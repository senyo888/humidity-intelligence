"""Provider recovery and independent AQ timers on a controlled monotonic clock."""

import asyncio
from types import SimpleNamespace

from test_runtime_card_sanity import ENTRY_ID, _FakeHass, _FakeState, _load_target_modules


FAN, RELAY = "fan.example", "switch.example"
FIRST, SECOND, CO = "sensor.example_iaq_a", "sensor.example_iaq_b", "sensor.example_co"


def _fixture(*, first=2, second=1, emergency=False, speed=100):
    module, _ = _load_target_modules()

    def lane(speed, minutes):
        return dict(enabled=True, outputs=[FAN, RELAY], triggers=["iaq_bad"],
                    thresholds={"iaq_bad": 75}, output_level=speed, run_duration=minutes)

    entry = SimpleNamespace(entry_id=ENTRY_ID, options={}, data={
        "target_profile": "winter",
        "telemetry": [
            dict(entity_id="sensor.example_rh", sensor_type="humidity", level="level1", room="Sample A"),
            dict(entity_id="sensor.example_t", sensor_type="temperature", level="level1", room="Sample A"),
            dict(entity_id=FIRST, sensor_type="iaq", level="level1", room="Sample A"),
            dict(entity_id=SECOND, sensor_type="iaq", level="level2", room="Sample B"),
            dict(entity_id=CO, sensor_type="co", level="level1", room="Sample A"),
        ],
        # Reverse configuration order to expose accidental tie breaks.
        "aq": {"level2": lane(33, second), "level1": lane(speed, first)},
    })
    hass = _FakeHass(entry, {
        "sensor.example_rh": _FakeState(55), "sensor.example_t": _FakeState(20),
        FIRST: _FakeState(40), SECOND: _FakeState(90),
        CO: _FakeState(200 if emergency else 0, {"unit_of_measurement": "ppm"}),
        FAN: _FakeState("off"), RELAY: _FakeState("off"),
    })
    engine = module.HIAutomationEngine(hass, entry)
    clock = [10000]
    engine._monotonic = lambda: clock[0]
    return engine, clock, hass.data[module.DOMAIN][ENTRY_ID]["hi_input_booleans"]


def _calls(engine):
    calls = engine.hass.services.calls
    result = [(data["entity_id"], service, data.get("percentage"))
              for domain, service, data, _ in calls if domain in ("fan", "switch")]
    calls.clear()
    return result


async def _report(engine, eid, value, **attrs):
    states = engine.hass.states._values
    old = states.get(eid)
    states[eid] = _FakeState(value, attrs)
    await engine._handle_change(SimpleNamespace(data={
        "entity_id": eid, "old_state": old, "new_state": states[eid],
    }))
    if task := engine._recovery_task:
        await task


def test_ordinary_retries_are_per_target_and_changed_intent_rearms():
    async def run():
        engine, clock, flags = _fixture(first=120)
        engine.hass.states._values[FAN] = _FakeState("unknown")
        try:
            await engine.async_start()
            expected = [(FAN, "turn_on", None), (FAN, "set_percentage", 100), (RELAY, "turn_on", None)]
            assert _calls(engine) == expected
            for elapsed in (1, 29, 30, 31, 149, 150, 151, 900):
                clock[0] = 10000 + elapsed
                await engine._periodic_check(None)
                assert _calls(engine) == (expected if elapsed in (30, 150) else [])
            await _report(engine, SECOND, 40)
            assert _calls(engine) == [(FAN, "turn_on", None), (FAN, "set_percentage", 33)]
            for key in ("air_isolate_fan_outputs", "air_control_manual_override"):
                flags[key].is_on = True
                await engine.async_request_evaluate()
                assert not _calls(engine)
                flags[key].is_on = False
                await engine.async_request_evaluate()
                assert _calls(engine) == [
                    (FAN, "turn_on", None), (FAN, "set_percentage", 33), (RELAY, "turn_on", None)
                ]
            await _report(engine, CO, 200, unit_of_measurement="ppm")
            assert sorted(_calls(engine)) == sorted(expected)
        finally:
            await engine.async_stop()

    asyncio.run(run())


