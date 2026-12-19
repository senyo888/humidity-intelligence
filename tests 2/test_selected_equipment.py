"""Exercise selected output provenance in actual offline engine cycles."""

import asyncio
from datetime import UTC, datetime
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import hi_runtime_fixtures as fixtures


@pytest.mark.parametrize(("sensor", "value", "selected"), [
    ("kitchen_humidity", 62, "zone1"),
    ("bedroom_humidity", 61, "zone2"),
    ("kitchen_humidity", 89, "zone1"),
    ("level1_iaq", 70, "aq"),
    ("hallway_humidity", 79, None),
    ("kitchen_humidity", 50, None),
])
def test_only_completed_selection_survives_until_next_decision(sensor, value, selected):
    module, core = fixtures._load_runtime_modules()
    data = fixtures._base_entry_data()
    entry = SimpleNamespace(entry_id=fixtures.ENTRY_ID, data=data, options={})
    states = {eid: fixtures._FakeState(v, fixtures._default_attrs(eid))
              for eid, v in fixtures.BASELINE_TELEMETRY.items()}
    states["sensor.hi_fixture_" + sensor].state = str(value)
    hass = fixtures._FakeHass(entry, states)
    runtime = hass.data[fixtures.DOMAIN][fixtures.ENTRY_ID]
    sensors, binary, _ = core.build_entities(hass, entry)
    fixtures._attach_entity_ids(sensors)
    runtime.update(core_sensors=sensors, core_binary_sensors=binary)
    engine = module.HIAutomationEngine(hass, entry)
    rows = {eid: SimpleNamespace(entity_id=eid, device_id="example", disabled_by=None,
                                 modified_at=datetime.now(UTC))
            for group in (data["zones"], data["aq"]) for cfg in group.values() for eid in cfg["outputs"]}
    registry = SimpleNamespace(async_get=lambda _: SimpleNamespace(async_get=rows.get))

    async def exercise():
        try:
            await fixtures._evaluate_and_refresh(engine, sensors)
            completed = runtime["completed_control"]
            expected = (rows["fan.hi_fixture_" + selected],) if selected else ()
            assert completed["selected_outputs"] == expected
            assert "selected_outputs" not in str(completed["reason"])
            assert not hass.services.calls  # The fixture isolates physical outputs.
            runtime["hi_input_booleans"]["air_control_manual_override"].is_on = True
            await fixtures._evaluate_and_refresh(engine, sensors)
            assert runtime["completed_control"] is not completed
            assert not runtime["completed_control"]["selected_outputs"]
            assert not hass.services.calls
        finally:
            await engine.async_stop()

    with patch.object(sys.modules["homeassistant.helpers"], "entity_registry", registry, create=True):
        asyncio.run(exercise())


def test_registry_and_provider_exceptions_degrade_with_private_debug_logs(caplog):
    engine, _ = fixtures._load_runtime_modules()
    equipment = sys.modules[engine.pin_selected_outputs.__module__]

    def unavailable(*_):
        raise RuntimeError("private provider detail")

    registry = SimpleNamespace(async_get=unavailable)
    auth = SimpleNamespace(POLICY_READ="read")
    with (caplog.at_level("DEBUG", logger=equipment.__name__),
          patch.object(sys.modules["homeassistant.helpers"], "entity_registry", registry, create=True),
          patch.dict(sys.modules, {"homeassistant.auth.permissions.const": auth}),
          patch.object(equipment, "_purifier", unavailable)):
        assert equipment.selected_outputs(object(), [], 0) == ()
        assert equipment.selected_function(None, None, {"selected_outputs": [object()], "started": 0}, []) == "unknown"
    assert len([r for r in caplog.records if r.name == equipment.__name__]) == 2
    assert "private provider detail" not in caplog.text
