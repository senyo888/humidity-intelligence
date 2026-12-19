"""Local Python client for one dedicated device. No HA account, retries or stored answers."""

from __future__ import annotations

import asyncio
import json
import math
import ssl
from contextlib import asynccontextmanager
from pathlib import Path

from hi_household_adapter.transport import DENIED, MAX_LINE, local, private_file, unique_keys

DISPLAY_SECONDS = 10.0


def _context(folder: Path):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_verify_locations(cafile=str(private_file(folder / "ca.pem")))
    ctx.load_cert_chain(
        private_file(folder / "device.pem"),
        private_file(folder / "device.key", True),
        password=lambda: b"",
    )
    return ctx


class DeviceBusy(RuntimeError):
    """Complete or cancel the current turn before starting another."""


def _finite_number(token):
    """Reject non-standard constants and exponents outside the client's range."""
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("Non-finite number")
    return value


def _reply(raw, request):
    """Validate a single v1 reply before handing it to speech or a display."""
    try:
        data = json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique_keys,
            parse_constant=_finite_number, parse_float=_finite_number,
        )
    except (ValueError, RecursionError):
        raise ValueError("Malformed household reply") from None
    if not isinstance(data, dict) or type(data.get("version")) is not int or data.pop("version") != 1:
        raise ValueError("Incompatible household protocol")
    if set(data) == {"tools"} and request.get("list") is True:
        tools = data["tools"]
        if isinstance(tools, list) and tools and all(isinstance(t, str) and t.strip() for t in tools):
            return data
    elif set(data) == {"clear"} and request.get("visible") is True and data["clear"] is True:
        return data
    elif (
        data.get("status") in ("answered", "unavailable", "denied")
        and all(isinstance(data.get(k), str) and data[k].strip() for k in ("reason", "answer"))
        and not data.keys() - {"status", "reason", "answer", "facts"}
        and isinstance(data.get("facts", {}), dict)
        and (data["status"] != "denied" or "facts" not in data)
        and (request.get("list") is not True or data["status"] == "denied")
    ):
        return data
    raise ValueError("Unexpected household reply")


class Device:
    """Use one connection per endpoint. Never send a signed-in turn via this client."""

    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self._lock = asyncio.Lock()

    @classmethod
    async def connect(cls, folder: Path, address: str = "127.0.0.1", port: int = 18766):
        ip = str(local(address))
        ctx = await asyncio.to_thread(_context, folder)
        async with asyncio.timeout(5):
            reader, writer = await asyncio.open_connection(
                ip, port, ssl=ctx, server_hostname=ip, ssl_shutdown_timeout=1
            )
        return cls(reader, writer)

    async def close(self):
        self.writer.close()
        try:
            await self.writer.wait_closed()
        except (OSError, TimeoutError):
            pass

    async def _exchange(self, request):
        if self.reader.at_eof() or self.writer.is_closing():
            raise ConnectionError("Device disconnected")
        buf = json.dumps(request, ensure_ascii=False, allow_nan=False).encode() + b"\n"
        if len(buf) > MAX_LINE:
            raise ValueError("Shorten the question.")
        try:
            async with asyncio.timeout(2):
                self.writer.write(buf)
                await self.writer.drain()
                raw = await self.reader.readline()
                if not raw or self.reader.at_eof() or self.writer.is_closing():
                    raise ConnectionError("Device disconnected")
                if not raw.endswith(b"\n"):
                    raise ValueError("Incomplete household reply")
                return _reply(raw, request)
        except BaseException:
            # A late response must never become the next resident's reply.
            self.writer.close()
            raise

    @asynccontextmanager
    async def _turn(self):
        if self._lock.locked():
            raise DeviceBusy("Finish the current turn first.")
        async with self._lock:
            yield

    async def call(self, tool: str, *, question=None, selected=None, layout=None, revision=None):
        """Use a discovered name with optional dashboard hints."""
        hints = {"question": question, "selected": selected, "layout": layout, "revision": revision}
        async with self._turn():
            return await self._exchange(
                {"tool": tool, **{k: v for k, v in hints.items() if v is not None}}
            )

    async def discover(self):
        async with self._turn():
            return await self._exchange({"list": True})

    async def ask(self, question: str, *, selected=None, layout=None, revision=None):
        """Ask when ready to deliver. Preserve the complete answer even for warnings."""
        hints = {"selected": selected, "layout": layout, "revision": revision}
        async with self._turn():
            return await self._exchange(
                {"question": question, **{k: v for k, v in hints.items() if v is not None}}
            )

    async def _display_exchange(self, request, deadline, render):
        """Consume exactly one response even if its view is dismissed mid-read."""

        clock = asyncio.get_running_loop().time

        async def receive():
            if clock() >= deadline:
                raise TimeoutError
            async with asyncio.timeout_at(deadline):
                return await self._exchange(request)

        pending = asyncio.create_task(receive())
        try:
            reply = await asyncio.shield(pending)
        except asyncio.CancelledError:
            # Clear before waiting. The turn remains locked until this one
            # response is discarded, never retried or given a fresh deadline.
            reusable = False
            try:
                render(None)
                (discarded,) = await asyncio.gather(pending, return_exceptions=True)
                reusable = (
                    clock() < deadline
                    and not self.reader.at_eof()
                    and not self.writer.is_closing()
                    and isinstance(discarded, dict)
                    and (
                        discarded == DENIED
                        or discarded == {"clear": True}
                        or discarded.get("status") in ("answered", "unavailable")
                    )
                )
            finally:
                if not reusable:
                    self.writer.close()
                    if not pending.done():
                        pending.cancel()
                        await asyncio.gather(pending, return_exceptions=True)
            raise
        # The shield resumes on a later loop turn. A withdrawal may have
        # closed this connection since the exchange accepted the frame.
        if self.reader.at_eof() or self.writer.is_closing():
            raise ConnectionError("Device disconnected")
        if clock() >= deadline:
            raise TimeoutError
        return reply

    async def display(self, question: str, render, notice, *, selected=None, layout=None, revision=None):
        """Use a synchronous local renderer. On cancellation or uncertainty clear immediately."""
        hints = {"selected": selected, "layout": layout, "revision": revision}
        async with self._turn():
            try:
                render(None)
                clock = asyncio.get_running_loop().time
                deadline = clock() + DISPLAY_SECONDS
                request = {
                    "question": question,
                    "display": True,
                    **{k: v for k, v in hints.items() if v is not None},
                }
                while clock() < deadline:
                    try:
                        reply = await self._display_exchange(request, min(deadline, clock() + 0.75), render)
                    except TimeoutError:
                        if clock() >= deadline:
                            return
                        raise
                    if clock() >= deadline or reply.get("clear") or "status" not in reply:
                        return
                    if reply["status"] != "answered":
                        # Clear the leased view first. Notices have a separate immediate output.
                        render(None)
                        notice(reply)
                        return
                    render(reply)
                    request = {"visible": True}
                    del reply
                    await asyncio.sleep(min(0.25, max(0, deadline - clock())))
            finally:
                render(None)