def test_reported_stop_after_speed_mismatch_reopens_only_that_fan_on_next_evaluation():
    async def run(shared):
        engine, clock, _ = _fixture(first=120, speed=66)
        if shared:
            engine.humidifiers["level1"] = dict(enabled=True, outputs=[FAN], band_adjust=0)
        start = [(FAN, "turn_on", None), (FAN, "set_percentage", 66)]

        async def check(elapsed):
            clock[0] = 10000 + elapsed
            await engine._periodic_check(None)
            return _calls(engine)

        try:
            await engine.async_start()
            assert _calls(engine) == start + [(RELAY, "turn_on", None)]
            for elapsed in (30, 150):
                await _report(engine, FAN, "on", percentage=75)
                assert not _calls(engine)
                assert await check(elapsed) == start[1:] + [(RELAY, "turn_on", None)]
            await _report(engine, FAN, "on", percentage=70)
            assert not await check(900)
            await _report(engine, FAN, "off")
            assert not _calls(engine)
            if shared:
                await _report(engine, FAN, "off", percentage=0)
                await _report(engine, FAN, "on", percentage=75)
                await _report(engine, FAN, "off")
                assert not _calls(engine)
            assert await check(901) == start
            for elapsed in (902, 931, 1051, 1500):
                await _report(engine, FAN, "off")
                assert not _calls(engine)
                assert await check(elapsed) == (start if elapsed in (931, 1051) else [])
        finally:
            await engine.async_stop()

    for shared in (False, True):
        asyncio.run(run(shared))


def test_unreported_stop_does_not_reopen_a_fixed_request():
    async def run(marker):
        engine, clock, _ = _fixture(first=120, speed=66)
        engine.hass.states._values[FAN] = _FakeState("on", {"percentage": 75})
        try:
            await engine.async_start()
            _calls(engine)
            for elapsed in (30, 150):
                clock[0] = 10000 + elapsed
                await engine._periodic_check(None)
                assert (FAN, "set_percentage", 66) in _calls(engine)
            await _report(engine, FAN, "off", **{marker: True})
            assert not _calls(engine)
            clock[0] += 300
            await engine._periodic_check(None)
            assert not _calls(engine)
        finally:
            await engine.async_stop()

    for marker in ("assumed_state", "restored"):
        asyncio.run(run(marker))


def test_feedback_flapping_is_bounded_and_normal_co_inputs_are_unrestricted():
    async def run(emergency, gap):
        engine, _, _ = _fixture(emergency=emergency)
        try:
            await engine.async_start()
            _calls(engine)
            for _ in range(8):
                await _report(engine, RELAY, gap)
                await _report(engine, RELAY, "off")
            assert _calls(engine) == [(RELAY, "turn_on", None)]
            await engine._periodic_check(None)
            writes = _calls(engine)
            assert writes.count((RELAY, "turn_on", None)) == int(emergency)
            if emergency:
                assert RELAY in engine._co_recovery_rechecks
            await _report(engine, RELAY, "on")
            assert RELAY not in engine._co_recovery_rechecks
        finally:
            await engine.async_stop()

    for emergency in (False, True):
        for gap in ("unknown", "unavailable"):
            asyncio.run(run(emergency, gap))


def test_co_rechecks_first_reliable_speed_after_losing_confidence_or_a_reload():
    async def run(marker):
        engine, _, _ = _fixture(emergency=True)
        engine.hass.states._values[FAN] = _FakeState("on", {"percentage": 100})
        try:
            await engine.async_start()
            assert _calls(engine) == [(RELAY, "turn_on", None)]
            if marker == "unknown":
                await _report(engine, FAN, "unknown")
            elif marker == "reload":
                await _report(engine, FAN, "unavailable", restored=True)
                await _report(engine, FAN, "on", percentage=100)
            else:
                await _report(engine, FAN, "on", percentage=100, **{marker: True})
            await _report(engine, FAN, "on", percentage=33)
            assert _calls(engine) == [(FAN, "set_percentage", 100)]
            await _report(engine, FAN, "on", percentage=66)
            assert not _calls(engine)
        finally:
            await engine.async_stop()

    for marker in ("unknown", "assumed_state", "restored", "reload"):
        asyncio.run(run(marker))


