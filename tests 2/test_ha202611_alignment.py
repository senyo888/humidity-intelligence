"""Unit, evidence and lifecycle regressions exposed by HA 2026.11."""
import asyncio
from datetime import datetime, timedelta, timezone
import importlib
import time
from types import SimpleNamespace

import pytest

from test_runtime_card_sanity import (
    PKG, ENTRY_ID, _FakeHass, _FakeState, _base_entry_data, _load_target_modules,
    _load_core_module, _load_integration_init_module, _load_services_module,
)


def environment(readings):
    engine_mod, _ = _load_target_modules()
    data = _base_entry_data()
    data["telemetry"] = [
        {"entity_id": entity, "sensor_type": kind, "level": "level1", "room": entity}
        for entity, kind, _value, _unit in readings
    ]
    entry = SimpleNamespace(entry_id=ENTRY_ID, data=data, options={})
    hass = _FakeHass(entry, {entity: _FakeState(value, {"unit_of_measurement": unit})
                           for entity, _kind, value, unit in readings})
    return engine_mod, engine_mod.HIAutomationEngine(hass, entry), hass, entry


@pytest.mark.parametrize("label", ["unknown", "unavailable", "Unavailable", "Example"])
def test_worst_risk_source_distinguishes_reserved_room_labels(label):
    _, _, hass, entry = environment([
        ("sensor.example_rh", "humidity", 99, "%"),
        ("sensor.example_temp", "temperature", 20, "°C"),
    ])
    for row in entry.data["telemetry"]:
        row.update(room="example", friendly_name=label)
    core = _load_core_module()._CoreComputations(hass, entry, entry.data["telemetry"])
    for kind, read in (("condensation", core._compute_worst_condensation_risk), ("mould", core._compute_worst_mould_risk)):
        risk, attrs = read()
        assert risk == "Danger"
        if label in ("unknown", "unavailable"):
            marker = attrs["source_room_marker"]
            binding = importlib.import_module(f"{PKG}.ui.revision").revision_metadata(entry.entry_id)["entry"]
            assert marker == {"entry": binding, "kind": kind, "room": label}
        else:
            assert "source_room_marker" not in attrs
    hass.states.get("sensor.example_rh").state = "unavailable"
    for read in (core._compute_worst_condensation_risk, core._compute_worst_mould_risk):
        risk, attrs = read()
        assert risk == "Unknown" and "source_room_marker" not in attrs


@pytest.mark.parametrize("kind,raw,unit,expected", [
    ("voc", .6, "ppm", 600), ("voc", 600, "ppb", 600),
    ("co", 14000, "ppb", 14), ("co2", 1200000, "ppb", 1200),
    ("pm25", .035, "mg/m³", 35), ("pm25", 35, "μg/m^3", 35),
    ("iaq", 75, None, 75), ("iaq", 75, "index", 75),
])
def test_shared_parser_canonical_equivalence(kind, raw, unit, expected):
    environment([])
    aq = importlib.import_module(f"{PKG}.helpers.air_quality")
    assert aq.parse_aq_value(kind, raw, unit) == (expected, None)


@pytest.mark.parametrize("value,unit", [
    (15, None), (15, ""), (15, "µg/m³"), (15, "index"),
    (True, "ppm"), (-1, "ppm"), ("inf", "ppm"), ("nan", "ppm"),
    ("14 ppm", "ppm"), ("error 20", "ppm"), (None, "ppm"),
])
def test_invalid_co_is_not_numeric_or_clear(value, unit):
    _mod, engine, hass, entry = environment([("sensor.example_co", "co", value, unit)])
    aq = importlib.import_module(f"{PKG}.helpers.air_quality")
    assert aq.parse_aq_value("co", value, unit)[0] is None
    assert not engine._co_emergency_triggered()
    engine._co_emergency_active = True
    engine._co_below_since = time.monotonic() - 600
    assert not engine._co_clear_ready()
    assert engine._co_below_since is None
    assert engine._co_emergency_triggered()
    summary = aq.aq_source_summary(hass, entry.data)
    assert not summary["complete"]
    assert "sensor.example_co" not in str(summary)


def test_conversion_overflow_and_dimensions():
    environment([])
    aq = importlib.import_module(f"{PKG}.helpers.air_quality")
    assert aq.parse_aq_value("voc", 1e308, "ppm")[0] is None
    assert aq.parse_aq_value("voc", 1000, "µg/m³")[0] is None
    assert aq.parse_aq_value("voc", 100, "index")[0] is None
    assert not aq.aq_source_summary(SimpleNamespace(states={}), {})["complete"]


@pytest.mark.parametrize("kind,unit,values", [
    ("iaq", None, (60.1, 60, 50.1, 50)),
    ("pm25", "µg/m³", (34.9, 35, 64.9, 65)),
    ("voc", "ppb", (39.9, 40, 59.9, 60)),
    ("co", "ppm", (9.9, 10, 14.9, 15)),
])
def test_aq_display_bands_follow_displayed_mean(kind, unit, values):
    for raw, expected in zip(values, (1, 2, 2, 3), strict=True):
        _, _, hass, entry = environment([("sensor.example_a", kind, raw, unit)])
        core = _load_core_module()._CoreComputations(hass, entry, entry.data["telemetry"])
        for scope in (None, "level1"):
            assert core._aq_average(kind, scope) == (raw, {"aq_display_band": expected})


