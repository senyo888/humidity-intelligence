"""Direct backend simulation checks for HI Air Control Mode sensor truth."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from hi_runtime_fixtures import _FakeState as SimulatedState
from hi_runtime_fixtures import (
    AIR_CONTROL_MODE_ENTITY_ID,
    AIR_CONTROL_REASON_ENTITY_ID,
    _base_entry_data as simulation_config,
    run_air_control_simulation,
)
from test_runtime_card_sanity import (
    ENTRY_ID as RUNTIME_ENTRY_ID,
    _FakeHass,
    _FakeState,
    _base_entry_data,
    _load_target_modules,
)


def _assert_mode(result, expected_mode: str, expected_display: str, *reason_parts: str) -> None:
    assert result.mode_entity_id == AIR_CONTROL_MODE_ENTITY_ID
    assert result.reason_entity_id == AIR_CONTROL_REASON_ENTITY_ID
    assert result.mode_sensor_state == expected_mode
    assert result.mode_sensor_attrs["display"] == expected_display
    assert result.runtime_mode == expected_mode
    for part in reason_parts:
        assert part in result.reason_sensor_state or part in (result.reason_sensor_attrs.get("full_reason") or "")


def _auto_fans():
    return {
        f"fan.hi_fixture_{name}": SimulatedState("on", {"preset_mode": "auto"})
        for name in ("zone1", "zone2", "aq")
    }


def test_normal_baseline_publishes_normal_air_control_mode_without_output_writes():
    result = run_air_control_simulation(state_overrides=_auto_fans())

    _assert_mode(result, "normal", "NORMAL", "HI is monitoring. No automated intervention is required.")
    assert result.fan_service_calls == []
    assert result.co_pressure_opted_in is False
    assert result.telemetry["sensor.hi_fixture_co_ppm"] == 0
    display = result.reason_sensor_attrs["display_reason"]
    assert display["schema"] == "hi.reason.v1"
    assert display["family"] == "normal"
    assert display["variant"] == "monitoring"
    assert display["headline"] == "Monitoring"
    assert "HI is monitoring. No automated intervention is required." in [
        line["text"] for line in display["lines"]
    ]


def test_monitoring_with_partial_readings_or_an_isolated_reset_avoids_an_idle_verdict():
    auto_fans = _auto_fans()
    for sensor in ("kitchen_humidity", "level1_iaq", "co_ppm"):
        result = run_air_control_simulation(
            telemetry_overrides={f"sensor.hi_fixture_{sensor}": "unavailable"},
            state_overrides=auto_fans,
        )
        assert "HI is monitoring the available readings." in result.runtime_reason
        assert "No automated intervention" not in str(result.reason_sensor_attrs)
    result = run_air_control_simulation(
        state_overrides={**auto_fans, "switch.hi_fixture_zone1": "on"},
        config_overrides={"zones": {"zone1": {"outputs": ["switch.hi_fixture_zone1"]}}},
        boolean_overrides={"air_isolate_fan_outputs": True},
    )
    assert result.fan_service_calls == []
    assert "No automated intervention" not in result.runtime_reason
    assert "No automated intervention" not in str(result.reason_sensor_attrs)


def test_monitoring_reason_when_a_zone_lacks_its_reading_or_aq_lacks_equipment():
    auto_fans = _auto_fans()
    zone = run_air_control_simulation(
        state_overrides=auto_fans,
        config_overrides={"zones": {"zone1": {"rooms": ["Unmapped room"]}}},
    )
    _assert_mode(zone, "normal", "NORMAL", "A zone needs a humidity reading")
    aq = run_air_control_simulation(
        state_overrides=auto_fans,
        telemetry_overrides={"sensor.hi_fixture_level1_iaq": 65},
        config_overrides={"aq": {"level1": {"outputs": []}}},
    )
    _assert_mode(aq, "normal", "NORMAL", "An air quality reading has reached its threshold")
    for result in (zone, aq):
        assert "No automated intervention" not in str(result.reason_sensor_attrs)
        assert result.fan_service_calls == []


def test_room_alert_names_its_missing_reading_even_when_other_rooms_report():
    healthy = "HI is monitoring. No automated intervention is required."
    for trigger, missing, enabled, expected in (
        ("condensation_danger", "temperature", True, "HI needs a temperature reading from Kitchen to assess condensation risk."),
        ("mould_risk", "humidity", True, "HI needs a humidity reading from Kitchen to assess mould risk."),
        ("humidity_danger", "humidity", True, "HI needs a humidity reading from Kitchen to check for high humidity."),
        ("humidity_danger", "temperature", True, healthy),
        ("condensation_danger", "temperature", False, healthy),
    ):
        # Options can remove a sensor mapping while leaving its room alert configured.
        telemetry = [row for row in simulation_config()["telemetry"]
                     if (row["room"], row["sensor_type"]) != ("Kitchen", missing)]
        result = run_air_control_simulation(
            config_overrides={"telemetry": telemetry, "alerts": [
                {"room": "Kitchen", "trigger_type": trigger, "enabled": enabled}
            ]},
            state_overrides=_auto_fans(),
        )
        _assert_mode(result, "normal", "NORMAL", expected)
        assert result.reason_sensor_attrs["display_reason"]["lines"][0]["text"] == expected
        assert result.fan_service_calls == []


def test_idle_claim_requires_reported_readings_and_recognised_equipment_states():
    co = "sensor.hi_fixture_co_ppm"
    for flag in ("restored", "assumed_state"):
        result = run_air_control_simulation(state_overrides={
            **_auto_fans(), co: SimulatedState(0, {"unit_of_measurement": "ppm", flag: True})
        })
        _assert_mode(result, "normal", "NORMAL", "HI is monitoring the available readings.")
        assert result.reason_sensor_attrs["display_reason"]["lines"][0]["text"] == "HI is monitoring the available readings."
        assert result.fan_service_calls == []
    for entity, state, attrs in (
        ("switch.hi_fixture_aq", "off", {"assumed_state": True}),
        ("fan.hi_fixture_aq", "on", {"preset_mode": "auto", "restored": True}),
        ("air_purifier.hi_fixture_aq", "on", {"preset_mode": "boost"}),
    ):
        result = run_air_control_simulation(
            config_overrides={"aq": {"level1": {"outputs": [entity]}}},
            state_overrides={**_auto_fans(), entity: SimulatedState(state, attrs)},
        )
        _assert_mode(result, "normal", "NORMAL", "HI is monitoring.")
        assert result.reason_sensor_attrs["display_reason"]["lines"][0]["text"] == "HI is monitoring."
        assert "No automated intervention" not in result.runtime_reason
        assert result.fan_service_calls == []


def test_room_alert_with_one_reported_and_one_unavailable_temperature_in_either_order():
    telemetry = simulation_config()["telemetry"]
    other = {"room": "Kitchen", "sensor_type": "temperature", "level": "level1",
             "entity_id": "sensor.hi_fixture_backup_temperature"}
    for mappings in ([*telemetry, other], [other, *telemetry]):
        result = run_air_control_simulation(
            config_overrides={"telemetry": mappings, "alerts": [
                {"room": "kitchen", "trigger_type": "condensation_danger", "enabled": True}
            ]},
            state_overrides={**_auto_fans(), other["entity_id"]: SimulatedState("unavailable")},
        )
        expected = "HI is monitoring the available readings."
        _assert_mode(result, "normal", "NORMAL", expected)
        assert result.reason_sensor_attrs["display_reason"]["lines"][0]["text"] == expected


def test_aq_crossing_without_equipment_requires_a_reported_reading():
    iaq = "sensor.hi_fixture_level1_iaq"
    for flag in ("restored", "assumed_state"):
        for pm25, confirmed in ((0, False), (35, True)):
            result = run_air_control_simulation(
                config_overrides={"aq": {"level1": {"outputs": [], "triggers": ["iaq_bad", "pm25_high"],
                                                   "thresholds": {"iaq_bad": 75, "pm25_high": 25}}}},
                state_overrides={**_auto_fans(), iaq: SimulatedState(60, {flag: True})},
                telemetry_overrides={"sensor.hi_fixture_level1_pm25": pm25},
            )
            expected = ("An air quality reading has reached its threshold. HI has not selected an equipment response."
                        if confirmed else "HI is monitoring the available readings.")
            _assert_mode(result, "normal", "NORMAL", expected)
            assert result.reason_sensor_attrs["display_reason"]["lines"][0]["text"] == expected
            assert result.fan_service_calls == []


def test_disabled_aq_outputs_affect_the_idle_reason_only_when_still_used_elsewhere():
    for owner, shared in (("aq", False), ("zone1", True), ("enabled_aq", True)):
        entity = "fan.hi_fixture_" + owner
        aq = {"level1": {"enabled": False, "outputs": [entity]}}
        if owner == "enabled_aq":
            aq["level2"] = {"enabled": True, "outputs": [entity]}
        result = run_air_control_simulation(
            config_overrides={"aq": aq},
            state_overrides={**_auto_fans(), entity: SimulatedState("unavailable")},
        )
        _assert_mode(result, "normal", "NORMAL", "HI is monitoring.")
        message = "No automated intervention is required."
        assert (message in result.runtime_reason) == (not shared)
        assert (message in result.reason_sensor_attrs["display_reason"]["lines"][0]["text"]) == (not shared)
        assert result.fan_service_calls == []


def test_idle_reason_requires_confirmation_from_an_enabled_humidifier():
    for output, attrs, confirmed in (
        ("humidifier.hi_fixture_room", {"assumed_state": True}, False),
        ("humidifier.hi_fixture_room", {}, True),
        ("light.hi_fixture_legacy", {}, False),
    ):
        result = run_air_control_simulation(
            config_overrides={"humidifiers": {"level1": {"enabled": True, "outputs": [output]}}},
            state_overrides={**_auto_fans(), output: SimulatedState("off", attrs)},
            boolean_overrides={"air_isolate_fan_outputs": False, "air_isolate_humidifier_outputs": False},
        )
        _assert_mode(result, "normal", "NORMAL", "HI is monitoring.")
        message = "No automated intervention is required."
        assert (message in result.runtime_reason) == confirmed
        assert (message in result.reason_sensor_attrs["display_reason"]["lines"][0]["text"]) == confirmed


def test_runtime_simulation_resets_to_baseline_between_runs():
    pressured = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_humidity": 61,
            "sensor.hi_fixture_level1_iaq": 70,
        }
    )
    baseline = run_air_control_simulation()

    assert pressured.mode_sensor_state != baseline.mode_sensor_state
    _assert_mode(baseline, "normal", "NORMAL", "HI is monitoring.")
    assert baseline.telemetry["sensor.hi_fixture_kitchen_humidity"] == 50
    assert baseline.telemetry["sensor.hi_fixture_level1_iaq"] == 90
    assert baseline.telemetry["sensor.hi_fixture_co_ppm"] == 0


def test_required_humidity_unavailable_publishes_telemetry_unavailable():
    result = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_humidity": "unavailable",
            "sensor.hi_fixture_hallway_humidity": "unknown",
            "sensor.hi_fixture_bedroom_humidity": "unavailable",
        }
    )

    _assert_mode(result, "telemetry_unavailable", "TELEMETRY UNAVAILABLE", "Required humidity telemetry is unavailable")
    assert result.lower_lane_trace == []
    assert result.fan_service_calls == []
    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "telemetry"
    assert display["attention"] == "degraded"
    assert "Required humidity telemetry is unavailable." in [
        line["text"] for line in display["lines"]
    ]


def test_configured_temperature_unavailable_publishes_telemetry_unavailable():
    result = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_temperature": "unavailable",
            "sensor.hi_fixture_hallway_temperature": "unknown",
            "sensor.hi_fixture_bedroom_temperature": "unavailable",
        }
    )

    _assert_mode(result, "telemetry_unavailable", "TELEMETRY UNAVAILABLE", "Required temperature telemetry is unavailable")
    assert result.lower_lane_trace == []
    assert result.fan_service_calls == []


def test_zone_pressure_uses_distinct_room_and_house_values_to_select_zone1():
    result = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_humidity": 61,
            "sensor.hi_fixture_hallway_humidity": 45,
            "sensor.hi_fixture_bedroom_humidity": 45,
        }
    )

    _assert_mode(result, "cooking", "Zone 1", "Humidity delta")
    assert result.runtime_mode == "cooking"
    assert result.fan_service_calls == []
    assert result.lower_lane_trace == ["_handle_alerts", "_handle_humidifiers", "_handle_zone_by_key:zone1"]
    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "zone"
    assert display["headline"] == "Selected equipment response · Zone 1"
    text = " ".join(line["text"] for line in display["lines"])
    assert "percentage points above the home average" in text
    assert "HI responds when the difference reaches 5 points" in text
    assert "Fan-output isolation is active" in text
    assert "Trigger detail" not in text
    assert ">=" not in text


def test_zone2_pressure_is_representable_when_zone1_is_idle():
    result = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_humidity": 45,
            "sensor.hi_fixture_hallway_humidity": 45,
            "sensor.hi_fixture_bedroom_humidity": 61,
        }
    )

    _assert_mode(result, "bathroom", "Zone 2", "Humidity delta")
    assert result.fan_service_calls == []
    assert result.lower_lane_trace == [
        "_handle_alerts",
        "_handle_humidifiers",
        "_handle_zone_by_key:zone1",
        "_handle_zone_by_key:zone2",
    ]


def test_aq_pressure_is_independent_when_zone_lanes_are_idle():
    result = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_level1_iaq": 70,
        }
    )

    _assert_mode(result, "air_quality", "AIR QUALITY", "HI selected 66%", "Trigger detail")
    assert result.fan_service_calls == []
    assert result.lower_lane_trace == [
        "_handle_alerts",
        "_handle_humidifiers",
        "_handle_zone_by_key:zone1",
        "_handle_zone_by_key:zone2",
        "_handle_aq",
    ]
    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "air_quality"
    text = " ".join(line["text"] for line in display["lines"])
    assert "indoor air quality index is 70" in text
    assert (
        "fan-output isolation is preventing HI from changing the air-quality "
        "ventilation outputs"
    ) in text
    assert "Trigger detail" not in text
    assert "<=" not in text


def test_pm25_aq_copy_survives_raw_entity_id_privacy_validation():
    result = run_air_control_simulation(
        telemetry_overrides={"sensor.hi_fixture_level1_pm25": 48},
        config_overrides={
            "aq": {
                "level1": {
                    "triggers": ["pm25_high"],
                    "thresholds": {"pm25_high": 25},
                }
            }
        },
    )

    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "air_quality"
    text = " ".join(line["text"] for line in display["lines"])
    assert "PM2.5 is 48 µg/m³" in text
    assert "sensor.hi_fixture_level1_pm25" not in text


def test_disabled_and_manual_gates_dominate_lower_lane_pressure():
    disabled = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_humidity": 61,
            "sensor.hi_fixture_level1_iaq": 70,
        },
        boolean_overrides={"air_control_enabled": False},
    )
    manual = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_humidity": 61,
            "sensor.hi_fixture_level1_iaq": 70,
        },
        boolean_overrides={"air_control_manual_override": True},
    )

    assert disabled.mode_sensor_state == "disabled"
    assert disabled.mode_sensor_attrs["display"] == "DISABLED"
    assert "System control is disabled" in disabled.reason_sensor_state
    assert disabled.lower_lane_trace == []
    assert disabled.reason_sensor_attrs["display_reason"]["family"] == "disabled"
    assert manual.mode_sensor_state == "manual_override"
    assert manual.mode_sensor_attrs["display"] == "MANUAL OVERRIDE"
    assert "Manual control is active" in manual.reason_sensor_state
    assert manual.lower_lane_trace == []
    assert manual.reason_sensor_attrs["display_reason"]["family"] == "manual"


def test_global_gate_publishes_global_gate_mode_before_lower_lanes():
    result = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_kitchen_humidity": 61,
            "sensor.hi_fixture_level1_iaq": 70,
        },
        config_overrides={
            "presence_gate": {
                "enabled": True,
                "entities": ["binary_sensor.hi_fixture_presence"],
                "present_states": ["on"],
                "away_states": ["off"],
            }
        },
        state_overrides={
            "binary_sensor.hi_fixture_presence": "off",
        },
    )

    _assert_mode(result, "global_gate", "GLOBAL GATE", "Presence gate is active")
    assert result.lower_lane_trace == []
    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "gate"
    assert display["variant"] == "presence_away"
    assert display["attention"] == "hold"


def test_pause_publishes_backend_owned_hold_explanation():
    result = run_air_control_simulation(
        timer_overrides={"air_control_pause": "active"},
    )

    assert result.mode_sensor_state == "paused"
    assert result.mode_sensor_attrs["display"] == "PAUSED"
    assert result.runtime_mode == "normal"
    assert "Pause is active" in result.reason_sensor_state
    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "pause"
    assert display["attention"] == "hold"
    assert "Pause remains active until the pause timer ends." in [
        line["text"] for line in display["lines"]
    ]


def test_manual_window_advice_observes_risk_without_starting_an_output_lane():
    for humidity, expected in ((50, False), (85, True)):
        result = run_air_control_simulation(
            config_overrides={"ventilation_guidance": {"temperature": "example", "humidity": "example"}},
            telemetry_overrides={"sensor.hi_fixture_kitchen_humidity": humidity},
            boolean_overrides={"air_control_manual_override": True},
        )
        display = result.reason_sensor_attrs["display_reason"]
        assert (display["family"], display["variant"]) == ("manual", "manual_override")
        assert any(line["code"] == "alert.manual_observation" for line in display["lines"]) == expected
        assert result.lower_lane_trace == []
        assert result.fan_service_calls == []


def test_alert_only_mode_has_backend_owned_capability_explanation():
    result = run_air_control_simulation(
        config_overrides={"alert_only_mode": True},
    )

    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "normal"
    assert display["variant"] == "alert_only_monitoring"
    assert display["headline"] == "Monitoring alerts"
    assert "Monitor + Alerts Only mode is active" in display["lines"][0]["text"]


def test_configured_level_label_is_used_by_backend_aq_copy():
    result = run_air_control_simulation(
        telemetry_overrides={"sensor.hi_fixture_level1_iaq": 70},
        config_overrides={
            "level_labels": {"level1": "Ground Floor", "level2": "Loft"},
        },
    )

    text = " ".join(
        line["text"]
        for line in result.reason_sensor_attrs["display_reason"]["lines"]
    )
    assert "Ground Floor" in text
    assert "Downstairs" not in text


def test_unmapped_active_alert_elevates_normal_presentation_to_degraded():
    result = run_air_control_simulation(
        telemetry_overrides={"sensor.hi_fixture_kitchen_humidity": 70},
        config_overrides={"zones": {"zone1": {"outputs": []}}},
    )

    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "normal"
    assert display["variant"] == "monitoring_with_degraded_alert"
    assert display["attention"] == "degraded"
    assert display["headline"] == "Monitoring with limited alert response"
    text = " ".join(line["text"] for line in display["lines"])
    assert "could not match it to equipment in its zone" in text


def test_output_summary_uses_exact_singular_plural_and_friendly_name_copy():
    engine_mod, _register_mod = _load_target_modules()
    entry = SimpleNamespace(
        entry_id=RUNTIME_ENTRY_ID,
        data=_base_entry_data(),
        options={},
    )
    hass = _FakeHass(
        entry,
        {
            "fan.named": _FakeState("off", {"friendly_name": "Kitchen Extractor"}),
            "fan.named_second": _FakeState("off", {"friendly_name": "Hall Extractor"}),
        },
    )
    engine = engine_mod.HIAutomationEngine(hass, entry)

    assert engine._presentation_output_summary(
        ["fan.unlabelled"],
        generic="configured zone ventilation output",
    ) == "the configured zone ventilation output"
    assert engine._presentation_output_summary(
        ["fan.unlabelled", "fan.unlabelled_second"],
        generic="configured zone ventilation output",
    ) == "2 configured zone ventilation outputs"
    assert engine._presentation_output_summary(
        ["fan.named"],
        generic="configured zone ventilation output",
    ) == "Kitchen Extractor"
    assert engine._presentation_output_summary(
        ["fan.named", "fan.named_second"],
        generic="configured zone ventilation output",
    ) == "Kitchen Extractor and Hall Extractor"


def test_every_environmental_alert_family_keeps_structured_reason_truth():
    engine_mod, _register_mod = _load_target_modules()
    entry = SimpleNamespace(
        entry_id=RUNTIME_ENTRY_ID,
        data=_base_entry_data(),
        options={},
    )
    hass = _FakeHass(
        entry,
        {
            "sensor.kitchen_h": _FakeState(90),
            "sensor.hall_h": _FakeState(50),
            "sensor.bed_h": _FakeState(50),
            "sensor.kitchen_t": _FakeState(21),
            "sensor.hall_t": _FakeState(21),
            "sensor.bed_t": _FakeState(20),
            "sensor.l1_iaq": _FakeState(90),
            "sensor.co_val": _FakeState(0),
        },
    )
    engine = engine_mod.HIAutomationEngine(hass, entry)
    expected = {
        "humidity_danger": (
            "High humidity alert lane selected",
            ("Danger alert:", "high-risk threshold", "active Winter profile"),
        ),
        "condensation_danger": (
            "Condensation alert lane selected",
            ("Danger alert:", "Winter Danger point"),
        ),
        "condensation_risk": (
            "Condensation alert lane selected",
            ("Risk alert:", "Winter Risk point"),
        ),
        "mould_danger": (
            "Mould alert lane selected",
            ("Danger alert:", "Danger range", "Winter profile"),
        ),
        "mould_risk": (
            "Mould alert lane selected",
            ("Risk alert:", "Danger range", "Winter profile", "response starts at Risk"),
        ),
    }

    for trigger_type, (expected_headline, phrases) in expected.items():
        detail = engine._alert_detail(
            0,
            {
                "enabled": True,
                "trigger_type": trigger_type,
                "room": "Kitchen",
                "threshold": None,
            },
        )
        assert detail is not None, trigger_type
        assert detail["measured_value"] is not None, trigger_type
        assert detail["threshold"] is not None, trigger_type
        original_profile_resolver = engine._active_target_profile
        if trigger_type == "humidity_danger":
            def _unexpected_profile_reresolution():
                raise AssertionError("presentation must use the cycle-captured profile")

            engine._active_target_profile = _unexpected_profile_reresolution
        try:
            headline, variant, lines = engine._alert_display_content([detail])
        finally:
            engine._active_target_profile = original_profile_resolver
        contract = engine_mod.build_display_reason(
            engine._make_reason_facts(
                "alert",
                variant,
                "critical",
                headline,
                lines,
            )
        )
        assert headline == expected_headline, trigger_type
        text = " ".join(line["text"] for line in contract["lines"])
        for phrase in phrases:
            assert phrase in text, (trigger_type, phrase, text)
        assert "Kitchen is assigned to Zone 1 for this response." in text
        assert "source room" not in text
        assert "resolved scope" not in text
        assert "sensor." not in text, trigger_type
        if trigger_type.startswith("mould_"):
            assert "Mould risk level" not in text
            assert "level is 2" not in text
            assert contract["lines"][0]["args"]["measured"] == detail["measured_value"]
            assert contract["lines"][0]["args"]["threshold"] == detail["threshold"]
        if trigger_type == "humidity_danger":
            assert "profile_label" not in detail
            assert detail["_display_profile_label"] == "Winter"
            engine._record_alert_resolution([detail])
            public_detail = hass.data["humidity_intelligence"][RUNTIME_ENTRY_ID][
                "alert_telemetry"
            ][0]
            assert "profile_label" not in public_detail
            assert "_display_profile_label" not in public_detail


def test_alert_copy_bounds_long_dynamic_labels_without_losing_severity_truth():
    engine_mod, _register_mod = _load_target_modules()
    entry = SimpleNamespace(
        entry_id=RUNTIME_ENTRY_ID,
        data=_base_entry_data(),
        options={},
    )
    engine = engine_mod.HIAutomationEngine(_FakeHass(entry, {}), entry)
    detail = {
        "alert_type": "Mould",
        "severity": "Risk",
        "trigger_type": "mould_risk",
        "measured_value": 3,
        "threshold": 2,
        "profile_label": "Seasonal profile " + ("P" * 100),
        "room": "Configured room " + ("R" * 100),
        "zone": "Configured zone " + ("Z" * 100),
        "outputs": [],
        "boost_level": None,
    }

    headline, variant, lines = engine._alert_display_content([detail])
    contract = engine_mod.build_display_reason(
        engine._make_reason_facts("alert", variant, "critical", headline, lines)
    )

    assert contract["headline"] == "Mould alert lane selected"
    assert contract["lines"][0]["text"].startswith("Risk alert:")
    assert "Danger range" in contract["lines"][0]["text"]
    assert all(
        len(line["text"]) <= engine_mod.DISPLAY_REASON_MAX_LINE_TEXT
        for line in contract["lines"]
    )


def test_zone_mould_copy_names_watch_risk_and_danger_with_safe_fallback():
    engine_mod, _register_mod = _load_target_modules()
    entry = SimpleNamespace(
        entry_id=RUNTIME_ENTRY_ID,
        data=_base_entry_data(),
        options={},
    )
    engine = engine_mod.HIAutomationEngine(_FakeHass(entry, {}), entry)

    cases = (
        (1.0, 1.0, "configured Watch response point"),
        (2.0, 2.0, "configured Risk response point"),
        (3.0, 2.0, "Danger range, above the configured Risk response point"),
        (2.0, 1.5, "configured mould response point"),
    )
    for measured, threshold, expected in cases:
        fact = engine_mod._TriggerFact(
            code="mould_risk",
            measured=measured,
            threshold=threshold,
            unit="risk_level",
            comparison="at_or_above",
            profile_label="Winter",
        )
        facts = engine._runtime_display_facts(
            runtime_mode="cooking",
            alert_details=[],
            zone_detail={
                "zone_key": "zone1",
                "ui_label": "Kitchen",
                "trigger_facts": (fact,),
                "outputs": [],
                "output_level": "boost",
            },
            aq_details=[],
            humidifier_details=[],
        )
        contract = engine_mod.build_display_reason(facts)
        assert contract["headline"] == "Selected equipment response · Kitchen"
        assert expected in contract["lines"][0]["text"]
        assert "configured configured" not in contract["lines"][0]["text"]
        assert contract["lines"][0]["args"]["measured"] == measured
        assert contract["lines"][0]["args"]["threshold"] == threshold


def test_zone_action_keeps_configured_label_and_bounds_long_output_names():
    engine_mod, _register_mod = _load_target_modules()
    entry = SimpleNamespace(
        entry_id=RUNTIME_ENTRY_ID,
        data=_base_entry_data(),
        options={},
    )
    long_name = "L" * 64
    hass = _FakeHass(
        entry,
        {
            "fan.zone_long_one": _FakeState("off", {"friendly_name": long_name}),
            "fan.zone_long_two": _FakeState("off", {"friendly_name": long_name}),
        },
    )
    engine = engine_mod.HIAutomationEngine(hass, entry)
    engine._fan_outputs_isolated = lambda: False

    normal_action = engine._zone_display_lines(
        {
            "ui_label": "Cooking",
            "outputs": ["fan.zone_long_one"],
            "output_level": "boost",
        }
    )[-1]
    assert normal_action.text.startswith("For Cooking, HI selected")

    bounded_action = engine._zone_display_lines(
        {
            "ui_label": "Z" * 40,
            "outputs": ["fan.zone_long_one", "fan.zone_long_two"],
            "output_level": "boost",
        }
    )[-1]
    assert bounded_action.text.startswith(f"For {'Z' * 40}, HI selected")
    assert long_name in bounded_action.text
    assert len(bounded_action.text) <= engine_mod.DISPLAY_REASON_MAX_LINE_TEXT
    contract = engine_mod.build_display_reason(
        engine._make_reason_facts(
            "zone",
            "zone1",
            "active",
            "Selected equipment response · Zone",
            [bounded_action],
        )
    )
    assert contract["lines"][0]["text"] == bounded_action.text


def test_presence_unavailable_is_degraded_fail_closed_without_claiming_away():
    result = run_air_control_simulation(
        config_overrides={
            "presence_gate": {
                "enabled": True,
                "entities": ["binary_sensor.hi_fixture_presence"],
                "present_states": ["on"],
                "away_states": ["off"],
            }
        },
        state_overrides={"binary_sensor.hi_fixture_presence": "unavailable"},
    )

    _assert_mode(result, "global_gate", "GLOBAL GATE", "Presence gate is active")
    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "gate"
    assert display["variant"] == "presence_unavailable"
    assert display["attention"] == "degraded"
    text = " ".join(line["text"] for line in display["lines"])
    assert "unknown or unavailable" in text
    assert "Occupancy cannot be confirmed" in text
    assert (
        "Automatic control is blocked. Output isolation is on, so HI did not send "
        "the affected reset commands."
    ) in text
    assert "nobody" not in text.lower()
    assert "away" not in text.lower()
    assert result.lower_lane_trace == []


def test_one_present_presence_source_still_allows_control_when_another_is_unavailable():
    result = run_air_control_simulation(
        config_overrides={
            "presence_gate": {
                "enabled": True,
                "entities": [
                    "binary_sensor.hi_fixture_presence",
                    "binary_sensor.hi_fixture_presence_backup",
                ],
                "present_states": ["on"],
                "away_states": ["off"],
            }
        },
        state_overrides={
            "binary_sensor.hi_fixture_presence": "on",
            "binary_sensor.hi_fixture_presence_backup": "unavailable",
        },
    )

    assert result.mode_sensor_state == "normal"
    assert result.reason_sensor_attrs["display_reason"]["family"] == "normal"


def test_incomplete_presence_evidence_is_not_presented_as_confirmed_away():
    result = run_air_control_simulation(
        config_overrides={
            "presence_gate": {
                "enabled": True,
                "entities": [
                    "binary_sensor.hi_fixture_presence",
                    "binary_sensor.hi_fixture_presence_backup",
                ],
                "present_states": ["on"],
                "away_states": ["off"],
            }
        },
        state_overrides={
            "binary_sensor.hi_fixture_presence": "off",
            "binary_sensor.hi_fixture_presence_backup": "unavailable",
        },
    )

    display = result.reason_sensor_attrs["display_reason"]
    assert display["variant"] == "presence_unavailable"
    assert display["attention"] == "degraded"
    text = " ".join(line["text"] for line in display["lines"])
    assert "evidence is incomplete" in text
    assert "away" not in text.lower()


def test_presenter_failure_preserves_runtime_and_legacy_reason_truth():
    scenarios = {
        "normal": {},
        "zone": {
            "telemetry_overrides": {"sensor.hi_fixture_kitchen_humidity": 61},
        },
        "air_quality": {
            "telemetry_overrides": {"sensor.hi_fixture_level1_iaq": 70},
        },
        "actionable_alert": {
            "telemetry_overrides": {
                "sensor.hi_fixture_kitchen_humidity": 70,
                "sensor.hi_fixture_hallway_humidity": 50,
                "sensor.hi_fixture_bedroom_humidity": 50,
            },
        },
        "disabled": {
            "boolean_overrides": {"air_control_enabled": False},
        },
        "manual": {
            "boolean_overrides": {"air_control_manual_override": True},
        },
        "presence_gate": {
            "config_overrides": {
                "presence_gate": {
                    "enabled": True,
                    "entities": ["binary_sensor.hi_fixture_presence"],
                    "present_states": ["on"],
                    "away_states": ["off"],
                }
            },
            "state_overrides": {"binary_sensor.hi_fixture_presence": "off"},
        },
        "pause": {
            "timer_overrides": {"air_control_pause": "active"},
        },
        "telemetry_unavailable": {
            "telemetry_overrides": {
                "sensor.hi_fixture_kitchen_humidity": "unavailable",
                "sensor.hi_fixture_hallway_humidity": "unavailable",
                "sensor.hi_fixture_bedroom_humidity": "unavailable",
            },
        },
        "co_emergency": {
            "telemetry_overrides": {"sensor.hi_fixture_co_ppm": 16},
            "co_pressure": True,
        },
    }

    for scenario, kwargs in scenarios.items():
        normal = run_air_control_simulation(**kwargs)
        assert "display_reason" in normal.reason_sensor_attrs, scenario
        assert len(normal.reason_sensor_attrs["display_reason"]["lines"]) <= 6, scenario
        for failure_stage, failure_kwargs in (
            ("presenter", {"display_presenter_failure": True}),
            ("fact_collection", {"display_fact_failure": True}),
        ):
            failed = run_air_control_simulation(**kwargs, **failure_kwargs)
            context = f"{scenario}:{failure_stage}"

            assert failed.runtime_mode == normal.runtime_mode, context
            assert failed.runtime_display == normal.runtime_display, context
            assert failed.runtime_reason == normal.runtime_reason, context
            assert failed.lower_lane_trace == normal.lower_lane_trace, context
            assert failed.fan_service_calls == normal.fan_service_calls, context
            assert failed.all_service_calls == normal.all_service_calls, context
            assert failed.reason_sensor_state == normal.reason_sensor_state, context
            assert failed.reason_sensor_attrs.get("full_reason") == normal.reason_sensor_attrs.get(
                "full_reason"
            ), context
            assert "display_reason" not in failed.reason_sensor_attrs, context


def test_co_emergency_pressure_is_opt_in_and_overrides_manual_gate():
    result = run_air_control_simulation(
        telemetry_overrides={
            "sensor.hi_fixture_co_ppm": 16,
            "sensor.hi_fixture_kitchen_humidity": 61,
            "sensor.hi_fixture_level1_iaq": 70,
        },
        boolean_overrides={"air_control_manual_override": True},
        co_pressure=True,
    )

    _assert_mode(result, "co_emergency", "CO EMERGENCY", "CO emergency protection is active")
    assert "HI is not sending emergency ventilation commands" in result.runtime_reason
    assert result.co_pressure_opted_in is True
    assert result.lower_lane_trace == []
    assert result.fan_service_calls == []
    display = result.reason_sensor_attrs["display_reason"]
    assert display["family"] == "co_emergency"
    assert display["attention"] == "critical"
    assert display["headline"] == "Carbon monoxide emergency lane selected"
    text = " ".join(line["text"] for line in display["lines"])
    assert "at or above the 15 ppm threshold" in text
    assert "must remain below 10 ppm for two minutes" in text


def test_manual_override_leaves_active_switch_and_manual_fans_unchanged():
    result = run_air_control_simulation(
        state_overrides={
            "switch.hi_fixture_zone1": "on",
            "fan.hi_fixture_zone2": _FakeState(
                "on",
                {"percentage": 66, "preset_mode": "manual"},
            ),
            "fan.hi_fixture_aq": _FakeState(
                "on",
                {"percentage": 66, "preset_mode": "manual"},
            ),
        },
        config_overrides={
            "zones": {
                "zone1": {"outputs": ["switch.hi_fixture_zone1"]},
                "zone2": {"outputs": ["fan.hi_fixture_zone2"]},
            }
        },
        boolean_overrides={
            "air_control_manual_override": True,
            "air_isolate_fan_outputs": False,
            "air_isolate_humidifier_outputs": False,
        },
    )

    _assert_mode(
        result,
        "manual_override",
        "MANUAL OVERRIDE",
        "Manual control is active",
    )
    assert result.lower_lane_trace == []
    assert result.fan_service_calls == []
    assert result.all_service_calls == []
    assert "HI leaves fans, switches, humidifiers, and alert lights as they are" in (
        result.reason_sensor_state
    )
    assert "Control stays with you or another automation" in result.reason_sensor_state
    assert "until Manual is turned off" in result.reason_sensor_state
    assert (
        "CO emergency protection can still run configured ventilation at full speed"
        in result.reason_sensor_state
    )
    display_text = " ".join(
        line["text"] for line in result.reason_sensor_attrs["display_reason"]["lines"]
    )
    assert (
        "HI leaves fans, switches, humidifiers, and alert lights as they are"
        in display_text
    )
    assert "Control stays with you or another automation" in display_text
    assert "until Manual is turned off" in display_text
    assert (
        "CO emergency protection can still run configured ventilation at full speed"
        in display_text
    )


def test_manual_override_remains_authoritative_with_other_non_co_gates():
    scenarios = (
        {
            "boolean_overrides": {
                "air_control_enabled": False,
                "air_control_manual_override": True,
                "air_isolate_fan_outputs": False,
            }
        },
        {
            "boolean_overrides": {
                "air_control_manual_override": True,
                "air_isolate_fan_outputs": False,
            },
            "timer_overrides": {"air_control_pause": "active"},
        },
        {
            "boolean_overrides": {
                "air_control_manual_override": True,
                "air_isolate_fan_outputs": False,
            },
            "config_overrides": {
                "presence_gate": {
                    "enabled": True,
                    "entities": ["binary_sensor.hi_fixture_presence"],
                    "present_states": ["on"],
                    "away_states": ["off"],
                }
            },
            "state_overrides": {"binary_sensor.hi_fixture_presence": "off"},
        },
    )

    for kwargs in scenarios:
        result = run_air_control_simulation(**kwargs)
        _assert_mode(
            result,
            "manual_override",
            "MANUAL OVERRIDE",
            "Manual control is active",
        )
        assert result.lower_lane_trace == []
        assert result.fan_service_calls == []


def test_normal_auto_still_reclaims_an_active_configured_switch():
    result = run_air_control_simulation(
        state_overrides={"switch.hi_fixture_zone1": "on"},
        config_overrides={
            "zones": {
                "zone1": {"outputs": ["switch.hi_fixture_zone1"]},
            }
        },
        boolean_overrides={"air_isolate_fan_outputs": False},
    )

    _assert_mode(result, "normal", "NORMAL", "HI is monitoring.")
    assert "No automated intervention" not in result.runtime_reason
    assert "No automated intervention" not in str(result.reason_sensor_attrs["display_reason"])
    assert (
        (
            "switch",
            "turn_off",
            {"entity_id": "switch.hi_fixture_zone1"},
            False,
        )
        in result.fan_service_calls
    )


def test_manual_handover_is_current_aq_task_safe_and_blocks_late_dispatch():
    async def run():
        engine_mod, _core_mod = _load_target_modules()
        data = _base_entry_data()
        data["alert_handling_enabled"] = False
        data["alerts"] = []
        data["humidifiers"] = {}
        data["zones"] = {
            "zone1": {
                "enabled": True,
                "outputs": ["fan.manual_zone"],
            }
        }
        data["aq"] = {
            "level1": {
                "enabled": True,
                "outputs": ["fan.manual_aq"],
                "triggers": [],
                "run_duration": 10,
            }
        }
        entry = SimpleNamespace(entry_id=RUNTIME_ENTRY_ID, data=data, options={})
        baseline_by_type = {
            "humidity": 50,
            "temperature": 21,
            "iaq": 90,
            "pm25": 5,
            "co": 0,
        }
        states = {
            item["entity_id"]: _FakeState(
                baseline_by_type.get(item["sensor_type"], 0)
            )
            for item in data["telemetry"]
        }
        states.update(
            {
                "fan.manual_zone": _FakeState(
                    "on",
                    {"percentage": 66, "preset_mode": "manual"},
                ),
                "fan.manual_aq": _FakeState(
                    "on",
                    {"percentage": 66, "preset_mode": "manual"},
                ),
            }
        )
        hass = _FakeHass(entry, states)
        runtime = hass.data["humidity_intelligence"][RUNTIME_ENTRY_ID]
        runtime["hi_input_booleans"]["air_control_manual_override"].is_on = True
        runtime["hi_input_booleans"]["air_isolate_fan_outputs"].is_on = False
        engine = engine_mod.HIAutomationEngine(hass, entry)

        visual_task = asyncio.create_task(asyncio.sleep(120))
        engine._visual_alert_tasks[("alert", "room", "zone")] = visual_task
        engine._visual_alert_active = {("alert", "room", "zone")}
        pending_aq_task = asyncio.create_task(asyncio.sleep(120))
        engine._aq_tasks["level2"] = pending_aq_task

        async def aq_wake_evaluation():
            engine._aq_tasks["level1"] = asyncio.current_task()
            await engine._evaluate()

        current_aq_task = asyncio.create_task(aq_wake_evaluation())
        try:
            await current_aq_task
            await asyncio.sleep(0)
            assert not current_aq_task.cancelled()
            assert visual_task.cancelled()
            assert pending_aq_task.cancelled()
            assert engine._aq_tasks == {}
            assert engine._visual_alert_tasks == {}
            assert runtime["runtime_mode"] == "manual_override"

            await engine._set_fan_outputs_auto(
                ["fan.manual_zone", "fan.manual_aq"]
            )
            await engine._set_fan_outputs_level(
                ["fan.manual_zone", "fan.manual_aq"],
                100,
            )
            await engine._start_aq("level1", data["aq"]["level1"])
            await engine._evaluate()
            assert hass.services.calls == []
        finally:
            await engine.async_stop()

    asyncio.run(run())


if __name__ == "__main__":
    tests = [
        (name, value)
        for name, value in sorted(globals().items())
        if name.startswith("test_") and callable(value)
    ]
    for name, test in tests:
        test()
    print(f"{len(tests)} air-control mode simulation checks passed.")