def test_newer_lower_aq_demand_survives_provider_outage_then_hands_back():
    async def run():
        engine, clock, _ = _fixture()
        try:
            await engine.async_start()
            assert (FAN, "set_percentage", 100) in _calls(engine)
            await _report(engine, FAN, "on", percentage=100)
            await _report(engine, RELAY, "on")
            clock[0] += 5
            await _report(engine, SECOND, 52)
            assert _calls(engine) == [(FAN, "set_percentage", 33)]
            data = engine.hass.data["humidity_intelligence"][ENTRY_ID]
            assert "For air quality in Level 2, HI selected 33%" in data["runtime_reason"]
            assert data["runtime_reason"].endswith("IAQ 52.0 <= threshold 75.")
            await _report(engine, FAN, "on", percentage=33)
            await _report(engine, SECOND, 90)
            assert "For air quality in Level 2, HI selected 33%" in data["runtime_reason"]
            assert data["runtime_reason"].endswith("recent trigger.")
            await _report(engine, FAN, "unavailable")
            await _report(engine, FAN, "on", percentage=100)
            assert _calls(engine) == [(FAN, "set_percentage", 33)]
            await _report(engine, FAN, "on", percentage=33)
            clock[0] += 61
            await engine.async_request_evaluate()
            assert _calls(engine) == [(FAN, "set_percentage", 100)]
            assert "For air quality in Level 1, HI selected 100%" in data["runtime_reason"]
            assert data["runtime_reason"].endswith("IAQ 40.0 <= threshold 75.")
        finally:
            await engine.async_stop()

    asyncio.run(run())


def test_simultaneous_aq_owners_resolve_once_and_no_action_gate_only_retires_expiry():
    async def run():
        engine, clock, flags = _fixture(first=1, second=3)
        engine.hass.states._values[SECOND] = _FakeState(40)
        engine.time_gate = {"enabled": False, "outside_action": "no_action"}
        engine.presence_gate = {"enabled": True, "entities": ["binary_sensor.example"],
                                "present_states": ["on"], "away_states": ["off"]}
        engine.hass.states._values["binary_sensor.example"] = _FakeState("on")
        try:
            await engine.async_start()
            assert _calls(engine) == [
                (FAN, "turn_on", None), (FAN, "set_percentage", 33), (RELAY, "turn_on", None)
            ]
            await _report(engine, "binary_sensor.example", "off")
            for offset, expected in ((61, (False, True)), (181, (False, False))):
                clock[0] = 10000 + offset
                await engine.async_request_evaluate()
                assert (flags["air_aq_downstairs_active"].is_on, flags["air_aq_upstairs_active"].is_on) == expected
                assert not _calls(engine)
            assert not engine._aq_trigger_order
            assert not engine._aq_deadlines
        finally:
            await engine.async_stop()

    asyncio.run(run())


def test_aq_only_release_survives_missing_service_and_ends_at_confirmed_feedback():
    async def run():
        engine, clock, flags = _fixture(first=1)
        try:
            await engine.async_start()
            _calls(engine)
            await _report(engine, FAN, "on", percentage=100)
            await _report(engine, RELAY, "on")
            await _report(engine, FIRST, 90)
            clock[0] += 61
            engine.hass.services.has_service = lambda *_: False
            await engine.async_request_evaluate()
            assert not _calls(engine)
            engine.hass.services.has_service = lambda *_: True
            release = [(FAN, "set_preset_mode", None), (RELAY, "turn_off", None)]
            for offset in (0, 30, 150, 450):
                clock[0] = 10061 + offset
                await engine.async_request_evaluate()
                if offset == 450:
                    assert not _calls(engine)
                    await engine._periodic_check(None)
                assert _calls(engine) == release
            flags["air_isolate_fan_outputs"].is_on = True
            await engine.async_request_evaluate()
            await _report(engine, RELAY, "off")
            await _report(engine, FAN, "on", preset_mode="auto")
            await _report(engine, RELAY, "on")
            await _report(engine, FAN, "on", percentage=66)
            flags["air_isolate_fan_outputs"].is_on = False
            await engine.async_request_evaluate()
            assert not _calls(engine)
        finally:
            await engine.async_stop()

    asyncio.run(run())


