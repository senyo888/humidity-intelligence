"""Run separately in pinned HA environments; no live instance or device I/O."""
import asyncio
import copy
from decimal import Decimal
import gc
import importlib
import json
from pathlib import Path
import sys
import tempfile
import time
from types import ModuleType, SimpleNamespace
import unittest
import weakref

from homeassistant import core, data_entry_flow
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, device_registry as dr, config_validation as cv
from homeassistant.helpers import area_registry, issue_registry, label_registry
from homeassistant.helpers.entity import entity_sources
import voluptuous as vol

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "_hi_alignment_native"
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT / "custom_components/humidity_intelligence")]
sys.modules[PACKAGE] = package
flow_module = importlib.import_module(PACKAGE + ".config_flow")
observer = importlib.import_module(PACKAGE + ".helpers.update_observation")
aq = importlib.import_module(PACKAGE + ".helpers.air_quality")
co_repairs = importlib.import_module(PACKAGE + ".helpers.co_repairs")
HA_INSTANCES = []


def tearDownModule():
    """Collect stopped native storage cycles before extension finalization.

    Preserve HA's dependency pins; see docs/config-flow-testing.md for the
    orjson.Fragment shutdown reproducer and the fixture-cleanup boundary.
    """
    for getter in (er.async_get, dr.async_get, area_registry.async_get, issue_registry.async_get,
                   label_registry.async_get, entity_sources):
        clear = getattr(getter, "cache_clear", None)
        if callable(clear):
            clear()
    gc.collect()
    if any(reference() is not None for reference in HA_INSTANCES):
        raise AssertionError("Native alignment fixture retained a Home Assistant instance")
    HA_INSTANCES.clear()


class NativeAlignmentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.hass = HomeAssistant(self.temp.name)
        HA_INSTANCES.append(weakref.ref(self.hass))
        self.addAsyncCleanup(self.stop)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        await self.hass.config_entries.async_initialize()
        setup = getattr(dr, "async_setup", None)
        if setup is not None:
            setup(self.hass)
        await dr.async_load(self.hass)
        await er.async_load(self.hass)

    async def drain_feedback(self):
        # HA can schedule indexed state callbacks in the next loop turn.
        for _ in range(6):
            await self.hass.async_block_till_done()
            await asyncio.sleep(0)

    async def test_danger_publication_uses_the_registered_entities_in_every_setup_order(self):
        """Interleave platform setup and deliver events before and after registration."""
        from unittest.mock import Mock, patch

        sensor = importlib.import_module(PACKAGE + ".sensor")
        binary = importlib.import_module(PACKAGE + ".binary_sensor")
        engine = importlib.import_module(PACKAGE + ".automations.engine")
        rh = "sensor.example_humidity"
        temp = "sensor.example_temperature"
        self.hass.states.async_set(temp, "21", {"unit_of_measurement": "°C"})
        for order in ("binary_first", "during_repair", "sensor_first"):
            with self.subTest(order=order):
                self.hass.states.async_set(rh, "52", {"unit_of_measurement": "%"})
                entry = SimpleNamespace(entry_id=order, options={}, async_on_unload=Mock(), data={
                    "alert_only_mode": True,
                    "telemetry": [
                        dict(sensor_type=key, entity_id=eid, room="Example", level="level1")
                        for key, eid in (("humidity", rh), ("temperature", temp))
                    ],
                })
                added, flags = [], []

                async def add_flags():
                    await binary.async_setup_entry(self.hass, entry, flags.extend)

                async def repair(_hass):
                    if order == "during_repair" and not flags:
                        await add_flags()

                with (
                    patch.object(sensor, "async_update_humidity_drift_repair_issue", repair),
                    patch.object(sensor, "async_track_point_in_utc_time"),
                    patch.object(sensor, "async_track_state_change_event") as track,
                ):
                    if order == "binary_first":
                        await add_flags()
                    await sensor.async_setup_entry(
                        self.hass, entry, lambda entities, **kwargs: added.extend(entities)
                    )
                    runtime = self.hass.data[sensor.DOMAIN][order]
                    handle = track.call_args.args[2]
                    if order == "sensor_first":
                        await handle(None)  # No entities attached yet.
                        await add_flags()
                    self.assertEqual(len(flags), 3)
                    self.assertEqual(len(runtime["core_binary_sensors"]), 3)
                    for registered, retained in zip(flags, runtime["core_binary_sensors"]):
                        self.assertIs(registered, retained)
                    removals = []
                    flags[0].async_on_remove = removals.append
                    for item in flags:
                        item.async_write_ha_state = Mock()
                    # A source can change after construction and before the first HA write.
                    self.hass.states.async_set(rh, "95", {"unit_of_measurement": "%"})
                    for item in flags:
                        await item.async_added_to_hass()
                        self.assertIs(item.is_on, True)
                    self.hass.states.async_set(rh, "54", {"unit_of_measurement": "%"})
                    await handle(None)
                    for item in flags:
                        self.assertIs(item.is_on, False)
                        item.async_write_ha_state.assert_called_once()
                    owner = engine.HIAutomationEngine(self.hass, entry)
                    runtime["automation_engine"] = owner
                    flags[0].async_write_ha_state.reset_mock()
                    for remove in removals:
                        remove()
                    self.hass.states.async_set(rh, "95", {"unit_of_measurement": "%"})
                    owner._refresh_core_entities()
                    self.assertTrue(all(item.is_on for item in flags))
                    flags[0].async_write_ha_state.assert_not_called()
                    self.assertEqual(flags[1].async_write_ha_state.call_count, 2)
                    self.hass.data[sensor.DOMAIN][order] = {}
                    await handle(None)
                    owner._refresh_core_entities()
                    self.assertEqual(flags[1].async_write_ha_state.call_count, 2)

    async def test_statistics_mean_never_resamples_its_own_source(self):
        """Only new humidity evidence may contribute another house average."""
        from unittest.mock import AsyncMock, Mock, patch

        sensor = importlib.import_module(PACKAGE + ".sensor")
        engine = importlib.import_module(PACKAGE + ".automations.engine")
        rh = "sensor.example_humidity"
        temp = "sensor.example_temperature"
        mean = "sensor.house_humidity_mean_7d"
        entry = SimpleNamespace(entry_id="example", options={}, async_on_unload=Mock(), data={
            "alert_only_mode": True,
            "telemetry": [
                dict(sensor_type=kind, entity_id=eid, room="Example", level="level1")
                for kind, eid in (("humidity", rh), ("temperature", temp))
            ],
        })
        states = self.hass.states
        states.async_set(rh, "53", {"unit_of_measurement": "%"})
        states.async_set(temp, "21", {"unit_of_measurement": "°C"})
        with (
            patch.object(sensor, "async_update_humidity_drift_repair_issue", new_callable=AsyncMock) as repair,
            patch.object(sensor, "async_track_point_in_utc_time"),
            patch.object(sensor, "async_track_state_change_event") as track,
            patch.object(sensor.HIDiagnosticsSensor, "async_refresh") as diagnostics,
        ):
            await sensor.async_setup_entry(self.hass, entry, lambda *args, **kwargs: None)
            runtime = self.hass.data[sensor.DOMAIN][entry.entry_id]
            owner = engine.HIAutomationEngine(self.hass, entry)
            runtime["automation_engine"] = owner
            self.assertIn(mean, track.call_args.args[1])
            handle = track.call_args.args[2]
            sensors = {item.unique_id: item for item in runtime["core_sensors"]}
            average = sensors["hi_example_house_avg_humidity"]
            drift = sensors["hi_example_house_drift_7d"]
            average.entity_id = "sensor.renamed_average"
            removals = []
            average.async_on_remove = removals.append
            average.async_write_ha_state = Mock()
            drift.async_write_ha_state = Mock()
            await average.async_added_to_hass()
            await drift.async_added_to_hass()

            async def change(entity, value, **attrs):
                if value is None:
                    states.async_remove(entity)
                else:
                    states.async_set(entity, value, attrs)
                await handle(SimpleNamespace(data={"entity_id": entity}))

            await change(mean, "49.3", age_coverage_ratio=0.84)
            self.assertIsNone(drift.native_value)
            await change(mean, "49.3", age_coverage_ratio=0.85)
            self.assertEqual(drift.native_value, 3.7)
            self.assertIs(drift.answer_snapshot[-1][1], states.get(mean))
            self.assertEqual(diagnostics.call_count, 2)
            self.assertEqual(repair.await_count, 3)  # Setup and both coverage updates.
            average.async_write_ha_state.assert_not_called()
            self.assertFalse(average.should_poll)

            await change(mean, None)
            self.assertIsNone(drift.native_value)
            await change(mean, "50", age_coverage_ratio=1)
            self.assertEqual(drift.native_value, 3)
            await change(temp, "23", unit_of_measurement="°C")
            owner._refresh_core_entities()
            average.async_write_ha_state.assert_not_called()

            # A new input can round to the same number. Both callback orders
            # must contribute exactly one sample per observation.
            await change(rh, "53.01", unit_of_measurement="%")
            owner._refresh_core_entities()
            self.assertEqual(average.native_value, 53)
            average.async_write_ha_state.assert_called_once()
            states.async_set(rh, "54", {"unit_of_measurement": "%"})
            owner._refresh_core_entities()
            await handle(SimpleNamespace(data={"entity_id": rh}))
            self.assertEqual(average.async_write_ha_state.call_count, 2)
            self.assertEqual(drift.native_value, 4)
            await change(rh, "unavailable")
            self.assertIsNone(average.native_value)
            self.assertIsNone(drift.native_value)
            await change(rh, "54", unit_of_measurement="%")
            self.assertEqual(drift.native_value, 4)
            self.assertEqual(average.async_write_ha_state.call_count, 4)
            # HA reuses a State on identical reports. A new provider report
            # is eligible once without waiting for the next engine check.
            previous = states.get(rh)
            states.async_set(rh, "54", {"unit_of_measurement": "%"},
                             timestamp=previous.last_reported.timestamp() + 0.001)
            await self.drain_feedback()
            self.assertEqual(average.async_write_ha_state.call_count, 5)
            owner._refresh_core_entities()
            self.assertEqual(average.async_write_ha_state.call_count, 5)
            average.registry_entry = SimpleNamespace(disabled=True)
            await change(rh, "55", unit_of_measurement="%")
            self.assertEqual(average.native_value, 55)
            self.assertEqual(average.async_write_ha_state.call_count, 5)
            average.registry_entry = None
            while removals:
                removals.pop()()
            await change(rh, "56", unit_of_measurement="%")
            self.assertEqual(average.native_value, 56)
            self.assertEqual(average.async_write_ha_state.call_count, 5)
            await average.async_added_to_hass()
            owner._refresh_core_entities()
            self.assertEqual(average.async_write_ha_state.call_count, 5)
            while removals:
                removals.pop()()
            runtime["core_unsub"]()
            runtime["stability_snapshot_unsub"]()
            states.async_set(rh, "56", {"unit_of_measurement": "%"})
            await self.drain_feedback()
            await change(rh, "57", unit_of_measurement="%")
            self.assertEqual(average.async_write_ha_state.call_count, 5)

    async def test_average_updates_once_when_a_room_disappears_and_returns(self):
        from unittest.mock import Mock

        module = importlib.import_module(PACKAGE + ".sensors.core")
        sources = ("sensor.example_first", "sensor.example_second")
        entry = SimpleNamespace(entry_id="rooms", options={}, data={"telemetry": [
            dict(sensor_type="humidity", entity_id=eid, room=eid, level="level1")
            for eid in sources
        ]})
        states = self.hass.states
        states.async_set(sources[0], "51")
        states.async_set(sources[1], "53")
        sensors, _, _ = module.entry_entities(self.hass, entry)
        average = next(item for item in sensors if item.unique_id == "hi_rooms_house_avg_humidity")
        average.entity_id = "sensor.example_average"
        average.async_write_ha_state = Mock()
        removals = []
        average.async_on_remove = removals.append
        await average.async_added_to_hass()
        self.assertEqual(average.native_value, 52)
        states.async_remove(sources[0])
        average.async_refresh()
        average.async_refresh()
        self.assertEqual(average.native_value, 53)
        average.async_write_ha_state.assert_called_once()
        states.async_set(sources[0], "51")
        average.async_refresh()
        self.assertEqual(average.native_value, 52)
        self.assertEqual(average.async_write_ha_state.call_count, 2)
        runtime = self.hass.data[module.DOMAIN][entry.entry_id]
        runtime["unload_task"] = object()
        states.async_set(sources[0], "51")
        await self.drain_feedback()
        self.hass.data[module.DOMAIN][entry.entry_id] = {}
        runtime.pop("unload_task")
        states.async_set(sources[1], "53")
        await self.drain_feedback()
        self.assertEqual(average.async_write_ha_state.call_count, 2)
        while removals:
            removals.pop()()

    async def test_confirmed_humidity_fan_loss_is_bounded_and_leaves_other_outputs_alone(self):
        """Exercise native HA events through to services, with a busy engine and command echoes."""
        from unittest.mock import patch

        module = importlib.import_module(PACKAGE + ".automations.engine")
        fan, other, rh = "fan.example", "fan.other", "sensor.example_humidity"
        entry = SimpleNamespace(entry_id="example", options={}, data={
            "target_profile": "winter",
            "telemetry": [dict(sensor_type="humidity", entity_id=rh, room="Example", level="level2")],
            "zones": {
                "zone1": dict(enabled=True, level="level1", rooms=["Other"], outputs=[other]),
                "zone2": dict(enabled=True, level="level2", rooms=["Example"], outputs=[fan],
                              triggers=["humidity_high"], thresholds={"humidity_high": 2},
                              output_level=66, boost_output_level=100),
            },
        })
        manual = SimpleNamespace(is_on=False)
        self.hass.data[module.DOMAIN] = {entry.entry_id: {
            "hi_input_booleans": {"air_control_manual_override": manual},
        }}
        writes = []

        @core.callback
        def capture(call):
            writes.append((call.service, call.data["entity_id"], call.data.get("percentage")))

        for service in ("turn_on", "set_percentage", "set_preset_mode"):
            self.hass.services.async_register("fan", service, capture)

        async def speed(percentage, **attrs):
            self.hass.states.async_set(fan, "on", dict(percentage=percentage, **attrs))
            await self.drain_feedback()

        self.hass.states.async_set(rh, "71", {"unit_of_measurement": "%"})
        self.hass.states.async_set(other, "on", {"preset_mode": "auto"})
        await speed(100)
        engine = module.HIAutomationEngine(self.hass, entry)
        self.addAsyncCleanup(engine.async_stop)
        await engine.async_start()
        await self.drain_feedback()
        self.assertFalse(writes)
        with patch.object(module, "_HUMIDITY_DROP_DELAY", 0):
            for attrs in ({"preset_mode": "auto"}, {"assumed_state": True}, {"restored": True}):
                await speed(66, **attrs)
                await speed(100)
                self.assertIsNone(engine._humidity_recheck_task)
            async with engine._get_evaluate_lock():
                await speed(66)
                wake = engine._humidity_recheck_task
                await speed(100)
                await speed(66)
                await speed(33)
                self.hass.states.async_set(other, "on", {"percentage": 33})
                await self.drain_feedback()
                self.assertIs(engine._humidity_recheck_task, wake)
                self.assertFalse(writes)
            await asyncio.wait_for(wake, 2)
            await self.drain_feedback()
            self.assertEqual(writes, [("set_percentage", fan, 100)])
            writes.clear()
            for _ in range(4):
                await speed(100)
                await speed(66)
                self.assertIsNone(engine._humidity_recheck_task)
            self.assertFalse(writes)

        self.hass.states.async_set(other, "on", {"preset_mode": "auto"})
        for cancel in ("manual", "unload"):
            self.hass.states.async_set(rh, "65", {"unit_of_measurement": "%"})
            await self.drain_feedback()
            await speed(100)
            self.hass.states.async_set(rh, "71", {"unit_of_measurement": "%"})
            await self.drain_feedback()
            writes.clear()
            await speed(66)
            wake = engine._humidity_recheck_task
            self.assertIsNotNone(wake)
            if cancel == "manual":
                manual.is_on = True
                await engine.async_request_evaluate()
                manual.is_on = False
            else:
                await engine.async_stop()
            await self.drain_feedback()
            self.assertTrue(wake.cancelled())
            self.assertFalse(writes)

    async def test_co_recovers_only_returning_outputs_and_bounds_provider_echoes(self):
        """Exercise HA state subscriptions, coalesced recovery and real service routing."""
        module = importlib.import_module(PACKAGE + ".automations.engine")
        fan, relay = "fan.example", "switch.example"
        entry = SimpleNamespace(entry_id="example", options={}, data={
            "telemetry": [{"sensor_type": "co", "entity_id": "sensor.example_co",
                           "room": "Example", "level": "level1"}],
            "zones": {"zone1": {"enabled": True, "outputs": [fan, relay]}},
            "ventilation_guidance": {"enabled": True},
        })
        isolation = SimpleNamespace(is_on=False)
        self.hass.data[module.DOMAIN] = {entry.entry_id: {
            "hi_input_booleans": {
                "air_control_manual_override": SimpleNamespace(is_on=True),
                "air_control_enabled": SimpleNamespace(is_on=False),
                "air_isolate_fan_outputs": isolation,
            },
            "hi_timers": {"air_control_pause": SimpleNamespace(native_value="active")},
        }}
        calls = []
        set_state = self.hass.states.async_set

        @core.callback
        def capture(call):
            target = call.data["entity_id"]
            calls.append((target, call.service, call.data.get("percentage")))
            if target == relay and self.hass.states.get(relay) is not None and len(calls) < 10:
                # A failed attempt causes an immediate provider restart.
                set_state(relay, "unavailable")
                set_state(relay, "off")

        for domain, service in (("fan", "turn_on"), ("fan", "set_percentage"), ("switch", "turn_on")):
            self.hass.services.async_register(domain, service, capture)

        set_state("sensor.example_co", "200", {"unit_of_measurement": "ppm"})
        set_state(fan, "unavailable")
        engine = module.HIAutomationEngine(self.hass, entry)
        self.addAsyncCleanup(engine.async_stop)
        await engine.async_start()
        await self.drain_feedback()
        self.assertTrue(engine._co_emergency_active)
        self.assertFalse({fan, relay}.intersection(engine.guidance_sources))
        calls.clear()
        set_state(fan, "unknown")
        await self.drain_feedback()
        self.assertEqual(calls, [(fan, "turn_on", None), (fan, "set_percentage", 100)])
        calls.clear()
        set_state(fan, "on", {"percentage": 33})
        await self.drain_feedback()
        self.assertEqual(calls, [(fan, "set_percentage", 100)])
        calls.clear()
        for pct in (50, 66, 100):
            set_state(fan, "on", {"percentage": pct})
        await self.drain_feedback()
        self.assertFalse(calls)
        # Reload can restore a matching snapshot before the provider
        # publishes live Off. Both outputs must still be corrected.
        set_state(fan, "unavailable", {"restored": True})
        set_state(relay, "unavailable", {"restored": True})
        set_state(fan, "on", {"percentage": 100})
        set_state(relay, "on")
        await self.drain_feedback()
        self.assertFalse(calls)
        set_state(fan, "off")
        await self.drain_feedback()
        self.assertEqual(calls, [(fan, "turn_on", None), (fan, "set_percentage", 100)])
        calls.clear()
        set_state(relay, "off")
        await self.drain_feedback()
        self.assertEqual(calls, [(relay, "turn_on", None)])
        calls.clear()
        await engine._periodic_check(None)
        await self.drain_feedback()
        self.assertCountEqual(calls, [(relay, "turn_on", None), (fan, "turn_on", None),
                                      (fan, "set_percentage", 100)])
        calls.clear()
        isolation.is_on = True
        await engine.async_request_evaluate()
        await self.drain_feedback()
        self.assertFalse(calls)
        await engine.async_stop()
        self.assertFalse(engine._co_recovery_rechecks)
        set_state(fan, "unavailable")
        set_state(fan, "on", {"percentage": 33})
        await self.drain_feedback()
        self.assertFalse(calls)

    async def test_co_unit_only_change_never_establishes_a_low(self):
        module = importlib.import_module(PACKAGE + ".automations.engine")
        source = "sensor.example_co"
        entry = SimpleNamespace(entry_id="example", options={}, data={
            "telemetry": [{"sensor_type": "co", "entity_id": source, "level": "level1"}],
        })
        publish = self.hass.states.async_set
        engine = module.HIAutomationEngine(self.hass, entry)
        self.addAsyncCleanup(engine.async_stop)
        ppm = {"unit_of_measurement": "ppm"}
        ppb = {"unit_of_measurement": "ppb"}
        for value, force in (("15", True), ("15.0", False)):
            publish(source, "15", ppm)
            self.assertTrue(engine._co_emergency_triggered())
            self.assertFalse(engine._co_clear_ready())
            publish(source, value, ppb, force_update=force)
            self.assertFalse(engine._co_clear_ready())
            self.assertIsNone(engine._co_below_since)
            self.assertEqual(engine._co_display_facts().variant, "clearance_unavailable")
            publish(source, "5000", ppb)
            self.assertFalse(engine._co_clear_ready())
            self.assertIsNotNone(engine._co_below_since)

    async def test_co_expiry_wakes_without_events_and_cached_writes_do_not_renew(self):
        module = importlib.import_module(PACKAGE + ".automations.engine")
        source = "sensor.example_co"
        entry = SimpleNamespace(entry_id="example", options={}, data={
            "telemetry": [{"sensor_type": "co", "entity_id": source, "level": "level1"}],
        })
        self.hass.data[module.DOMAIN] = {entry.entry_id: {"hi_input_booleans": {
            "air_control_manual_override": SimpleNamespace(is_on=True),
            "air_isolate_fan_outputs": SimpleNamespace(is_on=True),
        }}}
        publish = self.hass.states.async_set
        ppm = {"unit_of_measurement": "ppm"}
        publish(source, "15", ppm, timestamp=time.time() - 1800)
        engine = module.HIAutomationEngine(self.hass, entry)
        self.addAsyncCleanup(engine.async_stop)
        await engine.async_start()
        self.assertTrue(engine._co_emergency_active)
        self.assertEqual(engine._co_display_facts().lines[0].truth, "not_confirmed")
        publish(source, "5", ppm, timestamp=time.time() - 239)
        await self.drain_feedback()
        self.assertIsNotNone(engine._co_below_since)
        publish(source, "5", dict(ppm, example=1), force_update=True)
        await self.drain_feedback()
        publish(source, "5000", {"unit_of_measurement": "ppb"})
        await self.drain_feedback()
        self.assertIsNotNone(engine._co_below_since)
        await asyncio.sleep(1.1)
        await self.drain_feedback()
        self.assertIsNone(engine._co_below_since)
        self.assertIsNone(engine._co_clear_recheck_task)
        self.assertTrue(engine._co_emergency_active)
        self.assertEqual(engine._co_display_facts().variant, "clearance_unavailable")

    async def test_co_rechecks_reported_inputs_and_speed_after_attribute_only_changes(self):
        module = importlib.import_module(PACKAGE + ".automations.engine")
        fan, source = "fan.example", "sensor.example_co"
        entry = SimpleNamespace(entry_id="example", options={}, data={
            "telemetry": [{"sensor_type": "co", "entity_id": source, "room": "Example", "level": "level1"}],
            "zones": {"zone1": {"enabled": True, "outputs": [fan]}},
        })
        self.hass.data[module.DOMAIN] = {entry.entry_id: {"hi_input_booleans": {
            "air_control_manual_override": SimpleNamespace(is_on=True),
            "air_control_enabled": SimpleNamespace(is_on=False),
        }}}
        calls = []

        @core.callback
        def capture(call):
            calls.append((call.data["entity_id"], call.data.get("percentage")))

        self.hass.services.async_register("fan", "turn_on", capture)
        self.hass.services.async_register("fan", "set_percentage", capture)
        publish = self.hass.states.async_set
        ppm = {"unit_of_measurement": "ppm"}
        publish(source, "20", dict(ppm, restored=True))
        publish(fan, "on", {"percentage": 100})
        engine = module.HIAutomationEngine(self.hass, entry)
        self.addAsyncCleanup(engine.async_stop)
        await engine.async_start()
        self.assertTrue(engine._co_emergency_active)
        for marker in ("restored", "assumed_state"):
            publish(source, "5", ppm)
            await self.drain_feedback()
            self.assertIsNone(engine._co_below_since)
            publish(source, "4", ppm)
            await self.drain_feedback()
            self.assertIsNotNone(engine._co_below_since)
            publish(source, "4", {**ppm, marker: True})
            await self.drain_feedback()
            self.assertIsNone(engine._co_below_since)
            self.assertEqual(engine._co_display_facts().variant, "clearance_unavailable")

        publish(fan, "on", {"preset_mode": "auto"})
        await self.drain_feedback()
        self.assertFalse(calls)
        publish(fan, "on", {"percentage": 33})
        await self.drain_feedback()
        self.assertEqual(calls, [(fan, 100)])
        publish(fan, "on", {"percentage": 100})
        publish(fan, "on")
        publish(fan, "on", {"percentage": 33})
        publish(fan, "on", {"percentage": 100})
        await self.drain_feedback()
        self.assertEqual(calls, [(fan, 100)])
        self.assertTrue(engine._co_emergency_active)

    async def test_local_brand_images_are_served_without_cdn_or_cache(self):
        """Exercise HA discovery and its authenticated integration image handler."""
        from homeassistant.components import brands
        from homeassistant import loader
        from aiohttp import web
        from unittest.mock import MagicMock, patch

        domain = "humidity_intelligence"
        root = ModuleType("custom_components")
        root.__path__ = [str(ROOT / "custom_components")]
        # The native loader temporarily prepends the test configuration directory.
        with patch.object(sys, "path", sys.path.copy()):
            loader.async_setup(self.hass)
            integration = await self.hass.async_add_executor_job(
                loader.Integration.resolve_from_root, self.hass, root, domain
            )
        self.assertIsNotNone(integration)
        self.assertTrue(integration.has_branding)
        self.hass.data[loader.DATA_CUSTOM_COMPONENTS] = {domain: integration}
        self.hass.data[brands.DOMAIN] = ()
        view = brands.BrandsIntegrationView(self.hass)
        with patch.object(view, "_serve_from_cache_or_cdn", side_effect=AssertionError("local image missing")):
            # HA serves the standard icon for a missing logo. Card exports use
            # the original high-resolution PNG directly.
            for image, source in (
                ("icon.png", "icon.png"),
                ("icon@2x.png", "icon@2x.png"),
                ("logo.png", "icon.png"),
                ("dark_logo.png", "icon.png"),
            ):
                with self.subTest(image=image):
                    request = MagicMock(spec=web.Request, query={})
                    request.__getitem__.side_effect = {brands.KEY_AUTHENTICATED: True}.__getitem__
                    response = await view.get(request, domain, image)
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.content_type, "image/png")
                    expected = await self.hass.async_add_executor_job((ROOT / "brand" / source).read_bytes)
                    self.assertTrue(expected.startswith(b"\x89PNG\r\n\x1a\n"))
                    self.assertEqual(response.body, expected)

    async def stop(self):
        try:
            await self.hass.async_stop(force=True)
        finally:
            if core.async_get_hass_or_none() is self.hass:
                core._hass.__dict__.clear()
            self.hass = None

    async def test_airing_pause_service_is_entry_bound_persistent_and_independent_of_control(self):
        from types import MappingProxyType
        from unittest.mock import AsyncMock, Mock, patch
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.exceptions import HomeAssistantError

        integration = importlib.import_module(PACKAGE + ".__init__")
        services = importlib.import_module(PACKAGE + ".services")
        guidance = importlib.import_module(PACKAGE + ".outdoor.sensor")
        config = {"ventilation_guidance": {"temperature":"outside_t", "humidity":"outside_rh"}}
        entry = ConfigEntry(domain=guidance.DOMAIN, version=1, minor_version=1, title="Example",
                            source="user", unique_id=None, discovery_keys=MappingProxyType({}),
                            subentries_data=[], data=config, options={})
        self.hass.config_entries._entries[entry.entry_id] = entry
        runtime = self.hass.data.setdefault(guidance.DOMAIN, {}).setdefault(entry.entry_id, {"config":config})
        unique = f"hi_{entry.entry_id}_ventilation_guidance"
        record = er.async_get(self.hass).async_get_or_create("sensor", guidance.DOMAIN, unique, config_entry=entry)
        observer = guidance.VentilationGuidance(entry, unique, config["ventilation_guidance"])
        observer.hass, observer.entity_id = self.hass, record.entity_id
        user = SimpleNamespace(permissions=Mock())
        self.hass.auth = SimpleNamespace(async_get_user=AsyncMock(return_value=user))
        await services.async_register_services(self.hass)
        self.addCleanup(entry.add_update_listener(integration._async_options_updated))
        self.addAsyncCleanup(observer.async_will_remove_from_hass)

        async def set_pause(paused, *, user_id="resident", **extra):
            data = {"entity_id":record.entity_id, "binding":observer._binding, "paused":paused, **extra}
            await self.hass.services.async_call(guidance.DOMAIN, services.SERVICE_SET_AIRING_PAUSE, data,
                                               blocking=True, context=core.Context(user_id=user_id))

        with patch.object(self.hass.config_entries, "async_reload", new_callable=AsyncMock) as reload_entry, \
                patch.object(observer, "async_write_ha_state"), patch.object(observer, "async_on_remove") as remove:
            await observer.async_added_to_hass()
            self.addCleanup(remove.call_args.args[0])
            self.assertIs(observer.extra_state_attributes["airing_advice_paused"], False)
            with self.assertRaises(HomeAssistantError):
                await set_pause(True, user_id=None)
            user.permissions.check_entity.return_value = False
            with self.assertRaises(HomeAssistantError):
                await set_pause(True)
            user.permissions.check_entity.return_value = True
            for wrong in ({"binding":"other-entry"}, {"entity_id":"sensor.unrelated"}):
                with self.assertRaises(HomeAssistantError):
                    await set_pause(True, **wrong)
            await asyncio.gather(set_pause(True), set_pause(True))
            await self.hass.async_block_till_done()
            self.assertIs(entry.data["airing_advice_paused"], True)
            self.assertEqual(observer.extra_state_attributes["logo_tone"], "purple")
            self.assertEqual(observer.extra_state_attributes["rooms"], [])
            restored = guidance.VentilationGuidance(entry, unique, config["ventilation_guidance"])
            restored.hass, restored.entity_id = self.hass, record.entity_id
            restored._active = True
            with patch.object(restored, "async_write_ha_state"):
                restored._refresh()
                self.assertIs(restored.extra_state_attributes["airing_advice_paused"], True)
                self.assertEqual(restored.extra_state_attributes["cause"], "user_paused")
            if restored._cancel_timer:
                restored._cancel_timer()
            if restored._unwatch:
                restored._unwatch()
            await set_pause(False)
            await self.hass.async_block_till_done()
            self.assertIs(observer.extra_state_attributes["airing_advice_paused"], False)
            self.assertEqual(observer.extra_state_attributes["logo_tone"], "grey")
            self.assertEqual(runtime["config"]["ventilation_guidance"], config["ventilation_guidance"])
            reload_entry.assert_not_awaited()

    def options(self):
        entry = SimpleNamespace(data={
            "time_gate": {"enabled": True, "start": "06:15", "end": "22:45", "outside_action": "pause"},
            "presence_gate": {"enabled": True, "entities": ["person.example"],
                              "present_states": ["home"], "away_states": ["not_home"]},
        }, options={})
        flow = flow_module.HumidityIntelligenceOptionsFlow(entry)
        flow.hass = self.hass
        return flow, entry

    async def test_guidance_keeps_an_unconfirmed_indoor_source_until_explicit_selection(self):
        config = importlib.import_module(PACKAGE + ".outdoor.config")
        registry = er.async_get(self.hass)
        providers = {
            key: registry.async_get_or_create("sensor", "example", key, suggested_object_id=key)
            for key in ("outdoor_temperature", "outdoor_humidity", "indoor_humidity")
        }
        flow, _ = self.options()
        indoor_id = providers["indoor_humidity"].entity_id
        flow._options["telemetry"] = [{"entity_id": indoor_id, "sensor_type": "humidity", "room": "Example"}]
        settings = {"temperature": providers["outdoor_temperature"].id, "humidity": providers["outdoor_humidity"].id,
                    "indoor_registry_ids": {indoor_id: None}}
        flow._options[config.SECTION] = settings
        self.assertIsNone((await flow.async_step_options_done())["data"][config.SECTION]["indoor_registry_ids"][indoor_id])
        form = {"action": "save", "temperature": providers["outdoor_temperature"].entity_id,
                "humidity": providers["outdoor_humidity"].entity_id}
        rejected = await flow.async_step_ventilation_guidance({**form, "humidity": indoor_id})
        self.assertIn("humidity", rejected["errors"])
        await flow.async_step_ventilation_guidance({**form, "accept_replacements": [providers["indoor_humidity"].id]})
        self.assertEqual((await flow.async_step_options_done())["data"][config.SECTION]["indoor_registry_ids"][indoor_id],
                         providers["indoor_humidity"].id)

    async def test_system_effort_visibility_in_setup_and_options(self):
        config = importlib.import_module(PACKAGE + ".outdoor.config")
        registry = er.async_get(self.hass)
        providers = {role: registry.async_get_or_create("sensor", "example", "outside_" + role)
                     for role in ("temperature", "humidity")}
        station = {role: provider.entity_id for role, provider in providers.items()}
        setup = flow_module.HumidityIntelligenceConfigFlow()
        setup.hass = self.hass
        options, _ = self.options()
        for flow in (setup, options):
            form = await flow.async_step_ventilation_guidance()
            field = next(key for key in form["data_schema"].schema["show_advanced_options"].schema.schema if str(key) == config.EFFORT_VIEWS)
            self.assertEqual(field.default(), ["full"])
            self.assertNotIn("use_ha_report_times", {str(key) for key in form["data_schema"].schema})
            for choice in (["full", "mini"], ["mini"], [], ["full"]):
                await flow.async_step_ventilation_guidance({"action": "save", **station, "show_advanced_options": {config.EFFORT_VIEWS: choice}})
                effective, _, _ = flow._sensor_editor_context()
                self.assertEqual(config.system_effort_views(effective[config.SECTION]), choice)
                self.assertEqual(effective[config.SECTION]["temperature"], providers["temperature"].id)
                form = await flow.async_step_ventilation_guidance()
                field = next(key for key in form["data_schema"].schema["show_advanced_options"].schema.schema if str(key) == config.EFFORT_VIEWS)
                self.assertEqual(field.default(), choice)

    async def test_guidance_opening_editor_stages_changes_and_preserves_advanced_choices(self):
        config = importlib.import_module(PACKAGE + ".outdoor.config")
        openings = importlib.import_module(PACKAGE + ".outdoor.openings")
        registry = er.async_get(self.hass)
        station = {role: registry.async_get_or_create("sensor", "example", "outside_" + role, original_device_class=role)
                   for role in ("temperature", "humidity")}
        station_form = {role: record.entity_id for role, record in station.items()}
        contacts = [registry.async_get_or_create("binary_sensor", "example", kind, original_device_class=kind)
                    for kind in ("window", "door")]
        for record in contacts:
            self.hass.states.async_set(record.entity_id, "off")
        rows = []
        for room in ("First", "Second"):
            record = registry.async_get_or_create("sensor", "example", room.lower(), original_device_class="humidity")
            rows.append({"room": room, "sensor_type": "humidity", "entity_id": record.entity_id})
        room, excluded = config.inventory(rows)
        setup = flow_module.HumidityIntelligenceConfigFlow()
        setup.hass = self.hass
        options, _ = self.options()
        for flow in (setup, options):
            _, pending, _ = flow._sensor_editor_context()
            pending["telemetry"] = rows
            native = await flow.async_step_ventilation_guidance()
            def submit(form, values):
                return form["data_schema"](values)
            self.assertEqual(native["description_placeholders"], {"included": "2", "total": "2"})
            await flow.async_step_ventilation_guidance(submit(native, {
                **station_form, "representative": True, "show_advanced_options": {
                    config.EXCLUDED: [excluded], config.EFFORT_VIEWS: ["mini"]}}))
            # An outdated replacement approval must never trap the user on a hidden field.
            stale = await flow.async_step_ventilation_guidance({**station_form, "show_advanced_options": {
                "accept_replacements": ["removed-registration"]}})
            self.assertIn("guidance_replacement", stale["errors"].values())
            await flow.async_step_ventilation_guidance(submit(stale, station_form))
            saved = copy.deepcopy(pending[config.SECTION])
            form = await flow.async_step_ventilation_guidance()
            self.assertEqual(form["description_placeholders"]["included"], "1")
            invalid = await flow.async_step_ventilation_guidance(submit(form, {
                "humidity": station_form["temperature"], "show_advanced_options": {
                    config.EXCLUDED: [], config.EFFORT_VIEWS: []}}))
            self.assertIn("humidity", invalid["errors"])
            self.assertEqual(invalid["description_placeholders"]["included"], "2")
            await flow.async_step_ventilation_guidance(submit(invalid, station_form))
            self.assertEqual(pending[config.SECTION][config.EXCLUDED], [])
            self.assertEqual(pending[config.SECTION][config.EFFORT_VIEWS], [])
            pending[config.SECTION] = saved
            form = await flow.async_step_ventilation_guidance()
            await flow.async_step_ventilation_guidance(submit(form, {"action": "openings"}))
            window = {"action": "save", "room": room, "name": "Side window", "kind": "window",
                      "contact": contacts[0].id}
            editor = await flow.async_step_guidance_openings({"opening": "add"})
            self.assertNotIn("commissioned", editor["data_schema"].schema)
            binding_time = registry.async_get(contacts[0].entity_id).modified_at.timestamp()
            await flow.async_step_guidance_opening(submit(editor, window))
            await flow.async_step_guidance_openings({"opening": "add"})
            errors = (await flow.async_step_guidance_opening({**window, "name": " side  WINDOW "}))["errors"]
            self.assertEqual(set(errors), {"name", "contact"})
            await flow.async_step_guidance_opening({**window, "name": "Exterior door", "kind": "door", "contact": contacts[1].id})
            await flow.async_step_guidance_openings({"opening": "add"})
            await flow.async_step_guidance_opening({**window, "name": "Upper window", "contact": "none"})
            back = await flow.async_step_guidance_openings({"opening": "back"})
            self.assertEqual(pending[config.SECTION], saved)
            await flow.async_step_ventilation_guidance(submit(back, {}))
            settings = pending[config.SECTION]
            self.assertEqual(settings[config.EXCLUDED], [excluded])
            self.assertEqual(settings[config.EFFORT_VIEWS], ["mini"])
            self.assertTrue(settings["representative"])
            stored = copy.deepcopy(settings[openings.OPENINGS])
            self.assertEqual([item["contact"] for item in stored], [contacts[0].id, contacts[1].id, None])
            self.assertTrue(all("commissioned" not in item for item in stored))
            self.assertEqual(stored[0]["contact_report_since"], binding_time)
            await flow.async_step_ventilation_guidance({"action": "openings", **station_form})
            registry.async_update_entity(contacts[0].entity_id, disabled_by=er.RegistryEntryDisabler.USER)
            editor = await flow.async_step_guidance_openings({"opening": "0"})
            self.assertNotIn("commissioned", editor["data_schema"].schema)
            retained = await flow.async_step_guidance_opening(submit(editor, window))
            self.assertEqual(retained["step_id"], "guidance_openings")
            self.assertEqual(flow._guidance_draft[openings.OPENINGS][0], stored[0])
            registry.async_update_entity(contacts[0].entity_id, disabled_by=None)
            await flow.async_step_guidance_openings({"opening": "back"})
            await flow.async_step_ventilation_guidance({"action": "back"})
            await flow.async_step_ventilation_guidance({"action": "openings", **station_form,
                                                       "show_advanced_options": {config.EXCLUDED: [room, excluded]}})
            menu = await flow.async_step_guidance_openings()
            picker = menu["data_schema"].schema["opening"]
            self.assertNotIn("add", [item["value"] for item in picker.config["options"]])
            form = await flow.async_step_guidance_openings({"opening": "0"})
            self.assertNotIn("save", [item["value"] for item in form["data_schema"].schema["action"].config["options"]])
            await flow.async_step_guidance_opening({"action": "remove"})
            await flow.async_step_guidance_openings({"opening": "back"})
            await flow.async_step_ventilation_guidance({"action": "back"})
            self.assertEqual(pending[config.SECTION][openings.OPENINGS], stored)
            self.assertEqual(pending[config.SECTION][config.EXCLUDED], [excluded])

    async def test_closing_advice_uses_current_mapped_contact_and_qualified_room(self):
        from types import MappingProxyType
        from unittest.mock import patch
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.util import dt as dt_util

        guidance = importlib.import_module(PACKAGE + ".outdoor.sensor")
        openings = importlib.import_module(PACKAGE + ".outdoor.openings")
        privacy = importlib.import_module(PACKAGE + ".helpers.diagnostics_redaction")
        registry = er.async_get(self.hass)
        now = dt_util.utcnow().timestamp()
        settings = {"representative": True, "indoor_registry_ids": {}}
        telemetry = []
        for place, humidity in (("inside", 35), ("outside", 25)):
            for role, value, unit in (("temperature", 21, "°C"), ("humidity", humidity, "%")):
                record = registry.async_get_or_create("sensor", "example", place + role, original_device_class=role)
                self.hass.states.async_set(record.entity_id, str(value), {"device_class": role, "unit_of_measurement": unit,
                     "sample_exposure": place, "sampled_at": now})
                if place == "outside":
                    settings[role] = record.id
                else:
                    telemetry.append({"room": "Example", "sensor_type": role, "entity_id": record.entity_id})
                    settings["indoor_registry_ids"][record.entity_id] = record.id
        room = next(iter(guidance.inventory(telemetry)))
        door, window = [registry.async_get_or_create("binary_sensor", "example", kind, original_device_class=kind)
                        for kind in ("door", "window")]
        base = {"room": room, "room_sources": list(settings["indoor_registry_ids"].values()), "kind": "window"}
        settings[openings.OPENINGS] = [
            {**base, "name": "Side window", "contact": window.id, "contact_identity": openings.contact_identity(window), "commissioned": False},
            {**base, "name": "Exterior door", "kind": "door", "contact": door.id, "contact_identity": openings.contact_identity(door), "commissioned": True},
            {**base, "name": "Upper window", "contact": None},
        ]
        self.assertNotIn("Side window", str(privacy.redact_diagnostics_payload(settings)))
        entry = ConfigEntry(domain=guidance.DOMAIN, version=1, minor_version=1, title="Example", source="user", unique_id=None,
                            discovery_keys=MappingProxyType({}), subentries_data=[],
                            data={"telemetry": telemetry, "target_profile": "winter", "alert_only_mode": True,
                                  "ventilation_guidance": settings}, options={})
        self.hass.config_entries._entries[entry.entry_id] = entry
        reason = {"schema": "hi.reason.v1", "locale": "en", "family": "normal", "variant": "alert_only_monitoring",
                  "attention": "neutral", "truncated": False, "headline": "Monitoring",
                  "lines": [{"role": "why", "scope": "system", "code": "normal.alert_only_monitoring",
                             "truth": "observed", "text": "Monitoring."}]}
        runtime = {"automation_engine": SimpleNamespace(guidance_sources=set(), guidance_decision_status=lambda: "current"),
                   "runtime_mode": "normal", "runtime_display_reason": reason}
        self.hass.data.setdefault(guidance.DOMAIN, {})[entry.entry_id] = runtime
        native = {}
        for key, value in (("co", "off"), ("mode", "normal"), ("reason", "Monitoring")):
            domain, suffix = guidance.NATIVE[key]
            record = registry.async_get_or_create(domain, guidance.DOMAIN, f"hi_{entry.entry_id}_{suffix}", config_entry=entry)
            native[key] = record.entity_id
            self.hass.states.async_set(record.entity_id, value, {"display_reason": reason} if key == "reason" else {})
        self.hass.states.async_set(window.entity_id, "on")
        self.hass.states.async_set(door.entity_id, "off")
        await self.hass.async_block_till_done()
        observer = guidance.VentilationGuidance(entry, "example_guidance", settings)
        observer.hass, observer.entity_id = self.hass, "sensor.example_guidance"
        self.addAsyncCleanup(observer.async_will_remove_from_hass)

        def result():
            return observer.extra_state_attributes["rooms"][0]
        def positions():
            return [item["position"] for item in result()["openings"]]
        def prompts():
            return [item["name"] for item in result()["openings"] if item["suggest_close"]]
        async def report(entity_id, value, attributes=None):
            self.hass.states.async_set(entity_id, value, attributes or {})
            await self.hass.async_block_till_done()

        with patch.object(observer, "async_write_ha_state"), patch.object(observer, "async_on_remove", side_effect=self.addCleanup):
            await observer.async_added_to_hass()
            self.assertEqual(result()["status"], "adverse", result()["reason"])
            self.assertEqual(positions(), ["open_confirmed", "closed", "no_sensor"])
            self.assertEqual(prompts(), ["Side window"])
            await report(window.entity_id, "off")
            self.assertFalse(prompts())
            await report(door.entity_id, "on")
            self.assertEqual(prompts(), ["Exterior door"])
            observer._refresh()
            self.assertEqual(prompts(), ["Exterior door"])
            for lost, attrs in (("unknown", {}), ("unavailable", {}), ("on", {"restored": True}), ("on", {"assumed_state": True}),
                               ("on", {"device_class": ["door"]})):
                await report(door.entity_id, lost, attrs)
                self.assertFalse(prompts())
                self.assertEqual(positions()[1], "unavailable")
                await report(door.entity_id, "on")
                self.assertEqual(positions()[1], "open_confirmed")
                self.assertEqual(prompts(), ["Exterior door"])
            await report(native["co"], "on")
            self.assertFalse(prompts())
            await report(native["co"], "off")
            outdoor = registry.async_get(settings["humidity"]).entity_id
            sample = dict(self.hass.states.get(outdoor).attributes)
            await report(outdoor, "25", {**sample, "sampled_at": now - 901})
            self.assertFalse(prompts())
            await report(outdoor, "50", sample)
            self.assertEqual(result()["status"], "conditional")
            self.assertFalse(prompts())
            # The open door and closed window are sufficient once the unmapped
            # opening is removed. A new indoor value must survive control handoff.
            unmeasured = settings[openings.OPENINGS].pop()
            observer._refresh()
            stage = observer._response.stages[room]
            rh = next(item["entity_id"] for item in telemetry if item["sensor_type"] == "humidity")
            with patch.object(runtime["automation_engine"], "guidance_decision_status", return_value="pending"):
                await report(rh, "36", dict(self.hass.states.get(rh).attributes))
                self.assertEqual(result()["status"], "unknown")
                self.assertNotIn("window_action", result())
            observer._refresh()
            self.assertIs(observer._response.stages[room], stage)
            with (patch.object(guidance, "current_gate", return_value="alert"),
                  patch.object(runtime["automation_engine"], "guidance_decision_status", return_value="pending")):
                await report(rh, "37", dict(self.hass.states.get(rh).attributes))
                self.assertEqual(result()["status"], "unknown")
                self.assertNotIn("window_action", result())
                self.assertIs(observer._response.stages[room], stage)
            observer._refresh()
            self.assertIs(observer._response.stages[room], stage)
            settings[openings.OPENINGS].append(unmeasured)
            await report(outdoor, "25", sample)
            self.assertEqual(prompts(), ["Exterior door"])
            registry.async_update_entity(door.entity_id, new_unique_id="replacement")
            await self.hass.async_block_till_done()
            self.assertEqual(positions()[1], "check_mapping")
            self.assertFalse(prompts())
            # A deliberately rebound provider cannot inherit the previous device’s Open.
            replacement = registry.async_get(door.entity_id)
            mapped_door = settings[openings.OPENINGS][1]
            mapped_door.update(contact_identity=openings.contact_identity(replacement),
                               contact_report_since=replacement.modified_at.timestamp())
            observer._refresh()
            self.assertEqual(positions()[1], "unavailable")
            self.assertFalse(prompts())
            await report(door.entity_id, "on")
            observer._refresh()  # A same-value HA report is visible on the observer heartbeat.
            self.assertEqual(prompts(), ["Exterior door"])
            await report(door.entity_id, "off")
            renamed = registry.async_update_entity(window.entity_id, new_entity_id="binary_sensor.example_renamed")
            await self.hass.async_block_till_done()
            await report(renamed.entity_id, "on")
            self.assertEqual(positions()[0], "open_confirmed")
            self.assertEqual(prompts(), ["Side window"])
            registry.async_remove(renamed.entity_id)
            registry.async_get_or_create("binary_sensor", "example", "another", suggested_object_id="example_renamed",
                                         original_device_class="window")
            await self.hass.async_block_till_done()
            self.assertFalse(prompts())
            self.assertEqual(positions()[0], "unavailable")

    def guidance_fixture(self, rooms=(("a", 21, 70), ("b", 21, 38)), *, outside=(18, 38)):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        seasonal = importlib.import_module(PACKAGE + ".helpers.seasonal")
        profile = seasonal.resolve_target_profile({"target_profile": "winter"})
        rows, states = [], {}
        for name, temperature, humidity in (*rooms, ("outside", *outside)):
            for role, value, unit, error in (("temperature", temperature, "°C", 0.2), ("humidity", humidity, "%", 1)):
                source = f"sensor.example_{name}_{role}"
                states[source] = SimpleNamespace(state=str(value), attributes={
                    "device_class": role, "unit_of_measurement": unit, "sampled_at": 1000,
                    "sample_exposure": name, "sample_uncertainty": error,
                })
                if name != "outside":
                    rows.append({"room": name, "sensor_type": role, "entity_id": source})

        def compare(now=1001, authority=None, representative=True, excluded=(), alert_sources=(),
                    report_clock=None, registry_devices=None, unassigned=(), temperature_band=(18, 25), open_locations=(),
                    response_samples=None, room_openings=None):
            return model.evaluate(model.inventory(rows), set(excluded),
                                  ["sensor.example_outside_temperature", "sensor.example_outside_humidity"],
                                  representative, states.get, now, profile=profile, gate=authority,
                                  temperature_band=temperature_band, alert_sources=alert_sources, report_clock=report_clock,
                                  registry_devices=registry_devices, unassigned=unassigned, open_locations=open_locations,
                                  response_samples=response_samples, room_openings=room_openings)

        return rows, states, compare

    def combined_guidance_fixture(self, members=(("east", 21, 68), ("west", 23, 72))):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        combined = importlib.import_module(PACKAGE + ".outdoor.combined")
        seasonal = importlib.import_module(PACKAGE + ".helpers.seasonal")
        rows, states, _ = self.guidance_fixture(rooms=members)
        registry = er.async_get(self.hass)
        for eid in states:
            registry.async_get_or_create("sensor", "example", eid, suggested_object_id=eid.split(".")[1])
        raw = model.inventory(rows)
        group = {"name": "Open plan", "members": {}}
        for key, room in raw.items():
            group["members"][key] = {
                role: combined.source_identity(registry.async_get(next(iter(ids))))
                for role, ids in room.channels.items()}
        for index, (role, unit) in enumerate((("temperature", "°C"), ("humidity", "%")), 1):
            value = sum(member[index] for member in members) / len(members)
            eid = f"sensor.example_mean_{role}"
            rec = registry.async_get_or_create("sensor", "template", eid, suggested_object_id=eid.split(".")[1])
            sources = [r["entity_id"] for r in rows if r["sensor_type"] == role]
            group[role] = combined.source_identity(rec)
            states[eid] = SimpleNamespace(state=str(value), attributes={"device_class": role,
                "unit_of_measurement": unit, "source_entities": sources, "coverage": "complete"})

        def evaluate(now=1700, gate=None, **options):
            rooms = combined.combined_inventory(raw, {"combined_rooms": {"shared": group}}, registry, self.hass)
            return model.evaluate(rooms, set(), [f"sensor.example_outside_{role}" for role in model.ROLES],
                                  True, states.get, now, gate=gate, profile=seasonal.resolve_target_profile({"target_profile": "winter"}),
                                  temperature_band=(18, 25), **options)[0]

        return states, evaluate

    async def test_combined_room_editor_rejects_cross_room_device_aliases(self):
        from homeassistant.config_entries import ConfigEntry
        from types import MappingProxyType

        model = importlib.import_module(PACKAGE + ".outdoor.model")
        states, _ = self.combined_guidance_fixture()
        rows, _, _ = self.guidance_fixture(rooms=(("east", 21, 68), ("west", 23, 72)))
        for eid, value in states.items():
            self.hass.states.async_set(eid, value.state, value.attributes)
        flow, _ = self.options()
        flow._combined_key = None
        flow._guidance_draft = {}
        flow._options["telemetry"] = rows
        form = {"action": "save", "name": "Open plan", "members": list(model.inventory(rows)),
                "temperature": "sensor.example_mean_temperature", "humidity": "sensor.example_mean_humidity"}
        entry = ConfigEntry(domain="example", version=1, minor_version=1, title="Example sensors", source="user",
                            unique_id=None, discovery_keys=MappingProxyType({}), subentries_data=[], data={}, options={})
        self.hass.config_entries._entries[entry.entry_id] = entry
        devices = [dr.async_get(self.hass).async_get_or_create(config_entry_id=entry.entry_id,
                   identifiers={("example", name)}) for name in ("first", "second", "third")]
        registry = er.async_get(self.hass)
        # Only east temperature and west humidity share a device. Each role on
        # its own has two distinct contributors.
        for row in rows:
            alias = (row["room"], row["sensor_type"]) in {("east", "temperature"), ("west", "humidity")}
            owner = devices[0] if alias else devices[1 if row["room"] == "west" else 2]
            registry.async_update_entity(row["entity_id"], device_id=owner.id)
        result = await flow.async_step_guidance_combined_room(form)
        self.assertEqual(result["errors"], {"members": "combined_members"})
        self.assertFalse(flow._guidance_draft.get("combined_rooms"))
        for row in rows:
            if row["room"] == "west":
                registry.async_update_entity(row["entity_id"], device_id=devices[1].id)
        result = await flow.async_step_guidance_combined_room(form)
        self.assertEqual(result["step_id"], "guidance_combined_rooms")
        self.assertEqual(len(flow._guidance_draft["combined_rooms"]), 1)

    async def test_combined_room_prefers_the_confirmed_mean_and_accepts_either_member(self):
        states, evaluate = self.combined_guidance_fixture()
        registry = er.async_get(self.hass)
        initial = evaluate()
        self.assertEqual(initial["configured_rooms"], 1)
        self.assertTrue(initial["whole_house_qualified"])
        self.assertEqual(initial["rooms"][0]["indoor"], [22, 70])
        self.assertNotIn("reading_source", initial["rooms"][0])
        state = states["sensor.example_west_temperature"]
        state.attributes["sampled_at"] = 1600
        self.assertTrue(evaluate()["whole_house_qualified"])
        state.attributes["sampled_at"] = 1601
        east_only = evaluate()
        self.assertTrue(east_only["whole_house_qualified"])
        self.assertEqual(east_only["rooms"][0]["indoor"], [21, 68])
        self.assertEqual(east_only["rooms"][0]["reading_source"], "east")
        self.assertIn("from east", east_only["rooms"][0]["evidence"])
        state.attributes["sampled_at"] = 1000
        east_rh = states["sensor.example_east_humidity"]
        east_rh.state = "unavailable"
        west_only = evaluate()
        self.assertEqual(west_only["rooms"][0]["indoor"], [23, 72])
        self.assertIn("from west", west_only["rooms"][0]["reason"])
        state.state = "unavailable"
        neither = evaluate()
        self.assertIsNone(neither["rooms"][0]["direction"])  # Cannot pair east temperature with west humidity.
        self.assertFalse(neither["whole_house_qualified"])
        east_rh.state, state.state = "68", "23"

        self.assertFalse(evaluate(1901)["whole_house_qualified"])
        mean = states["sensor.example_mean_temperature"]
        mean.attributes["coverage"] = "partial"
        self.assertFalse(evaluate()["whole_house_qualified"])
        mean.attributes["coverage"] = "complete"
        mean.state = "21"
        self.assertFalse(evaluate()["whole_house_qualified"])
        mean.state = "22"
        registry.async_update_entity("sensor.example_mean_temperature", new_unique_id="replacement")
        self.assertFalse(evaluate()["whole_house_qualified"])

    async def test_combined_template_counts_accept_complete_numeric_text(self):
        states, evaluate = self.combined_guidance_fixture()
        temperature = states["sensor.example_mean_temperature"].attributes
        humidity = states["sensor.example_mean_humidity"].attributes
        temperature.update(source_count=2, expected_sources="2")
        humidity.update(source_count="2", expected_sources=2)

        room = evaluate()["rooms"][0]
        self.assertEqual(room["indoor"], [22, 70])
        self.assertNotIn("unavailable", room["airing_note"].lower())
        for field, value in (("source_count", "1"), ("expected_sources", "3"),
                             ("source_count", "unknown"), ("expected_sources", None),
                             ("coverage", "partial")):
            with self.subTest(field=field, value=value):
                previous = humidity[field]
                humidity[field] = value
                room = evaluate()["rooms"][0]
                self.assertIsNone(room["direction"])
                self.assertIn("waiting for all its sensors", room["evidence"])
                humidity[field] = previous

    async def test_combined_room_value_changes_can_qualify_one_side_and_reset_the_window_trend(self):
        reports = importlib.import_module(PACKAGE + ".outdoor.reports")
        response = importlib.import_module(PACKAGE + ".outdoor.response").WindowResponse()
        states, evaluate = self.combined_guidance_fixture()
        clock = reports.ReportClock(lambda: None)
        self.addCleanup(clock.close)
        sources = {}
        for eid, state in states.items():
            if "sampled_at" not in state.attributes:
                continue
            attrs = state.attributes
            attrs.pop("sampled_at")
            sources[eid] = reports.ChangeSource(eid, attrs.pop("sample_exposure"), attrs["device_class"], "example")
        clock.bind(self.hass, {}, sources)

        def change(eid, value, stamp):
            previous = states[eid]
            states[eid] = SimpleNamespace(state=str(value), attributes=dict(previous.attributes))
            clock.state_changed(eid, states[eid], stamp, old_state=previous)

        for eid in sources:
            value = float(states[eid].state)
            change(eid, value + 1, 900)
            if "_west_" not in eid:
                change(eid, value, 1000)

        def current(stamp):
            samples = {}
            data = evaluate(now=stamp, report_clock=clock, response_samples=samples)
            row, = data["rooms"]
            row["openings"] = [{"name": "Side window", "kind": "window", "position": "open_confirmed"}]
            response.update(data, samples, stamp)
            return row

        row = current(1000)
        self.assertEqual((row["timing_basis"], row["indoor"], row["window_action"]),
                         ("value_change", [21, 68], "watching"))
        for eid in sources:
            if "_west_" in eid:
                change(eid, float(states[eid].state) - 1, 1100)
        self.assertEqual(current(1100)["indoor"], [22, 70])
        self.assertEqual(response.stages["shared"].start, 1100)
        change("sensor.example_east_temperature", "unavailable", 1200)
        self.assertEqual(current(1200)["indoor"], [23, 72])
        self.assertEqual(response.stages["shared"].start, 1200)
        self.assertIsNone(current(1901)["direction"])  # The outdoor pair expired.

    async def test_combined_mean_owns_advice_when_current_members_differ(self):
        states, evaluate = self.combined_guidance_fixture((("east", 21, 65), ("west", 21, 49)))
        room, = evaluate()["rooms"]
        self.assertEqual((room["indoor"], room["status"]), ([21, 57], "steady"))
        states["sensor.example_west_humidity"].state = "unavailable"
        self.assertEqual(evaluate()["rooms"][0]["status"], "conditional")
        states["sensor.example_west_humidity"].state = "49"
        states["sensor.example_east_temperature"].state = "unavailable"
        self.assertEqual(evaluate()["rooms"][0]["status"], "adverse")

    async def test_combined_room_uses_only_compatible_members_for_shared_openings_and_alerts(self):
        states, evaluate = self.combined_guidance_fixture((("east", 21, 68), ("west", 23, 72), ("north", 22, 34)))
        states["sensor.example_north_humidity"].state = "unavailable"
        room, = evaluate()["rooms"]
        self.assertEqual(room["indoor"], [22, 70])  # Stored three-member humidity mean includes the dry member.
        self.assertIn("east, west", room["evidence"])
        states["sensor.example_east_temperature"].attributes["sampled_at"] = 700
        states["sensor.example_west_temperature"].attributes["sampled_at"] = 1400
        room, = evaluate(now=1500)["rooms"]  # Each qualifies separately, but together the span is 700 seconds.
        self.assertEqual(room["indoor"], [23, 72])
        keys = {name: json.dumps(["", name]) for name in ("north", "west")}
        missing_origin = evaluate(now=1500, gate="alert", corrective_members={"shared": {keys["north"]}})
        self.assertIsNone(missing_origin["alert_airing"])
        self.assertIn("does not cover the area", missing_origin["rooms"][0]["airing_note"])
        self.assertTrue(evaluate(now=1500, gate="alert", corrective_members={"shared": {keys["west"]}})["alert_airing"])
        unresolved_member = evaluate(now=1500, gate="alert", corrective_members={},
                                     alert_sources=[("humidity_danger", "sensor.example_north_humidity", "north")])
        self.assertEqual(unresolved_member["rooms"][0]["alert_scope"], "affected_room")
        self.assertEqual(unresolved_member["rooms"][0]["status"], "priority")
        self.assertIn("does not cover the area", unresolved_member["rooms"][0]["airing_note"])
        self.assertIsNone(unresolved_member["alert_airing"])

    async def test_window_response_tracks_confirmed_moves_and_independent_room_samples(self):
        response = importlib.import_module(PACKAGE + ".outdoor.response")
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        observer = response.WindowResponse()

        def observe(now, rh, opened, *, sample=None, status="conditional", basis="physical_sample", past=False,
                    pending=False):
            stamp = now if sample is None else sample
            row = {"key": "east", "room": "East", "display_name": "East", "direction": "lower",
                   "status": status, "timing_basis": basis, "indoor": [20, rh],
                   "openings": [{"name": name, "kind": kind,
                                 "position": "open_confirmed" if name in opened else "closed"}
                                for name, kind in (("A", "window"), ("B", "window"), ("C", "window"), ("D", "door"))]}
            data = {"rooms": [row], "target_band": [50, 60], "temperature_band": [18, 25],
                    "whole_house_qualified": True, "status": status, "cause": None,
                    "face_headline": "", "face_detail": ""}
            observer.update(data, {"east": response.Evidence((stamp,), stamp + 900, past)}, now,
                            decision_pending=pending)
            data.update(model.logo_presentation(data))
            return row.get("window_action"), data["logo_tone"], row.get("window_message", "")

        self.assertEqual(observe(0, 65, ())[:2], ("open_first", "gold"))
        for t in (0, 600, 1200, 1799):
            self.assertEqual(observe(t, 65, "A")[:2], ("watching", "teal"))
        self.assertEqual(observe(1800, 65, "A")[:2], ("open_another", "gold"))
        self.assertIn("B, C", observe(1801, 65, "A")[2])
        self.assertEqual(observe(1810, 65, "AB")[:2], ("watching", "teal"))
        for t in (2410, 3010, 3610):
            answer = observe(t, 65, "AB")
        self.assertEqual(answer, ("open_another", "gold", "Consider opening C."))
        for t in (3620, 4220, 4820, 5420):
            answer = observe(t, 65, "ABC")
        self.assertEqual(answer[:2], ("watching", "teal"))
        observer = response.WindowResponse()
        for t, rh in ((0, 66), (600, 65), (1200, 64), (1800, 63)):
            answer = observe(t, rh, "D")
        self.assertEqual(answer[:2], ("improving", "teal"))
        for past, samples, values in (
            (True, [0, 600, 1200, 1800], [65]*4),
            (False, [0, 0, 0, 1800], [65]*4),
            (False, [0, 600, 1200, 1800], [65, 63, 66, 65]),
            (False, [0, 600, 1200, 1800], [60.05]*4),
        ):
            observer = response.WindowResponse()
            for t, obs, rh in zip((0, 600, 1200, 1800), samples, values, strict=True):
                answer = observe(t, rh, "A", sample=obs, basis="value_change", past=past)
            self.assertEqual(answer[:2], ("watching", "teal"))
        observer = response.WindowResponse()
        for minute in range(31):
            if minute <= 15:
                rh = 74 - 7 * minute / 15
            elif minute <= 20:
                rh = 67 - 5.7 * (minute - 15) / 5
            else:
                rh = 61.3 + 0.1 * (minute - 20)
            answer = observe(minute * 60, rh, "A")
        self.assertEqual(answer[:2], ("watching", "teal"))
        observe(1810, 65, "A", status="priority")
        self.assertFalse(observer.stages)
        # Native controls briefly withdraw their decision on each numeric update.
        # Completed readings must still yield a trend, with no advice during handoff.
        for t, rh in ((0, 66), (600, 65), (1200, 64), (1800, 63)):
            self.assertIsNone(observe(t, rh, "A", pending=True, status="unknown")[0])
            answer = observe(t + 0.1, rh, "A")
        self.assertEqual(answer[:2], ("improving", "teal"))
        for t in (1850, 1854, 1856):
            self.assertIsNone(observe(t, 63, "A", pending=True, status="unknown")[0])
        self.assertFalse(observer.stages)
        self.assertEqual(observe(1857, 63, "A")[:2], ("watching", "teal"))
        observe(1858, 63, "AB", pending=True, status="unknown")
        self.assertFalse(observer.stages)

    async def test_air_sources_follow_registry_and_stay_out_of_history(self):
        from types import MappingProxyType
        from unittest.mock import patch
        from homeassistant.components.recorder.db_schema import StateAttributes
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.const import EVENT_STATE_CHANGED

        module = importlib.import_module(PACKAGE + ".sensor")
        reg = er.async_get(self.hass)
        options = {
            "alerts": [{"trigger_type": "humidity_danger"}],
            "telemetry": [
                {"room": "Front room", "sensor_type": "humidity", "entity_id": "sensor.example_rh"},
                {"room": "Other", "sensor_type": "temperature", "entity_id": "sensor.example_temp"},
            ],
        }
        entry = ConfigEntry(domain=module.DOMAIN, version=1, minor_version=1, title="Example",
                            source="user", unique_id=None, discovery_keys=MappingProxyType({}),
                            subentries_data=[], data={"alerts": [], "telemetry": []}, options=options)
        self.hass.config_entries._entries[entry.entry_id] = entry
        self.hass.data[module.DOMAIN] = {entry.entry_id: {"config": options}}
        diag = module.HIDiagnosticsSensor(self.hass, entry.entry_id)
        diag.entity_id = "sensor.example_diagnostics"
        diag.platform = SimpleNamespace(platform_name=module.DOMAIN, config_entry=entry)
        diag.update(publish=False)
        await diag.add_to_platform_finish()

        def inventory():
            return diag.extra_state_attributes["current_air_sources"]

        def add(domain, suffix):
            return reg.async_get_or_create(domain, module.DOMAIN, f"hi_{entry.entry_id}_{suffix}",
                                           config_entry=entry).entity_id

        # Read markers emitted by the actual producers, including missing telemetry.
        sensors, _, _ = importlib.import_module(PACKAGE + ".sensors.core").build_entities(self.hass, entry)
        switches = []
        await importlib.import_module(PACKAGE + ".switch").async_setup_entry(self.hass, entry, switches.extend)
        expected = {"active_alert_context": "context", "room_front_room_humidity_delta": "delta",
                    "input_air_alert_1_active": "alert", "input_air_co_emergency_active": "co"}
        marked = {}
        for entity in [*sensors, *switches]:
            key = entity.unique_id.removeprefix(f"hi_{entry.entry_id}_")
            if key in expected and entity in sensors:
                entity.update_from_hass()
            marker = (entity.extra_state_attributes or {}).get("hi_air_source")
            if marker:
                self.assertEqual(marker["entry"], inventory()["entry"])
                self.assertIn("hi_air_source", entity._unrecorded_attributes)
                marked[key] = marker["kind"]
        self.assertEqual(marked, expected)
        self.assertEqual(inventory()["alerts"], [])
        self.assertEqual(inventory()["deltas"], [])
        with patch.object(diag, "async_write_ha_state", wraps=diag.async_write_ha_state) as publish:
            add("sensor", "room_other_humidity_delta")
            add("switch", "input_air_alert_2_active")
            await self.hass.async_block_till_done()
            publish.assert_not_called()
            co = add("switch", "input_air_co_emergency_active")
            context = add("sensor", "active_alert_context")
            delta = add("sensor", "room_front_room_humidity_delta")
            switch = add("switch", "input_air_alert_1_active")
            await self.hass.async_block_till_done()
            self.assertEqual(inventory()["co"], co)
            self.assertEqual(inventory()["context"], context)
            self.assertEqual(inventory()["deltas"], [delta])
            self.assertEqual(inventory()["alerts"], [switch])
            self.assertTrue(publish.called)

            async def published(key, expected):
                await self.hass.async_block_till_done()
                publish.assert_called()
                state = self.hass.states.get(diag.entity_id)
                self.assertEqual(state.attributes["current_air_sources"][key], expected)
                publish.reset_mock()

            publish.reset_mock()
            reg.async_update_entity(delta, new_entity_id="sensor.renamed")
            await published("deltas", ["sensor.renamed"])
            reg.async_update_entity(switch, disabled_by=er.RegistryEntryDisabler.USER)
            await published("alerts", [])
            reg.async_remove(co)
            await published("co", None)
            reg.async_remove(context)
            await published("context", None)
            reg.async_update_entity(switch, disabled_by=None)
            await published("alerts", [switch])
            state = self.hass.states.get(diag.entity_id)
            event = core.Event(EVENT_STATE_CHANGED, {"new_state": state})
            recorded = json.loads(StateAttributes.shared_attrs_bytes_from_event(event, None))
            self.assertNotIn("current_air_sources", recorded)

            # Saved Options can differ from a still-running platform if reload
            # failed. A rename reuses the object and must keep the loaded set.
            self.hass.config_entries.async_update_entry(entry, options={"alerts": [], "telemetry": []})
            await self.hass.async_block_till_done()

            async def readd(entities, **kwargs):
                for entity in entities:
                    await entity.add_to_platform_finish()

            diag.platform.async_add_entities = readd
            for name in ("sensor.renamed_diagnostics", "sensor.example_diagnostics"):
                await diag._async_readd_on_entity_id_change(
                    diag.entity_id, SimpleNamespace(entity_id=name, config_subentry_id=None)
                )
                self.assertEqual(inventory()["alerts"], [switch])
                self.assertEqual(inventory()["deltas"], ["sensor.renamed"])
            await diag.async_remove(force_remove=True)
            publish.reset_mock()
            reg.async_remove(switch)
            await self.hass.async_block_till_done()
            publish.assert_not_called()

        replacement = module.HIDiagnosticsSensor(self.hass, entry.entry_id)
        replacement.entity_id = diag.entity_id
        replacement.platform = diag.platform
        await replacement.async_internal_added_to_hass()
        await replacement.async_added_to_hass()
        self.assertEqual(replacement.extra_state_attributes["current_air_sources"]["deltas"], [])
        await replacement.async_remove(force_remove=True)

    async def test_recorder_keeps_diagnostics_history_with_large_live_mappings(self):
        from homeassistant.components.recorder.db_schema import MAX_STATE_ATTRS_BYTES, StateAttributes
        from homeassistant.const import EVENT_STATE_CHANGED

        sensor = importlib.import_module(PACKAGE + ".sensor").HIDiagnosticsSensor(self.hass, "example")
        sensor.entity_id = "sensor.example_diagnostics"
        sensor.platform = SimpleNamespace(platform_name="humidity_intelligence", config_entry=None)
        await sensor.async_internal_added_to_hass()
        sources = [f"sensor.example_humidity_{i}" for i in range(600)]
        config = {"telemetry": [{"entity_id": eid, "sensor_type": "humidity"} for eid in sources]}
        self.hass.data["humidity_intelligence"] = {"example": {
            "config": config, "slope_map": {eid: f"{eid}_slope" for eid in sources},
            "unresolved_placeholders": sources[:20],
        }}
        sensor.update(publish=False)
        attrs = sensor.extra_state_attributes
        self.assertGreater(len(json.dumps(attrs["config"]).encode()), MAX_STATE_ATTRS_BYTES)
        self.hass.states.async_set(sensor.entity_id, sensor.native_value, attrs, state_info=sensor._state_info)
        state = self.hass.states.get(sensor.entity_id)
        self.assertEqual(len(state.attributes["config"]["telemetry"]), len(sources))
        self.assertEqual(len(state.attributes["slope_map"]), len(sources))
        self.assertEqual(state.attributes["unresolved_placeholders"], sources[:20])
        event = core.Event(EVENT_STATE_CHANGED, {"new_state": state})
        recorded = json.loads(StateAttributes.shared_attrs_bytes_from_event(event, None))
        self.assertFalse({"config", "slope_map", "unresolved_placeholders", "stability_score"} & recorded.keys())
        self.assertEqual(recorded["counts"]["telemetry"], len(sources))
        self.assertEqual(recorded["diagnostics_summary"], attrs["diagnostics_summary"])

    async def test_recorder_retains_active_alerts_and_stability_in_a_large_installation(self):
        from homeassistant.components.recorder.db_schema import MAX_STATE_ATTRS_BYTES, StateAttributes
        from homeassistant.const import EVENT_STATE_CHANGED

        sensor = importlib.import_module(PACKAGE + ".sensor").HIDiagnosticsSensor(self.hass, "example")
        sensor.entity_id = "sensor.example_diagnostics"
        sensor.platform = SimpleNamespace(platform_name="humidity_intelligence", config_entry=None)
        await sensor.async_internal_added_to_hass()
        rooms = [f"Example upstairs room {i}" for i in range(8)]
        triggers = ("humidity_danger", "condensation_risk", "mould_risk", "mould_danger", "condensation_danger")
        rules = [{"trigger_type": triggers[i % 5], "room": rooms[i % 8], "enabled": True,
                  "threshold": 70, "lights": ["light.example_warning"]} for i in range(20)]
        active = [{**rule, "zone": "1", "measured": 78, "threshold_source": "target_profile",
                   "source": f"sensor.example_{i}_humidity", "outputs": ["fan.example_vent"]}
                  for i, rule in enumerate(rules[:5])]
        config = {"alerts": rules, "telemetry": [
            {"entity_id": f"sensor.example_{i}_{kind}", "room": room, "sensor_type": kind}
            for i, room in enumerate(rooms) for kind in ("temperature", "humidity", "co2", "pm25")
        ]}
        self.hass.data["humidity_intelligence"] = {"example": {"config": config, "alert_telemetry": active}}
        sensor.update()
        attrs = sensor.extra_state_attributes
        self.hass.states.async_set(sensor.entity_id, sensor.native_value, attrs, state_info=sensor._state_info)
        event = core.Event(EVENT_STATE_CHANGED, {"new_state": self.hass.states.get(sensor.entity_id)})
        payload = StateAttributes.shared_attrs_bytes_from_event(event, None)
        self.assertLess(len(payload), MAX_STATE_ATTRS_BYTES)
        recorded = json.loads(payload)
        summary = recorded["diagnostics_summary"]
        self.assertTrue(summary["additional_live_details"])
        self.assertEqual(recorded["counts"]["active_alerts"], 5)
        self.assertEqual(len(summary["active_alert_resolution"]), 5)
        self.assertEqual(summary["stability_score"]["availability"], attrs["stability_score"]["availability"])
        self.assertNotIn("diagnostics_detail", recorded)
        self.assertTrue(attrs["diagnostics_detail"].keys().isdisjoint(summary))
        self.assertEqual(len((summary | attrs["diagnostics_detail"])["alert_mappings"]), len(rules))

    async def test_open_door_and_window_headlines_follow_reported_contacts(self):
        response = importlib.import_module(PACKAGE + ".outdoor.response")
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        contacts = {"Patio": "door", "Porch": "door", "Bay": "window", "Side": "window", "Sash": "window"}
        first, another = "Consider opening a window", "Consider another window"
        for starts, watching, prompts, house_watching, house_prompt in (
            ([("Patio",)], ["Exterior door open"], [first], "Exterior door open", first),
            ([("Patio", "Porch")], ["Exterior doors open"], [first], "Exterior doors open", first),
            ([("Bay",)], ["Window open"], [another], "Window open", another),
            ([("Patio", "Bay")], ["Openings in use"], [another], "Openings in use", another),
            ([("Patio",), ("Bay",)], ["Exterior door open", "Window open"], [first, another], "Openings in use", first),
            ([("Bay",), ("Side",)], ["Window open", "Window open"], [another, another], "Windows open", another),
            ([("Patio",), ("Patio", "Porch")], ["Exterior door open", "Exterior doors open"], [first, first],
             "Exterior doors open", first),
        ):
            with self.subTest(openings=starts):
                rooms = [(name, 21, 65) for name in ("east", "west")[:len(starts)]]
                _, states, evaluate = self.guidance_fixture(rooms, outside=(21, 55))
                observer = response.WindowResponse()
                for now in (1000, 1600, 2200, 2800):
                    for state in states.values():
                        state.attributes["sampled_at"] = now
                    result, _ = evaluate(now)
                    samples = {}
                    for row, opened in zip(result["rooms"], starts, strict=True):
                        row["openings"] = [
                            {"name": name, "kind": kind,
                             "position": "open_confirmed" if name in opened else "closed"}
                            for name, kind in contacts.items()
                        ]
                        samples[row["key"]] = response.Evidence((now,), now + 900, False)
                    observer.update(result, samples, now)
                    logo = model.logo_presentation(result)
                    expected = prompts if now == 2800 else watching
                    self.assertEqual([r["window_headline"] for r in result["rooms"]], expected)
                    shared = house_prompt if now == 2800 else house_watching
                    self.assertEqual(result["house_caption"], shared)
                    self.assertEqual(logo["logo_headline"], shared)
                    self.assertEqual(logo["logo_tone"], "gold" if now == 2800 else "teal")
                for row, opened, prompt in zip(result["rooms"], starts, prompts, strict=True):
                    windows = sorted(name for name in ("Bay", "Side", "Sash") if name not in opened)
                    prefix = "Open one window" if prompt == first else "Open one more window"
                    self.assertEqual(row["window_message"], f"{prefix}. Choose from {', '.join(windows)}.")

    async def test_report_times_qualify_without_accuracy_and_preserve_gate_boundaries(self):
        reports = importlib.import_module(PACKAGE + ".outdoor.reports")
        rows, states, evaluate = self.guidance_fixture(rooms=(("a", 21, 70),))
        clock = reports.ReportClock(lambda: None)
        for eid, state in states.items():
            role = state.attributes["device_class"]
            unit = eid.rsplit("_", 1)[0]
            clock.sources[eid] = reports.ReportSource(eid, unit, eid, role)
            state.attributes.pop("sample_exposure")
            state.attributes.pop("sample_uncertainty")
            # A recent physical stamp cannot silently stand in for receipt timing.
            self.assertEqual(state.attributes["sampled_at"], 1000)
            clock.receipts[eid] = reports.Receipt(float(state.state), 1000, (1000000, 1))
        wet = "sensor.example_a_humidity"
        states[wet].attributes.pop("sampled_at")
        def result(now=1600, **kw):
            return evaluate(now=now, report_clock=clock, **kw)[0]
        def received(eid, at):
            clock.receipts[eid] = reports.Receipt(float(states[eid].state), at, (int(at*1000), 2))

        received(wet, 700)
        uncalibrated = result()
        self.assertEqual(uncalibrated["rooms"][0]["report_timing"], "aligned")
        self.assertEqual(uncalibrated["qualified_rooms"], 1)
        self.assertIn("reported temperature and humidity", uncalibrated["rooms"][0]["evidence"])
        self.assertEqual(uncalibrated["status"], "conditional")
        self.assertIsNotNone(result(authority="alert", alert_sources=[("humidity_danger", wet, "a")])["alert_airing"])

        for state in states.values():
            state.attributes["sample_uncertainty"] = 1 if state.attributes["device_class"] == "humidity" else 0.2
        self.assertEqual(result()["status"], "conditional")
        self.assertEqual(result(authority="co")["status"], "co")
        self.assertEqual(result(authority="user_paused")["cause"], "user_paused")
        self.assertEqual(result(representative=False)["whole_house_qualified"], False)
        alias = "sensor.example_companion"
        shared = {alias: "same_station", "sensor.example_outside_temperature": "same_station"}
        self.assertEqual(result(registry_devices=shared, unassigned=[alias])["qualified_rooms"], 0)
        rows.append({"room": "spare", "sensor_type": "humidity", "entity_id": alias})
        excluded_key = result()["rooms"][-1]["key"]
        excluded = result(registry_devices=shared, excluded=[excluded_key])
        self.assertEqual(excluded["qualified_rooms"], 0)
        self.assertIn("outdoor exposure also mapped indoors", excluded["rooms"][0]["evidence"])
        rows.pop()
        self.assertEqual(result(now=1600.01)["rooms"][0]["report_timing"], "stale")
        received(wet, 400)
        self.assertEqual(result(now=1200)["rooms"][0]["report_timing"], "aligned")
        received(wet, 399.99)
        bad = result(now=1200)
        self.assertEqual(bad["rooms"][0]["report_timing"], "misaligned")
        self.assertEqual(bad["qualified_rooms"], 0)
        clock.receipts[wet] = reports.Receipt(float(states[wet].state), 1000, (399999, 3))
        backlog = result(now=1200)
        self.assertEqual(backlog["rooms"][0]["report_timing"], "delayed")
        self.assertIn("Bridge report times", backlog["rooms"][0]["timing_details"][0])
        self.assertIn("over 10 minutes apart", backlog["rooms"][0]["timing_details"][0])
        self.assertEqual(backlog["qualified_rooms"], 0)
        self.assertEqual(result(now=1300)["rooms"][0]["report_timing"], "stale")
        self.assertIn("received at the bridge over 15 minutes earlier",
                      result(now=1300)["rooms"][0]["timing_details"][0])
        clock.invalidate(wet)
        self.assertEqual(result()["rooms"][0]["report_timing"], "waiting")
        self.assertEqual(result()["qualified_rooms"], 0)
        self.assertIn("listener on your existing bridge", result()["rooms"][0]["evidence"])
        clock.order[wet] = (1000000, 1)
        self.assertIn("next matching Zigbee2MQTT", result()["rooms"][0]["evidence"])
        clock.sources.pop(wet)
        evidence = result()["rooms"][0]["evidence"]
        self.assertIn("this source needs a physical sample time", evidence)
        self.assertNotIn("listener on your existing bridge", evidence)

    async def test_each_room_selects_one_clock_before_checking_eligibility(self):
        reports = importlib.import_module(PACKAGE + ".outdoor.reports")
        _, states, evaluate = self.guidance_fixture()
        clock = reports.ReportClock(lambda: None)
        for eid, state in states.items():
            role = state.attributes["device_class"]
            clock.sources[eid] = reports.ReportSource(eid, eid.rsplit("_", 1)[0], eid, role)
            clock.receipts[eid] = reports.Receipt(float(state.state), 1000, (1000000, 1))
        def snapshot():
            return evaluate(now=1001, report_clock=clock)[0]
        self.assertEqual(snapshot()["timing_basis"], "physical_sample")
        one = states["sensor.example_b_humidity"].attributes
        one.pop("sampled_at")
        result = snapshot()
        self.assertEqual([r["timing_basis"] for r in result["rooms"]], ["physical_sample", "ha_report"])
        self.assertEqual(result["timing_basis"], "mixed")
        self.assertEqual(result["qualified_rooms"], 2)
        self.assertTrue(result["whole_house_qualified"])
        # A receipt for the one missing physical timestamp cannot complete a hybrid quartet.
        clock.invalidate("sensor.example_outside_temperature")
        missing = snapshot()
        self.assertEqual(missing["qualified_rooms"], 1)
        self.assertFalse(missing["whole_house_qualified"])
        self.assertFalse(missing["rooms"][1]["outdoor_qualified"])
        self.assertTrue(missing["rooms"][0]["outdoor_qualified"])
        for bad_time in (100, 399, 1002):
            with self.subTest(time=bad_time):
                one["sampled_at"] = bad_time
                clock.receipts["sensor.example_outside_temperature"] = reports.Receipt(18, 1000, (1000000, 2))
                result = snapshot()
                self.assertEqual(result["rooms"][1]["timing_basis"], "physical_sample")
                self.assertIsNone(result["rooms"][1]["direction"])
                self.assertEqual(result["qualified_rooms"], 1)
        one["sampled_at"] = 1000
        one.pop("sample_uncertainty")
        self.assertEqual(snapshot()["qualified_rooms"], 2)

    async def test_value_changes_use_one_clock_and_expire_without_new_numeric_values(self):
        reports = importlib.import_module(PACKAGE + ".outdoor.reports")
        _, states, evaluate = self.guidance_fixture(rooms=(("a", 21, 70),))
        clock = reports.ReportClock(lambda: None)
        sources = {}
        for eid, st in states.items():
            role = st.attributes["device_class"]
            sources[eid] = reports.ChangeSource(eid, st.attributes.pop("sample_exposure"), role, "sensor_provider")
            st.attributes.pop("sampled_at")
        clock.bind(self.hass, {}, sources)
        def room(now):
            return evaluate(now=now, report_clock=clock)[0]["rooms"][0]
        def transition(eid, text, at):
            old = states[eid]
            new = SimpleNamespace(state=text, attributes=dict(old.attributes))
            states[eid] = new
            clock.state_changed(eid, new, at, old_state=old)

        for eid, st in states.items():
            transition(eid, str(float(st.state) + 1), 600)
        self.assertEqual((room(1000)["timing_basis"], room(1000)["change_timing"]), ("value_change", "waiting"))
        for i, (eid, st) in enumerate(states.items()):
            transition(eid, str(float(st.state) - 1), 700 if i == 0 else 1300)
        self.assertEqual((room(1600)["change_timing"], room(1600)["status"]), ("aligned", "conditional"))
        self.assertNotIn("timing_details", room(1600))
        for eid, st in states.items():
            transition(eid, f"{float(st.state):.2f}", 1600)
        self.assertEqual(room(1600.001)["change_timing"], "stale")
        self.assertEqual(room(1840)["timing_details"],
                         ["Temperature in room “a” last changed 19 minutes earlier (15-minute limit)."])
        wet = "sensor.example_a_humidity"
        transition(wet, "69", 1601)
        self.assertEqual(room(1601)["change_timing"], "stale")
        for eid, st in states.items():
            transition(eid, str(float(st.state) + 1), 1650)
        self.assertEqual(room(1650)["change_timing"], "aligned")
        for eid, st in states.items():
            src = sources[eid]
            clock.sources[eid] = reports.ReportSource(eid, src.device_id, eid, src.role)
            clock.receipts[eid] = reports.Receipt(float(st.state), 600, (600000, 1))
        self.assertEqual((room(1650)["timing_basis"], room(1650)["report_timing"]), ("ha_report", "stale"))
        clock.invalidate(wet)
        self.assertEqual(room(1650)["timing_basis"], "value_change")
        transition(wet, "unavailable", 1660)
        transition(wet, "70", 1661)
        self.assertEqual(room(1661)["change_timing"], "waiting")
        transition(wet, "71", 2250.01)
        self.assertEqual(room(2250.01)["change_timing"], "misaligned")
        self.assertIsNone(room(2250.01)["direction"])
        clock.close()

    async def test_registered_exposure_qualifies_on_either_clock_without_accuracy(self):
        reports = importlib.import_module(PACKAGE + ".outdoor.reports")
        _, states, evaluate = self.guidance_fixture(rooms=(("a", 21, 70),))
        clock = reports.ReportClock(lambda: None)
        for eid, state in states.items():
            role = state.attributes["device_class"]
            device = state.attributes.pop("sample_exposure")
            state.attributes.pop("sample_uncertainty")
            clock.sources[eid] = reports.ReportSource(eid, device, eid, role)
            clock.receipts[eid] = reports.Receipt(float(state.state), 1000, (1000000, 1))
        def result():
            return evaluate(now=1001, report_clock=clock)[0]
        self.assertTrue(result()["whole_house_qualified"])
        wet = "sensor.example_a_humidity"
        states[wet].attributes.pop("sampled_at")
        self.assertEqual(result()["timing_basis"], "ha_report")
        self.assertTrue(result()["whole_house_qualified"])
        states[wet].attributes["sampled_at"] = 1000
        clock.invalidate(wet)
        self.assertEqual(result()["timing_basis"], "physical_sample")
        self.assertTrue(result()["whole_house_qualified"])

    async def test_early_mqtt_failure_allows_heartbeat_to_subscribe_once(self):
        from unittest.mock import Mock, patch
        from homeassistant import components

        reports = importlib.import_module(PACKAGE + ".outdoor.reports")
        sources = {"sensor.example_humidity": reports.ChangeSource("pin", "device", "humidity", "mqtt")}
        self.hass.config.components.add("mqtt")
        def bind():
            clock.bind(self.hass, {}, sources)
        clock = reports.ReportClock(bind)
        unsubscribe = Mock()
        mqtt = SimpleNamespace(is_connected=Mock(side_effect=[KeyError("not ready"), True]),
                               async_subscribe_connection_status=Mock(return_value=unsubscribe))
        with patch.object(components, "mqtt", mqtt, create=True):
            bind()
            await self.hass.async_block_till_done()
            self.assertFalse(clock._ready)
            self.assertIsNone(clock._task)
            bind()
            await self.hass.async_block_till_done()
            bind()
            self.assertTrue(clock._ready)
            mqtt.async_subscribe_connection_status.assert_called_once()
            clock.close()
            unsubscribe.assert_called_once()

    async def test_report_receiver_binds_channels_and_clears_cached_frames(self):
        import json
        from datetime import UTC, datetime
        from unittest.mock import Mock, patch
        from homeassistant import components

        reports = importlib.import_module(PACKAGE + ".outdoor.reports")
        role = "humidity"
        ieee = "0x" + "0" * 16
        record = SimpleNamespace(id="pin", device_id="device", platform="mqtt", disabled_by=None,
                                 device_class=None, original_device_class=role, unique_id=f"{ieee}_{role}_zigbee2mqtt")
        device = SimpleNamespace(id="device", identifiers={("mqtt", "zigbee2mqtt_" + ieee)},
                                 manufacturer="Aqara", model_id="PS-S04D")
        source = reports.report_source(record, device, role)
        self.assertEqual(source.device_id, device.id)
        self.assertIsNone(reports.report_source(record, device, "temperature"))
        device.model_id = "WSDCGQ11LM"
        self.assertEqual(reports.report_source(record, device, role), source)
        device.identifiers = set()
        self.assertIsNone(reports.report_source(record, device, role))

        subscribers = {}
        async def subscribe(hass, topic, handler, qos):
            subscribers[topic] = handler
            return lambda: subscribers.pop(topic)
        connection = Mock(return_value=lambda: None)
        mqtt = SimpleNamespace(is_connected=lambda hass: True, async_subscribe=subscribe,
                               async_subscribe_connection_status=connection)
        clock = reports.ReportClock(Mock())
        eid = "sensor.example_humidity"
        now = 1000
        self.hass.config.components.add("mqtt")
        def packet(seq, ms, value=55, retained=False, delay=0):
            return SimpleNamespace(topic=source.topic, timestamp=50-delay, qos=0, retain=retained, payload=json.dumps(
                {"value": value, "received_ms": ms, "sequence": seq}))
        with patch.object(components, "mqtt", mqtt, create=True), patch.object(reports, "monotonic", return_value=50), patch.object(
                reports.dt_util, "utcnow", side_effect=lambda: datetime.fromtimestamp(now, UTC)):
            clock.bind(self.hass, {eid: source}, {eid: reports.ChangeSource("pin", "device", role, "mqtt")})
            await self.hass.async_block_till_done()
            handler = subscribers[source.topic]
            now = 1001
            handler(packet(1, 999000))
            handler(packet(1, 1001000, retained=True))
            handler(packet(1, 1002000))
            self.assertFalse(clock.receipts)
            handler(packet(1, 1001000))
            now = 1002
            handler(packet(1, 1001000))
            self.assertEqual(clock.receipts[eid].arrived, 1001)
            handler(packet(2, 1002000))  # Same humidity, separately reported.
            self.assertEqual(clock.receipts[eid].arrived, 1002)
            now = 1010
            handler(packet(3, 1004000, delay=5))
            self.assertEqual(clock.receipts[eid].arrived, 1005)

            def native(value):
                return SimpleNamespace(state=value, attributes={"device_class": role, "unit_of_measurement": "%"})

            clock.state_changed(eid, native("unavailable"), 1010)
            handler(packet(4, 1009000))  # Older than the outage, delivered late.
            self.assertFalse(clock.receipts)
            now = 1011
            handler(packet(5, 1011000))  # Recovery report reaches HA before its native sensor update.
            clock.state_changed(eid, native("55"), 1011.01)
            self.assertEqual(clock.receipts[eid].arrived, 1011)
            clock.state_changed(eid, native("54"), 1012)
            clock.state_changed(eid, native("55"), 1013)
            self.assertFalse(clock.receipts)  # A return to the old value cannot restore its report.
            now = 1014
            handler(packet(6, 1014000))  # A real repeat also works after the native update.
            self.assertEqual(clock.receipts[eid].arrived, 1014)
            def change(old, new, at):
                clock.state_changed(eid, native(new), at, old_state=native(old))
            change("54", "55", 1014)
            change("55", "54", 1015)
            self.assertIn(eid, clock._changes)
            connection.call_args.args[1](False)
            handler(packet(3, 1002000))
            self.assertFalse(clock.receipts)
            now = 1003
            connection.call_args.args[1](True)
            change("54", "56", 1016)
            self.assertNotIn(eid, clock._changes)
            change("56", "57", 1017)
            self.assertIn(eid, clock._changes)
            handler(packet(3, 1002000))
            self.assertFalse(clock.receipts)
            clock.close()
            handler(packet(4, 1003000))
            self.assertFalse(clock.receipts)
            self.assertFalse(subscribers)

    async def test_alert_airing_is_tied_to_the_affected_room_and_qualified_drying(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        rows, states, compare = self.guidance_fixture()
        source = ("humidity_danger", "sensor.example_a_humidity", "A")
        def observed(sources=(source,), **kw):
            return compare(authority="alert", alert_sources=sources, **kw)[0]
        result = observed()
        self.assertEqual(result["status"], "priority")
        self.assertEqual(model.logo_presentation(result)["logo_tone"], "red")
        self.assertEqual([r["room"] for r in result["alert_airing"]["rooms"]], ["a"])
        self.assertNotIn("sensor.", str(result["alert_airing"]))
        key = result["alert_airing"]["rooms"][0]["key"]
        for trigger in ("condensation_risk", "condensation_danger", "mould_risk", "mould_danger"):
            self.assertEqual(observed([(trigger, source[1], source[2])])["alert_airing"]["rooms"][0]["key"], key)
        for bad in (("co_emergency", "", ""), ("custom", source[1], "A"),
                    ("humidity_danger", source[1], "B"), ("mould_risk", "", "A")):
            self.assertIsNone(observed([source, bad])["alert_airing"])
        self.assertIsNone(observed(excluded=[key])["alert_airing"])
        stale = observed(now=1900.001)
        self.assertIsNone(stale["alert_airing"])
        self.assertTrue(all("out of date" in room["airing_note"] for room in stale["rooms"]))
        unaffected = next(room for room in result["rooms"] if room["key"] != key)
        self.assertEqual(unaffected["airing_note"], compare()[0]["rooms"][1]["airing_note"])
        self.assertIsNone(compare(authority="co", alert_sources=[source])[0]["alert_airing"])
        # The second room needs moisture. Its resolved alert cannot borrow the first room's drying opportunity.
        self.assertIsNone(observed([("mould_risk", "sensor.example_b_humidity", "b")])["alert_airing"])
        rows.append({"room":"a", "level":"other", "entity_id":"sensor.example_other", "sensor_type":"temperature"})
        self.assertIsNone(observed([("condensation_risk", source[1], "a")])["alert_airing"])
        self.assertIsNotNone(observed()["alert_airing"])  # Exact RH origin resolves the humidity-only alert.
        outdoor_t = states["sensor.example_outside_temperature"]
        outdoor_t.state = "28"
        states["sensor.example_outside_humidity"].state = "90"
        damp = observed()
        self.assertIsNone(damp["alert_airing"])
        self.assertEqual(next(r["airing_note"] for r in damp["rooms"] if r["key"] == key),
                         "Venting is unlikely to help this alert")
        outdoor_t.state = "18"
        states["sensor.example_outside_humidity"].state = "38"
        states["sensor.example_outside_temperature"].attributes.pop("sample_uncertainty")
        self.assertIsNotNone(observed()["alert_airing"])
        _, _, both = self.guidance_fixture((("a", 21, 70), ("b", 21, 68)))
        witnesses = [source, ("mould_risk", source[1], "A"), ("mould_danger", "sensor.example_b_humidity", "b")]
        multi = both(authority="alert", alert_sources=witnesses)[0]["alert_airing"]
        self.assertEqual([row["room"] for row in multi["rooms"]], ["a", "b"])
        self.assertIn("2 affected rooms", multi["text"])

    async def test_alert_logo_names_the_reported_opening_and_reflects_contact_changes(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        _, states, compare = self.guidance_fixture()
        source = ("humidity_danger", "sensor.example_a_humidity", "a")
        key = compare()[0]["rooms"][0]["key"]
        def read(openings, **kwargs):
            result, _ = compare(authority="alert", alert_sources=[source], room_openings={key: openings}, **kwargs)
            return result["alert_airing"], model.logo_presentation(result)
        window = {"name":"Side window", "kind":"window", "position":"closed"}
        door = {"name":"Patio door", "kind":"door", "position":"closed"}
        for contacts, phrase in [
            ([door, window], "Advice · Open Side window briefly · a"),
            ([door], "Advice · Open Patio door briefly · a"),
            ([dict(door, position="open_confirmed"), window], "Patio door open · a · Recheck humidity before closing it"),
            ([dict(window, name="A window", position="open_confirmed")], "A window open · Recheck humidity before closing it"),
            ([dict(o, position="open_confirmed") for o in (window, door)],
             "Openings in use in a · Recheck humidity before closing them"),
            ([dict(door, position="unavailable"), window], "Advice · Check openings in a"),
            ([dict(door, position="no_sensor")], "Advice · Check openings in a"),
            ([], "Advice · Vent a briefly"),
        ]:
            with self.subTest(phrase=phrase):
                correction, logo = read(contacts)
                self.assertEqual(logo["logo_detail"], phrase)
                self.assertEqual(logo["logo_tone"], "red")
                if contacts == [door]:
                    self.assertIn("opening Patio door", correction["text"])
        _, _, shared = self.guidance_fixture((("Den", 21, 70), ("Family", 21, 55)))
        same_name = [dict(window, name="Garden window")]
        contacts = {r["key"]: same_name for r in shared()[0]["rooms"]}
        data, _ = shared(authority="alert", alert_sources=[("humidity_danger", "sensor.example_Den_humidity", "Den")],
                         room_openings=contacts)
        self.assertEqual(data["alert_airing"]["detail"], "Advice · Open Garden window briefly · Den")
        states["sensor.example_a_humidity"].attributes["sampled_at"] = 1
        correction, logo = read([door])
        self.assertIsNone(correction)
        self.assertNotIn("Open Patio door", logo["logo_detail"])

    async def test_moisture_alert_keeps_other_rooms_ordinary_and_never_borrows_their_benefit(self):
        _, states, compare = self.guidance_fixture(
            (("origin", 19, 50), ("humid", 22, 65), ("cold", 19, 65), ("dry", 22, 42)),
            outside=(12, 45))
        source = ("condensation_risk", "sensor.example_origin_humidity", "origin")
        def during(sources=(source,), **kwargs):
            return compare(authority="alert", alert_sources=sources, temperature_band=(19, 23), **kwargs)[0]
        samples = {}
        live = during(response_samples=samples)
        origin, humid, cold, dry = live["rooms"]
        self.assertEqual((live["cause"], live["alert_airing"]), ("alert", None))
        self.assertIn("Current Air Control", live["house_note"])
        self.assertEqual(live["reason"], live["house_note"])
        self.assertEqual((origin["status"], origin["alert_scope"], origin["airing_note"]),
                         ("priority", "affected_room", "Humidity on target · No drying advised"))
        normal = compare(temperature_band=(19, 23))[0]["rooms"]
        for room, ordinary in zip((humid, cold, dry), normal[1:], strict=True):
            self.assertEqual(room["alert_scope"], "other_room")
            for field in ("status", "reason", "airing_note", "options", "option_summary"):
                self.assertEqual(room[field], ordinary[field])
        self.assertEqual((humid["status"], cold["temperature_hold"], dry["status"]), ("conditional", "cold", "adverse"))
        self.assertEqual(set(samples), {humid["key"]})
        states["sensor.example_humid_temperature"].attributes["sampled_at"] = 1
        self.assertEqual(during()["rooms"][1]["status"], "incomplete")
        states["sensor.example_origin_humidity"].state = "70"
        result = during()
        self.assertEqual([r["key"] for r in result["alert_airing"]["rooms"]], [origin["key"]])
        for unresolved in ([], [source, ("humidity_danger", "sensor.missing", "elsewhere")]):
            held = during(unresolved)
            self.assertTrue(all(r["status"] == "priority" and "alert_scope" not in r for r in held["rooms"]))
        for gate in ("user_paused", "co"):
            held = compare(authority=gate, alert_sources=[source])[0]
            self.assertIsNone(held["alert_airing"])
            self.assertTrue(all("alert_scope" not in r for r in held["rooms"]))

    async def test_completed_engine_alert_evidence_for_automatic_manual_and_alert_only(self):
        engine_type = importlib.import_module(PACKAGE + ".automations.engine").HIAutomationEngine
        sensor = importlib.import_module(PACKAGE + ".outdoor.sensor")
        rows, samples, compare = self.guidance_fixture()
        for entity_id, sample in samples.items():
            self.hass.states.async_set(entity_id, sample.state, sample.attributes)
        for policy in ("automatic", "selected", "manual", "alert_only"):
            with self.subTest(policy=policy):
                rh = samples["sensor.example_a_humidity"]
                self.hass.states.async_set("sensor.example_a_humidity", rh.state, rh.attributes)
                entry = SimpleNamespace(entry_id=policy, options={}, data={
                    "telemetry": rows, "target_profile": "winter", "alert_only_mode": policy == "alert_only",
                    "ventilation_guidance": {"temperature": "example_t", "humidity": "example_rh"},
                })
                if policy == "selected":
                    entry.data["zones"] = {"zone1": {"enabled": True, "rooms": ["a"], "outputs": ["fan.example_extract"]}}
                runtime = self.hass.data.setdefault("humidity_intelligence", {}).setdefault(policy, {})
                if policy == "manual":
                    runtime["hi_input_booleans"] = {"air_control_manual_override": SimpleNamespace(is_on=True)}
                engine = engine_type(self.hass, entry)
                engine.guidance_sources = tuple(sample["entity_id"] for sample in rows)
                await engine._evaluate()
                self.assertTrue(engine.guidance_decision_is_current())
                self.assertIn(("humidity_danger", "sensor.example_a_humidity", "a"), engine.guidance_alert_sources)
                def st(value, **attrs):
                    return SimpleNamespace(state=value, attributes=attrs)
                reason = runtime["runtime_display_reason"]
                if policy == "selected":
                    self.assertEqual(runtime["runtime_mode"], "alert")
                    self.assertEqual(reason["variant"], engine.guidance_alert_sources[0][0])
                states = {"mode":st(runtime["runtime_mode"]), "reason":st("Alert", display_reason=reason),
                          "co":st("off"), "manual":st("on" if policy == "manual" else "off"),
                          "enabled":st("on"), "pause":st("idle")}
                alert_only = policy == "alert_only"
                self.assertEqual(sensor.current_gate(states, alert_only=alert_only), "alert")
                witnesses = sensor._corrective_alert_sources(states, engine, alert_only)
                self.assertEqual(compare(authority="alert", alert_sources=witnesses)[0]["alert_airing"]["rooms"][0]["room"], "a")
                states["reason"] = st("Partial", display_reason={**reason, "truncated":True})
                self.assertFalse(sensor._corrective_alert_sources(states, engine, alert_only))
                # A genuine degraded-notice line cannot qualify an unrelated mode or family.
                if policy == "automatic":
                    states.update(mode=st("paused"), reason=st("Other", display_reason=reason))
                    self.assertFalse(sensor._corrective_alert_sources(states, engine, alert_only))
                self.hass.states.async_set("sensor.example_a_humidity", "50", rh.attributes)
                self.assertFalse(engine.guidance_decision_is_current())
                await engine._evaluate()
                self.assertTrue(engine.guidance_decision_is_current())
                self.assertFalse(engine.guidance_alert_sources)

    async def test_guidance_uses_inclusive_fifteen_minute_age_and_ten_minute_span(self):
        _, states, compare = self.guidance_fixture()
        self.assertEqual(compare(now=1900)[0]["qualified_rooms"], 2)
        expired, _ = compare(now=1900.000001)
        self.assertEqual(expired["cause"], "stale")
        self.assertIn("older than 15 minutes", expired["reason"])
        outside_t = states["sensor.example_outside_temperature"].attributes
        outside_h = states["sensor.example_outside_humidity"].attributes
        for channel in (outside_t, outside_h):
            channel["sampled_at"] = 400
        self.assertEqual(compare(now=1200)[0]["qualified_rooms"], 2)
        for channel in (outside_t, outside_h):
            channel["sampled_at"] = 399.999999
        unaligned, _ = compare(now=1200)
        self.assertEqual(unaligned["cause"], "alignment")
        self.assertIn("four physical sample times span more than 10 minutes", unaligned["reason"])
        outside_h["sampled_at"] = 1000
        unaligned, _ = compare(now=1200)
        self.assertEqual(unaligned["cause"], "alignment")
        self.assertIn("channel sample times span more than 10 minutes", unaligned["outdoor_evidence"])

    async def test_initial_observer_fault_retries_and_pm25_accepts_first_registry_identity(self):
        from unittest.mock import Mock, patch

        module = importlib.import_module(PACKAGE + ".outdoor.sensor")
        registry = er.async_get(self.hass)
        settings = {role: registry.async_get_or_create("sensor", "example", role).id
                    for role in ("humidity", "temperature")}
        pm_id = "sensor.example_particles"
        entry = SimpleNamespace(entry_id="sample", options={}, data={
            "telemetry":[{"sensor_type":"pm25", "entity_id":pm_id, "room":"Example"}]})
        self.hass.data[module.DOMAIN] = {entry.entry_id:{}}
        observer = module.VentilationGuidance(entry, "hi_example_guidance", settings)
        observer.hass, observer.entity_id = self.hass, "sensor.example_guidance"
        observer._active = True
        # Capturing a traceback in the runner retains this native HA instance.
        with (patch.object(observer, "async_write_ha_state") as write,
              patch.object(module._LOGGER, "exception") as notice,
              patch.object(module, "async_track_point_in_utc_time", return_value=Mock()) as schedule):
            with patch.object(observer, "_observe", side_effect=ValueError("provider unavailable")):
                observer._refresh()
            self.assertEqual(observer.native_value, "unknown")
            retry = schedule.call_args.args[1]
            delay = schedule.call_args.args[2] - module.dt_util.utcnow()
            self.assertTrue(55 < delay.total_seconds() <= 60)
            retry()
            self.assertEqual(observer.extra_state_attributes["pm25"], {"configured":True, "value":None})
            runtime = self.hass.data[module.DOMAIN][entry.entry_id]
            self.assertIn("guidance_publication", runtime)
            schedule.side_effect = [RuntimeError("timer unavailable"), Mock()]
            observer._refresh()
            self.assertEqual(observer.native_value, "unknown")
            self.assertNotIn("guidance_publication", runtime)
            self.assertNotIn("guidance_overshoot", runtime)
            self.assertEqual(notice.call_count, 2)
            schedule.side_effect = None
            schedule.call_args.args[1]()
            self.assertIn("guidance_publication", runtime)
            self.assertIn("guidance_overshoot", runtime)
            # Neither the expiry timer nor its retry can be installed. A later
            # source update must still be able to restore the publication.
            observer._attr_native_value = "conditional"
            write.reset_mock()
            schedule.reset_mock()
            schedule.side_effect = RuntimeError("timer unavailable")
            observer._refresh()
            self.assertEqual(schedule.call_count, 2)
            write.assert_called_once_with()
            self.assertEqual(observer.native_value, "unknown")
            self.assertEqual(runtime["ventilation_guidance_summary"], {"status": "unknown"})
            self.assertNotIn("guidance_publication", runtime)
            self.assertNotIn("guidance_overshoot", runtime)
            schedule.side_effect = None
            rec = registry.async_get_or_create("sensor", "example", "first", suggested_object_id="example_particles",
                                              original_device_class="pm25")
            self.assertEqual(rec.entity_id, pm_id)
            self.hass.states.async_set(pm_id, "12", {"unit_of_measurement":"µg/m³", "device_class":"pm25"})
            observer._refresh()
            self.assertIn("guidance_publication", runtime)
            self.assertEqual(observer.extra_state_attributes["pm25"]["value"], 12)
            registry.async_remove(pm_id)
            registry.async_get_or_create("sensor", "example", "other", suggested_object_id="example_particles",
                                         original_device_class="pm25")
            self.hass.states.async_set(pm_id, "15", {"unit_of_measurement":"µg/m³", "device_class":"pm25"})
            observer._refresh()
            self.assertIsNone(observer.extra_state_attributes["pm25"]["value"])
            await observer.async_will_remove_from_hass()

    async def test_guidance_history_binds_each_measure_to_verified_registry_ownership(self):
        from types import MappingProxyType
        from unittest.mock import patch
        from homeassistant.config_entries import ConfigEntry

        module = importlib.import_module(PACKAGE + ".outdoor.sensor")
        registry = er.async_get(self.hass)
        domain = "humidity_intelligence"
        entry = ConfigEntry(domain=domain, version=1, minor_version=1, title="Example", source="user",
                            unique_id=None, discovery_keys=MappingProxyType({}), subentries_data=[], data={}, options={})
        self.hass.config_entries._entries[entry.entry_id] = entry
        runtime = self.hass.data.setdefault(domain, {}).setdefault(entry.entry_id, {})
        house = {role: registry.async_get_or_create("sensor", domain, f"hi_{entry.entry_id}_house_avg_{role}",
                                                     config_entry=entry) for role in ("temperature", "humidity")}
        station = {role: registry.async_get_or_create("sensor", "example", role, original_device_class=role)
                   for role in house}
        settings = {role: record.id for role, record in station.items()}
        observer = module.VentilationGuidance(entry, "hi_example_guidance", settings)
        observer.hass, observer.entity_id = self.hass, "sensor.example_guidance"
        self.addAsyncCleanup(observer.async_will_remove_from_hass)
        def history():
            return observer.extra_state_attributes["history_sources"]

        with patch.object(observer, "async_write_ha_state"), patch.object(observer, "async_on_remove") as remove:
            await observer.async_added_to_hass()
            self.addCleanup(remove.call_args.args[0])
            for role in house:
                for scope, record in (("house", house[role]), ("outdoor", station[role])):
                    self.assertEqual(history()[role][scope], {"entity_id": record.entity_id,
                                                             "since": max(record.created_at, record.modified_at).timestamp()})
            self.assertIsNone(module._history_binding(self.hass, house["temperature"], "temperature", "another_entry"))
            self.assertIsNone(module._history_binding(self.hass, house["temperature"], "temperature", entry.entry_id,
                                                      outdoor_id=house["temperature"].id))
            self.assertIsNone(module._history_binding(self.hass, station["humidity"], "humidity", entry.entry_id,
                                                      outdoor_id=station["humidity"].entity_id))
            self.assertIn("history_sources", observer._unrecorded_attributes)
            self.assertNotIn("history_sources", runtime["ventilation_guidance_summary"])

            original = station["temperature"]
            retired = registry.async_get_or_create("sensor", "example", "retired",
                                                  suggested_object_id="example_renamed_station")
            new_id = retired.entity_id
            registry.async_remove(new_id)
            renamed = registry.async_update_entity(original.entity_id, new_entity_id=new_id)
            await self.hass.async_block_till_done()
            self.assertEqual(history()["temperature"]["outdoor"], {"entity_id": new_id, "since": renamed.modified_at.timestamp()})
            self.assertGreater(renamed.modified_at, retired.created_at)
            self.hass.states.async_set(new_id, "10", {"device_class": "pressure"})
            await self.hass.async_block_till_done()
            self.assertIsNone(history()["temperature"]["outdoor"])
            self.hass.states.async_set(new_id, "unavailable")
            await self.hass.async_block_till_done()
            self.assertEqual(history()["temperature"]["outdoor"]["entity_id"], new_id)

            registry.async_remove(new_id)
            registry.async_get_or_create("sensor", "example", "new_station", suggested_object_id="example_renamed_station",
                                         original_device_class="temperature")
            registry.async_update_entity(house["humidity"].entity_id, disabled_by=er.RegistryEntryDisabler.USER)
            await self.hass.async_block_till_done()
            self.assertIsNone(history()["temperature"]["outdoor"])
            self.assertIsNone(history()["humidity"]["house"])
            self.assertEqual(history()["humidity"]["outdoor"]["entity_id"], station["humidity"].entity_id)

    async def test_advice_requires_matching_control_evidence_and_fresh_samples(self):
        gate = importlib.import_module(PACKAGE + ".outdoor.sensor").current_gate

        def state(value, **attrs):
            return SimpleNamespace(state=value, attributes=attrs)

        def observed(mode, family, variant, code):
            reason = {"schema": "hi.reason.v1", "locale": "en", "family": family, "variant": variant,
                      "attention": "hold" if family == "manual" else "neutral", "truncated": False,
                      "headline": "Current status", "lines": [{"role": "why", "scope": "system",
                      "code": code, "truth": "observed", "text": "Current status."}]}
            return {"mode": state(mode), "reason": state("Current status", display_reason=reason), "co": state("off")}

        manual = observed("manual_override", "manual", "manual_override", "control.manual_override_active")
        manual.update(manual=state("on"), enabled=state("on"), pause=state("idle"))
        monitor = observed("normal", "normal", "alert_only_monitoring", "normal.alert_only_monitoring")
        for controls, alert_only in [(manual, False), (monitor, True)]:
            _, _, compare = self.guidance_fixture()
            authority = gate(controls, alert_only=alert_only)
            self.assertIsNone(authority)
            fresh, deadline = compare(authority=authority)
            self.assertEqual(fresh["rooms"][0]["status"], "conditional")
            self.assertEqual(compare(now=deadline, authority=authority)[0]["cause"], "stale")
            self.assertEqual(gate({**controls, "co": state("on")}, alert_only=alert_only), "co")
            for key in ("reason", "co", "mode"):
                self.assertEqual(gate({**controls, key: None}, alert_only=alert_only), "unknown")
        self.assertEqual(gate(monitor), "unknown")
        self.assertEqual(gate(manual, alert_only=True), "priority")
        for key, value in (("manual", "off"), ("enabled", "off"), ("pause", "active")):
            self.assertEqual(gate({**manual, key: state(value)}), "priority")
        manual["reason"].attributes["display_reason"]["lines"].append({
            "role": "notice", "scope": "safety", "code": "alert.manual_observation",
            "truth": "observed", "text": "Humidity danger."})
        self.assertEqual(gate(manual), "alert")
        monitor["reason"].attributes["display_reason"]["truncated"] = True
        self.assertEqual(gate(monitor, alert_only=True), "unknown")
        self.assertEqual(gate(observed("alert", "alert", "humidity_danger", "alert.selected"),
                              alert_only=True), "alert")

    async def test_mechanical_lanes_and_airing_advice_share_the_native_decision(self):
        module = importlib.import_module(PACKAGE + ".outdoor.sensor")
        engine_type = importlib.import_module(PACKAGE + ".automations.engine").HIAutomationEngine
        present = importlib.import_module(PACKAGE + ".helpers.reason_presentation").build_display_reason
        engine = engine_type(self.hass, SimpleNamespace(entry_id="example", data={}, options={}))
        def state(value, **attrs):
            return SimpleNamespace(state=value, attributes=attrs)
        controls = dict(co=state("off"), enabled=state("on"), manual=state("off"), pause=state("idle"))
        _, _, compare = self.guidance_fixture()
        for mode, zone, aq in (("cooking", "zone1", []), ("bathroom", "zone2", []),
                               ("air_quality", None, [{"trigger_active": True}]),
                               ("air_quality", None, [{"trigger_active": False}])):
            with self.subTest(mode=mode, zone=zone, aq=aq):
                reason = present(engine._runtime_display_facts(runtime_mode=mode, alert_details=[],
                    zone_detail={"zone_key": zone} if zone else None, aq_details=aq, humidifier_details=[]))
                native = {**controls, "mode": state(mode), "reason": state(reason["headline"], display_reason=reason)}
                gate = module.current_gate(native)
                self.assertIsNone(gate)
                result, expiry = compare(authority=gate)
                self.assertEqual(result["rooms"][0]["status"], "conditional")
                self.assertEqual(compare(now=expiry, authority=gate)[0]["cause"], "stale")
                self.assertEqual(module.current_gate({**native, "pause": state("active")}), "priority")
                self.assertEqual(module.current_gate({**native, "co": state("on")}), "co")
                self.assertEqual(module.current_gate(native, alert_only=True), "priority")
                mismatch = {**reason, "variant": "zone2" if zone == "zone1" else "unknown_variant"}
                self.assertEqual(module.current_gate({**native, "reason": state("Mismatch", display_reason=mismatch)}), "priority")
                degraded = {**reason, "lines": [*reason["lines"], {"role":"notice", "scope":"safety",
                    "code":"alert.degraded_candidate_not_selected", "truth":"unmapped", "text":"Active alert."}]}
                self.assertEqual(module.current_gate({**native, "reason": state("Alert", display_reason=degraded)}), "alert")

    async def test_logo_compares_included_rooms_and_preserves_house_conclusion(self):
        logo = importlib.import_module(PACKAGE + ".outdoor.model").logo_presentation
        _, states, compare = self.guidance_fixture((("a", 21, 70), ("b", 14, 50), ("c", 21, 35)))
        mixed, _ = compare()
        self.assertEqual(mixed["status"], "mixed")
        self.assertEqual((logo(mixed)["logo_tone"], logo(mixed)["logo_headline"], logo(mixed)["logo_detail"]),
                         ("grey", "Advice varies by room", "Venting may help a"))
        excluded = [mixed["rooms"][0]["key"]]
        partial, _ = compare(excluded=excluded)
        self.assertEqual((partial["status"], logo(partial)["logo_tone"], logo(partial)["logo_detail"]),
                         ("incomplete", "grey", "Hold off · c"))
        states["sensor.example_a_humidity"].state = "35"
        states["sensor.example_b_humidity"].attributes["sampled_at"] = 1
        partial, _ = compare()
        self.assertEqual((partial["cause"], logo(partial)["logo_tone"], logo(partial)["logo_detail"]),
                         ("stale", "rust", "2 rooms"))
        stale = next(row for row in partial["rooms"] if row["display_name"] == "b")
        self.assertEqual(stale["airing_note"], "Humidity out of date")
        self.assertIsNone(stale["indoor"])
        self.assertEqual(stale["observed_indoor"], [14, 50])
        states["sensor.example_b_humidity"].attributes["sampled_at"] = 1000
        states["sensor.example_b_humidity"].state = "35"
        states["sensor.example_b_temperature"].state = "21"
        all_rust, _ = compare()
        self.assertEqual((all_rust["status"], logo(all_rust)["logo_tone"]), ("adverse", "rust"))
        self.assertEqual((logo(all_rust)["logo_headline"], logo(all_rust)["logo_detail"]),
                         ("Hold off on venting", "3 rooms"))
        self.assertEqual(all_rust["rooms"][0]["airing_note"], "Could get even drier")
        missing_house = {**all_rust, "whole_house_qualified": False, "status": "incomplete", "cause":"unavailable"}
        self.assertEqual(logo(missing_house)["logo_detail"], "3 rooms")
        states["sensor.example_outside_humidity"].attributes["sampled_at"] = 1
        for gate, tone in ((None, "grey"), ("priority", "grey"), ("unknown", "grey"), ("alert", "red"), ("co", "red")):
            result, _ = compare(authority=gate)
            self.assertEqual(logo(result)["logo_tone"], tone)
            if gate == "alert":
                self.assertEqual((result["status"], result["cause"]), ("priority", "alert"))
                self.assertTrue(all(row["status"] == "priority" for row in result["rooms"]))

    async def test_closing_reason_uses_the_open_contacts_own_room_comparison(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        response = importlib.import_module(PACKAGE + ".outdoor.response").WindowResponse()
        self.assertEqual(model._closing_name("The Front Door"), "the front door")
        self.assertEqual(model._closing_name("Bathroom Window"), "the bathroom window")
        self.assertEqual(model._closing_name("Robin’s West Window"), "Robin’s west window")
        rooms = (("Studio", 22, 46), ("Loft", 22, 65))
        _, states, compare = self.guidance_fixture(rooms, outside=(22, 30))
        keys = {row["display_name"]: row["key"] for row in compare()[0]["rooms"]}
        window = {"kind":"window", "name":"Studio window", "position":"open_confirmed"}
        door = {"kind":"door", "name":"Patio door", "position":"open_confirmed"}
        contacts = {keys["Studio"]: [window], keys["Loft"]: [door]}

        def face():
            data, _ = compare(room_openings=contacts, temperature_band=(20, 24))
            for row in data["rooms"]:
                row["openings"] = contacts[row["key"]]
            response.update(data, {}, 1001)
            logo = model.logo_presentation(data)
            return logo["logo_headline"], logo["logo_detail"]

        self.assertEqual(face(), ("Consider closing the Studio window", "Venting could dry the room further"))
        states["sensor.example_outside_humidity"].state = "80"
        self.assertEqual(face(), ("Consider closing the patio door", "Venting could raise humidity further · Loft"))
        states["sensor.example_Studio_humidity"].state = "55"
        headline, detail = face()
        self.assertIn("the Studio window", headline)
        self.assertIn("the patio door", headline)
        self.assertIn("Studio · Venting could push humidity above target", detail)
        self.assertIn("Loft · Venting could raise humidity further", detail)
        contacts[keys["Studio"]][0] = dict(window, name="Patio door", kind="door")
        headline, detail = face()
        self.assertEqual(headline, "Consider closing 2 openings")
        self.assertIn("Loft · Venting could raise humidity further (Patio door)", detail)
        contacts[keys["Loft"]][0] = dict(door, position="unavailable")
        contacts[keys["Studio"]].append(dict(window, name="Side window"))
        self.assertEqual(face(), ("Consider closing the patio door and the side window",
                                  "Venting could push humidity above target · Studio"))
        contacts[keys["Studio"]].append(dict(door, name="Front door"))
        self.assertEqual(face(), ("Consider closing 3 openings",
                                  "Venting could push humidity above target · Studio (Patio door, Side window, Front door)"))
        states["sensor.example_outside_humidity"].attributes["sampled_at"] = 1
        self.assertNotIn("Consider closing", face()[0])

    async def test_dominant_room_logo_scopes_temperature_holds_and_open_contacts(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        response = importlib.import_module(PACKAGE + ".outdoor.response").WindowResponse()
        rooms = tuple((f"room{i}", 20.5, 65) for i in range(8)) + (("study", 21, 55),)
        _, states, compare = self.guidance_fixture(rooms, outside=(16, 70))

        def snapshot(**options):
            data, _ = compare(temperature_band=(20, 22), representative=False, **options)
            self.assertFalse(data["whole_house_qualified"])
            return data

        def face(data):
            logo = model.logo_presentation(data)
            return logo["logo_tone"], logo["logo_headline"], logo["logo_detail"]

        data = snapshot()
        self.assertEqual(data["status"], "incomplete")
        self.assertEqual(face(data), ("rust", "Cold limits venting", "8 of 9 rooms above target"))
        self.assertEqual({r.get("temperature_hold") for r in data["rooms"]}, {"cold", None})
        self.assertNotIn("logo_thermal_detail", model.logo_presentation(data))  # Venting is held at 0.5 °C.
        data["rooms"].reverse()
        self.assertEqual(face(data), ("rust", "Cold limits venting", "8 of 9 rooms above target"))

        third = next(row for row in data["rooms"] if not row.get("temperature_hold"))
        third.update(humidity_position="high", status="uncertain")
        self.assertEqual(face(data), ("rust", "Cold limits venting",
                                     "8 of 9 rooms affected · 9 of 9 rooms above target"))

        states["sensor.example_study_humidity"].state = "65"
        data = snapshot()
        self.assertEqual(face(data), ("rust", "Cold limits venting", "Venting may help study"))
        row = data["rooms"][0]
        row["openings"] = [
            {"name": "Garden door", "kind": "door", "position": "open_confirmed"},
            {"name": "Side window", "kind": "window", "position": "unavailable"},
        ]
        response.update(data, {}, 1001)
        self.assertEqual(face(data), ("rust", "Consider closing the garden door", "Outdoor air is too cold · room0"))
        self.assertNotIn("logo_thermal_detail", model.logo_presentation(data))
        self.assertEqual(row["window_action"], "consider_closing")
        for gate, expected in (("alert", "red"), ("co", "red"), ("user_paused", "purple"), ("unknown", "grey")):
            gated = snapshot(authority=gate)
            self.assertEqual(face(gated)[0], expected)

        # The same held count can have several causes. Name a thermal cause only
        # when that specific hold covers an absolute majority of the included rooms.
        states["sensor.example_study_humidity"].state = "55"
        for i in range(3):
            states[f"sensor.example_room{i}_temperature"].state = "23"
            states[f"sensor.example_room{i}_humidity"].state = "50"
        self.assertEqual(face(snapshot()), ("rust", "Cold limits venting", "5 of 9 rooms"))
        states["sensor.example_room3_temperature"].state = "23"
        states["sensor.example_room3_humidity"].state = "50"
        states["sensor.example_study_humidity"].state = "65"
        self.assertEqual(face(snapshot()), ("rust", "Hold off on venting", "Venting may help study"))
        for i in range(8):
            states[f"sensor.example_room{i}_temperature"].state = "22"
            states[f"sensor.example_room{i}_humidity"].state = "65"
        states["sensor.example_outside_temperature"].state = "26"
        states["sensor.example_outside_humidity"].state = "40"
        data = snapshot()
        self.assertEqual(face(data)[1], "Heat limits venting")
        self.assertNotIn("logo_thermal_detail", model.logo_presentation(data))  # Cooling would increase high RH.

    async def test_thermal_logo_scopes_in_band_fit_partial_and_unqualified_rooms(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        for temp, humid_fit, humid_closer, outside, side, action in (
                (20.4, 65, 67, (16, 70), "cold", "Warming"),
                (22, 46, 40, (25.5, 46), "hot", "Cooling")):
            with self.subTest(side=side):
                rooms = (("first", temp, humid_fit), ("second", temp, humid_closer), ("third", 21, 55))
                _, states, compare = self.guidance_fixture(rooms, outside=outside)

                def read(**kwargs):
                    result, _ = compare(temperature_band=(20, 22), representative=False, **kwargs)
                    return model.logo_presentation(result), result["rooms"]

                logo, rows = read()
                self.assertEqual([r.get("thermal_outcome") for r in rows], ["fit", "closer", None])
                self.assertEqual(logo["logo_thermal_detail"], f"{action} could bring humidity into range in 1 room and closer in 1 more")
                states["sensor.example_first_humidity"].state = str(humid_closer)
                self.assertEqual(read()[0]["logo_thermal_detail"], f"{action} could bring humidity closer to target in 2 rooms")
                for gate in ("co", "alert", "user_paused", "priority", "unknown"):
                    self.assertNotIn("logo_thermal_detail", read(authority=gate)[0])
                states["sensor.example_second_humidity"].attributes["sampled_at"] = 1
                self.assertNotIn("logo_thermal_detail", read()[0])  # One hold among three included rooms.
                states["sensor.example_outside_humidity"].attributes["sampled_at"] = 1
                logo, rows = read()
                self.assertTrue(rows[0]["options"]["warming"])
                self.assertFalse(any("thermal_outcome" in row for row in rows))
                self.assertNotIn("logo_thermal_detail", logo)

    async def test_thermal_logo_requires_proximity_to_the_relevant_comfort_limit(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        for side, humidity, outside, option, readings in (
                ("cold", 65, (16, 70), "warming", [
                    ("19.6999", False), ("19.7", True), ("20.1", True), ("20.5", True), ("20.5001", False)]),
                ("hot", 46, (26, 46), "cooling", [
                    ("21.7999", False), ("21.8", True), ("22.1", True), ("22.4", True), ("22.4001", False)])):
            _, states, compare = self.guidance_fixture((("one", 21, humidity),), outside=outside)
            sensor = states["sensor.example_one_temperature"]
            for celsius, eligible in readings:
                for unit in ("°C", "°F"):
                    with self.subTest(celsius=celsius, unit=unit):
                        sensor.state = celsius if unit == "°C" else str(Decimal(celsius) * Decimal("1.8") + 32)
                        sensor.attributes["unit_of_measurement"] = unit
                        result, _ = compare(temperature_band=(20.1, 22.1))
                        room, = result["rooms"]
                        self.assertEqual(room["temperature_hold"], side)
                        self.assertIn(option.capitalize(), room["option_summary"])
                        self.assertEqual("logo_thermal_detail" in model.logo_presentation(result), eligible)

    async def test_thermal_logo_omits_unchanged_or_subprecision_humidity(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        rooms = (("east", 22, 46), ("west", 22, 0), ("south", 22, 0.1))
        _, _, compare = self.guidance_fixture(rooms, outside=(25.5, 46))
        result, _ = compare(temperature_band=(20, 22))
        logo = model.logo_presentation(result)
        self.assertEqual(logo["logo_headline"], "Heat limits venting")
        self.assertEqual(logo["logo_thermal_detail"], "Cooling could bring humidity into range in east")
        for row in result["rooms"][1:]:
            self.assertEqual(row["temperature_hold"], "hot")
            self.assertNotIn("thermal_outcome", row)
            self.assertIn("no change at this precision", row["options"]["cooling"])

    async def test_logo_scopes_minority_escalations_and_majority_openings(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        response = importlib.import_module(PACKAGE + ".outdoor.response")
        rooms = (("east", 20.4, 65), ("west", 20.4, 65), ("study", 21, 65))
        _, states, compare = self.guidance_fixture(rooms, outside=(16, 70))
        for kind, detail in (("window", "Another window · study"), ("door", "Window advised · study")):
            observer = response.WindowResponse()
            for now in (1000, 1600, 2200, 2800):
                for state in states.values():
                    state.attributes["sampled_at"] = now
                samples = {}
                data, _ = compare(now, temperature_band=(20, 22), response_samples=samples)
                row = data["rooms"][-1]
                row["openings"] = [{"name": "First", "kind": kind, "position": "open_confirmed"},
                                   {"name": "Second", "kind": "window", "position": "closed"}]
                observer.update(data, samples, now)
            self.assertEqual(row["window_action"], "open_another")
            self.assertEqual(model.logo_presentation(data), {
                "logo_tone": "rust", "logo_headline": "Cold limits venting", "logo_detail": detail,
                "logo_thermal_detail": "Warming could bring humidity into range in 2 rooms"})

        for name in ("east", "west"):
            states[f"sensor.example_{name}_temperature"].state = "21"
        data, _ = compare(2800, temperature_band=(20, 22))
        for row in data["rooms"][:2]:
            row["openings"] = [{"name": "Window", "kind": "window", "position": "open_confirmed"}]
        response.WindowResponse().update(data, {}, 2800)
        self.assertEqual(model.logo_presentation(data), {
            "logo_tone": "teal", "logo_headline": "Windows open", "logo_detail": "Venting may help study"})

    async def test_uncertain_majority_and_missing_temperature_target_retain_their_causes(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        rooms = tuple((f"room{i}", 21, 65) for i in range(8)) + (("study", 21, 72),)
        _, states, compare = self.guidance_fixture(rooms, outside=(21, 65))
        for stamp in (1000, 1):
            states["sensor.example_room0_humidity"].attributes["sampled_at"] = stamp
            data, _ = compare()
            self.assertEqual(data["qualified_rooms"], 9 if stamp == 1000 else 8)
            self.assertEqual(model.logo_presentation(data), {
                "logo_tone": "grey", "logo_headline": "No clear venting benefit",
                "logo_detail": "Venting may help study"})
        states["sensor.example_outside_temperature"].state = "16"
        states["sensor.example_outside_humidity"].state = "70"
        states["sensor.example_study_temperature"].state = "17"
        data, _ = compare(temperature_band=None)
        self.assertEqual(sum(row.get("temperature_target_needed") is True for row in data["rooms"]), 7)
        self.assertEqual(model.logo_presentation(data), {
            "logo_tone": "grey", "logo_headline": "Check temperature target",
            "logo_detail": "Venting may help study"})

    async def test_uncounted_rooms_keep_the_majority_denominator_and_specific_missing_reason(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        rooms = (("one", 21, 65), ("two", 21, 65), ("three", 21, 65), ("four", 21, 65))
        _, states, compare = self.guidance_fixture(rooms, outside=(21, 55))
        for name in ("three", "four"):
            states[f"sensor.example_{name}_humidity"].attributes["sampled_at"] = 1
        data, _ = compare()
        self.assertEqual(model.logo_presentation(data), {
            "logo_tone": "grey", "logo_headline": "Limited room coverage", "logo_detail": "Venting may help 2 rooms"})
        states["sensor.example_outside_humidity"].attributes["sampled_at"] = 1
        data, _ = compare()
        self.assertEqual(data["qualified_rooms"], 0)
        self.assertEqual(model.logo_presentation(data)["logo_headline"], "Waiting for fresh readings")

    async def test_presence_equipment_hold_permits_only_checked_window_guidance(self):
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        from types import MappingProxyType
        from unittest.mock import AsyncMock, patch
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.util import dt as dt_util

        guidance = importlib.import_module(PACKAGE + ".outdoor.sensor")
        engine_type = importlib.import_module(PACKAGE + ".automations.engine").HIAutomationEngine
        registry = er.async_get(self.hass)
        now = dt_util.utcnow().timestamp()
        settings = {"representative": True, "indoor_registry_ids": {}}
        telemetry = []
        for place, humidity in (("inside", 62), ("outside", 42)):
            for role, value, unit in (("temperature", 21, "°C"), ("humidity", humidity, "%")):
                record = registry.async_get_or_create("sensor", "example", place + role, original_device_class=role)
                self.hass.states.async_set(record.entity_id, str(value), {
                    "device_class": role, "unit_of_measurement": unit, "sample_exposure": place, "sampled_at": now,
                })
                if place == "outside":
                    settings[role] = record.id
                else:
                    telemetry.append({"room": "Example", "sensor_type": role, "entity_id": record.entity_id})
                    settings["indoor_registry_ids"][record.entity_id] = record.id
        source = "binary_sensor.example_presence"
        self.hass.states.async_set(source, "off")
        entry = ConfigEntry(
            domain=guidance.DOMAIN, version=1, minor_version=1, title="Example", source="user", unique_id=None,
            discovery_keys=MappingProxyType({}), subentries_data=[], options={},
            data={"telemetry": telemetry, "target_profile": "winter", "ventilation_guidance": settings,
                  "presence_gate": {"enabled": True, "entities": [source],
                                    "present_states": ["on"], "away_states": ["off"]}},
        )
        self.hass.config_entries._entries[entry.entry_id] = entry
        runtime = self.hass.data.setdefault(guidance.DOMAIN, {}).setdefault(entry.entry_id, {})
        engine = runtime["automation_engine"] = engine_type(self.hass, entry)
        engine.guidance_sources = tuple(engine._evaluation_sources())
        native = {}
        for key, (domain, suffix) in guidance.NATIVE.items():
            native[key] = registry.async_get_or_create(
                domain, guidance.DOMAIN, f"hi_{entry.entry_id}_{suffix}", config_entry=entry
            ).entity_id
        for key, value in dict(enabled="on", manual="off", pause="idle", co="off").items():
            self.hass.states.async_set(native[key], value)
        for key, value, unit in (("house_t", "21", "°C"), ("house_h", "62", "%")):
            self.hass.states.async_set(native[key], value, {"unit_of_measurement": unit})
        observer = guidance.VentilationGuidance(entry, "example_guidance", settings)
        observer.hass, observer.entity_id = self.hass, "sensor.example_guidance"
        self.addAsyncCleanup(observer.async_will_remove_from_hass)

        async def evaluate():
            await engine._evaluate()
            self.assertEqual(runtime["runtime_mode"], "global_gate")
            self.hass.states.async_set(native["mode"], runtime["runtime_mode"])
            self.hass.states.async_set(native["reason"], "Held", {"display_reason": runtime["runtime_display_reason"]})
            await self.hass.async_block_till_done()

        with (patch.object(observer, "async_write_ha_state"),
              patch.object(observer, "async_on_remove", side_effect=self.addCleanup),
              patch.object(engine, "_handle_alerts", new_callable=AsyncMock) as lower_lane,
              patch.object(engine, "_return_to_normal", wraps=engine._return_to_normal) as reset,
              patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as writes):
            await evaluate()
            self.assertEqual(runtime["runtime_display_reason"]["variant"], "presence_away")
            reset.assert_awaited_once()
            await observer.async_added_to_hass()
            def room_status():
                return observer.extra_state_attributes["rooms"][0]["status"]
            self.assertEqual(room_status(), "conditional", observer.extra_state_attributes["rooms"][0]["reason"])
            self.assertNotIn("presence", str(observer.extra_state_attributes).lower())
            reset.reset_mock()
            engine.time_gate = {"outside_action": "no_action"}
            await evaluate()
            reset.assert_not_awaited()
            self.assertEqual(room_status(), "conditional")
            self.assertIn("gate.no_output_change", str(runtime["runtime_display_reason"]))
            # One healthy pair can keep the house averages available while a
            # second configured pair cannot be checked for built-in risks.
            extra = [{"room": "Other", "sensor_type": kind, "entity_id": f"sensor.other_{kind}"}
                     for kind in ("temperature", "humidity")]
            self.hass.states.async_set("sensor.other_temperature", "21", {"unit_of_measurement": "°C"})
            with patch.object(engine, "telemetry", [*telemetry, *extra]):
                self.hass.states.async_set("sensor.other_humidity", "unavailable")
                await evaluate()
                self.assertNotIn("window_comparison_until", runtime["completed_control"])
                self.assertEqual(room_status(), "priority")
                self.hass.states.async_set("sensor.other_humidity", "50", {"unit_of_measurement": "%"})
                await evaluate()
                self.assertEqual(room_status(), "conditional")
            inside = telemetry[1]["entity_id"]
            attrs = dict(self.hass.states.get(inside).attributes)
            for unsafe in ("91", "unavailable"):
                self.hass.states.async_set(inside, unsafe, attrs)
                await evaluate()
                self.assertEqual(room_status(), "priority")
            for humidity in ("91", "62"):
                self.hass.states.async_set(inside, humidity, attrs)
                with patch.object(engine, "alert_handling_enabled", False):
                    await evaluate()
                    self.assertEqual(room_status(), "priority")
            await evaluate()
            self.assertEqual(room_status(), "conditional")
            self.hass.states.async_set(source, "off", {"assumed_state": True})
            await self.hass.async_block_till_done()
            self.assertNotEqual(room_status(), "conditional")
            await evaluate()
            self.assertEqual(room_status(), "priority")
            self.hass.states.async_set(source, "unavailable")
            await evaluate()
            self.assertEqual(runtime["runtime_display_reason"]["variant"], "presence_unavailable")
            self.assertEqual(room_status(), "priority")
            self.hass.states.async_set(source, "off")
            for method in ("_configured_alert_details", "_inferred_alert_details"):
                with patch.object(engine, method, return_value=[{"trigger_type": "humidity_danger"}]):
                    await evaluate()
                    self.assertEqual(room_status(), "priority")
            with patch.object(engine, "_configured_alert_details", side_effect=RuntimeError):
                await evaluate()
                self.assertEqual(room_status(), "priority")
            await evaluate()
            self.assertEqual(room_status(), "conditional")
            for key, blocked, clear in (("pause", "active", "idle"), ("enabled", "off", "on"),
                                       ("manual", "on", "off"), ("co", "on", "off")):
                self.hass.states.async_set(native[key], blocked)
                await self.hass.async_block_till_done()
                self.assertNotEqual(room_status(), "conditional")
                self.hass.states.async_set(native[key], clear)
                await self.hass.async_block_till_done()
            self.assertEqual(room_status(), "conditional")
            states = {key: self.hass.states.get(eid) for key, eid in native.items()}
            for start, end in (("08:00", 17), ("22:00", 6), ("22:00", 0)):
                engine.time_gate = {"enabled": True, "start": start, "end": f"{end:02d}:00",
                                    "outside_action": "safe_state"}
                boundary = dt_util.now().replace(hour=end, minute=0, second=0, microsecond=0)
                with patch.object(dt_util, "now", return_value=boundary - timedelta(seconds=1)):
                    deadline = engine._presence_window_deadline(engine._gate_evaluation(), 62)
                    self.assertEqual(deadline, boundary.timestamp())
                    cycle = {**runtime["completed_control"], "window_comparison_until": deadline}
                    self.assertIsNone(guidance.current_gate(states, completed=cycle))
                with patch.object(dt_util, "now", return_value=boundary + timedelta(seconds=1)):
                    self.assertEqual(guidance.current_gate(states, completed=cycle), "priority")
                    self.assertIsNone(engine._presence_window_deadline(engine._gate_evaluation(), 62))
            london = ZoneInfo("Europe/London")
            for local, start, end in (
                (datetime(2027, 3, 28, 0, 59, 59, tzinfo=london), "22:00", "01:30"),
                (datetime(2027, 10, 31, 1, 59, 59, tzinfo=london), "01:15", "03:00"),
            ):
                engine.time_gate.update(start=start, end=end)
                with patch.object(dt_util, "now", return_value=local):
                    hold = engine._gate_evaluation()
                    self.assertEqual(hold.presentation_variant, "presence_away")
                    self.assertIsNone(engine._presence_window_deadline(hold, 62))
                later = datetime.fromtimestamp(local.timestamp() + 2, london)
                with patch.object(dt_util, "now", return_value=later):
                    self.assertEqual(engine._gate_evaluation().presentation_variant, "time_outside_window")
            runtime["completed_control"]["expires"] = 0
            observer._refresh()
            self.assertEqual(room_status(), "priority")
            lower_lane.assert_not_awaited()
            writes.assert_not_awaited()

    async def test_window_advice_waits_for_the_engine_to_cover_each_changed_input(self):
        engine_type = importlib.import_module(PACKAGE + ".automations.engine").HIAutomationEngine
        rh = "sensor.example_room_rh"
        co = "sensor.example_room_co"
        entry = SimpleNamespace(entry_id="example", options={}, data={
            "ventilation_guidance": {"temperature": "example_t", "humidity": "example_rh"},
            "telemetry": [{"entity_id": rh, "sensor_type": "humidity", "room": "Room"},
                          {"entity_id": co, "sensor_type": "co", "room": "Room"}],
        })
        self.hass.states.async_set(rh, "55", {"unit_of_measurement": "%"})
        self.hass.states.async_set(co, "0", {"unit_of_measurement": "ppm"})
        engine = engine_type(self.hass, entry)
        notifications = []
        runtime = self.hass.data.setdefault("humidity_intelligence", {}).setdefault(entry.entry_id, {})
        runtime["ventilation_guidance_evaluated"] = lambda: notifications.append(engine.guidance_decision_is_current())
        await engine.async_start()
        self.addAsyncCleanup(engine.async_stop)
        await self.hass.async_block_till_done()
        self.assertEqual(notifications, [True])
        original_reason = runtime["runtime_display_reason"]

        async with engine._get_evaluate_lock():
            self.hass.states.async_set(rh, "55", {"unit_of_measurement": "%", "sampled_at": 123})
            self.assertTrue(engine.guidance_decision_is_current())
            self.hass.states.async_set(rh, "56", {"unit_of_measurement": "%"})
            await self.hass.async_block_till_done()
            self.assertEqual(engine.guidance_decision_status(), "pending")
        await engine.async_request_evaluate()
        await self.hass.async_block_till_done()
        self.assertEqual(runtime["runtime_display_reason"], original_reason)
        self.assertEqual(notifications, [True, True])

        async with engine._get_evaluate_lock():
            self.hass.states.async_set(co, "20", {"unit_of_measurement": "ppm"})
            await self.hass.async_block_till_done()
            self.assertFalse(engine.guidance_decision_is_current())
        await engine.async_request_evaluate()
        await self.hass.async_block_till_done()
        self.assertEqual(runtime["runtime_mode"], "co_emergency")
        self.assertTrue(engine.guidance_decision_is_current())

    async def test_guidance_room_evidence_and_independent_co_priority(self):
        gate = importlib.import_module(PACKAGE + ".outdoor.sensor").current_gate
        _, states, compare = self.guidance_fixture()
        snapshot, expiry = compare()
        self.assertEqual(snapshot["status"], "mixed")
        self.assertEqual([r["status"] for r in snapshot["rooms"]], ["conditional", "adverse"])
        self.assertGreater(expiry, 1900)
        self.assertEqual(compare(now=expiry)[0]["qualified_rooms"], 0)
        # Independent native witnesses must win even with missing station and mode.
        for observed, expected in [({"manual": SimpleNamespace(state="on", attributes={})}, "unknown"),
                                   ({"reason": SimpleNamespace(state="active", attributes={"display_reason": {
                                       "schema": "hi.reason.v1", "family": "co_emergency"}})}, "co")]:
            deltas, _ = compare(authority=gate(observed))
            self.assertEqual(deltas["status"], expected)
            self.assertTrue(all(r["status"] == expected for r in deltas["rooms"]))
        # Moister outdoor air can move a dry room toward its target.
        states["sensor.example_outside_temperature"].state = "21"
        states["sensor.example_outside_humidity"].state = "50"
        self.assertEqual(compare()[0]["rooms"][1]["status"], "conditional")
        states["sensor.example_outside_temperature"].state = "5"
        states["sensor.example_outside_humidity"].state = "90"
        attrs = states["sensor.example_a_temperature"].attributes
        for field, value in [("sampled_at", None), ("sampled_at", 10**350),
                             ("sample_exposure", "wrong exposure"), ("unit_of_measurement", "K")]:
            with self.subTest(field=field, value=value):
                old = attrs[field]
                attrs[field] = value
                snapshot, _ = compare()
                self.assertEqual((snapshot["status"], snapshot["qualified_rooms"]), ("incomplete", 1))
                self.assertEqual(snapshot["rooms"][1]["status"], "adverse")
                attrs[field] = old

    async def test_identical_displayed_moisture_gives_no_open_window_prompt(self):
        _, states, compare = self.guidance_fixture(rooms=(("a", 21, 70),))
        states["sensor.example_outside_temperature"].state = "21"
        states["sensor.example_outside_humidity"].state = "69.99"
        for state in states.values():
            state.attributes["sample_uncertainty"] = 10**350
        result, _ = compare()
        room = result["rooms"][0]
        self.assertEqual((result["qualified_rooms"], room["direction"], room["status"]), (1, "overlap", "uncertain"))
        self.assertEqual(room["equivalent"], [70, 70])
        states["sensor.example_a_humidity"].state = "35.05"
        states["sensor.example_outside_humidity"].state = "35.051"
        room = compare()[0]["rooms"][0]
        self.assertEqual((room["equivalent"], room["direction"], room["status"]), ([35.1, 35.1], "overlap", "uncertain"))
        self.assertIn("about 35.1% RH", room["comparison"])

    async def test_in_range_dry_warning_uses_room_proximity_and_incoming_air(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        _, states, compare = self.guidance_fixture((("example", 21, 52),), outside=(21, 40))
        for current, incoming, note, tone in [
            (48, 40, "Could get even drier", "rust"),
            (49, 40, "Could get too dry", "rust"),
            (52, 40, "Could get too dry", "rust"),
            (52.1, 40, "Already in target", "blue"),
            (55, 40, "Already in target", "blue"),
            (52, 49, "Already in target", "blue"),
            (52, 48.99, "Already in target", "blue"),
            (52, 50, "Already in target", "blue"),
            (65, 40, "May bring down humidity", "gold"),
            (48, 55, "May bring up humidity", "gold"),
            (55, 70, "Could get too damp", "rust"),
        ]:
            with self.subTest(current=current, incoming=incoming):
                states["sensor.example_example_humidity"].state = str(current)
                states["sensor.example_outside_humidity"].state = str(incoming)
                result, _ = compare()
                row, = result["rooms"]
                self.assertEqual(row["equivalent"], [round(incoming, 1)] * 2)
                self.assertEqual(row["airing_note"], note)
                self.assertEqual(model.logo_presentation(result)["logo_tone"], tone)

    async def test_cold_outdoors_holds_ordinary_advice_and_exempts_confirmed_alert_rooms(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        _, states, compare = self.guidance_fixture((("cool", 19.5, 70), ("warm", 20, 70)), outside=(15, 45))
        sources = [("humidity_danger", f"sensor.example_{name}_humidity", name) for name in ("cool", "warm")]
        def snapshot(**kwargs):
            return compare(temperature_band=(19, 22), **kwargs)[0]

        mixed = snapshot()
        cool, warm = mixed["rooms"]
        self.assertEqual((mixed["qualified_rooms"], mixed["status"], cool["status"], warm["status"]),
                         (2, "mixed", "adverse", "conditional"))
        self.assertEqual((cool["direction"], cool["airing_note"]), ("lower", "Outdoor air is too cold"))
        self.assertIn("3 °C colder", cool["options"]["airing"])
        self.assertEqual(model.logo_presentation(mixed)["logo_detail"], "Venting may help warm")
        alert = snapshot(authority="alert", alert_sources=sources)
        self.assertEqual([r["room"] for r in alert["alert_airing"]["rooms"]], ["cool", "warm"])
        self.assertEqual(alert["rooms"][0]["airing_note"], "Venting briefly may help")
        self.assertIn("This could cool the room.", alert["alert_airing"]["rooms"][0]["text"])
        self.assertIn("Recheck temperature and humidity", alert["alert_airing"]["rooms"][0]["text"])
        self.assertIn("Recheck humidity", alert["alert_airing"]["rooms"][1]["text"])
        self.assertEqual(model.logo_presentation(alert)["logo_tone"], "red")

        states["sensor.example_warm_temperature"].state = "15"
        same_as_outdoors = snapshot()
        self.assertEqual(model.logo_presentation(same_as_outdoors)["logo_detail"], "Venting may help warm")
        states["sensor.example_warm_temperature"].state = "19"
        held = snapshot()
        self.assertTrue(held["whole_house_qualified"])
        self.assertEqual((held["status"], model.logo_presentation(held)["logo_tone"]), ("adverse", "rust"))
        self.assertIn("3 °C colder", held["house_note"])
        self.assertIn("19 °C minimum", held["house_note"])
        one_alert = snapshot(authority="alert", alert_sources=sources[:1])
        self.assertEqual([r["room"] for r in one_alert["alert_airing"]["rooms"]], ["cool"])
        self.assertEqual(one_alert["rooms"][1]["airing_note"], "Outdoor air is too cold")
        cool_rh = states["sensor.example_cool_humidity"]
        cool_rh.attributes["sampled_at"] = 399  # Fresh, but 601 seconds apart.
        self.assertIsNone(snapshot(authority="alert", alert_sources=sources[:1])["alert_airing"])
        cool_rh.attributes["sampled_at"] = 1000
        cool_rh.state = "35"  # Outdoor drying would take this room further below its humidity target.
        self.assertIsNone(snapshot(authority="alert", alert_sources=sources[:1])["alert_airing"])
        cool_rh.state = "70"
        self.assertIsNone(snapshot(authority="alert", alert_sources=sources, now=1901)["alert_airing"])
        for higher_gate in ("co", "user_paused"):
            self.assertIsNone(snapshot(authority=higher_gate, alert_sources=sources)["alert_airing"])
        self.assertIsNone(snapshot(authority="alert", alert_sources=[])["alert_airing"])
        self.assertEqual(snapshot(now=1901)["cause"], "stale")
        no_target = compare(temperature_band=None)[0]
        self.assertEqual(no_target["rooms"][0]["status"], "uncertain")
        self.assertEqual(no_target["rooms"][0]["caption"], "Temperature target unavailable")
        self.assertEqual(no_target["caption"], no_target["rooms"][0]["caption"])
        self.assertEqual(no_target["face_headline"], "Check temperature target")

        outside = states["sensor.example_outside_temperature"]
        for value, unit, expected in [(16.5, "°C", "conditional"), (16.4999999995, "°C", "adverse"),
                                      (61.7, "°F", "conditional"), (61.69, "°F", "adverse")]:
            with self.subTest(value=value, unit=unit):
                outside.state = str(value)
                outside.attributes["unit_of_measurement"] = unit
                self.assertEqual(snapshot()["rooms"][0]["status"], expected)
        indoor = states["sensor.example_cool_temperature"]
        outside.state, outside.attributes["unit_of_measurement"] = "14", "°C"
        for value, expected in [("18.4", "adverse"), ("19.5", "adverse"), ("19.5000000005", "conditional"),
                                ("21", "conditional"), ("22", "conditional"), ("22.1", "conditional")]:
            with self.subTest(indoor=value):
                indoor.state = value
                self.assertEqual(snapshot()["rooms"][0]["status"], expected)
        indoor.state = "19.4"
        narrow = compare(temperature_band=(19, 19.3))[0]
        self.assertEqual(narrow["rooms"][0]["status"], "conditional")
        indoor.state, indoor.attributes["unit_of_measurement"] = "67.1", "°F"  # Exactly 19.5 °C.
        self.assertEqual(snapshot()["rooms"][0]["status"], "adverse")
        indoor.state = "67.10001"
        self.assertEqual(snapshot()["rooms"][0]["status"], "conditional")
        indoor.state, indoor.attributes["unit_of_measurement"] = "60.9", "°F"
        outside.attributes["unit_of_measurement"] = "°F"
        outside.state = "55.5"  # Exactly 3 °C colder, even though both Celsius values recur.
        self.assertEqual(snapshot()["rooms"][0]["status"], "conditional")
        outside.state = "55.4999"
        self.assertEqual(snapshot()["rooms"][0]["status"], "adverse")

    async def test_open_room_cold_closing_threshold_tracks_excess_humidity(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        openings = importlib.import_module(PACKAGE + ".outdoor.openings").OpeningObserver()
        response = importlib.import_module(PACKAGE + ".outdoor.response").WindowResponse()
        rows, states, _ = self.guidance_fixture((("example", 20.5, 63),), outside=(16.5, 45))
        rooms = model.inventory(rows)
        key, = rooms
        outside = ["sensor.example_outside_temperature", "sensor.example_outside_humidity"]

        def snapshot(rh, gap, *, position="open_confirmed", kind="window", upper=60, indoor=20.5,
                     gate=None, now=1001, temperature_band=(20, 22)):
            states["sensor.example_example_humidity"].state = str(rh)
            states["sensor.example_example_temperature"].state = str(indoor)
            states[outside[0]].state = str(indoor - gap)
            openings.rooms[key] = [{"name": "Side opening", "kind": kind, "position": position},
                                   {"name": "Other window", "kind": "window", "position": "closed"}]
            samples = {}
            data, _ = model.evaluate(rooms, (), outside, True, states.get, now,
                profile=SimpleNamespace(low=49, high=upper, label="Example"), gate=gate,
                alert_sources=[("humidity_danger", "sensor.example_example_humidity", "example")],
                temperature_band=temperature_band, open_locations={key} if position == "open_confirmed" else set(),
                response_samples=samples)
            openings.annotate(data["rooms"])
            response.update(data, samples, now)
            data.update(model.logo_presentation(data))
            return data, data["rooms"][0]

        for rh, gap, expected in [
            (62.5, 3, "watching"), (62.5, 4, "watching"), (62.5, 4.01, "consider_closing"),
            (62.51, 4.01, "watching"), (63, 8, "watching"), (63, 8.01, "consider_closing"),
        ]:
            for kind in ("door", "window"):
                with self.subTest(rh=rh, gap=gap, kind=kind):
                    data, row = snapshot(rh, gap, kind=kind)
                    self.assertEqual(row["window_action"], expected)
                    closing = expected == "consider_closing"
                    self.assertEqual([o["suggest_close"] for o in row["openings"]], [closing, False])
                    self.assertEqual(data["logo_tone"], "rust" if closing else "teal")
                    if closing:
                        cutoff = "4" if rh <= 62.5 else "8"
                        self.assertIn(f"more than {cutoff} °C colder", row["reason"])
                        self.assertIn(f"more than {cutoff} °C colder", data["house_note"])
                    elif gap > 3:
                        self.assertFalse(response.stages)  # No evidence towards opening another window.
                        self.assertEqual(row["airing_note"], "Watch room temperature")

        for position in ("closed", "unavailable"):
            _, row = snapshot(63, 4, position=position)
            self.assertEqual(row["airing_note"], "Outdoor air is too cold")
            self.assertNotIn("window_action", row)
            self.assertFalse(any(o["suggest_close"] for o in row["openings"]))

        self.assertEqual(snapshot(63, 8.1, indoor=20.6)[1]["window_action"], "watching")
        self.assertEqual(snapshot(65.5, 5, upper=63)[1]["window_action"], "consider_closing")
        self.assertEqual(snapshot(65.51, 5, upper=63)[1]["window_action"], "watching")
        self.assertEqual(snapshot(63, -2.1, indoor=22)[1]["window_action"], "consider_closing")
        self.assertEqual(snapshot(63, 4, temperature_band=None)[1]["status"], "uncertain")
        self.assertEqual(snapshot(63, 4, now=1901)[1]["status"], "incomplete")
        alert, row = snapshot(63, 4, gate="alert")
        self.assertIn("Recheck temperature and humidity", alert["alert_airing"]["text"])
        self.assertFalse(row["openings"][0]["suggest_close"])
        states[outside[1]].state = "100"  # Cold outdoor air would add moisture to this humid room.
        _, row = snapshot(63, 4)
        self.assertEqual(row["window_action"], "consider_closing")
        self.assertEqual(row["direction"], "higher")
        _, dry = snapshot(40, 4)
        self.assertEqual(dry["window_action"], "watching")
        self.assertIn("add moisture", dry["options"]["airing"])

    async def test_whole_house_cold_warning_with_two_different_closing_thresholds(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        rooms, _, compare = self.guidance_fixture((("east", 20.5, 62.5), ("west", 20.5, 63)), outside=(12, 72))
        data, _ = compare(temperature_band=(20, 22), open_locations=set(model.inventory(rooms)))
        self.assertEqual([row["status"] for row in data["rooms"]], ["adverse", "adverse"])
        self.assertIn("4 °C colder", data["rooms"][0]["reason"])
        self.assertIn("8 °C colder", data["rooms"][1]["reason"])
        self.assertIn("Colder outdoor air", data["house_note"])
        self.assertNotIn("varies", data["house_note"])

    async def test_hot_outdoors_holds_near_upper_limit_and_keeps_alert_correction(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        _, states, compare = self.guidance_fixture((("example", 21.5, 65),), outside=(25, 30))
        indoor = states["sensor.example_example_temperature"]
        outdoor = states["sensor.example_outside_temperature"]
        for value, outside, status in [
            (21.5, 23.5, "conditional"), (21.5, 23.500001, "adverse"),
            (21.5, 24.5, "adverse"), (21.4, 24.5, "conditional"),
            (22.2, 24.2, "conditional"), (22.2, 24.3, "adverse"),
            (18.8, 25, "conditional"),
        ]:
            with self.subTest(indoor=value, outdoor=outside):
                indoor.state, outdoor.state = str(value), str(outside)
                result, _ = compare(temperature_band=(19, 22))
                self.assertEqual(result["rooms"][0]["status"], status)
                if status == "adverse":
                    self.assertEqual(result["rooms"][0]["airing_note"], "Outdoor air is too hot")
                    self.assertIn("more than 2 °C warmer", result["rooms"][0]["reason"])
                    self.assertIn("22 °C maximum", result["house_note"])
                    self.assertEqual(model.logo_presentation(result)["logo_tone"], "rust")
        indoor.state, outdoor.state = "21.5", "23.6"
        alert, _ = compare(temperature_band=(19, 22), authority="alert", alert_sources=[
            ("humidity_danger", "sensor.example_example_humidity", "example")])
        message = alert["alert_airing"]["rooms"][0]["text"]
        self.assertIn("warm the room above target", message)
        self.assertIn("Recheck temperature and humidity", message)
        self.assertEqual(model.logo_presentation(alert)["logo_tone"], "red")
        indoor.state, outdoor.state = "22", "23"
        mild_alert, _ = compare(temperature_band=(19, 22), authority="alert", alert_sources=[
            ("humidity_danger", "sensor.example_example_humidity", "example")])
        mild_message = mild_alert["alert_airing"]["rooms"][0]["text"]
        self.assertIn("Could warm this room above target.", mild_message)
        self.assertIn("Recheck humidity after venting.", mild_message)
        indoor.state, outdoor.state = "21.5", "23.6"
        self.assertEqual(compare(temperature_band=None)[0]["rooms"][0]["status"], "uncertain")
        _, _, mixed_sides = self.guidance_fixture((("cool", 18.5, 70), ("warm", 25, 70)), outside=(21, 30))
        unknown, _ = mixed_sides(temperature_band=None)
        self.assertTrue(unknown["whole_house_qualified"])
        self.assertEqual(unknown["caption"], "Temperature target unavailable")
        self.assertIn("needs the indoor temperature target", unknown["house_note"])

    async def test_room_temperature_tradeoffs_and_localised_timing_evidence(self):
        rows, states, compare = self.guidance_fixture((("study", 17, 68),), outside=(16.5, 40))
        def room(**kwargs):
            return compare(**kwargs)[0]["rooms"][0]
        self.assertIn("May cool this room.", room()["airing_note"])
        self.assertIn("Outdoor air may cool this room.", room()["thermal"])
        self.assertIn("May cool this room.", room(authority="alert", alert_sources=[
            ("humidity_danger", "sensor.example_study_humidity", "study")])["airing_note"])
        self.assertNotIn("cool", room(authority="co")["airing_note"])
        states["sensor.example_study_temperature"].state = "18"
        self.assertIn("May drop below 18 °C.", room()["airing_note"])
        self.assertIn("Room temperature may drop below 18 °C.", room()["thermal"])
        states["sensor.example_study_temperature"].state = "19.5"
        self.assertIn("May drop below 19.5 °C.", room(temperature_band=(19.5, 24))["airing_note"])
        states["sensor.example_study_temperature"].state = "26"
        self.assertNotIn("cool this room", room()["airing_note"])
        states["sensor.example_outside_temperature"].state = "30"
        self.assertEqual(room()["airing_note"], "Outdoor air is too hot")
        self.assertIn("warm this room further", room()["thermal"])
        states["sensor.example_outside_temperature"].state = "28"
        self.assertIn("Could warm this room further.", room()["airing_note"])
        for row in rows:
            row["room"] = "Outdoor"
        states["sensor.example_outside_temperature"].attributes["sampled_at"] = 280
        self.assertEqual(room()["timing_details"],
                         ["Sample times for room “Outdoor” and outdoors were 12 minutes apart (10-minute limit)."])
        states["sensor.example_study_humidity"].state = "unavailable"
        states["sensor.example_study_temperature"].attributes["sampled_at"] = 100
        missing = room(now=1240)
        self.assertIn("Temperature in room “Outdoor” was sampled 19 minutes earlier (15-minute limit).",
                      missing["timing_details"])
        self.assertIsNone(missing["direction"])
        self.assertNotIn("further", missing["airing_note"])

    async def test_thermal_projection_crossing_the_opposite_limit_can_be_closer(self):
        _, _, compare = self.guidance_fixture(rooms=(("example", 24.8, 48),))
        result, _ = compare(temperature_band=(20, 21))
        cooling = result["rooms"][0]["options"]["cooling"]
        self.assertIn("21 °C", cooling)
        self.assertIn("closer", cooling)
        self.assertIn("above the target", cooling)
        _, _, compare = self.guidance_fixture(rooms=(("example", 24.96, 48),))
        result, _ = compare(temperature_band=(20, 21))
        self.assertIn("just as far outside", result["rooms"][0]["options"]["cooling"])
        _, _, compare = self.guidance_fixture(rooms=(("example", 25.03, 55),))
        result, _ = compare(temperature_band=(27, 28))
        self.assertIn("just outside", result["rooms"][0]["options"]["warming"])

    async def test_first_opening_waits_for_other_contact_positions(self):
        response = importlib.import_module(PACKAGE + ".outdoor.response").WindowResponse()
        openings = [{"kind":"window", "name":"Side window", "position":"closed"},
                    {"kind":"door", "name":"Side door", "position":"unavailable"}]
        row = {"key":"room", "status":"conditional", "direction":"lower", "openings":openings}
        result = {"rooms":[row], "whole_house_qualified":True}
        response.update(result, {}, 1000)
        self.assertEqual(row["window_action"], "check_positions")
        self.assertIn("Side door", row["window_message"])
        openings[1]["position"] = "closed"
        response.update(result, {}, 1010)
        self.assertEqual(row["window_action"], "open_first")
        self.assertIn("Side window", row["window_message"])

    async def test_guidance_room_projections_and_reported_values_have_separate_eligibility(self):
        _, states, compare = self.guidance_fixture(outside=(5, 90))
        result, _ = compare()
        room = result["rooms"][0]
        self.assertEqual(result["temperature_band"], [18, 25])
        self.assertEqual(room["equivalent"], [31.6, 31.6])
        self.assertIn("about 31.6% RH", result["comparison"])
        self.assertIn("Warming could meet both targets", room["option_summary"])
        self.assertIn("23.6 °C", room["options"]["warming"])
        self.assertIn("59.8% RH", room["options"]["warming"])
        self.assertIn("away from target", room["options"]["cooling"])
        self.assertEqual(room["status"], "conditional")
        self.assertIn("could help this humid room dry", room["options"]["airing"])
        self.assertIn("cool this room", room["thermal"])

        states["sensor.example_outside_temperature"].state = "35"
        result, _ = compare()
        self.assertEqual(result["rooms"][0]["equivalent"], [100, 100])
        self.assertIn("condensation possible", result["rooms"][0]["comparison"])
        for role in ("temperature", "humidity"):
            states["sensor.example_outside_" + role].attributes["sampled_at"] = 399
        result, _ = compare()
        self.assertEqual(result["cause"], "alignment")
        self.assertEqual(result["rooms"][0]["indoor"], [21, 70])
        self.assertIsNone(result["rooms"][0]["equivalent"])
        self.assertIn("23.6 °C", result["rooms"][0]["options"]["warming"])
        for role in ("temperature", "humidity"):
            states["sensor.example_outside_" + role].attributes["sampled_at"] = 1000

        states["sensor.example_outside_temperature"].state = "-3"
        result, _ = compare()
        room = result["rooms"][0]
        self.assertEqual(result["observed_outdoor"], [-3, 90])
        self.assertIsNone(result["outdoor"])
        self.assertIsNone(room["equivalent"])
        self.assertIn("outside the model range", result["outdoor_evidence"])
        self.assertIn("23.6 °C", room["options"]["warming"])
        self.assertIn("unknown", room["thermal"])

        states["sensor.example_outside_humidity"].state = "unavailable"
        states["sensor.example_a_temperature"].attributes["sampled_at"] = None
        result, _ = compare()
        self.assertEqual(result["observed_outdoor"], [-3, None])
        self.assertEqual(result["rooms"][0]["observed_indoor"], [21, 70])
        self.assertIsNone(result["rooms"][0]["indoor"])
        self.assertIn("needs a qualified indoor pair", result["rooms"][0]["options"]["warming"])
        for authority in ("priority", "co"):
            result, _ = compare(authority=authority)
            self.assertEqual(result["status"], authority)
            self.assertEqual(result["rooms"][0]["observed_indoor"], [21, 70])
            for room in result["rooms"]:
                self.assertEqual(set(room["options"].values()), {result["reason"]})

    async def test_closed_logo_uses_short_backend_copy_and_keeps_gate_priority(self):
        model = importlib.import_module(PACKAGE + ".outdoor.model")
        for line in [*model.GAP_HEADLINES.values(), *(line for pair in model.FACE_LINES.values() for line in pair)]:
            self.assertLessEqual(len(line.split()), 4)
        _, states, compare = self.guidance_fixture()
        states["sensor.example_a_humidity"].attributes.pop("sampled_at")
        result, _ = compare()
        self.assertEqual((result["face_headline"], result["face_detail"]),
                         ("Sample details needed", "Indoor humidity"))
        for gate in ("co", "priority", "unknown"):
            result, _ = compare(authority=gate)
            self.assertEqual((result["face_headline"], result["face_detail"]), model.FACE_LINES[gate])
            self.assertEqual(result["status"], gate)

    async def test_guidance_captions_name_the_actual_feature_gap(self):
        rows, states, compare = self.guidance_fixture()
        indoor_id = "sensor.example_a_humidity"
        sample = states[indoor_id]
        sample.state = "unavailable"
        result, _ = compare()
        self.assertEqual(result["caption"], "Indoor humidity unavailable")
        self.assertEqual(result["house_caption"], "1 of 2 rooms ready")
        self.assertIn("Ventilation guidance · indoor humidity · a", result["source"])
        self.assertEqual(result["rooms"][1]["status"], "adverse")
        sample.state = "70"
        sample.attributes["assumed_state"] = True
        result, _ = compare()
        self.assertEqual(result["rooms"][0]["observed_indoor"], [21, None])
        self.assertIn("assumed state", result["reason"])
        sample.attributes.pop("assumed_state")
        sample.attributes["sampled_at"] = 100
        result, _ = compare()
        self.assertEqual(result["cause"], "stale")
        self.assertIn("expired", result["reason"])
        self.assertEqual(result["rooms"][0]["observed_indoor"], [21, 70])
        rows[:] = [row for row in rows if row["entity_id"] != indoor_id]
        result, _ = compare()
        self.assertEqual(result["cause"], "mapping")
        self.assertEqual(result["caption"], "Ventilation guidance setup required")
        self.assertEqual(result["source"], "Indoor humidity mapping · a")
        self.assertIn("no mapping", result["reason"])
        self.assertIn("HI Sensors", result["reason"])
        self.assertEqual(result["rooms"][0]["observed_indoor"], [21, None])
        rows.clear()
        self.assertEqual(compare()[0]["caption"], "Ventilation guidance setup required")

        _, _, compare = self.guidance_fixture()
        result, _ = compare(representative=False)
        self.assertEqual(result["cause"], "coverage")
        self.assertEqual((result["face_headline"], result["face_detail"]),
                         ("Review house coverage", "Confirm outdoor coverage"))
        self.assertIn("outdoor exposure", result["reason"])
        self.assertEqual(result["qualified_rooms"], 2)
        result, _ = compare(excluded=[result["rooms"][1]["key"]])
        self.assertEqual(result["caption"], "House coverage incomplete")
        self.assertEqual(result["qualified_rooms"], 1)

    async def test_room_table_distinguishes_names_and_keeps_the_blocking_channel_local(self):
        rows, states, compare = self.guidance_fixture((("a", 21, 70), ("b", 21, 68),
                                                        ("c", 21, 69), ("d", 21, 64)))
        for row in rows:
            row["room"], row["level"] = {"a": ("Room", "Upper"), "b": ("Room", "Lower"),
                                        "c": ("Room · Upper", "Loft"), "d": ("Whole house", "")}[row["room"]]
        result, _ = compare()
        names = [room["display_name"] for room in result["rooms"]]
        self.assertEqual(len({name.casefold() for name in names}), 4)
        self.assertNotIn("whole house", [name.casefold() for name in names])
        self.assertIn("Room · Upper · Loft", names)

        states["sensor.example_outside_temperature"].attributes.pop("sample_exposure")
        states["sensor.example_a_humidity"].attributes.pop("sample_exposure")
        result, _ = compare()
        self.assertTrue(all(row["airing_note"] == "Check the sensor location for outdoor temperature"
                            for row in result["rooms"]))
        self.assertEqual(result["qualified_rooms"], 0)

    async def test_guidance_groups_shared_provider_evidence_without_hiding_different_rooms(self):
        rooms = [(f"room{index}", 21, 70) for index in range(6)]
        rows, states, compare = self.guidance_fixture(rooms)
        for row in rows:
            attrs = states[row["entity_id"]].attributes
            for attribute in ("sampled_at", "sample_uncertainty", "sample_exposure"):
                attrs.pop(attribute)
        result, _ = compare()
        self.assertEqual(result["caption"], "Ventilation guidance needs sample details")
        self.assertEqual(result["source"], "Indoor temperature and humidity · 6 affected rooms")
        self.assertEqual(result["reason"].count("physical sample time"), 1)
        self.assertIn("All 6 included rooms", result["reason"])
        self.assertIn("temperature and humidity", result["reason"])
        self.assertTrue(all(row["cause"] == "metadata" for row in result["rooms"]))
        states["sensor.example_room5_temperature"].state = "unavailable"
        result, _ = compare()
        self.assertNotIn("All 6", result["reason"])
        self.assertIn("room5: temperature", result["reason"])
        self.assertIn("reading is unavailable", result["reason"])
        self.assertEqual(result["rooms"][-1]["cause"], "unavailable")
        self.assertEqual(result["rooms"][-1]["observed_indoor"], [None, 70])

    async def test_co_unit_repair_uses_native_events_and_entry_cleanup(self):
        await issue_registry.async_load(self.hass)
        registry = issue_registry.async_get(self.hass)
        source = "sensor.example_co"
        cleanup = []
        entry = SimpleNamespace(entry_id="example_co_entry", async_on_unload=cleanup.append)
        config = {"telemetry": [{"entity_id": source, "sensor_type": "co"}] * 2,
                  "aq": {"level1": {"enabled": False}}}
        issue_id = "co_unit_unsupported_example_co_entry"
        self.hass.states.async_set(source, "30")
        co_repairs.async_setup_co_unit_repair(self.hass, entry, config)
        issue = registry.async_get_issue("humidity_intelligence", issue_id)
        self.assertIsNotNone(issue)
        self.assertEqual(issue.translation_placeholders, {"entities": source})
        self.assertEqual(issue.severity, issue_registry.IssueSeverity.WARNING)
        for unit in ("ppm", "ppb"):
            self.hass.states.async_set(source, "30", {"unit_of_measurement": unit})
            await self.hass.async_block_till_done()
            self.assertIsNone(registry.async_get_issue("humidity_intelligence", issue_id))
            self.hass.states.async_set(source, "30", {"unit_of_measurement": "mg/m³"})
            await self.hass.async_block_till_done()
            self.assertIsNotNone(registry.async_get_issue("humidity_intelligence", issue_id))
        for state in ("unknown", "unavailable"):
            self.hass.states.async_set(source, state)
            await self.hass.async_block_till_done()
            self.assertIsNone(registry.async_get_issue("humidity_intelligence", issue_id))
            self.hass.states.async_set(source, "30")
            await self.hass.async_block_till_done()
            self.assertIsNotNone(registry.async_get_issue("humidity_intelligence", issue_id))
        self.assertEqual(len(cleanup), 1)
        cleanup.pop()()
        self.assertIsNone(registry.async_get_issue("humidity_intelligence", issue_id))
        self.hass.states.async_set(source, "31")
        await self.hass.async_block_till_done()
        self.assertIsNone(registry.async_get_issue("humidity_intelligence", issue_id))
        co_repairs.async_setup_co_unit_repair(self.hass, entry, config)
        self.assertIsNotNone(registry.async_get_issue("humidity_intelligence", issue_id))
        cleanup.pop()()

    async def test_co_repairs_are_entry_scoped_and_do_not_infer_availability(self):
        await issue_registry.async_load(self.hass)
        registry = issue_registry.async_get(self.hass)
        cleanups = []
        for suffix in ("a", "b"):
            entry = SimpleNamespace(entry_id="example_" + suffix, async_on_unload=cleanups.append)
            source = "sensor.example_co_" + suffix
            co_repairs.async_setup_co_unit_repair(self.hass, entry, {
                "telemetry": [{"entity_id": source, "sensor_type": "co"}],
            })
            self.assertIsNone(registry.async_get_issue("humidity_intelligence", "co_unit_unsupported_example_" + suffix))
            for state in ("unknown", "unavailable"):
                for attributes in ({}, {"unit_of_measurement": "ppm"}):
                    self.hass.states.async_set(source, state, attributes)
                    await self.hass.async_block_till_done()
                    self.assertIsNone(registry.async_get_issue("humidity_intelligence", "co_unit_unsupported_example_" + suffix))
            self.hass.states.async_set(source, "30")
        await self.hass.async_block_till_done()
        cleanups[0]()
        self.assertIsNone(registry.async_get_issue("humidity_intelligence", "co_unit_unsupported_example_a"))
        self.assertIsNotNone(registry.async_get_issue("humidity_intelligence", "co_unit_unsupported_example_b"))
        cleanups[1]()

    async def test_co_repairs_skip_unavailable_source_and_report_later_invalid_source(self):
        await issue_registry.async_load(self.hass)
        registry = issue_registry.async_get(self.hass)
        unavailable_source = "sensor.example_co_a"
        invalid_source = "sensor.example_co_b"
        cleanups = []
        entry = SimpleNamespace(entry_id="example_mixed", async_on_unload=cleanups.append)
        self.hass.states.async_set(
            unavailable_source, "unavailable", {"unit_of_measurement": "mg/m³"}
        )
        self.hass.states.async_set(invalid_source, "30")
        co_repairs.async_setup_co_unit_repair(self.hass, entry, {
            "telemetry": [
                {"entity_id": source, "sensor_type": "co"}
                for source in (invalid_source, unavailable_source)
            ],
        })
        issue = registry.async_get_issue(
            "humidity_intelligence", "co_unit_unsupported_example_mixed"
        )
        self.assertIsNotNone(issue)
        self.assertEqual(issue.translation_placeholders, {"entities": invalid_source})
        self.hass.states.async_set(unavailable_source, "30")
        await self.hass.async_block_till_done()
        issue = registry.async_get_issue(
            "humidity_intelligence", "co_unit_unsupported_example_mixed"
        )
        self.assertIsNotNone(issue)
        self.assertEqual(
            issue.translation_placeholders,
            {"entities": f"{unavailable_source}, {invalid_source}"},
        )
        self.hass.states.async_set(unavailable_source, "unavailable")
        await self.hass.async_block_till_done()
        issue = registry.async_get_issue(
            "humidity_intelligence", "co_unit_unsupported_example_mixed"
        )
        self.assertIsNotNone(issue)
        self.assertEqual(issue.translation_placeholders, {"entities": invalid_source})
        cleanups.pop()()

    async def test_co_repairs_clear_existing_warning_for_unavailable_states_and_retained_units(self):
        await issue_registry.async_load(self.hass)
        registry = issue_registry.async_get(self.hass)
        source = "sensor.example_co_retained"
        cleanups = []
        entry = SimpleNamespace(entry_id="example_retained", async_on_unload=cleanups.append)
        issue_id = "co_unit_unsupported_example_retained"
        co_repairs.async_setup_co_unit_repair(self.hass, entry, {
            "telemetry": [{"entity_id": source, "sensor_type": "co"}],
        })
        for state in ("unknown", "unavailable"):
            for attributes in ({}, {"unit_of_measurement": "ppm"}, {"unit_of_measurement": "mg/m³"}):
                with self.subTest(state=state, attributes=attributes):
                    self.hass.states.async_set(source, "30", {"unit_of_measurement": "mg/m³"})
                    await self.hass.async_block_till_done()
                    self.assertIsNotNone(registry.async_get_issue("humidity_intelligence", issue_id))
                    self.hass.states.async_set(source, state, attributes)
                    await self.hass.async_block_till_done()
                    self.assertIsNone(registry.async_get_issue("humidity_intelligence", issue_id))
        cleanups.pop()()

    async def test_co_repair_uses_effective_options_without_writing_devices(self):
        from unittest.mock import AsyncMock, patch

        integration = importlib.import_module(PACKAGE + ".__init__")
        await issue_registry.async_load(self.hass)
        registry = issue_registry.async_get(self.hass)
        cleanup = []
        entry = SimpleNamespace(
            entry_id="example_options", async_on_unload=cleanup.append,
            data={"telemetry": [{"entity_id": "sensor.example_old_co", "sensor_type": "co"}]},
            options={"telemetry": [{"entity_id": "sensor.example_saved_co", "sensor_type": "co"}]},
        )
        self.hass.states.async_set("sensor.example_old_co", "30")
        self.hass.states.async_set("sensor.example_saved_co", "30", {"unit_of_measurement": "ppm"})
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as service_call:
            co_repairs.async_setup_co_unit_repair(self.hass, entry, integration._effective_entry_config(entry))
            self.assertIsNone(registry.async_get_issue("humidity_intelligence", "co_unit_unsupported_example_options"))
            self.hass.states.async_set("sensor.example_saved_co", "30")
            await self.hass.async_block_till_done()
            issue = registry.async_get_issue("humidity_intelligence", "co_unit_unsupported_example_options")
            self.assertEqual(issue.translation_placeholders, {"entities": "sensor.example_saved_co"})
            cleanup.pop()()
            service_call.assert_not_called()

    async def test_voc_index_setup_and_options_preserve_concentration_and_source_identity(self):
        from uuid import UUID
        setup = flow_module.HumidityIntelligenceConfigFlow()
        setup.hass = self.hass
        missing = {"sensor_type": "voc", "entity_id": "sensor.example_missing",
                   "room": "Example", "friendly_name": "", "level": "level1"}
        setup._data["telemetry"] = setup._telemetry = [missing.copy()]
        result = await setup.async_step_telemetry_add({
            "entity_id": "sensor.example_index", "sensor_type": "voc_index", "room": "Example",
        })
        self.assertEqual(result["step_id"], "voc_index_edit")
        await setup.async_step_voc_index_edit({"entity_id": "sensor.example_index", "label": "Example"})
        row = setup._data["voc_index_sources"][0].copy()
        self.assertEqual(str(UUID(row["source_key"])), row["source_key"])
        self.assertEqual(setup._telemetry, [missing])

        flow, entry = self.options()
        entry.data.update(copy.deepcopy(setup._data))
        await flow.async_step_options_telemetry({"action": "voc_index"})
        await flow.async_step_voc_index({"source": row["source_key"]})
        await flow.async_step_voc_index_edit({"action": "cancel", "label": "Discard"})
        self.assertNotIn("voc_index_sources", flow._options)
        await flow.async_step_voc_index({"source": row["source_key"]})
        await flow.async_step_voc_index_edit({"label": "Renamed", "entity_id": row["entity_id"]})
        renamed = flow._options["voc_index_sources"][0]
        self.assertEqual(renamed, dict(row, label="Renamed"))
        await flow.async_step_voc_index({"source": "add"})
        for label, entity_id, field in [
            ("Second", missing["entity_id"], "entity_id"),
            ("Second", row["entity_id"], "entity_id"),
            ("Renamed", "sensor.example_other", "label"),
        ]:
            result = await flow.async_step_voc_index_edit({"entity_id": entity_id, "label": label})
            self.assertIn(field, result["errors"])
        await flow.async_step_voc_index_edit({"action": "cancel"})
        await flow.async_step_voc_index({"source": row["source_key"]})
        await flow.async_step_voc_index_edit({"label": "Rebound", "entity_id": "sensor.example_other"})
        rebound = flow._options["voc_index_sources"][0]
        self.assertNotEqual(row["source_key"], rebound["source_key"])
        await flow.async_step_voc_index({"source": rebound["source_key"]})
        await flow.async_step_voc_index_edit({"action": "delete"})
        saved = await flow.async_step_options_done()
        self.assertEqual(saved["data"]["voc_index_sources"], [])
        self.assertNotIn("telemetry", saved["data"])
        self.assertEqual(entry.data["telemetry"], [missing])
        entry.options = saved["data"]
        reopened = flow_module.HumidityIntelligenceOptionsFlow(entry)
        self.assertEqual(reopened._effective_config()["voc_index_sources"], [])
        self.assertEqual(reopened._effective_config()["telemetry"], [missing])

    async def test_voc_index_registry_rename_and_reused_id(self):
        from unittest.mock import patch
        backend = importlib.import_module(PACKAGE + ".helpers.voc_index")
        display = importlib.import_module(PACKAGE + ".sensors.voc_index")
        registry = er.async_get(self.hass)
        original = registry.async_get_or_create("sensor", "example", "voc-a", suggested_object_id="example_a")
        new_id = "sensor.example_renamed"
        flow, _ = self.options()
        await flow.async_step_voc_index({"source": "add"})
        await flow.async_step_voc_index_edit({"label": "A", "entity_id": original.entity_id})
        row, = flow._options["voc_index_sources"]
        self.assertNotEqual(row["provider_identity"], original.id)
        self.hass.states.async_set(original.entity_id, "17")
        created = []
        display.async_setup_index_sensor(self.hass, SimpleNamespace(entry_id="example"), created.extend, [row])
        sensor, = created
        sensor.entity_id, sensor.hass = "sensor.example_index_feed", self.hass
        cleanups = []
        with patch.object(sensor, "async_write_ha_state") as write, patch.object(sensor, "async_on_remove", side_effect=cleanups.append):
            await sensor.async_added_to_hass()
            self.assertEqual(sensor.native_value, 1)
            registry.async_update_entity(original.entity_id, new_entity_id=new_id)
            await self.hass.async_block_till_done()
            self.assertTrue(write.called)
            self.assertEqual(sensor.native_value, 0)
            flow._options["telemetry"] = [{"entity_id": "sensor.example_existing", "sensor_type": "iaq",
                                           "level": "level1", "room": "Example"}]
            for method in (flow.async_step_options_telemetry_add, flow.async_step_options_telemetry_edit):
                rejected = await method({"entity_id": new_id, "sensor_type": "iaq", "action": "save"})
                self.assertEqual(rejected["errors"].get("entity_id"), "duplicate_entity")
            registry.async_get_or_create("sensor", "example", "voc-b", suggested_object_id="example_a")
            self.hass.states.async_set(original.entity_id, "995")
            self.assertEqual(backend.source_counts(self.hass, [row])["unavailable"], 1)
            await flow.async_step_voc_index({"source": row["source_key"]})
            await flow.async_step_voc_index_edit({"label": "Old", "entity_id": original.entity_id})
            self.assertEqual(flow._options["voc_index_sources"][0]["provider_identity"], row["provider_identity"])
            await flow.async_step_voc_index({"source": "add"})
            duplicate = await flow.async_step_voc_index_edit({"label": "B", "entity_id": new_id})
            self.assertEqual(duplicate["errors"]["entity_id"], "duplicate_entity")
            await flow.async_step_voc_index({"source": row["source_key"]})
            await flow.async_step_voc_index_edit({"label": "Renamed", "entity_id": new_id})
            updated, = flow._options["voc_index_sources"]
            self.assertEqual(updated, dict(row, label="Renamed", entity_id=new_id))
            self.hass.states.async_set(new_id, "0")
            reading = backend.source_readings(self.hass, [updated])[row["source_key"]]
            self.assertEqual(reading, {"label": "Renamed", "status": "available", "value": 0})
            # Another newly added mapping has an independent key and proof, even for the same provider.
            second, _ = self.options()
            await second.async_step_voc_index({"source": "add"})
            await second.async_step_voc_index_edit({"label": "Separate", "entity_id": new_id})
            distinct, = second._options["voc_index_sources"]
            self.assertNotEqual(distinct["provider_identity"], updated["provider_identity"])
            registry.async_update_entity(new_id, disabled_by=er.RegistryEntryDisabler.USER)
            self.assertEqual(backend.source_counts(self.hass, [updated])["unavailable"], 1)
            self.assertEqual(backend.source_counts(self.hass, [dict(updated, provider_identity=None)])["unavailable"], 1)
            await flow.async_step_voc_index({"source": updated["source_key"]})
            await flow.async_step_voc_index_edit({"action": "delete"})
            await flow.async_step_voc_index({"source": "add"})
            await flow.async_step_voc_index_edit({"label": "Replacement", "entity_id": original.entity_id})
            replacement, = flow._options["voc_index_sources"]
            self.assertNotEqual(replacement["source_key"], row["source_key"])
            for cleanup in cleanups:
                cleanup()

    async def test_voc_index_observes_only_selected_sources_and_stops_on_removal(self):
        from unittest.mock import AsyncMock, patch

        display = importlib.import_module(PACKAGE + ".sensors.voc_index")
        entry = SimpleNamespace(entry_id="example_index")
        key = "00000000-0000-4000-8000-000000000005"
        entity_id = "sensor.example_selected_index"
        rows = [{"source_key": key, "entity_id": entity_id, "label": "Index A"}]
        created = []
        display.async_setup_index_sensor(self.hass, entry, created.extend, rows)
        sensor, = created
        sensor.hass = self.hass
        sensor.entity_id = "sensor.example_index_sources"
        self.assertEqual(sensor.unique_id, "hi_example_index_voc_index_sources")
        self.assertTrue({"entry", "readings"} <= sensor._unrecorded_attributes)
        with patch.object(sensor, "async_write_ha_state") as write, patch.object(
            type(self.hass.services), "async_call", new_callable=AsyncMock
        ) as service, patch.object(sensor, "async_on_remove") as register_cleanup:
            await sensor.async_added_to_hass()
            self.assertEqual(sensor.native_value, 0)
            revision = importlib.import_module(PACKAGE + ".ui.revision")
            attrs = sensor.extra_state_attributes
            self.assertEqual(set(attrs), {"schema", "entry", "readings"})
            self.assertEqual(attrs["schema"], 2)
            self.assertEqual(attrs["entry"], revision.revision_metadata(entry.entry_id)["entry"])
            self.assertNotEqual(attrs["entry"], entry.entry_id)
            self.assertEqual(attrs["readings"][key]["status"], "unavailable")
            self.hass.states.async_set("sensor.example_other_index", "25")
            await self.hass.async_block_till_done()
            write.assert_not_called()
            self.hass.states.async_set(entity_id, "0")
            await self.hass.async_block_till_done()
            write.assert_called_once()
            self.assertEqual(sensor.native_value, 1)
            self.assertEqual(sensor.extra_state_attributes["readings"][key]["value"], 0)
            register_cleanup.call_args.args[0]()
            self.hass.states.async_set(entity_id, "20")
            await self.hass.async_block_till_done()
            write.assert_called_once()
            service.assert_not_called()

    async def test_voc_index_removal_retires_only_its_registered_sensor(self):
        from types import MappingProxyType
        from homeassistant.config_entries import ConfigEntry

        display = importlib.import_module(PACKAGE + ".sensors.voc_index")
        entry = ConfigEntry(domain="humidity_intelligence", version=1, minor_version=1,
                            title="Example HI", source="user", unique_id=None,
                            discovery_keys=MappingProxyType({}), subentries_data=[], data={}, options={})
        self.hass.config_entries._entries[entry.entry_id] = entry
        registry = er.async_get(self.hass)
        unique_id = f"hi_{entry.entry_id}_voc_index_sources"
        feed = registry.async_get_or_create("sensor", "humidity_intelligence", unique_id,
                                            suggested_object_id="example_renamed_feed", config_entry=entry)
        other = registry.async_get_or_create("sensor", "humidity_intelligence", unique_id + "_other",
                                             suggested_object_id="example_other_feed", config_entry=entry)
        created = []
        display.async_setup_index_sensor(self.hass, entry, created.extend, None)
        self.assertIsNotNone(registry.async_get(feed.entity_id))
        display.async_setup_index_sensor(self.hass, entry, created.extend, [])
        self.assertIsNone(registry.async_get(feed.entity_id))
        self.assertIsNotNone(registry.async_get(other.entity_id))
        self.assertFalse(created)

    async def test_visibility_uses_real_ha_schema_and_hidden_input_processing(self):
        for setup in (False, True):
            flow, _entry = self.options()
            if setup:
                flow = flow_module.HumidityIntelligenceConfigFlow()
                flow.hass = self.hass
            step = flow.async_step_gates if setup else flow.async_step_options_gates
            result = await step()
            schema = result["data_schema"]
            markers = {key.schema: key for key in schema.schema}
            fields = ("start_time", "end_time", "outside_action", "presence_entities")
            if hasattr(data_entry_flow, "Optional"):
                import probatio
                self.assertIsInstance(schema, probatio.Schema)
                serialized = probatio.to_field_list(schema, custom_serializer=cv.custom_serializer)
                data_entry_flow.add_visible_conditions_to_serialized_schema(schema, serialized)
                serialized = {item["name"]: item for item in serialized}
                for field in fields:
                    gate = "enable_presence_gate" if field == "presence_entities" else "enable_time_gate"
                    self.assertEqual(serialized[field]["visible"], {"field": gate, "value": True})
                stripped, submitted = data_entry_flow._strip_hidden_fields(schema, {
                    "enable_time_gate": False, "enable_presence_gate": False,
                    "start_time": "01:00", "presence_entities": [],
                })
                values = stripped(submitted)
                for field in fields:
                    self.assertNotIn(field, values)
            else:
                for field in fields:
                    self.assertIsNone(getattr(markers[field], "visible", None))
                values = schema({"enable_time_gate": False, "enable_presence_gate": False})
                self.assertIn("start_time", values)

    async def test_hidden_gate_settings_preserve_staged_options_and_reject_empty_enabled_presence(self):
        flow, entry = self.options()
        before = copy.deepcopy(entry.data)
        flow._options["time_gate"] = dict(before["time_gate"], start="07:00")
        await flow.async_step_options_gates({"enable_time_gate": False, "enable_presence_gate": False})
        self.assertEqual(flow._options["time_gate"]["start"], "07:00")
        self.assertEqual(flow._options["time_gate"]["end"], "22:45")
        self.assertEqual(flow._options["presence_gate"]["entities"], ["person.example"])
        self.assertEqual(flow._options["presence_gate"]["present_states"], ["home"])
        self.assertEqual(entry.data, before)
        self.assertEqual(entry.options, {})
        result = await flow.async_step_options_gates({"enable_time_gate": True, "enable_presence_gate": True})
        self.assertEqual(result["step_id"], "options_presence_states")
        result = await flow.async_step_options_presence_states({"present_states": ["away"], "away_states": ["away"]})
        self.assertEqual(result["errors"]["away_states"], "overlap")
        markers = {key.schema: key for key in result["data_schema"].schema}
        self.assertEqual(markers["present_states"].default(), ["away"])
        self.assertEqual(entry.data, before)
        self.assertEqual(entry.options, {})
        result = await flow.async_step_options_gates()
        schema = result["data_schema"]
        submitted = {"enable_time_gate": False, "enable_presence_gate": True, "presence_entities": []}
        if hasattr(data_entry_flow, "_strip_hidden_fields"):
            schema, submitted = data_entry_flow._strip_hidden_fields(schema, submitted)
        invalid = await flow.async_step_options_gates(schema(submitted))
        self.assertEqual(invalid["errors"], {"presence_entities": "presence_entities_required"})
        self.assertEqual(flow._options["presence_gate"]["entities"], ["person.example"])

    async def test_fresh_disabled_gates_receive_existing_defaults(self):
        flow = flow_module.HumidityIntelligenceConfigFlow()
        flow.hass = self.hass
        await flow.async_step_gates({"enable_time_gate": False, "enable_presence_gate": False})
        self.assertEqual(flow._data["time_gate"]["start"], flow_module.DEFAULT_TIME_START)
        self.assertEqual(flow._data["time_gate"]["end"], flow_module.DEFAULT_TIME_END)
        self.assertEqual(flow._data["presence_gate"]["entities"], [])

    async def test_presence_entity_replacement_requires_mapping_in_setup_and_options(self):
        engine_class = importlib.import_module(PACKAGE + ".automations.engine").HIAutomationEngine
        self.hass.states.async_set("person.example", "home")
        self.hass.states.async_set("binary_sensor.example_presence", "on")
        for setup in (False, True):
            with self.subTest(setup=setup):
                flow, entry = self.options()
                before = copy.deepcopy(entry.data)
                if setup:
                    flow = flow_module.HumidityIntelligenceConfigFlow()
                    flow.hass = self.hass
                    flow._data = copy.deepcopy(before)
                gates = flow.async_step_gates if setup else flow.async_step_options_gates
                states = flow.async_step_presence_states if setup else flow.async_step_options_presence_states
                await gates({"enable_presence_gate": False})
                form = await gates()
                values = {"enable_presence_gate": True, "presence_entities": ["binary_sensor.example_presence"]}
                schema = form["data_schema"]
                if hasattr(data_entry_flow, "_strip_hidden_fields"):
                    schema, values = data_entry_flow._strip_hidden_fields(schema, values)
                form = await gates(schema(values))
                with self.assertRaises(vol.Invalid):
                    form["data_schema"]({})
                rejected = await states({})
                self.assertEqual(rejected["errors"], {"present_states": "required"})
                await states(form["data_schema"]({"present_states": ["on"], "away_states": ["off"]}))
                cfg = flow._data if setup else flow._options
                self.assertEqual(cfg["presence_gate"]["present_states"], ["on"])
                engine = engine_class(self.hass, SimpleNamespace(entry_id="example_mapping", data=cfg, options={}))
                self.assertTrue(engine._gate_evaluation().allowed)
                self.assertEqual(entry.data, before)
                self.assertEqual(entry.options, {})
                # An intentionally empty mapping remains empty on later visits.
                await states({"present_states": [], "away_states": []})
                form = await states()
                self.assertEqual(form["data_schema"]({}), {"present_states": [], "away_states": []})

    async def test_presence_changed_while_disabled_stays_unmapped_after_save(self):
        flow, entry = self.options()
        self.hass.states.async_set("binary_sensor.example_presence", "unknown")
        await flow.async_step_options_gates({
            "enable_presence_gate": False, "presence_entities": ["binary_sensor.example_presence"],
        })
        staged = copy.deepcopy(flow._options)
        self.assertNotIn("present_states", staged["presence_gate"])
        self.assertEqual(entry.options, {})
        # Simulate the explicit final save and a fresh Options session.
        entry.options = staged
        reopened = flow_module.HumidityIntelligenceOptionsFlow(entry)
        reopened.hass = self.hass
        form = await reopened.async_step_options_gates({"enable_presence_gate": True})
        with self.assertRaises(vol.Invalid):
            form["data_schema"]({})
        self.assertEqual(entry.options, staged)

    async def test_presence_reordered_entities_keep_custom_mapping_and_error_values(self):
        flow, entry = self.options()
        entry.data["presence_gate"] = {
            "enabled": True, "entities": ["person.example", "person.example_other"],
            "present_states": ["custom_present"], "away_states": ["custom_away"],
        }
        before = copy.deepcopy(entry.data)
        form = await flow.async_step_options_gates({
            "enable_presence_gate": True, "presence_entities": ["person.example_other", "person.example"],
        })
        self.assertEqual(form["data_schema"]({}), {"present_states": ["custom_present"], "away_states": ["custom_away"]})
        form = await flow.async_step_options_presence_states({"present_states": ["custom"], "away_states": ["custom"]})
        self.assertEqual(form["errors"], {"away_states": "overlap"})
        self.assertEqual(form["data_schema"]({}), {"present_states": ["custom"], "away_states": ["custom"]})
        self.assertEqual(entry.data, before)
        self.assertEqual(entry.options, {})

    async def test_setup_gate_revisit_renders_and_resubmits_staged_values(self):
        flow = flow_module.HumidityIntelligenceConfigFlow()
        flow.hass = self.hass
        _options, entry = self.options()
        flow._data.update(copy.deepcopy(entry.data))
        flow._data["engine_interval_minutes"] = 8
        flow._data["custom_target_low"] = 42.0
        flow._data["custom_target_high"] = 54.0
        before = copy.deepcopy(flow._data)
        result = await flow.async_step_gates()
        markers = {key.schema: key for key in result["data_schema"].schema}
        for key, expected in {
            "enable_time_gate": True, "start_time": "06:15", "end_time": "22:45",
            "outside_action": "pause", "enable_presence_gate": True,
            "presence_entities": ["person.example"],
        }.items():
            self.assertEqual(markers[key].default(), expected)
        submitted = {key: markers[key].default() for key in (
            "enable_time_gate", "enable_presence_gate", "start_time", "end_time",
            "outside_action", "presence_entities",
        )}
        # Leave Advanced collapsed, as the real frontend may omit that section.
        result = await flow.async_step_gates(result["data_schema"](submitted))
        self.assertEqual(result["step_id"], "presence_states")
        await flow.async_step_presence_states(result["data_schema"]({}))
        for key in ("time_gate", "presence_gate", "engine_interval_minutes", "custom_target_low", "custom_target_high"):
            self.assertEqual(flow._data[key], before[key])
        # Revisit, disable (HA 2026.11 omits hidden fields), then re-enable.
        for enabled in (False, True):
            result = await flow.async_step_gates()
            schema = result["data_schema"]
            submitted = {"enable_time_gate": enabled, "enable_presence_gate": enabled}
            if hasattr(data_entry_flow, "_strip_hidden_fields"):
                schema, submitted = data_entry_flow._strip_hidden_fields(schema, submitted)
            await flow.async_step_gates(schema(submitted))
            self.assertEqual(flow._data["time_gate"]["start"], "06:15")
            self.assertEqual(flow._data["time_gate"]["end"], "22:45")
            self.assertEqual(flow._data["presence_gate"]["entities"], ["person.example"])
            self.assertEqual(flow._data["presence_gate"]["present_states"], ["home"])
            self.assertEqual(flow._data["engine_interval_minutes"], 8)
        result = await flow.async_step_presence_states({"present_states": ["away"], "away_states": ["away"]})
        self.assertEqual(result["errors"]["away_states"], "overlap")
        markers = {key.schema: key for key in result["data_schema"].schema}
        self.assertEqual(markers["present_states"].default(), ["away"])
        self.assertEqual(flow._data["presence_gate"]["present_states"], ["home"])
        await flow.async_step_presence_states({"present_states": [], "away_states": []})
        result = await flow.async_step_presence_states()
        self.assertEqual(result["data_schema"]({}), {"present_states": [], "away_states": []})
        result = await flow.async_step_gates()
        invalid = await flow.async_step_gates(result["data_schema"]({
            "enable_time_gate": True, "enable_presence_gate": True, "presence_entities": [],
        }))
        self.assertEqual(invalid["errors"], {"presence_entities": "presence_entities_required"})
        self.assertEqual(flow._data["presence_gate"]["entities"], ["person.example"])

    async def test_options_rejects_unmatched_residual_slope_without_changing_saved_pairs(self):
        flow, entry = self.options()
        entry.data["telemetry"] = [
            {"entity_id": "sensor.example_temp_a", "sensor_type": "temperature", "room": "Room A"},
            {"entity_id": "sensor.example_temp_b", "sensor_type": "temperature", "room": "Room B"},
        ]
        entry.data["slope"] = {"mode": "user_provided",
            "source_entities": ["sensor.example_temp_a"],
            "provided_sensors": ["sensor.example_trend_x"],
            "bindings": {"sensor.example_temp_a": "sensor.example_trend_x"}}
        self.hass.states.async_set("sensor.example_trend_z", "1", {"friendly_name": "Room A slope"})
        before = copy.deepcopy(entry.data)
        result = await flow.async_step_options_slope({
            "slope_mode": "user_provided",
            "slope_sources": ["sensor.example_temp_a", "sensor.example_temp_b"],
            "slope_sensors": ["sensor.example_trend_x", "sensor.example_trend_z"],
        })
        self.assertEqual(result["errors"]["slope_sensors"], "ambiguous_slope_mapping")
        self.assertNotIn("slope", flow._options)
        self.assertEqual(entry.data, before)
        self.assertEqual(entry.options, {})

    async def test_saved_slope_bindings_survive_names_and_prune_deleted_source(self):
        flow, entry = self.options()
        telemetry = [
            {"entity_id": "sensor.example_temp_a", "sensor_type": "temperature", "room": "Room A"},
            {"entity_id": "sensor.example_temp_b", "sensor_type": "temperature", "room": "Room B"},
        ]
        entry.data["telemetry"] = telemetry
        for suffix, room in (("x", "Room A"), ("y", "Room B")):
            self.hass.states.async_set("sensor.example_trend_" + suffix, "1", {"friendly_name": room + " slope"})
        values = {"slope_mode": "user_provided", "slope_sources": [item["entity_id"] for item in telemetry],
                  "slope_sensors": ["sensor.example_trend_y", "sensor.example_trend_x"]}
        result = await flow.async_step_options_slope(values)
        self.assertEqual(result["step_id"], "init")
        bindings = copy.deepcopy(flow._options["slope"]["bindings"])
        self.assertEqual(bindings["sensor.example_temp_a"], "sensor.example_trend_x")
        for suffix in ("x", "y"):
            self.hass.states.async_set("sensor.example_trend_" + suffix, "unavailable", {"friendly_name": "Renamed"})
        await flow.async_step_options_slope(values)
        self.assertEqual(flow._options["slope"]["bindings"], bindings)
        self.assertEqual(entry.options, {})
        flow._purge_deleted_telemetry_associations("sensor.example_temp_a", telemetry[1:])
        self.assertEqual(flow._options["slope"]["bindings"], {"sensor.example_temp_b": "sensor.example_trend_y"})

    async def test_real_registry_provider_identity_and_ambiguity(self):
        registry = er.async_get(self.hass)
        for provider in ("hacs", "marketplace"):
            entry = registry.async_get_or_create("update", provider, "1127166185")
            self.hass.states.async_set(entry.entity_id, "on", {
                "installed_version": "2.1.1", "latest_version": "2.1.2-beta.1",
                "in_progress": False,
            })
            result = observer.update_observation(self.hass)
            self.assertEqual(result["provider"], provider)
            self.assertEqual(result["status"], "reported_update")
            registry.async_remove(entry.entity_id)
        for provider in ("hacs", "marketplace"):
            registry.async_get_or_create("update", provider, "1127166185")
        self.assertEqual(observer.update_observation(self.hass)["reason"], "entity_ambiguous")

    async def test_real_states_and_runtime_imports(self):
        for name in ("sensor", "sensors.core", "automations.engine", "diagnostics"):
            importlib.import_module(PACKAGE + "." + name)
        self.hass.states.async_set("sensor.example_voc", ".6", {"unit_of_measurement": "ppm"})
        config = {"telemetry": [{"entity_id": "sensor.example_voc", "sensor_type": "voc", "level": "level1"}],
                  "aq": {"level1": {"enabled": True, "triggers": ["voc_bad"], "thresholds": {"voc_bad": 600}}}}
        self.assertEqual(aq.capture_configured_aq_evidence(self.hass, config)["bad_trigger_count"], 1)


if __name__ == "__main__":
    unittest.main()
