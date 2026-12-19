"""Paired environmental risks, warning integrity and downstream score evidence."""
import math
from datetime import datetime, timezone
from importlib import import_module
from types import SimpleNamespace

import pytest

import hi_runtime_fixtures as fixtures


@pytest.fixture(scope="module")
def modules():
    engine, core = fixtures._load_runtime_modules()
    seasonal = import_module(fixtures.PKG + ".helpers.seasonal")
    stability = import_module(fixtures.PKG + ".helpers.stability")
    return engine, core, seasonal, stability


def build(modules, rooms):
    engine, core, _, _ = modules
    states, telemetry = {}, []
    for room, channels in rooms.items():
        for kind, (value, unit) in channels.items():
            key = f"sensor.example_{room}_{kind}"
            states[key] = fixtures._FakeState(value, {"unit_of_measurement": unit, "device_class": kind})
            telemetry.append(dict(room=room, level="level1", entity_id=key, sensor_type=kind))
    entry = SimpleNamespace(entry_id="example", data={"target_profile": "winter", "telemetry": telemetry}, options={})
    hass = SimpleNamespace(states=states, data={})
    sensors, binary, _ = core.build_entities(hass, entry)
    items = {s._attr_unique_id.removeprefix("hi_example_"): s for s in sensors + binary}
    return engine.HIAutomationEngine(hass, entry), items, hass, entry, sensors


def readings(temp, rh, unit="°C"):
    return {"temperature": (temp, unit), "humidity": (rh, "%")}