def test_co_fan_speed_gap_preserves_one_recovery_edge_only():
    async def run(isolated):
        engine, _, flags = _fixture(emergency=True)
        flags["air_control_manual_override"].is_on = True
        flags["air_isolate_fan_outputs"].is_on = isolated
        engine.hass.states._values[FAN] = _FakeState("on", {"percentage": 100})
        try:
            await engine.async_start()
            _calls(engine)
            for speed in (100, 33, 66):
                for attrs in ({}, {"preset_mode": "auto"}, {"percentage": "unknown"},
                              {"percentage": -1}, {"percentage": 101}):
                    await _report(engine, FAN, "on", **attrs)
                    assert not _calls(engine)
                await _report(engine, FAN, "on", percentage=speed)
                expected = [(FAN, "set_percentage", 100)] if speed == 33 and not isolated else []
                assert _calls(engine) == expected
                assert not engine._co_recovery_rechecks
            assert engine._co_emergency_active
            await _report(engine, FAN, "on", percentage=100)
            await _report(engine, FAN, "on", preset_mode="auto")
            await _report(engine, FAN, "off")
            assert _calls(engine) == ([] if isolated else [(FAN, "turn_on", None), (FAN, "set_percentage", 100)])
        finally:
            await engine.async_stop()

    for isolated in (False, True):
        asyncio.run(run(isolated))


def test_humidity_recovery_yields_to_a_new_decision_between_fans():
    """A pending evaluation or time gate can supersede the second retry."""
    from datetime import datetime
    from unittest.mock import patch

    async def run(interrupt):
        module, _ = _load_target_modules()
        fans = (FAN, "fan.example_second")
        rh = "sensor.example_rh"
        entry = SimpleNamespace(entry_id=ENTRY_ID, options={}, data={
            "target_profile": "winter",
            "telemetry": [
                dict(sensor_type="humidity", entity_id=rh, room="Example", level="level2"),
                dict(sensor_type="co", entity_id=CO, room="Example", level="level2"),
            ],
            "zones": {"zone2": dict(enabled=True, level="level2", rooms=["Example"], outputs=list(fans),
                                    triggers=["humidity_high"], thresholds={"humidity_high": 2},
                                    output_level=33, boost_output_level=66)},
            "time_gate": dict(enabled=True, start="08:00", end="18:00", outside_action="safe_state"),
        })
        hass = _FakeHass(entry, {
            rh: _FakeState(71), CO: _FakeState(0, {"unit_of_measurement": "ppm"}),
            **{fan: _FakeState("on", {"percentage": 66}) for fan in fans},
        })
        engine = module.HIAutomationEngine(hass, entry)
        flags = hass.data[module.DOMAIN][ENTRY_ID]["hi_input_booleans"]
        original = hass.services.async_call
        clock = datetime(2026, 1, 1, 17, 59, 59)
        interrupted = False

        async def send(domain, service, data=None, blocking=False):
            nonlocal clock, interrupted
            await original(domain, service, data, blocking)
            if interrupted or service != "set_percentage":
                return
            interrupted = True
            if interrupt == "co":
                await _report(engine, CO, 200, unit_of_measurement="ppm")
            elif interrupt == "release":
                await _report(engine, rh, 49)
            elif interrupt == "disabled":
                flags["air_control_enabled"].is_on = False
                await engine.async_request_evaluate()
            elif interrupt == "time":
                clock = clock.replace(hour=18, minute=1)
            else:
                await _report(engine, fans[1], "off")

        with patch.object(module.dt_util, "now", lambda: clock), patch.object(module, "_HUMIDITY_DROP_DELAY", 0):
            try:
                await engine.async_start()
                assert not _calls(engine)
                hass.services.async_call = send
                async with engine._get_evaluate_lock():
                    for fan in fans:
                        await _report(engine, fan, "on", percentage=33)
                    task = engine._humidity_recheck_task
                    await asyncio.sleep(0)
                    assert task and not task.done() and not _calls(engine)
                await asyncio.wait_for(task, 2)
                calls = _calls(engine)
                assert interrupted
                assert [eid for eid, _, pct in calls if pct == 66] == [FAN], (interrupt, calls)
                if interrupt == "co":
                    assert {eid for eid, _, pct in calls if pct == 100} == set(fans)
                if interrupt in ("time", "off"):
                    assert calls == [(FAN, "set_percentage", 66)]
                    assert fans[1] not in engine._ventilation_attempts
            finally:
                await engine.async_stop()

    for reason in ("co", "release", "disabled", "time", "off"):
        asyncio.run(run(reason))