def test_display_band_uses_canonical_units_and_requires_complete_scope():
    _, _, hass, entry = environment([
        ("sensor.example_voc_a", "voc", 0.03999, "ppm"),
        ("sensor.example_voc_b", "voc", 1, "index"),
    ])
    entry.data["telemetry"][1]["level"] = "level2"
    core = _load_core_module()._CoreComputations(hass, entry, entry.data["telemetry"])
    assert core._compute_level_voc_avg("level1") == (40, {"aq_display_band": 2})
    assert core._compute_level_voc_avg("level2") == (None, {})
    assert core._compute_house_voc_avg() == (40, {})

    # Old entries may contain a source without a level. The house still owns it.
    entry.data["telemetry"][1]["level"] = None
    core = _load_core_module()._CoreComputations(hass, entry, entry.data["telemetry"])
    assert core._compute_house_voc_avg() == (40, {})


def test_house_aq_averages_unlevelled_sources_without_changing_level_control():
    _, engine, hass, entry = environment([
        ("sensor.example_level_voc", "voc", 20, "ppb"),
        ("sensor.example_unlevelled_voc", "voc", 0.06, "ppm"),
    ])
    del entry.data["telemetry"][1]["level"]
    core = _load_core_module()._CoreComputations(hass, entry, entry.data["telemetry"])
    assert core._compute_house_voc_avg() == (40, {"aq_display_band": 2})
    assert core._compute_level_voc_avg("level1") == (20, {"aq_display_band": 1})
    assert engine._level_avg("voc", "level1") == 20
    hass.states.get("sensor.example_unlevelled_voc").state = "unavailable"
    assert core._compute_house_voc_avg() == (20, {})
    assert core._compute_level_voc_avg("level1") == (20, {"aq_display_band": 1})


def test_nonfinite_aggregate_has_no_display_band():
    _, _, hass, entry = environment([
        ("sensor.example_iaq_a", "iaq", 1e308, "index"),
        ("sensor.example_iaq_b", "iaq", 1e308, "index"),
    ])
    core = _load_core_module()._CoreComputations(hass, entry, entry.data["telemetry"])
    assert core._compute_house_iaq_avg() == (None, {})


def test_mixed_units_runtime_aggregate_and_stability_agree():
    readings = [("sensor.example_voc_a", "voc", .6, "ppm"),
                ("sensor.example_voc_b", "voc", 700, "ppb")]
    for ordered in (readings, list(reversed(readings))):
        _mod, engine, hass, entry = environment(ordered)
        cfg = {"enabled": True, "triggers": ["voc_bad"], "thresholds": {"voc_bad": 650}}
        entry.data["aq"] = {"level1": cfg}
        assert engine._level_avg("voc", "level1") == 650
        assert engine._aq_trigger_details("level1", cfg)
        core = _load_core_module()
        computations = core._CoreComputations(hass, entry, entry.data["telemetry"])
        assert computations._compute_house_voc_avg()[0] == 650
        aq = importlib.import_module(f"{PKG}.helpers.air_quality")
        evidence = aq.capture_configured_aq_evidence(hass, entry.data)
        assert evidence["bad_trigger_count"] == 1
        assert evidence["available_source_count"] == 2
        assert evidence["unit_invalid_source_count"] == 0


def test_threshold_uses_unrounded_canonical_value():
    _mod, engine, _hass, _entry = environment([("sensor.example_voc", "voc", .59996, "ppm")])
    assert not engine._aq_trigger_details("level1", {
        "triggers": ["voc_bad"], "thresholds": {"voc_bad": 600},
    })


