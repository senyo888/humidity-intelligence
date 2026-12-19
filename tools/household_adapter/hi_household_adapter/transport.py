"""Dedicated local TLS transport. HI alone grants and renders household answers."""

from __future__ import annotations

import asyncio
import json
import re
import ssl
import stat
from contextlib import suppress
from dataclasses import asdict
from hashlib import sha256
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from time import monotonic

NETWORKS = tuple(
    IPv4Network(s) for s in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
MAX_CLIENTS = 12
MAX_LINE = 2048
OFFER_TIMEOUT = 300
CHECK_INTERVAL = 1.0
ALLOWED = {"question", "tool", "layout", "revision", "selected", "display"}
DENIED = {"status": "denied", "reason": "access", "answer": "I can’t share that information here."}
INVALID = {
    "status": "unavailable",
    "reason": "invalid_request",
    "answer": "Please ask about one HI item at a time.",
}


def local(value: str) -> IPv4Address:
    """Use an explicit literal address. Never resolve a name or bind a wildcard."""
    if type(value) is not str:
        raise ValueError("Expected a local IPv4 address")
    ip = IPv4Address(value)
    if not any(ip in net for net in NETWORKS):
        raise ValueError("Expected a local IPv4 address")
    return ip


def private_file(path: Path, secret=False):
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular provisioning file")
    if secret and stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError("Restrict the key to its owner")
    return path


def permitted(folder: Path) -> frozenset[str]:
    """Removing a device pin also revokes existing sessions on the next check."""
    raw = private_file(folder / "devices.txt").read_bytes()
    pins = raw.decode("ascii").splitlines()
    if not 1 <= len(pins) <= MAX_CLIENTS or not all(re.fullmatch("[0-9a-f]{64}", p) for p in pins):
        raise ValueError("Invalid device list")
    return frozenset(pins)


class CertificateAddressError(ValueError):
    """The leaf certificate does not identify the requested IP address."""


def server_context(folder: Path, address: IPv4Address):
    # Only the HA server needs X.509 parsing. The device client stays stdlib-only.
    from cryptography import x509

    permitted(folder)
    certificate = private_file(folder / "server.pem")
    leaf = x509.load_pem_x509_certificate(certificate.read_bytes())
    try:
        names = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        raise CertificateAddressError from None
    except (x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise ValueError("Invalid server certificate") from None
    if address not in names.get_values_for_type(x509.IPAddress):
        raise CertificateAddressError
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.num_tickets = 0
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(cafile=str(private_file(folder / "ca.pem")))
    ctx.load_cert_chain(
        certificate,
        private_file(folder / "server.key", True),
        password=lambda: b"",
    )
    return ctx


def unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Ambiguous object")
    return data


def respond(host, route, request):
    """Answer now. Only HI holds a pending reply or a short display lease."""
    if not (tools := host.discover(route)):
        return DENIED
    if not isinstance(request, dict):
        return INVALID
    if set(request) == {"list"} and request["list"] is True:
        return {"tools": list(tools)}
    if set(request) == {"visible"} and request["visible"] is True:
        answer = host.visible(route)
        return asdict(answer) if answer else {"clear": True}
    if set(request) - ALLOWED or not request.keys() & {"tool", "selected", "question"}:
        return INVALID
    if any(
        type(value) is not (bool if key == "display" else int if key == "revision" else str)
        for key, value in request.items()
    ):
        return INVALID
    args = request.copy()
    display = args.pop("display", False)
    ref = host.begin(route, **args)
    return asdict(host.deliver(route, ref, display=display))


def close_stream(writer):
    try:
        writer.close()
    except Exception:  # noqa: BLE001 - isolate transport failure on teardown
        # One failing client cannot keep other connections alive.
        with suppress(Exception):
            writer.transport.abort()


class Listener:
    """Own only this companion's sockets. Never use a Home Assistant identity."""

    def __init__(self, hass, entry, get_host, folder):
        self.hass = hass
        self.entry = entry
        self.get_host = get_host
        self.folder = folder
        self.clients = {}
        self.server = None
        self.closed = False

    async def start(self):
        addr = local(self.entry.data["address"])
        port = self.entry.data["port"]
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("Invalid local port")
        ctx = await self.hass.async_add_executor_job(server_context, self.folder, addr)
        self.server = await asyncio.start_server(
            self.accept,
            str(addr),
            port,
            ssl=ctx,
            limit=MAX_LINE,
            backlog=MAX_CLIENTS,
            ssl_handshake_timeout=4,
            ssl_shutdown_timeout=1,
        )

    def accept(self, reader, writer):
        if self.closed or len(self.clients) >= MAX_CLIENTS:
            close_stream(writer)
            return
        task = asyncio.create_task(self.serve(reader, writer))
        self.clients[task] = writer
        task.add_done_callback(self.finished)

    def finished(self, task):
        close_stream(self.clients.pop(task))
        if not task.cancelled():
            task.exception()  # No peer-supplied input or exception text in HA logs.

    async def close(self):
        self.closed = True
        if self.server:
            self.server.close()
        current = tuple(self.clients.items())
        for task, writer in current:
            task.cancel()
            close_stream(writer)
        if current:
            await asyncio.wait([task for task, _ in current], timeout=2)
            for _, writer in current:
                with suppress(Exception):
                    writer.transport.abort()
        if self.server:
            self.server.abort_clients()
            with suppress(TimeoutError):
                async with asyncio.timeout(2):
                    await self.server.wait_closed()

    async def serve(self, reader, writer):
        host = route = None
        try:
            peer = local(writer.get_extra_info("peername")[0])
            if peer.is_loopback != local(self.entry.data["address"]).is_loopback:
                return
            tls = writer.get_extra_info("ssl_object")
            pin = sha256(tls.getpeercert(binary_form=True)).hexdigest()
            if pin not in await self.hass.async_add_executor_job(permitted, self.folder):
                return
            host = self.get_host()
            if not host or self.closed:
                return
            route = host.offer(self.entry, writer, local_only=True)
            if not route:
                return
            offer_timeout = getattr(host, "offer_timeout", None)
            deadline = monotonic() + (offer_timeout if offer_timeout is not None else OFFER_TIMEOUT)
            approved = False
            while not self.closed:
                try:
                    async with asyncio.timeout(CHECK_INTERVAL):
                        line = await reader.readline()
                    if not line.endswith(b"\n") or len(line) > MAX_LINE or reader.at_eof():
                        return
                except TimeoutError:
                    line = None
                # Recheck admission after every wait, including idle displays.
                if (
                    pin not in await self.hass.async_add_executor_job(permitted, self.folder)
                    or self.closed
                    or writer.is_closing()
                    or self.get_host() is not host
                ):
                    return
                expired = not approved and monotonic() >= deadline
                # Older HI hosts cannot distinguish an on-time grant from a
                # late one. Keep their original conservative cutoff.
                if expired and offer_timeout is None:
                    return
                if host.discover(route):
                    approved = True
                elif approved or expired:
                    return
                if line is None:
                    continue
                request = json.loads(line.decode("utf-8"), object_pairs_hook=unique_keys)
                reply = respond(host, route, request)
                writer.write(json.dumps({"version": 1, **reply}, allow_nan=False).encode() + b"\n")
                del reply, request, line
                async with asyncio.timeout(2):
                    await writer.drain()
                await asyncio.sleep(0.05)
        finally:
            if route is not None:
                host.disconnect(route)
