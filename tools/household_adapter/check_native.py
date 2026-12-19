"""Standalone offline exercise with real HA options, TLS and synthetic HI data."""

import asyncio
import contextlib
import json
import os
import shutil
import socket
import sys
import tempfile
from datetime import UTC, datetime
from ipaddress import IPv4Address, IPv6Address
from pathlib import Path
from types import MappingProxyType
from unittest.mock import AsyncMock, Mock, patch

from homeassistant import bootstrap, core, loader
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.helpers import entity_registry as er

ADAPTER = "hi_household_adapter"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ADDRESS = "127.0.0.1"
QUESTIONS = {
    "hi_explain_ventilation_guidance": "Why should I open the windows?",
    "hi_explain_control": "Why is the fan running?",
    "hi_explain_stability": "Has the Stability Score changed?",
    "hi_get_humidification": "Is humidification needed?",
    "hi_get_output_monitoring": "Are the outputs reporting?",
    "hi_explain_dashboard": "What happens when I hold the logo?",
}


def audit(event, args):
    if (
        event in ("socket.bind", "socket.connect")
        and isinstance(args[1], tuple)
        and args[1][0] not in ("127.0.0.1", "::1")
    ):
        raise PermissionError("offline")


sys.addaudithook(audit)


@contextlib.contextmanager
def loopback_port():
    """Hand one reserved socket to asyncio through the port-only setup APIs."""
    loop = asyncio.get_running_loop()
    create_server = loop.create_server
    reserved = socket.socket()
    try:
        reserved.bind((ADDRESS, 0))
        selected = reserved.getsockname()[1]

        async def bind(factory, host=None, port=None, **options):
            nonlocal reserved
            if port != selected or host not in (ADDRESS, [ADDRESS], (ADDRESS,)):
                return await create_server(factory, host, port, **options)
            server = await create_server(factory, sock=reserved, **options)
            reserved = None  # asyncio owns the socket until server teardown.
            return server

        with patch.object(loop, "create_server", bind):
            yield selected
        assert reserved is None, "Listener did not acquire its reserved socket"
    finally:
        if reserved is not None:
            reserved.close()


def entry(domain, data, options):
    return ConfigEntry(
        domain=domain,
        version=1,
        minor_version=1,
        title="Example",
        source="user",
        unique_id=None,
        discovery_keys=MappingProxyType({}),
        subentries_data=[],
        data=data,
        options=options,
    )


async def check_reply_frames():
    """Each invalid envelope must close its stream before reaching the caller."""
    from client import Device
    from hi_household_adapter.transport import DENIED

    question, discovery, visible = {"question": "Why?"}, {"list": True}, {"visible": True}
    answer = {"version": 1, "status": "answered", "reason": "explained", "answer": "Example."}
    tools = {"version": 1, "tools": list(QUESTIONS)}
    clear = {"version": 1, "clear": True}
    for request, payload in (
        (question, []),
        (question, {"version": 1}),
        (question, {**answer, "version": 1.0}),
        (question, {**answer, "status": "other"}),
        (question, {**answer, "answer": None}),
        (question, {**answer, "reason": 1}),
        (question, {**answer, "facts": []}),
        (question, {**answer, "facts": {"values": [float("nan")]}}),
        (question, {**answer, "facts": {"value": float("inf")}}),
        (question, {**answer, "facts": {"value": float("-inf")}}),
        (question, b'{"version":1,"status":"answered","reason":"ok","answer":"Example.","facts":{"n":1e999}}'),
        (question, {"version": 1, **DENIED, "facts": {}}),
        (question, tools),
        (question, clear),
        (discovery, {**tools, "version": True}),
        (discovery, {**tools, "tools": [1]}),
        (discovery, answer),
        (visible, {**clear, "clear": 1}),
        (visible, {**clear, "answer": "Example."}),
        (visible, b'{"version":2,"version":1,"clear":true}'),
        (visible, b'\xff'),
    ):
        reader = asyncio.StreamReader()
        reader.feed_data((payload if isinstance(payload, bytes) else json.dumps(payload).encode()) + b"\n")
        writer = Mock(is_closing=Mock(return_value=False), drain=AsyncMock())
        try:
            await Device(reader, writer)._exchange(request)
        except ValueError:
            writer.close.assert_called_once_with()
        else:
            raise AssertionError("Malformed household reply accepted")
    print("PASS malformed and mismatched replies close their streams")