def test_completed_fan_targets_follow_shared_ownership_release_and_gates():
    async def run():
        engine, clock, flags = _fixture()
        data = engine.hass.data["humidity_intelligence"][ENTRY_ID]

        def targets():
            return {eid: target for eid, (target, _) in data["completed_control"]["fan_targets"].items()}

        try:
            await engine.async_start()
            assert targets() == {FAN: "100"}
            await _report(engine, FAN, "on", percentage=100)
            await _report(engine, SECOND, 40)
            assert targets() == {FAN: "33"}
            await _report(engine, FAN, "on", percentage=33)
            await engine.async_request_evaluate()
            assert targets() == {FAN: "33"}  # already matched
            for key in ("air_control_manual_override", "air_isolate_fan_outputs"):
                flags[key].is_on = True
                await engine.async_request_evaluate()
                assert targets() == {}
                flags[key].is_on = False
                await engine.async_request_evaluate()
            await _report(engine, SECOND, 90)
            clock[0] += 61
            await engine.async_request_evaluate()
            assert targets() == {FAN: "100"}
            await _report(engine, FIRST, 90)
            clock[0] += 61
            await engine.async_request_evaluate()
            assert targets() == {FAN: "auto"}
        finally:
            await engine.async_stop()

    asyncio.run(run())


def test_co_fixed_target_rejects_retained_auto_speed_and_coalesces_feedback():
    async def run(isolated, report):
        engine, _, flags = _fixture(emergency=True)
        flags["air_control_manual_override"].is_on = True
        flags["air_isolate_fan_outputs"].is_on = isolated
        engine.hass.states._values[FAN] = _FakeState("on", {"preset_mode": "Auto", "percentage": 100})
        engine.hass.states._values[RELAY] = _FakeState("on")
        request = [] if isolated else [(FAN, "set_percentage", 100)]
        try:
            await engine.async_start()
            assert _calls(engine) == request
            await _report(engine, FAN, "on", preset_mode="manual", percentage=100)
            await engine.async_request_evaluate()
            assert not _calls(engine)
            await _report(engine, FAN, "on", **report)
            if "percentage" not in report and not isolated:
                assert not _calls(engine)
                assert FAN in engine._co_recovery_rechecks
                await asyncio.sleep(1.1)
                if engine._recovery_task:
                    await engine._recovery_task
            assert _calls(engine) == request
            for speed in (100, 66, 100):
                await _report(engine, FAN, "on", preset_mode="auto", percentage=speed)
            assert not _calls(engine)
            await _report(engine, FAN, "unavailable")
            await _report(engine, FAN, "on", preset_mode="auto", percentage=100)
            assert not _calls(engine)
            assert len(engine._co_recovery_rechecks) <= 1
            await engine.async_request_evaluate()
            assert _calls(engine) == request
        finally:
            await engine.async_stop()

    for isolated in (True, False):
        for report in ({"preset_mode": "AUTO", "percentage": 100}, {"preset_mode": "auto"},
                       {"preset_mode": "quiet", "percentage": 100}):
            asyncio.run(run(isolated, report))


def test_retained_percentage_does_not_confirm_ordinary_demand_or_reset_retry_budget():
    async def run():
        engine, clock, _ = _fixture(first=120, speed=66)
        engine.hass.states._values[FAN] = _FakeState("on", {"preset_mode": "Auto", "percentage": 66})
        engine.hass.states._values[RELAY] = _FakeState("on")
        request = [(FAN, "set_percentage", 66)]
        try:
            await engine.async_start()
            assert _calls(engine) == request
            for seconds in (2, 30, 31, 150, 300):
                clock[0] = 10000 + seconds
                await _report(engine, FAN, "on", preset_mode="quiet", percentage=66)
                await engine.async_request_evaluate()
                assert _calls(engine) == (request if seconds in (30, 150) else [])
            await _report(engine, FAN, "on", preset_mode="Manual", percentage=66)
            await engine.async_request_evaluate()
            assert not _calls(engine)
        finally:
            await engine.async_stop()

    asyncio.run(run())