@pytest.mark.parametrize(("temp", "unit", "rh", "condensation", "mould"), [
    (20, "°C", 74, "Risk", "Risk"),
    (68, "°F", 74, "Risk", "Risk"),
    (68, "degF", 74.7, "Risk", "Risk"),
    (20, "degC", 74.7, "Risk", "Risk"),
    (21, "celsius", 75.1, "Risk", "Danger"),
    (20, "C", 85.1, "Danger", "Danger"),
    ("20.", "°C", "90.", "Danger", "Danger"),
    (68, "fahrenheit", 100, "Danger", "Danger"),
])
def test_published_bands_match_decision_inputs_and_snapshot(modules, temp, unit, rh, condensation, mould):
    engine, items, hass, entry, sensors = build(modules, {"a": readings(temp, rh, unit)})
    _, _, seasonal, stability = modules
    assert seasonal.condensation_risk(engine._worst_spread(), engine._active_target_profile()) == condensation
    assert engine._worst_mould_level() == {"Risk": 2, "Danger": 3}[mould]
    snapshot = stability.capture_stability_snapshot(
        hass, entry, {"runtime_mode": "normal", "core_sensors": sensors},
        observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    for kind, band in (("condensation", condensation), ("mould", mould)):
        assert items["worst_" + kind]._attr_extra_state_attributes["risk"] == band
        assert items[f"worst_{kind}_risk"]._attr_native_value == band
        assert items[kind + "_danger"]._attr_is_on is (band == "Danger")
        assert getattr(snapshot, f"worst_{kind}_state") == band


def test_adjacent_spreads_have_no_epsilon_or_rounding(modules):
    _, _, seasonal, _ = modules
    for name in ("winter", "spring", "summer", "autumn", "custom"):
        p = seasonal.resolve_target_profile(
            {"target_profile": name, "custom_target_low": 42, "custom_target_high": 57},
            datetime(2026, 1, 1),
        )
        for edge, inside, outside in (
            (p.condensation_danger_spread, "Danger", "Risk"),
            (p.condensation_risk_spread, "Risk", "Watch"),
            (p.condensation_watch_spread, "Watch", "OK"),
        ):
            assert seasonal.condensation_risk(math.nextafter(edge, -math.inf), p) == inside
            assert seasonal.condensation_risk(edge, p) == inside
            assert seasonal.condensation_risk(math.nextafter(edge, math.inf), p) == outside
        for edge, inside, outside in (
            (p.mould_spread_danger, "Risk", "Watch"), (p.mould_spread_risk, "Watch", "OK")
        ):
            assert seasonal.mould_risk(p.high, math.nextafter(edge, -math.inf), p) == inside
            assert seasonal.mould_risk(p.high, edge, p) == inside
            assert seasonal.mould_risk(p.high, math.nextafter(edge, math.inf), p) == outside


@pytest.mark.parametrize(("kind", "value", "unit"), [
    ("temperature", 293.15, "K"), ("temperature", 20, None), ("temperature", 20, ""),
    ("temperature", 20, "unexpected"), ("temperature", "sensor 20", "°C"),
    ("temperature", -243.12, "°C"), ("temperature", "nan", "°C"),
    ("humidity", 101, "%"), ("humidity", 0, "%"), ("humidity", -1, "%"),
    ("humidity", 55, "ppm"), ("humidity", "RH 55", "%"), ("humidity", 50, None),
    ("humidity", "unavailable", "%"), ("humidity", "1e999", "%"),
])
def test_invalid_pair_cannot_publish_a_clearance_or_valid_score(modules, kind, value, unit):
    _, items, hass, entry, sensors = build(modules, {
        "a": {**readings(20, 74), kind: (value, unit)}, "b": readings(20, 45),
    })
    stability = modules[3]
    snapshot = stability.capture_stability_snapshot(hass, entry, {"runtime_mode": "normal", "core_sensors": sensors})
    invalid = stability.stability_snapshot_invalid_reasons(snapshot)
    for risk in ("condensation", "mould"):
        assert items["worst_" + risk]._attr_native_value == "Unknown"
        assert items[f"worst_{risk}_risk"]._attr_native_value == "Unknown"
        assert items[risk + "_danger"]._attr_is_on is None
        assert risk + "_state_invalid" in invalid


def test_lost_coverage_preserves_proven_warning_and_recovers(modules):
    _, items, hass, _, _ = build(modules, {
        "a": readings(20, 90), "b": readings(20, 50), "c": {"humidity": (51, "%")},
    })
    for flag in (items["mould_danger"], items["condensation_danger"]):
        first, second = hass.states["sensor.example_a_temperature"], hass.states["sensor.example_b_temperature"]
        first.attributes["unit_of_measurement"] = "°C"
        second.attributes["restored"] = True
        flag.update_from_hass()
        assert flag._attr_is_on is True
        second.attributes.pop("restored")
        first.attributes["unit_of_measurement"] = "K"
        flag.update_from_hass()
        assert flag._attr_is_on is None
        first.attributes["unit_of_measurement"] = "°C"
        hass.states["sensor.example_a_humidity"].state = "50"
        flag.update_from_hass()
        assert flag._attr_is_on is False
        hass.states["sensor.example_a_humidity"].state = "90"


@pytest.mark.parametrize("first", ["a", "b"])
def test_tie_source_follows_existing_order_without_redirecting_control(modules, first):
    rows = {"a": readings(20, 85.1), "b": readings(20, 90)}
    engine, items, *_ = build(modules, {first: rows[first], **rows})
    assert items["worst_condensation"]._attr_native_value == first
    assert items["condensation_danger"]._attr_is_on is True
    assert engine._matching_condensation_room("Danger", None).room == "b"


def test_singular_inputs_have_no_dew_point(modules):
    seasonal = modules[2]
    assert seasonal.dew_point(-243.12, 50) is None
    assert seasonal.dew_point(20, 0) is None
    assert seasonal.dew_point(20, 100) == pytest.approx(20)


def test_extreme_positive_humidity_retains_a_finite_dew_point(modules):
    seasonal = modules[2]
    smallest = math.nextafter(0, 1)
    first = seasonal.dew_point(20, smallest)
    second = seasonal.dew_point(20, 1e-323)
    assert first is not None and second is not None
    assert -243.12 < first < second < seasonal.dew_point(20, 1e-300)
    _, items, *_ = build(modules, {"a": readings(20, smallest)})
    for kind in ("condensation", "mould"):
        assert items[f"worst_{kind}_risk"]._attr_native_value == "OK"
        assert items[kind + "_danger"]._attr_is_on is False


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(("humidity", "expected", "danger"), [
    (50, "Unknown", None), (74, "Risk", None), (95, "Danger", True),
])
def test_split_room_blocks_clearance_and_keeps_other_verified_warnings(
    modules, reverse, humidity, expected, danger
):
    _, _, hass, entry, _ = build(modules, {"kitchen": readings(20, 99), "hall": readings(20, humidity)})
    rows = entry.data["telemetry"]
    rows[0].update(room=" Kitchen ", level=" LEVEL1 ")
    if reverse:
        rows.reverse()
    sensors, binary, _ = modules[1].build_entities(hass, entry)
    items = {s._attr_unique_id.removeprefix("hi_example_"): s for s in sensors + binary}
    for kind in ("condensation", "mould"):
        assert items["worst_" + kind]._attr_native_value == ("Unknown" if expected == "Unknown" else "hall")
        assert items[f"worst_{kind}_risk"]._attr_native_value == expected
        assert items[kind + "_danger"]._attr_is_on is danger


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("fault", ["humidity", "temperature", "level"])
def test_ambiguous_sensor_mapping_never_makes_a_pair(modules, fault, reverse):
    _, _, hass, entry, _ = build(modules, {"a": readings(20, 90), "b": readings(20, 50)})
    core = modules[1]
    rows = entry.data["telemetry"]
    if fault == "level":
        rows[0]["level"] = "level2"
    else:
        key = f"sensor.example_duplicate_{fault}"
        value, unit = readings(25, 40)[fault]
        hass.states[key] = fixtures._FakeState(value, {"unit_of_measurement": unit, "device_class": fault})
        rows.append(dict(entity_id=key, level="level1", room="a", sensor_type=fault))
    if reverse:
        rows.reverse()
    obj = core._CoreComputations(hass, entry, rows)
    assert obj._compute_worst_condensation_risk()[0] == "Unknown"
    assert obj._compute_worst_mould_risk()[0] == "Unknown"
    assert obj._compute_mould_danger()[0] is None
    assert obj._compute_condensation_danger()[0] is None
    hass.states["sensor.example_b_humidity"].state = "95"
    for fetch in (obj._compute_mould_danger, obj._compute_condensation_danger):
        active, attrs = fetch()
        assert active is True and attrs["worst_room"] == "b"