async def run(d):
    domain = "humidity_intelligence"
    sys.path.insert(0, d)
    shutil.copytree(ROOT / "custom_components" / domain, Path(d) / "custom_components" / domain)
    shutil.copytree(HERE / ADAPTER, Path(d) / "custom_components" / ADAPTER)
    from client import Device, DeviceBusy
    from provision import provision

    await check_reply_frames()
    bundle = Path(d) / "private"
    unsafe = Path(d) / "checkout"
    unsafe.mkdir()
    (unsafe / ".git").mkdir()
    try:
        provision(unsafe / "keys", ADDRESS, 1)
    except ValueError:
        assert not (unsafe / "keys").exists()
    else:
        raise AssertionError("Provisioning wrote into a checkout")
    # A buffered write can report its first failure on close.
    before = set(Path(d).iterdir())
    fdopen = os.fdopen
    closed = 0

    @contextlib.contextmanager
    def fail_on_close(*args, **kwargs):
        nonlocal closed
        with fdopen(*args, **kwargs) as stream:
            yield stream
        closed += 1
        if closed == 5:
            raise OSError("Synthetic close failure")

    with patch.object(os, "fdopen", fail_on_close):
        try:
            provision(bundle, ADDRESS, 2)
        except OSError:
            assert closed == 5 and set(Path(d).iterdir()) == before
        else:
            raise AssertionError("Incomplete kit published")

    raced = Path(d) / "raced"

    @contextlib.contextmanager
    def competing_destination(*args, **kwargs):
        with fdopen(*args, **kwargs) as stream:
            yield stream
        raced.mkdir(exist_ok=True)

    with patch.object(os, "fdopen", competing_destination):
        try:
            provision(raced, ADDRESS, 1)
        except FileExistsError:
            assert not any(raced.iterdir()) and set(Path(d).iterdir()) == before | {raced}
        else:
            raise AssertionError("Replaced an empty directory created during provisioning")
    before.add(raced)
    with patch.object(Path, "rename", side_effect=OSError("Synthetic publish failure")):
        try:
            provision(bundle, ADDRESS, 1)
        except OSError:
            assert set(Path(d).iterdir()) == before
        else:
            raise AssertionError("Expected publication failure")

    pins = provision(bundle, ADDRESS, 2)
    try:
        provision(bundle, ADDRESS, 1)
    except FileExistsError:
        assert set(Path(d).iterdir()) == before | {bundle}
    else:
        raise AssertionError("Existing device kit replaced")
    print("PASS failed provisioning cleanup, same-path retry and existing kit protection")
    bundle.joinpath(ADAPTER).rename(Path(d) / ADAPTER)
    pin_list = Path(d) / ADAPTER / "devices.txt"
    h = core.HomeAssistant(d)
    h.config.skip_pip = True
    loader.async_setup(h)
    try:
        config = {
            "homeassistant": {
                "name": "Offline",
                "latitude": 0,
                "longitude": 0,
                "elevation": 0,
                "time_zone": "UTC",
                "unit_system": "metric",
                "country": "GB",
                "language": "en",
            },
            "conversation": {},
        }
        with loopback_port() as port:
            config["http"] = {"server_host": [ADDRESS], "server_port": port}
            assert await bootstrap.async_from_config_dict(config, h)
        await h.async_start()
        print("running", h.state, flush=True)

        registry = er.async_get(h)
        eid = "humidifier.shared"
        old = registry.async_get_or_create(
            "humidifier", "example", "first", suggested_object_id="shared"
        )
        assert old.entity_id == eid
        h.states.async_set(eid, "off")
        settings = {"representative": True, "indoor_registry_ids": {}}
        telemetry = []
        now = datetime.now(UTC).timestamp()
        inside, outside = (21, 59), (19, 40)
        for place, temperature, humidity in (("inside", *inside), ("outside", *outside)):
            for role, value, unit in (("temperature", temperature, "°C"), ("humidity", humidity, "%")):
                row = registry.async_get_or_create(
                    "sensor", "example", place + role, original_device_class=role
                )
                h.states.async_set(
                    row.entity_id,
                    str(value),
                    {
                        "device_class": role,
                        "unit_of_measurement": unit,
                        "sample_exposure": place,
                        "sampled_at": now - 1,
                    },
                )
                if place == "outside":
                    settings[role] = row.id
                else:
                    telemetry.append(
                        {
                            "room": "Example",
                            "level": "level1",
                            "sensor_type": role,
                            "entity_id": row.entity_id,
                        }
                    )
                    settings["indoor_registry_ids"][row.entity_id] = row.id
        hi = entry(
            domain,
            {
                "humidifiers": {
                    level: {"enabled": True, "outputs": [eid]} for level in ("level1", "level2")
                }
            },
            {
                "mcp_read_only": True,
                "output_observation": {"enabled": True},
                "ventilation_guidance": settings,
                "telemetry": telemetry,
                "temperature_comfort_mode": "custom",
                "temperature_comfort_custom_low": 19,
                "temperature_comfort_custom_high": 24,
                "target_profile": "custom",
                "custom_target_low": 40,
                "custom_target_high": 55,
            },
        )
        await h.config_entries.async_add(hi)
        from dataclasses import asdict

        from homeassistant.const import __version__

        from custom_components.humidity_intelligence.household import (
            DASHBOARD,
            DENIED,
            TOOLS,
            get_household,
        )

        print("Core", __version__)
        assert hi.state is ConfigEntryState.LOADED
        await h.async_block_till_done()
        rt = h.data[domain][hi.entry_id]
        engine = rt["automation_engine"]
        assert get_household(h, hi.entry_id) is None

        async def choose(pin=None, enabled=True, before_save=None):
            manager = h.config_entries.options
            start = await manager.async_init(hi.entry_id)
            assert "options_household" in start["menu_options"]
            fid = start["flow_id"]
            result = await manager.async_configure(fid, {"next_step_id": "options_household"})
            assert result["step_id"] == "options_household"
            schema = result["data_schema"].schema
            req = {"household_answers": enabled}
            if any(str(k) == "household_connections" for k in schema):
                req["household_connections"] = []
            if pin is not None:
                selector = next(v for k, v in schema.items() if str(k) == "household_connections")
                opts = selector.config["options"]
                hits = [x["value"] for x in opts if x["label"] == ADAPTER + " · SHA-256 " + pin]
                assert len(hits) == 1
                req["household_connections"] = hits
            menu = await manager.async_configure(fid, req)
            assert "options_done" in menu["menu_options"]
            original = dict(hi.options)
            if before_save:
                before_save()
            saved = await manager.async_configure(fid, {"next_step_id": "options_done"})
            await h.async_block_till_done()
            assert h.data[domain][hi.entry_id]["automation_engine"] is engine
            if before_save:
                assert saved["type"] == "abort" and saved["reason"] == "household_connection_unavailable"
                assert dict(hi.options) == original
                return
            assert saved["type"] == "create_entry"
            assert hi.options["household_answers"] is enabled and len(
                hi.options["household_connections"]
            ) == int(pin is not None)

        assert (await h.config_entries.flow.async_init(ADAPTER, context={"source": "user"}))[
            "reason"
        ] == "enable_sharing"
        await choose()
        host = get_household(h, hi.entry_id)
        assert host and not host.connections()
        flow = h.config_entries.flow
        form = await flow.async_init(ADAPTER, context={"source": "user"})
        assert form["type"] == "form"
        from custom_components.hi_household_adapter import async_setup_entry
        from custom_components.hi_household_adapter.config_flow import HouseholdAdapterFlow
        from homeassistant.exceptions import ConfigEntryNotReady

        with socket.socket() as occupied:
            occupied.bind((ADDRESS, 0))
            occupied.listen()
            config = {"address": ADDRESS, "port": occupied.getsockname()[1], "hi_entry": hi.entry_id}
            try:
                await async_setup_entry(h, entry(ADAPTER, config, {}))
            except ConfigEntryNotReady as err:
                assert "port already in use" in str(err) and "unused port" in str(err)
            else:
                raise AssertionError("Opened an occupied port")

        # A replacement entry or a withdrawal at the last await must abort setup.
        set_unique_id = HouseholdAdapterFlow.async_set_unique_id
        entries = h.config_entries.async_entries
        replaced = False

        async def replace_entry(flow_instance, unique_id):
            nonlocal replaced
            result = await set_unique_id(flow_instance, unique_id)
            replaced = True
            return result

        def lookup(*args, **kwargs):
            if replaced and args == (domain,):
                return [Mock(state=ConfigEntryState.LOADED, options=hi.options, entry_id=hi.entry_id)]
            return entries(*args, **kwargs)

        with (
            patch.object(HouseholdAdapterFlow, "async_set_unique_id", replace_entry),
            patch.object(h.config_entries, "async_entries", lookup),
        ):
            aborted = await flow.async_configure(form["flow_id"], {"address": ADDRESS, "port": 18766})
        assert aborted["reason"] == "need_hi" and not entries(ADAPTER)
        form = await flow.async_init(ADAPTER, context={"source": "user"})

        async def withdraw(flow_instance, unique_id):
            result = await set_unique_id(flow_instance, unique_id)
            h.config_entries.async_update_entry(
                hi, options={**hi.options, "household_answers": False}
            )
            return result

        with patch.object(HouseholdAdapterFlow, "async_set_unique_id", withdraw):
            aborted = await flow.async_configure(form["flow_id"], {"address": ADDRESS, "port": 18766})
        assert aborted["reason"] == "enable_sharing" and not h.config_entries.async_entries(ADAPTER)
        await h.async_block_till_done()
        await choose()
        host = get_household(h, hi.entry_id)
        assert host and not host.connections()
        form = await flow.async_init(ADAPTER, context={"source": "user"})
        # Setup must reject wildcard addresses for both families before binding.
        wildcards = (str(IPv4Address(0)), str(IPv6Address(0)))
        with loopback_port() as port:
            for bad in (*wildcards, "example.invalid", "192.0.2.1"):
                form = await flow.async_configure(form["flow_id"], {"address": bad, "port": port})
                assert form["errors"].get("address") == "invalid_address"
            form = await flow.async_configure(form["flow_id"], {"address": "127.0.0.2", "port": port})
            assert form["errors"].get("address") == "certificate_address"
            assert not h.config_entries.async_entries(ADAPTER)
            key = Path(d) / ADAPTER / "server.key"
            await asyncio.to_thread(key.chmod, 0o644)
            form = await flow.async_configure(form["flow_id"], {"address": ADDRESS, "port": port})
            assert form["errors"]["base"] == "invalid_keys"
            await asyncio.to_thread(key.chmod, 0o600)
            result = await flow.async_configure(form["flow_id"], {"address": ADDRESS, "port": port})
        adapter = result["result"]
        assert adapter.state is ConfigEntryState.LOADED, adapter.state
        assert set(adapter.data) == {"address", "hi_entry", "port"}
        assert Path(
            sys.modules["custom_components.humidity_intelligence.household"].__file__
        ).is_relative_to(d)
        assert Path(sys.modules["custom_components." + ADAPTER].__file__).is_relative_to(d)
        print("HI and separate companion loaded from the temporary configuration")
        print("PASS occupied port, HI replacement, sharing withdrawal and certificate IP mismatch")

        async def connect(number=1):
            return await Device.connect(bundle / f"device-{number}", ADDRESS, port)

        async def rejected(client, *, malformed=False):
            try:
                if malformed:
                    assert await asyncio.wait_for(client.reader.read(1), 3) == b""
                else:
                    with contextlib.suppress(OSError, TimeoutError):
                        await asyncio.wait_for(client.reader.read(), 3)
                assert client.reader.at_eof() or client.writer.is_closing()
            finally:
                await client.close()

        # No client certificate, and a certificate signed by a different device CA.
        import ssl

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cafile=str(bundle / "device-1/ca.pem"))

        async def failed_handshake(context):
            try:
                cr, cw = await asyncio.open_connection(
                    ADDRESS, port, ssl=context, server_hostname=ADDRESS
                )
            except ssl.SSLError:
                return
            await rejected(Device(cr, cw))

        await failed_handshake(ctx)
        other = Path(d) / "other"
        provision(other, ADDRESS, 1)
        ctx.load_cert_chain(other / "device-1/device.pem", other / "device-1/device.key")
        await failed_handshake(ctx)
        # Also verify the other direction. A device must reject an untrusted server.
        try:
            await Device.connect(other / "device-1", ADDRESS, port)
        except ssl.SSLCertVerificationError:
            pass
        else:
            raise AssertionError("Untrusted server certificate accepted")
        assert not host.connections()
        # The five minute offer boundary applies even if a selection arrives during a read.
        from custom_components.hi_household_adapter import transport
        from custom_components.humidity_intelligence import household

        with (
            patch.object(transport, "monotonic", return_value=0) as clock,
            patch.object(household, "monotonic", clock),
        ):
            early = await connect()
            assert await early.discover() == asdict(DENIED)
            # Use HA's real menu dispatch. Keeping the draft must not approve
            # the stream, reload HI or trap the user on the confirmation form.
            manager = h.config_entries.options
            fid = (await manager.async_init(hi.entry_id))["flow_id"]
            await manager.async_configure(fid, {"next_step_id": "options_gates"})
            await manager.async_configure(fid, {"alert_only_mode": True})
            await manager.async_configure(fid, {"next_step_id": "options_household"})
            await manager.async_configure(fid, {
                "household_answers": True, "household_connections": list(host.connections()),
            })
            prompt = await manager.async_configure(fid, {"next_step_id": "options_done"})
            assert prompt["type"] == "form" and prompt["step_id"] == "options_done"
            menu = await manager.async_configure(fid, {"action": "edit"})
            assert "options_household" in menu["menu_options"]
            manager.async_abort(fid)
            assert h.data[domain][hi.entry_id]["automation_engine"] is engine
            assert await early.discover() == asdict(DENIED)
            clock.return_value = transport.OFFER_TIMEOUT - 1
            await choose(pins["device-1"])
            clock.return_value = transport.OFFER_TIMEOUT + 1
            assert (await early.discover())["tools"] == list(TOOLS)
            await early.close()

            clock.return_value = 0
            late = await connect()
            assert await late.discover() == asdict(DENIED)

            def expire():
                clock.return_value = transport.OFFER_TIMEOUT

            await choose(pins["device-1"], before_save=expire)
            assert not host.connections()
            await rejected(late)
        assert not host.connections()
        print("PASS approval before expiry retained, save at expiry rejected without changing options")
        # An interrupted read cannot supply its answer to the next question.
        waiting = await connect()
        blocked = asyncio.Event()

        async def hold():
            blocked.set()
            await asyncio.Future()

        with patch.object(waiting.reader, "readline", hold):
            task = asyncio.create_task(waiting.discover())
            await asyncio.wait_for(blocked.wait(), 1)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        assert waiting.writer.is_closing()
        await waiting.close()
        # Losing an in-flight frame cannot leave an ambiguous exchange on
        # the same stream. Prove both timeout and second cancellation.
        async def fail_interruption(cancel_again):
            device = await connect()
            blocked.clear()
            cleared = asyncio.Event()

            def clear(reply):
                assert reply is None
                if blocked.is_set():
                    cleared.set()

            with patch.object(device.reader, "readline", hold):
                job = asyncio.create_task(device.display(QUESTIONS[DASHBOARD], clear, clear))
                await asyncio.wait_for(blocked.wait(), 1)
                job.cancel()
                await asyncio.wait_for(cleared.wait(), 0.4)
                if cancel_again:
                    job.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.wait_for(job, 1.2)
                assert job.cancelled() and device.writer.is_closing()
            await device.close()

        await fail_interruption(False)
        await fail_interruption(True)
        # A loss observed after the child reads a valid reply but before the
        # parent resumes must suppress both the response and any notice.
        closing = await connect()
        assert await closing.discover() == asdict(DENIED)
        await choose(pins["device-1"])
        original_exchange = closing._exchange

        async def close_after_frame(request):
            reply = await original_exchange(request)
            assert reply["status"] == "answered"
            asyncio.get_running_loop().call_soon(closing.writer.close)
            return reply

        on_loss = []
        with patch.object(closing, "_exchange", close_after_frame):
            try:
                await closing.display(QUESTIONS[DASHBOARD], on_loss.append, on_loss.append)
            except ConnectionError:
                pass
            else:
                raise AssertionError("Disconnected display accepted a reply")
        assert on_loss and not any(on_loss)
        await closing.close()
        await choose()

        # Revoking an approved route while a dismissed reply is draining
        # must never revive the grant or disclose that reply.
        retiring = await connect()
        assert await retiring.discover() == asdict(DENIED)
        await choose(pins["device-1"])
        held, unblock, erased = asyncio.Event(), asyncio.Event(), asyncio.Event()
        read_frame = retiring.reader.readline

        async def hold_approved_reply():
            line = await read_frame()
            assert json.loads(line)["status"] == "answered"
            held.set()
            await unblock.wait()
            return line

        def withdrawn_frame(frame):
            assert frame is None
            if held.is_set():
                erased.set()

        with patch.object(retiring.reader, "readline", hold_approved_reply):
            job = asyncio.create_task(retiring.display(QUESTIONS[DASHBOARD], withdrawn_frame, withdrawn_frame))
            await asyncio.wait_for(held.wait(), 1)
            job.cancel()
            await asyncio.wait_for(erased.wait(), 0.4)
            await choose()
            unblock.set()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait_for(job, 1)
            assert job.cancelled()
        await rejected(retiring)
        panel = await connect()
        speaker = await connect(2)
        for device in [panel, speaker]:
            assert await device.discover() == asdict(DENIED)
            assert await device.ask(QUESTIONS[DASHBOARD]) == asdict(DENIED)
        await choose(pins["device-1"])
        assert set((await panel.discover())["tools"]) == set(QUESTIONS) == set(TOOLS)
        assert await panel._exchange({"visible": True}) == {"clear": True}
        with patch.object(type(h.services), "async_call", new_callable=AsyncMock) as writes:
            for topic, q in QUESTIONS.items():
                assert await speaker.ask(q) == asdict(DENIED)
                answer = await panel.ask(q)
                direct = await panel.call(topic, question=q if topic == DASHBOARD else None)
                assert answer == direct and answer["status"] in {"answered", "unavailable"}
                assert not any(
                    k in json.dumps(answer)
                    for k in (hi.entry_id, adapter.entry_id, "sensor.", eid, "Example")
                )
                if topic == "hi_explain_ventilation_guidance":
                    assert answer["reason"] == "help_lower"
                if topic == "hi_explain_stability":
                    assert answer["status"] == "unavailable"
                print(topic, answer["status"], answer["reason"])
            for req in (
                {"question": "Why should I open the windows?", "user_id": "owner"},
                {"tool": DASHBOARD, "revision": True},
                {"list": 1},
                {"display": True},
                {"mode": "resident"},
            ):
                assert (await panel._exchange(req))["reason"] == "invalid_request"
            assert (await panel.ask("Open the windows"))["reason"] == "refused"
            assert (await panel.ask("Why is it red?"))["reason"] == "clarify"
            assert (await panel.ask("Why now?", selected="logo", layout="v2_tablet", revision=68))[
                "reason"
            ] == "help_lower"
            assert (await panel.ask("Why now?", selected="logo", layout="v2_mobile", revision=1))[
                "reason"
            ] == "unsupported_revision"
            writes.assert_not_awaited()
        frames, notices = [], []
        await panel.display("Why is the logo red now?", frames.append, notices.append)
        assert frames[-1] is None and notices[-1]["reason"] == "unverified_colour"
        assert "alert" in notices[-1]["answer"].lower()
        # Hold a genuine initial or visibility response. Clear before draining it,
        # then ask a different question on the same still-approved connection.
        async def interrupt_display(device, poll):
            received, release, cleared = asyncio.Event(), asyncio.Event(), asyncio.Event()
            seen = []
            notices_before = len(notices)
            original = device.reader.readline

            async def hold_response():
                line = await original()
                if device is speaker:
                    assert json.loads(line) == {"version": 1, **asdict(DENIED)}
                if not poll or seen:
                    received.set()
                    await release.wait()
                return line

            def paint(reply):
                if reply is not None:
                    seen.append(reply)
                elif received.is_set():
                    cleared.set()

            with patch.object(device.reader, "readline", hold_response):
                showing = asyncio.create_task(device.display(QUESTIONS[DASHBOARD], paint, notices.append))
                await asyncio.wait_for(received.wait(), 2)
                showing.cancel()
                await asyncio.wait_for(cleared.wait(), 0.4)
                assert len(seen) == int(poll) and not showing.done()
                release.set()
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.wait_for(showing, 1)
                assert showing.cancelled() and len(seen) == int(poll)
            assert len(notices) == notices_before and not device.writer.is_closing()
            if device is speaker:
                assert await speaker.discover() == asdict(DENIED)
            else:
                assert (await panel.ask(QUESTIONS["hi_explain_ventilation_guidance"]))["reason"] == "help_lower"
        await interrupt_display(speaker, False)
        await interrupt_display(panel, False)
        await interrupt_display(panel, True)
        # A completed frame can be delivered after the individual read
        # deadline even with time left on the ten-second display.
        async def delayed_initial(request):
            reply = await exchange(request)
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(1)
            return reply

        exchange = panel._exchange
        expired = []
        with patch.object(panel, "_exchange", delayed_initial):
            try:
                await panel.display(QUESTIONS[DASHBOARD], expired.append, expired.append)
            except TimeoutError:
                pass
            else:
                raise AssertionError("Late display was accepted")
        assert expired and not any(expired)
        print("PASS display interruption, withdrawal, cancellation deadlines and reuse")
        # Simulate delivery at the very end of the display lifetime. A valid
        # answer handed off by HI can still arrive too late at the device.
        import client as shared_client

        on_time = []

        async def delayed_poll(request):
            reply = await exchange(request)
            if request.get("visible"):
                assert reply["status"] == "answered"
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.sleep(1)
                on_time.append("late reply")
            return reply

        with (
            patch.object(shared_client, "DISPLAY_SECONDS", 0.6),
            patch.object(panel, "_exchange", delayed_poll),
        ):
            await panel.display(QUESTIONS[DASHBOARD], on_time.append, notices.append)
        assert [item for item in on_time if item] == [on_time[1], "late reply"] and on_time[-1] is None
        frames.clear()
        display = asyncio.create_task(panel.display(QUESTIONS[DASHBOARD], frames.append, notices.append))
        async with asyncio.timeout(3):
            while len([x for x in frames if x]) < 2:
                await asyncio.sleep(0.05)
        try:
            await asyncio.wait_for(panel.ask(QUESTIONS[DASHBOARD]), 0.2)
        except DeviceBusy:
            pass
        else:
            raise AssertionError("A busy display queued another question")
        await choose()
        with contextlib.suppress(OSError):
            await asyncio.wait_for(display, 3)
        assert frames[-1] is None
        await rejected(panel)
        assert await speaker.discover() == asdict(DENIED)
        await choose(pins["device-2"])
        for q in QUESTIONS.values():
            assert (await speaker.ask(q))["status"] in ("answered", "unavailable")
        await speaker.close()
        new = await connect(2)
        assert await new.discover() == asdict(DENIED)
        await choose(pins["device-2"])
        assert (await new.discover())["tools"]
        # Changing the provisioning allowlist retires a connected approved device.
        await asyncio.to_thread(pin_list.write_text, pins["device-1"] + "\n")
        await rejected(new)
        await rejected(await connect(2))
        # Rejected frames must never be treated as a second valid question.
        for raw in (b'{"question":"A","question":"B"}\n', b"x" * 2050 + b"\n", b"\xff\n"):
            bad = await connect()
            bad.writer.write(raw)
            await bad.writer.drain()
            await rejected(bad, malformed=True)
        active = await connect()
        assert await active.discover() == asdict(DENIED)
        await choose(pins["device-1"])
        assert (await active.discover())["tools"]
        await choose(enabled=False)
        await rejected(active)
        assert get_household(h, hi.entry_id) is None
        await rejected(await connect())
        await choose()
        fresh = await connect()
        assert await fresh.discover() == asdict(DENIED)
        await choose(pins["device-1"])
        assert (await fresh.discover())["tools"]
        # No TLS client hello. An incomplete handshake cannot hold unloading open.
        pending_reader, pending = await asyncio.open_connection(ADDRESS, port)
        await asyncio.sleep(0.05)
        # A different broken writer cannot skip cancellation of either session.
        listener = adapter.runtime_data
        broken = Mock()
        broken.close.side_effect = OSError
        extra = asyncio.create_task(asyncio.sleep(30))
        listener.clients[extra] = broken
        extra.add_done_callback(listener.finished)
        assert await asyncio.wait_for(h.config_entries.async_unload(adapter.entry_id), 3)
        assert extra.cancelled() and broken.transport.abort.called
        assert not listener.clients
        assert await asyncio.wait_for(pending_reader.read(1), 5) == b""
        pending.close()
        await rejected(fresh)
        assert not get_household(h, hi.entry_id).connections()
        assert h.data[domain][hi.entry_id]["automation_engine"] is engine
        print(
            "PASS certificate, selection, denial, six tools, no actions, display clearing, reapproval, pin removal, disable and unload"
        )
        assert await h.config_entries.async_unload(hi.entry_id)
    finally:
        await h.async_stop(force=True)


async def main():
    with tempfile.TemporaryDirectory() as d:
        await asyncio.wait_for(run(d), 60)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    asyncio.run(main())
