"""Provider recovery and independent AQ timers on a controlled monotonic clock."""

import asyncio
from types import SimpleNamespace

from test_runtime_card_sanity import ENTRY_ID, _FakeHass, _FakeState, _load_target_modules


FAN, RELAY = "fan.example", "switch.example"
FIRST, SECOND, CO = "sensor.example_iaq_a", "sensor.example_iaq_b", "sensor.example_co"


def _fixture(*, first=2, second=1, emergency=False):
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
        "aq": {"level2": lane(33, second), "level1": lane(100, first)},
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


def test_ordinary_retries_are_per_target_and_only_changed_intent_rearms():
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
            await _report(engine, SECOND, 40)
            assert _calls(engine) == [(FAN, "set_percentage", 33)]
            await _report(engine, FAN, "on", percentage=33)
            await _report(engine, SECOND, 90)
            await _report(engine, FAN, "unavailable")
            await _report(engine, FAN, "on", percentage=100)
            assert _calls(engine) == [(FAN, "set_percentage", 33)]
            await _report(engine, FAN, "on", percentage=33)
            clock[0] += 61
            await engine.async_request_evaluate()
            assert _calls(engine) == [(FAN, "set_percentage", 100)]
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