def _co_clock(monkeypatch):
    a, b = "sensor.example_co_a", "sensor.example_co_b"
    mod, engine, hass, _ = environment([(a, "co", 15, "ppm"), (b, "co", 4, "ppm")])
    clock = [3000.0]
    monkeypatch.setattr(mod, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(mod, "_co_wall_time", lambda: clock[0])

    def publish(source, value, age=0, unit="ppm", **attrs):
        state = _FakeState(value, {"unit_of_measurement": unit, **attrs})
        state.last_changed = datetime.fromtimestamp(clock[0] - age, timezone.utc)
        hass.states._values[source] = state
        return state

    publish(a, 15, 1800)
    publish(b, 4, 1800)
    assert engine._co_emergency_triggered()  # Old high still activates protection.
    return engine, clock, publish, a, b


def test_co_cached_sibling_cannot_clear_or_gain_time_by_reappearing(monkeypatch):
    async def run():
        engine, clock, publish, a, b = _co_clock(monkeypatch)
        publish(a, 5)
        assert not engine._co_clear_ready()
        clock[0] += 123.5
        assert not engine._co_clear_ready()
        for value, unit in [(4, "ppm"), ("4.00", "ppm"), (4000, "ppb"),
                            ("unavailable", "ppm"), (4, "ppm")]:
            clock[0] += 1
            publish(b, value, unit=unit, example=clock[0])
            assert not engine._co_clear_ready()
            assert engine._co_below_since is None
            assert engine._co_clear_recheck_task is None
            assert engine._co_display_facts().variant == "clearance_unavailable"
        clock[0] += 1
        publish(a, 3)
        publish(b, 5000, unit="ppb")
        assert not engine._co_clear_ready()
        assert engine._co_below_since == clock[0]
        clock[0] += 119.999
        assert not engine._co_clear_ready()
        clock[0] += 0.001
        assert engine._co_clear_ready()
        await engine.async_stop()
    asyncio.run(run())


@pytest.mark.parametrize("elapsed", [119, 120, 121])
def test_co_replacement_during_busy_evaluation_checks_previous_expiry(monkeypatch, elapsed):
    async def run():
        engine, clock, publish, a, b = _co_clock(monkeypatch)
        publish(a, 2)
        publish(b, 5, age=120)
        assert not engine._co_clear_ready()
        start = engine._co_below_since
        assert start == clock[0]
        async with engine._get_evaluate_lock():
            clock[0] += elapsed
            await engine._handle_change(SimpleNamespace(data={
                "entity_id": b, "new_state": publish(b, 6),
            }))
        if elapsed < 120:
            assert engine._co_below_since == start
            clock[0] = start + 120
            assert engine._co_clear_ready()
        else:
            assert engine._co_below_since is None
            assert not engine._co_clear_ready()
            assert engine._co_below_since == clock[0]
            clock[0] += 10
            publish(a, 3)
            assert not engine._co_clear_ready()
            clock[0] += 110
            assert engine._co_clear_ready()
        await engine.async_stop()
    asyncio.run(run())


def test_co_exact_threshold_and_busy_high_take_priority(monkeypatch):
    async def run():
        engine, clock, publish, a, b = _co_clock(monkeypatch)
        publish(a, 9.999999999999)
        publish(b, 6)
        assert not engine._co_clear_ready()
        assert engine._co_below_since is not None
        clock[0] += 120
        publish(a, 10)
        assert not engine._co_clear_ready()
        assert engine._co_below_since is None
        assert engine._co_display_facts().variant == "clearance_threshold_not_met"
        engine._co_emergency_active = False
        async with engine._get_evaluate_lock():
            for value in (15, 2):
                clock[0] += 1
                await engine._handle_change(SimpleNamespace(data={
                    "entity_id": a, "new_state": publish(a, value),
                }))
        assert engine._co_emergency_triggered()
        assert not engine._co_clear_ready()
        await engine.async_stop()
    asyncio.run(run())


@pytest.mark.parametrize("bad", ["regressing", "future", "missing", "naive", "expired"])
def test_co_invalid_time_interrupts_and_same_value_cannot_renew(monkeypatch, bad):
    async def run():
        engine, clock, publish, a, b = _co_clock(monkeypatch)
        publish(a, 5)
        publish(b, 3)
        assert not engine._co_clear_ready()
        assert engine._co_below_since is not None
        clock[0] += 120
        state = publish(b, 2, age={"regressing": 121, "future": -1, "expired": 240}.get(bad, 0))
        if bad == "missing":
            del state.last_changed
        if bad == "naive":
            state.last_changed = state.last_changed.replace(tzinfo=None)
        assert not engine._co_clear_ready()
        assert engine._co_below_since is None
        assert engine._co_display_facts().variant == "clearance_unavailable"
        publish(b, 2)
        assert not engine._co_clear_ready()
        assert engine._co_below_since is None
        await engine.async_stop()
    asyncio.run(run())


def test_co_activation_and_complete_clearance():
    async def run():
        _mod, engine, hass, _entry = environment([
            ("sensor.example_co_a", "co", 15000, "ppb"),
            ("sensor.example_co_b", "co", "unavailable", "ppm"),
        ])
        assert engine._co_emergency_triggered()
        hass.states._values["sensor.example_co_a"] = _FakeState(9, {"unit_of_measurement": "ppm"})
        engine._co_below_since = time.monotonic() - 180
        assert not engine._co_clear_ready()
        assert engine._co_below_since is None
        hass.states._values["sensor.example_co_b"] = _FakeState(9, {"unit_of_measurement": "ppm"})
        assert not engine._co_clear_ready()
        assert engine._co_below_since is None  # First numeric state after an outage.
        hass.states._values["sensor.example_co_b"] = _FakeState(8, {"unit_of_measurement": "ppm"})
        assert not engine._co_clear_ready()
        assert engine._co_below_since is not None
        engine._co_below_since = time.monotonic() - 180
        assert engine._co_clear_ready()
        hass.states._values["sensor.example_co_b"] = _FakeState(10, {"unit_of_measurement": "ppm"})
        assert not engine._co_clear_ready()
        assert engine._co_below_since is None
        engine.telemetry = []
        assert not engine._co_clear_ready()
        await engine.async_stop()
    asyncio.run(run())


def test_co_interruption_is_not_lost_when_evaluations_coalesce():
    async def run():
        _mod, engine, _hass, _entry = environment([("sensor.example_co", "co", 1, "ppm")])
        engine._co_emergency_active = True
        engine._co_below_since = time.monotonic() - 180
        lock = engine._get_evaluate_lock()
        async with lock:
            await engine._handle_change(SimpleNamespace(data={
                "entity_id": "sensor.example_co", "new_state": _FakeState("unavailable"),
            }))
            await engine._handle_change(SimpleNamespace(data={
                "entity_id": "sensor.example_co", "new_state": _FakeState(1, {"unit_of_measurement": "ppm"}),
            }))
        assert engine._evaluate_pending
        assert engine._co_below_since is None
        assert not engine._co_clear_ready()
        assert engine._co_emergency_active
        await engine.async_stop()
    asyncio.run(run())


def test_clear_deadline_finishes_evaluation_and_reset_invalidates_old_deadline():
    async def run():
        _mod, engine, _hass, _entry = environment([("sensor.example_co", "co", 1, "ppm")])
        completed = []
        async def evaluate():
            engine._cancel_co_clear_recheck()
            await asyncio.sleep(0)
            completed.append(True)
        engine.async_request_evaluate = evaluate
        engine._co_below_since = time.monotonic() - 180
        engine._schedule_co_clear_recheck(time.monotonic())
        task = engine._co_clear_recheck_task
        await task
        assert completed == [True]
        completed.clear()
        engine._co_below_since = time.monotonic() - 180
        engine._schedule_co_clear_recheck(time.monotonic())
        obsolete = engine._co_clear_recheck_task
        engine._reset_co_clear_hold()
        await asyncio.gather(obsolete, return_exceptions=True)
        assert completed == []
        await engine.async_stop()
    asyncio.run(run())


def test_failed_platform_unload_keeps_runtime_custody():
    async def run():
        _load_services_module()
        mod = _load_integration_init_module()
        data = {"output_observer": SimpleNamespace(active=True), "sentinel": object()}
        hass = SimpleNamespace(data={"humidity_intelligence": {ENTRY_ID: data}})
        async def failed(*_args):
            return False
        hass.config_entries = SimpleNamespace(async_unload_platforms=failed)
        assert await mod.async_unload_entry(hass, SimpleNamespace(entry_id=ENTRY_ID)) is False
        assert hass.data["humidity_intelligence"][ENTRY_ID] is data
        assert "output_observer" in data
    asyncio.run(run())


@pytest.mark.parametrize("deadline", [False, True])
def test_unload_drains_suspended_evaluation_and_discards_follow_up(deadline):
    async def run():
        _mod, engine, hass, entry = environment([("sensor.example_co", "co", 30, "ppm")])
        _load_services_module()
        integration = _load_integration_init_module()
        hass.data["humidity_intelligence"][ENTRY_ID]["automation_engine"] = engine
        entered, release = asyncio.Event(), asyncio.Event()
        evaluations = []

        async def suspend_visual_sync(_details):
            evaluations.append(True)
            entered.set()
            await release.wait()

        async def unload_platforms(*_args):
            return True

        async def unregister(*_args):
            pass

        engine._sync_visual_alert_tasks = suspend_visual_sync
        hass.config_entries.async_unload_platforms = unload_platforms
        integration.async_unregister_services = unregister
        if deadline:
            engine._co_below_since = time.monotonic() - 180
            engine._schedule_co_clear_recheck(time.monotonic())
            evaluation = engine._co_clear_recheck_task
        else:
            evaluation = asyncio.create_task(engine.async_request_evaluate())
        await asyncio.wait_for(entered.wait(), 1)
        await engine.async_request_evaluate()
        assert engine._evaluate_pending
        assert await asyncio.wait_for(integration.async_unload_entry(hass, entry), 1)
        assert evaluation.done()
        assert ENTRY_ID not in hass.data["humidity_intelligence"]
        calls_at_unload = list(hass.services.calls)
        release.set()
        await asyncio.gather(evaluation, return_exceptions=True)
        await engine.async_request_evaluate()
        await engine.async_stop()  # Repeated cleanup remains safe.
        assert evaluations == [True]
        assert hass.services.calls == calls_at_unload == []
        assert ENTRY_ID not in hass.data["humidity_intelligence"]
        assert not engine._evaluate_pending
    asyncio.run(run())


def test_stop_waits_for_owned_task_cleanup_and_propagates_its_own_cancellation():
    async def run():
        _mod, engine, _hass, _entry = environment([])
        started, cleaning, finish = asyncio.Event(), asyncio.Event(), asyncio.Event()
        cleaned = []

        async def worker():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await finish.wait()
                cleaned.append(True)

        task = asyncio.create_task(worker())
        engine._aq_tasks["level1"] = task
        await started.wait()
        stopping = asyncio.create_task(engine.async_stop())
        await cleaning.wait()
        assert not stopping.done()
        finish.set()
        await stopping
        assert cleaned == [True] and task.done()
        assert not engine._aq_tasks

        started.clear()
        cleaning.clear()
        finish.clear()
        engine._aq_tasks["level1"] = asyncio.create_task(worker())
        await started.wait()
        stopping = asyncio.create_task(engine.async_stop())
        await cleaning.wait()
        stopping.cancel()
        with pytest.raises(asyncio.CancelledError):
            await stopping
        assert engine._stopped
        await engine.async_stop()
    asyncio.run(run())


@pytest.mark.parametrize("readings,variant", [
    ([15, "unavailable"], "threshold_active"),
    ([0, "unavailable"], "clearance_unavailable"),
    (["unavailable", "unknown"], "clearance_unavailable"),
    ([], "clearance_unavailable"),
    ([0, 9], "clearance_hold"),
    ([0, 10], "clearance_threshold_not_met"),
    ([14, 9], "clearance_threshold_not_met"),
])
def test_latched_co_reason_matches_clearance_evidence_without_mutating_hold(readings, variant):
    _mod, engine, _hass, _entry = environment([
        (f"sensor.example_co_{index}", "co", value, "ppm")
        for index, value in enumerate(readings)
    ])
    # Establish a baseline without changing the readings under test.
    originals = _hass.states._values.copy()
    for eid, state in originals.items():
        baseline = _FakeState(11, state.attributes)
        baseline.last_changed -= timedelta(seconds=1)
        _hass.states._values[eid] = baseline
    engine._co_emergency_triggered()
    _hass.states._values.update(originals)
    engine._co_emergency_triggered()
    engine._co_emergency_active = True
    engine._co_below_since = 123.0
    before = (engine._co_below_since, engine._co_clear_generation, engine._co_clear_recheck_task)
    facts = engine._co_display_facts()
    assert facts.variant == variant
    assert facts.attention == "critical"
    assert facts.lines[0].code == ("co.reading_above_threshold" if variant == "threshold_active" else "co." + variant)
    assert ("at or above" in facts.lines[0].text) == (variant == "threshold_active")
    assert (engine._co_below_since, engine._co_clear_generation, engine._co_clear_recheck_task) == before
    assert engine._co_emergency_active
    presentation = importlib.import_module(f"{PKG}.helpers.reason_presentation")
    presentation.validate_display_reason(presentation.build_display_reason(facts))


def test_residual_slope_pair_requires_room_evidence_but_true_singleton_remains_supported():
    _mod, _engine, hass, entry = environment([
        ("sensor.example_temp_a", "temperature", 20, "°C"),
        ("sensor.example_temp_b", "temperature", 21, "°C"),
    ])
    mapping = importlib.import_module(f"{PKG}.helpers.slope_mapping")
    sources = [item["entity_id"] for item in entry.data["telemetry"]]
    for item, room in zip(entry.data["telemetry"], ("Room A", "Room B")):
        item["room"] = room
    sensors = ["sensor.example_trend_x", "sensor.example_trend_z"]
    previous = {sources[0]: sensors[0]}
    for name in ("Room A slope", "Unrelated slope"):
        hass.states._values[sensors[1]] = _FakeState(1, {"friendly_name": name})
        assert mapping.bindings_for_save(hass, sources, sensors, entry.data["telemetry"], previous) == previous
    hass.states._values[sensors[1]] = _FakeState(1, {"friendly_name": "Room B slope"})
    assert mapping.bindings_for_save(hass, sources, sensors, entry.data["telemetry"], previous) == dict(zip(sources, sensors))
    hass.states._values[sensors[1]] = _FakeState("unavailable", {"friendly_name": "Renamed"})
    assert mapping.bindings_for_save(hass, sources[1:] * 2, sensors[1:] * 2, entry.data["telemetry"]) == {sources[1]: sensors[1]}


def test_co_hold_uses_continuous_monotonic_boundary(monkeypatch):
    async def run():
        mod, engine, _hass, _entry = environment([('sensor.example_co', 'co', 15, 'ppm')])
        engine._co_emergency_triggered()
        _hass.states._values['sensor.example_co'] = _FakeState(9, {"unit_of_measurement": "ppm"})
        now = [1000.0]
        monkeypatch.setattr(mod, 'time', SimpleNamespace(monotonic=lambda: now[0]))
        monkeypatch.setattr(mod, 'datetime', SimpleNamespace(now=lambda: (_ for _ in ()).throw(AssertionError('wall clock used'))))
        assert not engine._co_clear_ready()
        now[0] += 119.999
        assert not engine._co_clear_ready()
        now[0] += .001
        assert engine._co_clear_ready()
        await engine.async_stop()
    asyncio.run(run())


def test_diagnostics_export_contains_bounded_aq_quality():
    _mod, _engine, hass, entry = environment([('sensor.example_private_voc', 'voc', 600, 'index')])
    services = _load_services_module()
    summary = services._build_diagnostics_summary(hass, entry.data, {}, {}, {})
    exported = services._support_safe_diagnostics_summary(summary)
    assert exported['aq_inputs']['by_type']['voc']['unit_unsupported'] == 1
    assert 'sensor.example_private_voc' not in str(exported['aq_inputs'])
    assert not exported['aq_inputs']['complete']


def test_aggregate_units_and_voc_reason_match_canonical_readings():
    _mod, engine, hass, entry = environment([
        ('sensor.example_voc', 'voc', .6, 'ppm'),
        ('sensor.example_co', 'co', 14000, 'ppb'),
        ('sensor.example_pm25', 'pm25', .035, 'mg/m³'),
    ])
    core = _load_core_module()
    sensors = core._CoreComputations(hass, entry, entry.data['telemetry']).build_sensors()
    for sensor in sensors:
        for kind, unit in [('voc', 'ppb'), ('co', 'ppm'), ('pm25', 'µg/m³')]:
            if sensor._attr_unique_id.endswith(kind + '_average'):
                assert sensor._attr_native_unit_of_measurement == unit
    _details, facts = engine._aq_trigger_evaluation('level1', {'triggers': ['voc_bad'], 'thresholds': {'voc_bad': 600}})
    assert facts[0].unit == 'ppb'
    assert '600 ppb' in engine._trigger_display_line('aq', facts[0]).text


def test_unmapped_source_cannot_borrow_another_rooms_slope():
    _mod, _engine, hass, entry = environment([
        ('sensor.example_temp_a', 'temperature', 20, '°C'),
        ('sensor.example_temp_b', 'temperature', 21, '°C'),
    ])
    entry.data['telemetry'][0]['room'] = 'Room A'
    entry.data['telemetry'][1]['room'] = 'Room B'
    core = _load_core_module()
    for mode in ('hi_calculates', 'user_provided'):
        entry.data['slope'] = {'mode': mode}
        hass.data['humidity_intelligence'][ENTRY_ID]['slope_map'] = {
            'sensor.example_temp_b': 'sensor.room_a_old_slope',
        }
        computations = core._CoreComputations(hass, entry, entry.data['telemetry'])
        assert computations._slope_entity_for_room('Room A') is None
        assert computations._slope_entity_for_room('Room B') == 'sensor.room_a_old_slope'
    assert computations._slope_entity_for_room('room_a') is None


@pytest.mark.parametrize('mode,expected', [('hi_calculates', 0.8), ('user_provided', None)])
def test_independent_calculated_kitchen_source_keeps_numeric_delta(mode, expected):
    _mod, _engine, hass, entry = environment([
        ('sensor.example_kitchen_temperature', 'temperature', 20, '°C'),
    ])
    entry.data['telemetry'][0]['room'] = 'Kitchen'
    entry.data['slope'] = {'mode': mode, 'source_entities': ['sensor.example_kitchen_probe']}
    hass.data['humidity_intelligence'][ENTRY_ID]['slope_map'] = {
        'sensor.example_kitchen_probe': 'sensor.example_kitchen_slope',
    }
    hass.states._values['sensor.example_kitchen_slope'] = _FakeState(0.8)
    computations = _load_core_module()._CoreComputations(hass, entry, entry.data['telemetry'])
    assert computations._compute_kitchen_slope_delta()[0] == expected


def test_calculated_kitchen_fallback_rejects_ambiguity_and_direct_binding_wins():
    _mod, _engine, hass, entry = environment([
        ('sensor.example_kitchen_temperature', 'temperature', 20, '°C'),
    ])
    entry.data['telemetry'][0]['room'] = 'Kitchen'
    entry.data['slope'] = {'mode': 'hi_calculates'}
    slope_map = {
        'sensor.example_kitchen_probe_a': 'sensor.example_slope_a',
        'sensor.example_kitchen_probe_b': 'sensor.example_slope_b',
    }
    hass.data['humidity_intelligence'][ENTRY_ID]['slope_map'] = slope_map
    computations = _load_core_module()._CoreComputations(hass, entry, entry.data['telemetry'])
    assert computations._slope_entity_for_room('kitchen') is None
    slope_map['sensor.example_kitchen_temperature'] = 'sensor.example_direct_slope'
    assert computations._slope_entity_for_room('kitchen') == 'sensor.example_direct_slope'


def test_full_telemetry_prevents_fallback_from_borrowing_an_overwritten_room_source():
    _mod, _engine, hass, entry = environment([
        ('sensor.example_kitchen', 'temperature', 20, '°C'),
        ('sensor.example_other', 'temperature', 21, '°C'),
        ('sensor.example_kitchen_probe', 'temperature', 22, '°C'),
    ])
    for item, room in zip(entry.data['telemetry'], ['Kitchen', 'Other', 'Other']):
        item['room'] = room
    # Reverse duplicate room rows to ensure neither indexed winner can hide ownership.
    entry.data['slope'] = {'mode': 'hi_calculates'}
    hass.data['humidity_intelligence'][ENTRY_ID]['slope_map'] = {
        'sensor.example_kitchen_probe': 'sensor.example_kitchen_slope',
    }
    core = _load_core_module()
    for rows in (entry.data['telemetry'], list(reversed(entry.data['telemetry']))):
        computations = core._CoreComputations(hass, entry, rows)
        assert computations._slope_entity_for_room('kitchen') is None


@pytest.mark.parametrize('route', ['/local/community/', '/hacsfiles/'])
def test_frontend_resources_do_not_require_package_manager_files(route):
    environment([])
    frontend = importlib.import_module(f'{PKG}.helpers.frontend_dependencies')
    status = frontend.frontend_dependency_status_from_urls([
        route + 'button-card/button-card.js',
        route + 'lovelace-card-mod/card-mod.js',
    ])
    assert status['button-card']['detected']
    assert status['mod-card']['detected']
    assert not status['apexcharts-card']['detected']
    assert 'HACS:' not in frontend.render_dependency_status(status)


def test_successful_unload_releases_custody_after_platforms(monkeypatch):
    async def run():
        _load_services_module()
        mod = _load_integration_init_module()
        calls = []
        async def unload(*_args):
            calls.append('platforms')
            return True
        async def stop_automations(*_args):
            calls.append('automations')
        async def stop_observer():
            calls.append('observer')
        async def unregister(*_args):
            calls.append('services')
        monkeypatch.setattr(mod, 'async_unload_automations', stop_automations)
        monkeypatch.setattr(mod, 'async_unregister_services', unregister)
        data = {'output_observer': SimpleNamespace(active=True, async_stop=stop_observer),
                'core_unsub': lambda: calls.append('listener')}
        hass = SimpleNamespace(data={'humidity_intelligence': {ENTRY_ID: data}},
                               config_entries=SimpleNamespace(async_unload_platforms=unload))
        assert await mod.async_unload_entry(hass, SimpleNamespace(entry_id=ENTRY_ID))
        assert calls == ['automations', 'platforms', 'observer', 'listener', 'services']
        assert ENTRY_ID not in hass.data['humidity_intelligence']
    asyncio.run(run())


def test_voc_index_isolation_with_missing_concentration_and_active_co():
    from uuid import UUID

    _mod, engine, hass, entry = environment([
        ("sensor.example_missing_voc", "voc", "unavailable", "ppb"),
        ("sensor.example_co", "co", "unavailable", "ppm"),
    ])
    aq = importlib.import_module(f"{PKG}.helpers.air_quality")
    index = importlib.import_module(f"{PKG}.helpers.voc_index")
    core = _load_core_module()._CoreComputations(hass, entry, entry.data["telemetry"])
    entry.data["aq"] = {"level1": {"enabled": True, "triggers": ["voc_bad", "co_warning"],
                                  "thresholds": {"voc_bad": 300, "co_warning": 10}}}
    engine._co_emergency_active = True

    def control_evidence():
        return (
            aq.aq_source_summary(hass, entry.data),
            aq.capture_configured_aq_evidence(hass, entry.data, stability_selection=True),
            engine._aq_trigger_details("level1", entry.data["aq"]["level1"]),
            engine._co_emergency_triggered(),
            core._compute_house_voc_avg(),
        )

    baseline = control_evidence()
    assert not baseline[0]["complete"] and baseline[3] and baseline[4][0] is None
    # Different provider scales are retained individually, including finite zero.
    section = [
        {"source_key": str(UUID(int=i + 1)), "entity_id": f"sensor.example_index_{i}", "label": f"Source {i}"}
        for i in range(2)
    ]
    entry.data["voc_index_sources"] = section
    for source, value, unit in zip(section, (0, 1023), (None, "index")):
        hass.states._values[source["entity_id"]] = _FakeState(value, {"unit_of_measurement": unit})
    assert control_evidence() == baseline
    readings = index.source_readings(hass, index.configured_sources(section))
    assert [record["value"] for record in readings.values()] == [0, 1023]
    assert all(record["status"] == "available" for record in readings.values())
    services = _load_services_module()
    summary = services._build_diagnostics_summary(hass, entry.data, {}, {}, {})
    exported = services._support_safe_diagnostics_summary(summary)
    assert exported["voc_index_sources"] == {
        "configured": 2, "available": 2, "unknown": 0, "unavailable": 0, "invalid": 0, "unsupported_unit": 0
    }
    assert exported["aq_inputs"] == baseline[0]
    masked = services._build_diagnostics_summary(hass, entry.data, {"voc_index_sources": []}, {}, {})
    assert masked["voc_index_sources"]["configured"] == 0


def test_voc_index_invalid_states_and_units_have_no_reading():
    environment([])
    index = importlib.import_module(f"{PKG}.helpers.voc_index")
    source = {"source_key": "00000000-0000-4000-8000-000000000003", "entity_id": "sensor.example_index", "label": "<Source>"}
    for raw, unit, status in [
        ("unavailable", "ppm", "unavailable"), ("unknown", "ppb", "unknown"),
        ("", None, "invalid"), (False, None, "invalid"), ("inf", None, "invalid"), ("1_0", None, "invalid"),
        ("nan", "index", "invalid"), ("50", "ppb", "unsupported_unit"), ("0.1", "ppm", "unsupported_unit"),
    ]:
        state = SimpleNamespace(state=raw, attributes={"unit_of_measurement": unit})
        hass = SimpleNamespace(states={source["entity_id"]: state})
        row = index.source_readings(hass, [source])[source["source_key"]]
        assert row == {"label": "<Source>", "status": status, "value": None}
    row = index.source_readings(SimpleNamespace(states={}), [source])[source["source_key"]]
    assert row == {"label": "<Source>", "status": "unavailable", "value": None}


def test_voc_index_does_not_change_control_cycle_or_output_calls():
    engine_mod, _ = _load_target_modules()
    display_id = "sensor.example_display_index"
    row = {"source_key": "00000000-0000-4000-8000-000000000022", "entity_id": display_id, "label": "Index B"}

    async def evaluate(include_index, co_value):
        config = _base_entry_data()
        config["zones"] = {}
        config["humidifiers"] = {}
        config["alerts"] = []
        config["aq"]["level1"].update(triggers=["voc_bad"], thresholds={"voc_bad": 50})
        config["telemetry"].append({"entity_id": "sensor.example_absent_concentration", "sensor_type": "voc",
                                    "level": "level1", "room": "Example"})
        options = {"voc_index_sources": [row]} if include_index else {}
        entry = SimpleNamespace(entry_id=ENTRY_ID, data=config, options=options)
        states = {item["entity_id"]: _FakeState(50 if item["sensor_type"] == "humidity" else 21)
                  for item in config["telemetry"] if item["sensor_type"] in {"temperature", "humidity"}}
        states["sensor.co_val"] = _FakeState(co_value, {"unit_of_measurement": "ppm"})
        states[display_id] = _FakeState(900)
        hass = _FakeHass(entry, states)
        engine = engine_mod.HIAutomationEngine(hass, entry)
        try:
            await engine._evaluate()
            return hass.data["humidity_intelligence"][ENTRY_ID]["runtime_mode"], list(hass.services.calls)
        finally:
            await engine.async_stop()

    for co_value, expected_mode in ((0, "normal"), (16, "co_emergency")):
        baseline = asyncio.run(evaluate(False, co_value))
        assert baseline[0] == expected_mode
        assert asyncio.run(evaluate(True, co_value)) == baseline


@pytest.mark.parametrize("marker", ["assumed_state", "restored"])
def test_marked_co_low_interrupts_clearance_even_if_replaced_before_evaluation(monkeypatch, marker):
    async def run():
        source = "sensor.example_co_b"
        mod, engine, hass, entry = environment([
            ("sensor.example_co_a", "co", 1, "ppm"), (source, "co", 1, "ppm"),
        ])
        now = [1000.0]
        monkeypatch.setattr(mod, "time", SimpleNamespace(monotonic=lambda: now[0]))
        quality = importlib.import_module(f"{PKG}.helpers.air_quality").aq_source_summary

        def reading(value, marked):
            state = _FakeState(value, {"unit_of_measurement": "ppm", marker: marked})
            hass.states._values[source] = state
            return SimpleNamespace(data={"entity_id": source, "new_state": state})

        try:
            reading(15, True)
            assert engine._co_emergency_triggered()
            high = engine._co_display_facts()
            assert high.variant == "threshold_active" and high.lines[0].truth == "not_confirmed"
            assert "measured" not in high.lines[0].args
            hass.states.get("sensor.example_co_a").state = "16"
            reading(20, True)
            current = engine._co_display_facts().lines[0]
            assert current.truth == "observed" and current.args["measured"] == 16
            hass.states.get("sensor.example_co_a").state = "1"
            reading(1, True)
            assert not engine._co_clear_ready()
            assert engine._co_below_since is None
            assert engine._co_display_facts().variant == "clearance_unavailable"
            summary = quality(hass, entry.data)
            assert not summary["complete"] and summary["by_type"]["co"]["available"] == 1
            reading(1, False)
            assert quality(hass, entry.data)["complete"]
            assert not engine._co_clear_ready()
            assert engine._co_below_since is None
            hass.states._values["sensor.example_co_a"] = _FakeState(2, {"unit_of_measurement": "ppm"})
            reading(2, False)
            assert not engine._co_clear_ready()
            assert engine._co_below_since is not None
            now[0] += 119.999
            async with engine._get_evaluate_lock():
                await engine._handle_change(reading(1, True))
                await engine._handle_change(reading(1, False))
            assert engine._co_below_since is None
            now[0] = 1120.0
            assert not engine._co_clear_ready()
            assert engine._co_below_since is None
            hass.states._values["sensor.example_co_a"] = _FakeState(3, {"unit_of_measurement": "ppm"})
            reading(3, False)
            assert not engine._co_clear_ready()
            assert engine._co_display_facts().variant == "clearance_hold"
            now[0] += 119.999
            assert not engine._co_clear_ready()
            now[0] = 1240.0
            assert engine._co_clear_ready()
            reading(1, True)
            assert not engine._co_clear_ready()
            assert engine._co_below_since is None
        finally:
            await engine.async_stop()

    asyncio.run(run())
