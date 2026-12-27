"""Disposable real-HA API tests; no integration setup, live target or output calls.

Run with a Python environment containing the supported Home Assistant version:
    python 'tests 2/test_adaptive_ha_native.py'
HA's registries, config-entry state events, state machine, Store and Recorder
serializer are real. The HI parent package is isolated to avoid booting control.
"""
import asyncio
from datetime import timedelta
import gc
import importlib
import json
import logging
from pathlib import Path
import sys
import tempfile
from types import MappingProxyType, ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch
import weakref

from homeassistant import core
from homeassistant.components.diagnostics import ExtendedJSONEncoder
from homeassistant.config_entries import ConfigEntries, ConfigEntry, ConfigEntryState
from homeassistant.const import EntityCategory, EVENT_STATE_CHANGED, __version__ as HA_VERSION
from homeassistant.core import HomeAssistant, Event
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers import area_registry, issue_registry, label_registry, json as ha_json
from homeassistant.helpers.entity import entity_sources
from homeassistant.helpers.entity_platform import EntityPlatform
from homeassistant.helpers.storage import Store
from homeassistant.components.recorder.db_schema import StateAttributes

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = '_hi_adaptive_native'
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT / 'custom_components/humidity_intelligence')]
sys.modules[PACKAGE] = package
coordinator = importlib.import_module(PACKAGE + '.adaptive_output.coordinator')
sensor_module = importlib.import_module(PACKAGE + '.adaptive_output.sensor')
DOMAIN = 'humidity_intelligence'
HA_INSTANCES = []


def tearDownModule():
    """Release native registry caches before storage fragments are finalised."""
    for getter in (er.async_get, dr.async_get, area_registry.async_get, issue_registry.async_get,
                   label_registry.async_get, entity_sources):
        clear = getattr(getter, 'cache_clear', None)
        if callable(clear):
            clear()
    gc.collect()
    if any(reference() is not None for reference in HA_INSTANCES):
        raise AssertionError('Native adaptive fixture retained a Home Assistant instance')
    HA_INSTANCES.clear()


class NativeHomeAssistantTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.hass = HomeAssistant(self.temp.name)
        self.addAsyncCleanup(self.stop_hass)
        HA_INSTANCES.append(weakref.ref(self.hass))
        self.hass.config_entries = ConfigEntries(self.hass, {})
        await self.hass.config_entries.async_initialize()
        setup = getattr(dr, "async_setup", None)
        if setup is not None:
            setup(self.hass)
        await dr.async_load(self.hass)
        await er.async_load(self.hass)
        self.entry = ConfigEntry(
            version=1, minor_version=1, domain=DOMAIN, title='Example HI',
            source='user', unique_id='example-hi', options={}, data={},
            discovery_keys=MappingProxyType({}), subentries_data=None,
            state=ConfigEntryState.LOADED,
        )
        # Register a real entry without loading HI's control integration.
        self.hass.config_entries._entries[self.entry.entry_id] = self.entry
        self.hass.data[DOMAIN] = {self.entry.entry_id: {}}
        self.registry = er.async_get(self.hass)
        device = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={('example', 'example-device')}, name='Example device')
        self.output = self.registry.async_get_or_create(
            'fan', 'example', 'example-fan', suggested_object_id='hi_example_fan',
            config_entry=self.entry, device_id=device.id)
        self.source = self.registry.async_get_or_create(
            'binary_sensor', 'example', 'example-problem',
            suggested_object_id='hi_example_problem', config_entry=self.entry,
            device_id=device.id, original_device_class='problem',
            entity_category=EntityCategory.DIAGNOSTIC)
        self.hass.config_entries.async_update_entry(self.entry, data={
            'zones': {'zone1': {'enabled': True, 'outputs': [self.output.entity_id]}},
            'output_observation': {'enabled': True},
        })
        self.hass.states.async_set(self.output.entity_id, 'on', {'percentage': 50})
        self.hass.states.async_set(self.source.entity_id, 'off')
        for key in coordinator.HELPERS:
            helper = self.registry.async_get_or_create(
                'switch', DOMAIN, f'hi_{self.entry.entry_id}_input_{key}',
                suggested_object_id='hi_example_' + key, config_entry=self.entry)
            self.hass.states.async_set(helper.entity_id, 'on' if key == 'air_control_enabled' else 'off')
        await self.hass.async_block_till_done()

    async def stop_hass(self):
        try:
            # HA was initialised but never started. A normal stop is a no-op.
            await self.hass.async_stop(force=True)
            self.assertIs(self.hass.state, core.CoreState.stopped)
        finally:
            if core.async_get_hass_or_none() is self.hass:
                core._hass.__dict__.clear()
            self.hass = None

    def make_observer(self):
        observer = coordinator.OutputObserver(self.hass, self.entry)
        self.addAsyncCleanup(self.stop_observer, observer)
        return observer

    async def stop_observer(self, observer):
        if observer.active:
            await observer.async_stop()

    async def start_observer(self):
        observer = self.make_observer()
        await observer.async_start()
        self.assertIsNotNone(observer.payload, observer.failure)
        return observer

    async def set_and_observe(self, observer, entity_id, value):
        # HA 2026.5 dispatches indexed state callbacks one event-loop turn
        # later than 2026.9. async_block_till_done does not drain every raw
        # call_soon callback, so await the observer's actual publication.
        published = asyncio.get_running_loop().create_future()
        def on_publish():
            if not published.done():
                published.set_result(None)
        unsubscribe = observer.subscribe(on_publish)
        try:
            self.hass.states.async_set(entity_id, value)
            await asyncio.wait_for(published, timeout=1)
        finally:
            unsubscribe()

    async def test_diagnostics_poll_publishes_on_native_ha_event_loop(self):
        import threading
        from datetime import datetime, timedelta, timezone
        main_sensor = importlib.import_module(PACKAGE + '.sensor')
        runtime = self.hass.data[DOMAIN][self.entry.entry_id]
        runtime.update(config=dict(self.entry.data), options={}, runtime_mode='normal')
        sensor = main_sensor.HIDiagnosticsSensor(self.hass, self.entry.entry_id)
        loop, owner_thread = asyncio.get_running_loop(), threading.get_ident()
        published = []
        real_publish = main_sensor.publish_stability_score
        def publish(data, **kwargs):
            self.assertEqual(threading.get_ident(), owner_thread)
            self.assertIs(asyncio.get_running_loop(), loop)
            published.append(kwargs['observed_at'])
            return real_publish(data, **kwargs)
        start = datetime(2026, 10, 11, 12, tzinfo=timezone.utc)
        with patch.object(main_sensor, 'publish_stability_score', side_effect=publish), \
             patch.object(main_sensor, '_utc_now', side_effect=[start, start + timedelta(seconds=30)]), \
             patch.object(type(self.hass.services), 'async_call') as service_call:
            for _ in range(2):
                # Exercise HA's actual polling dispatcher, which otherwise runs update in its executor.
                await sensor.async_device_update(warning=False)
                self.assertEqual(sensor._attr_extra_state_attributes['stability_score'], runtime['stability_published'])
            service_call.assert_not_called()
        self.assertEqual(published, [start, start + timedelta(seconds=30)])

    async def test_native_lifecycle_and_state_events(self):
        observer = await self.start_observer()
        self.assertIn(self.source.entity_id, observer._watch)
        first = json.dumps(observer.payload)
        await self.set_and_observe(observer, self.source.entity_id, 'on')
        self.assertNotEqual(first, json.dumps(observer.payload))
        self.assertIsNotNone(observer.payload)
        self.assertEqual(observer.payload['observation']['basis'], 'home_assistant_state')
        await observer.async_stop()
        self.assertIsNone(observer.payload)
        self.assertFalse(observer._unsub)
        self.assertIsNone(observer._state_unsub)
        self.assertIsNone(observer._report_unsub)

    async def test_assumed_and_restored_states_do_not_confirm_output_or_linked_fault(self):
        observer = await self.start_observer()
        with patch.object(type(self.hass.services), 'async_call') as service_call:
            for marker, basis in (('assumed_state', 'assumed'), ('restored', 'restored')):
                self.hass.states.async_set(self.output.entity_id, 'on', {marker: True, 'percentage': 100})
                self.hass.states.async_set(self.source.entity_id, 'on', {marker: True})
                observer.refresh()
                record = observer.payload['records'][0]
                self.assertEqual(record['observation_basis'], basis)
                self.assertEqual(record['operation']['state'], 'unknown')
                self.assertIsNone(record['percentage'])
                self.assertEqual(observer.payload['counts']['on'], 0)
                self.assertEqual(observer.payload['coverage']['state'], 'incomplete')
                self.assertEqual({item['code'] for item in record['attention']},
                                 {'state_unknown', 'monitoring_unknown'})
            self.hass.states.async_set(self.output.entity_id, 'on', {'percentage': 100})
            self.hass.states.async_set(self.source.entity_id, 'off')
            observer.refresh()
            self.assertEqual(observer.payload['records'][0]['observation_basis'], 'reported')
            self.assertEqual(observer.payload['counts']['on'], 1)
            self.assertEqual(observer.payload['coverage']['state'], 'complete')
            service_call.assert_not_called()

    async def test_entry_custom_meanings_refresh_and_custody_reload_without_actuation(self):
        meanings = importlib.import_module(PACKAGE + '.adaptive_output.meanings')
        mappings = importlib.import_module(PACKAGE + '.adaptive_output.mappings')
        ident = 'custom_' + 'a' * 32
        library = {ident: {'name': 'Inspect intake', 'classification': 'generic_attention',
                           'instructions': 'Read the device label.'}}
        binding = mappings.bind(dict(self.entry.data), {},
            [coordinator.registry_row(row) for row in self.registry.entities.values()],
            {'output': self.output.entity_id, 'source': self.source.entity_id,
             'semantic': 'generic_attention', 'custom_meaning_id': ident,
             'rule': 'binary_active'}, custom_meanings=library)
        settings = mappings.section({'enabled': True, 'custom_meanings': library,
                                     'confirmations': [binding]})
        self.hass.config_entries.async_update_entry(self.entry, options={'output_observation': settings})
        self.hass.states.async_set(self.source.entity_id, 'on')
        await self.hass.async_block_till_done()
        output_before = self.hass.states.get(self.output.entity_id)
        # Calls to HA services would violate this observer's read-only contract.
        with patch.object(type(self.hass.services), 'async_call') as service_call:
            observer = await self.start_observer()
            attention = observer.payload['attention'][0]
            self.assertEqual(attention['title'], 'Inspect intake')
            self.assertEqual(attention['code'], 'generic_attention')
            self.assertIn('Your guidance: Read the device label.', attention['action'])

            changed = meanings.save_meaning(settings, 'Intake obstruction', 'obstruction', ident,
                                            instructions='Consult the device manual.')
            self.hass.config_entries.async_update_entry(self.entry, options={'output_observation': changed})
            observer.refresh()
            self.assertIsNotNone(observer.payload, observer.failure)
            attention = observer.payload['attention'][0]
            self.assertEqual((attention['title'], attention['code']), ('Intake obstruction', 'obstruction'))
            self.assertIn('Consult the device manual.', attention['action'])
            self.assertEqual(changed['confirmations'][0]['source_identity'], binding['source_identity'])

            await observer.async_stop()
            saved_path = Path(self.temp.name) / '.storage' / observer.store.key
            saved = json.loads(saved_path.read_text())['data']
            self.assertEqual(saved['known'][0]['custom_meaning_id'], ident)
            self.assertNotIn('custom_label', json.dumps(saved))
            self.assertNotIn('custom_instructions', json.dumps(saved))
            self.assertNotIn('Consult the device manual.', json.dumps(saved))
            restarted = await self.start_observer()
            self.assertEqual(restarted.payload['attention'][0]['title'], 'Intake obstruction')

            # A retained off state would be clear under either saved or automatic
            # binary rules, but a deleted definition must block both interpretations.
            self.hass.config_entries.async_update_entry(self.entry, options={
                'output_observation': {**changed, 'custom_meanings': {}}})
            await self.set_and_observe(restarted, self.source.entity_id, 'off')
            self.assertEqual(restarted.payload['coverage']['state'], 'incomplete')
            self.assertEqual(restarted.payload['discovery']['review_count'], 1)
            self.assertEqual(restarted.payload['attention'][0]['code'], 'monitoring_unknown')
            self.assertIn('Saved meaning unavailable', json.dumps(restarted.payload))
            await restarted.async_stop()
            missing_reloaded = await self.start_observer()
            self.assertEqual(missing_reloaded.payload['attention'][0]['code'], 'monitoring_unknown')
            self.assertEqual(missing_reloaded.payload['coverage']['state'], 'incomplete')
            service_call.assert_not_called()
        self.assertIs(self.hass.states.get(self.output.entity_id), output_before)

    async def test_registry_quarantine_survives_real_store_reload(self):
        observer = await self.start_observer()
        self.registry.async_update_entity(self.source.entity_id, original_device_class='battery')
        await self.hass.async_block_till_done()
        self.assertIn(self.source.entity_id, observer.bridge.quarantined)
        await observer.async_stop()
        saved_path = Path(self.temp.name) / '.storage' / observer.store.key
        self.assertTrue(saved_path.exists())
        restarted = await self.start_observer()
        self.assertIn(self.source.entity_id, restarted.bridge.quarantined)
        await self.set_and_observe(restarted, self.source.entity_id, 'on')
        self.assertNotIn(self.source.entity_id, restarted.bridge.quarantined)

    async def test_same_value_report_releases_registry_quarantine(self):
        observer = await self.start_observer()
        self.registry.async_update_entity(self.source.entity_id, original_device_class='battery')
        await self.hass.async_block_till_done()
        self.assertIn(self.source.entity_id, observer.bridge.quarantined)
        state_before = self.hass.states.get(self.source.entity_id)
        self.assertEqual(state_before.state, 'off')
        # Identical state/attributes emits STATE_REPORTED, not STATE_CHANGED.
        await self.set_and_observe(observer, self.source.entity_id, 'off')
        state_after = self.hass.states.get(self.source.entity_id)
        self.assertEqual(state_after.last_changed, state_before.last_changed)
        self.assertEqual(state_after.last_updated, state_before.last_updated)
        self.assertNotIn(self.source.entity_id, observer.bridge.quarantined)
        self.assertEqual(observer.payload['counts']['reporting'], 1)
        self.assertEqual(observer.payload['observation']['physical_freshness'], 'not_established')

    async def test_report_before_registry_change_cannot_release_new_quarantine(self):
        observer = await self.start_observer()
        # HA 2026.5 defers report callback dispatch. Event receipt must not
        # reclassify a pre-registry report as post-registry fresh evidence.
        self.hass.states.async_set(self.source.entity_id, 'off')
        self.registry.async_update_entity(self.source.entity_id, original_device_class='battery')
        await self.hass.async_block_till_done()
        for _ in range(3):
            await asyncio.sleep(0)
        self.assertIn(self.source.entity_id, observer.bridge.quarantined)

    async def test_changed_state_before_registry_change_cannot_release_new_quarantine(self):
        observer = await self.start_observer()
        self.hass.states.async_set(self.source.entity_id, 'on')
        self.registry.async_update_entity(self.source.entity_id, original_device_class='battery')
        await self.hass.async_block_till_done()
        for _ in range(3):
            await asyncio.sleep(0)
        self.assertIn(self.source.entity_id, observer.bridge.quarantined)

    async def test_first_setup_registry_events_accept_current_snapshot(self):
        self.entry._async_set_state(self.hass, ConfigEntryState.SETUP_IN_PROGRESS, None)
        observer = self.make_observer()
        await observer.async_start()
        self.assertIsNone(observer.payload)
        self.assertIsNone(observer.bridge.registry)
        # The first observer sees registry initialization before HI is loaded.
        self.registry.async_update_entity(self.source.entity_id, original_name='Example problem reading')
        await self.hass.async_block_till_done()
        self.assertTrue(observer._registry_event)
        self.entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
        await self.hass.async_block_till_done()
        self.assertIsNotNone(observer.payload, observer.failure)
        self.assertEqual(observer.bridge.quarantined, set())
        self.assertEqual(observer.payload['counts']['available'], 1)
        self.assertEqual(observer.payload['counts']['reporting'], 1)

    async def test_registry_change_while_stopped_is_detected_on_start(self):
        observer = await self.start_observer()
        await observer.async_stop()
        self.registry.async_update_entity(self.source.entity_id, original_device_class='battery')
        await self.hass.async_block_till_done()
        restarted = await self.start_observer()
        self.assertIn(self.source.entity_id, restarted.bridge.quarantined)

    async def test_queued_registry_change_flushes_before_stop(self):
        observer = await self.start_observer()
        self.registry.async_update_entity(self.source.entity_id, original_device_class='battery')
        # Allow the registry event handler to schedule refresh, then stop before
        # the later call_soon callback. Both possible orderings must be safe.
        await asyncio.sleep(0)
        await observer.async_stop()
        restarted = await self.start_observer()
        self.assertIn(self.source.entity_id, restarted.bridge.quarantined)

    async def test_start_during_hi_setup_recovers_when_loaded(self):
        self.entry._async_set_state(self.hass, ConfigEntryState.SETUP_IN_PROGRESS, None)
        observer = self.make_observer()
        await observer.async_start()
        self.assertIsNone(observer.payload)
        self.entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
        await self.hass.async_block_till_done()
        self.assertIsNotNone(observer.payload, observer.failure)

    async def test_real_entry_state_transition_pauses_and_recovers(self):
        observer = await self.start_observer()
        self.entry._async_set_state(self.hass, ConfigEntryState.UNLOAD_IN_PROGRESS, None)
        await self.hass.async_block_till_done()
        self.assertIsNone(observer.payload)
        self.entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
        await self.hass.async_block_till_done()
        self.assertIsNotNone(observer.payload, observer.failure)

    async def test_bad_custody_fails_closed(self):
        observer = self.make_observer()
        await observer.store.async_save({'target_id': 'different-entry', 'known': []})
        await observer.async_start()
        self.assertIsNone(observer.payload)
        self.assertIn('custody', observer.failure)

    async def test_diagnostics_and_custody_round_trip_with_native_serializers(self):
        diagnostics = importlib.import_module(PACKAGE + '.diagnostics')
        observer = await self.start_observer()
        self.hass.data[DOMAIN][self.entry.entry_id]['output_observer'] = observer
        payload = await diagnostics.async_get_config_entry_diagnostics(self.hass, self.entry)
        self.assertTrue(payload['output_observation']['available'])
        encoded = json.dumps(payload, cls=ExtendedJSONEncoder, allow_nan=False)
        wire = ha_json.json_bytes(payload)
        self.assertEqual(json.loads(wire), json.loads(encoded))
        self.assertNotIn(self.entry.entry_id, encoded)
        if HA_VERSION == '2026.12.2':
            # Verify HA's compatibility alias and Fragment path only for this pin.
            import meteorjson
            import orjson
            self.assertIs(orjson, meteorjson)
            self.assertIs(ha_json.orjson, meteorjson)
            wrapped = ha_json.json_bytes({'diagnostics': orjson.Fragment(wire)})
            self.assertEqual(json.loads(wrapped)['diagnostics'], json.loads(encoded))

        expected = json.loads(json.dumps(observer._stored_data(), allow_nan=False))
        self.assertEqual(expected['target_id'], self.entry.entry_id)
        await observer.async_stop()
        self.assertFalse(observer.active)
        reopened = await Store(self.hass, 1, observer.store.key).async_load()
        self.assertEqual(reopened, expected)

    async def add_output_sensor(self):
        platform = EntityPlatform(
            hass=self.hass, logger=logging.getLogger(__name__), domain='sensor',
            platform_name=DOMAIN, platform=None, scan_interval=timedelta(seconds=30),
            entity_namespace=None)
        platform.config_entry = self.entry
        platform.async_prepare()
        self.addAsyncCleanup(platform.async_destroy)
        added = []
        await sensor_module.async_setup_observation(self.hass, self.entry, added.extend)
        entity, = added
        self.addAsyncCleanup(self.stop_observer, entity.observer)
        entity.entity_id = 'sensor.hi_example_output_status'
        await platform.async_add_entities(added)
        await self.hass.async_block_till_done()
        self.assertIs(platform.entities[entity.entity_id], entity)
        return entity

    async def test_monitor_after_rename_proves_sensor_and_checks_current_access(self):
        publications = importlib.import_module(PACKAGE + '.household_publications')
        with patch.object(type(self.hass.services), 'async_call') as service_call:
            sensor = await self.add_output_sensor()
            old = sensor.entity_id
            reader = publications.Publications(self.hass, self.entry)
            def ask(allowed=None):
                user = None if allowed is None else SimpleNamespace(
                    permissions=SimpleNamespace(check_entity=lambda eid, _: eid == allowed))
                return reader.read(user, publications.MONITOR)
            baseline, before = ask()
            self.assertEqual(baseline.status, 'answered')
            other = SimpleNamespace(active=True, payload=sensor.observer.payload)
            with patch.dict(reader.runtime, output_observer=other):
                self.assertEqual(ask()[0].status, 'unavailable')
            self.registry.async_update_entity(old, name='Equipment')
            await self.hass.async_block_till_done()
            result, after = ask()
            self.assertEqual(result.status, 'answered')
            self.assertIsNot(before[0], after[0])
            new = 'sensor.hi_changed_output'
            self.registry.async_update_entity(old, new_entity_id=new)
            await self.hass.async_block_till_done()
            self.hass.states.async_set(old, 'clear', dict(self.hass.states.get(new).attributes))
            await self.set_and_observe(sensor.observer, self.source.entity_id, 'on')
            self.assertEqual(ask(old)[0].status, 'denied')
            self.assertEqual(ask(new)[0].status, 'answered')
            self.assertEqual(ask()[0].status, 'answered')
            self.assertIs(ask()[1][0], self.registry.async_get(new))
            self.hass.states.async_set(new, 'unavailable')
            self.assertEqual(ask()[0].status, 'unavailable')
            self.registry.async_remove(new)
            await self.hass.async_block_till_done()
            self.assertEqual(ask()[0].status, 'unavailable')
            service_call.assert_not_called()

    async def test_output_status_follows_registry_renames_until_removal(self):
        with patch.object(type(self.hass.services), 'async_call') as service_call:
            entity = await self.add_output_sensor()
            observer = self.hass.data[DOMAIN][self.entry.entry_id]['output_observer']
            original = entity.entity_id
            self.assertIs(entity.observer, observer)
            self.assertEqual(self.hass.states.get(original).state, 'clear')
            listener, = observer._listeners
            self.registry.async_update_entity(original, name='Example display name')
            await self.hass.async_block_till_done()
            self.assertEqual(entity.entity_id, original)

            for new_id, value, expected in (
                ('sensor.hi_renamed_status', 'on', 'attention'),
                ('sensor.hi_another_status', 'off', 'clear'),
                (original, 'on', 'attention'),
            ):
                old_id = entity.entity_id
                self.registry.async_update_entity(old_id, new_entity_id=new_id)
                await self.hass.async_block_till_done()
                self.assertEqual(entity.entity_id, new_id)
                self.assertIs(entity.platform.entities[new_id], entity)
                self.assertNotIn(old_id, entity.platform.entities)
                self.assertIsNone(self.registry.async_get(old_id))
                self.assertTrue(observer.active)
                self.assertEqual(len(observer._listeners), 1)
                self.assertIs(observer._listeners[0], listener)
                self.assertNotEqual(self.hass.states.get(new_id).state, 'unavailable')
                await self.set_and_observe(observer, self.source.entity_id, value)
                self.assertIsNone(self.hass.states.get(old_id))
                published = self.hass.states.get(new_id)
                self.assertEqual(published.state, expected)
                self.assertEqual(published.attributes['payload'], observer.payload)

            self.registry.async_remove(entity.entity_id)
            await self.hass.async_block_till_done()
            self.assertFalse(observer.active)
            self.assertFalse(observer._listeners)
            self.assertIsNone(observer._state_unsub)
            self.assertIsNone(observer._report_unsub)
            self.assertIsNone(observer._scheduled)
            self.hass.states.async_set(self.source.entity_id, 'off')
            await self.hass.async_block_till_done()
            self.assertIsNone(self.hass.states.get(original))
            saved = await Store(self.hass, 1, observer.store.key).async_load()
            self.assertEqual(saved['target_id'], self.entry.entry_id)
            service_call.assert_not_called()

    async def test_rename_preserves_unavailable_state_and_disable_stops_observation(self):
        with patch.object(type(self.hass.services), 'async_call') as service_call:
            entity = await self.add_output_sensor()
            self.entry._async_set_state(self.hass, ConfigEntryState.UNLOAD_IN_PROGRESS, None)
            await self.hass.async_block_till_done()
            new_id = 'sensor.hi_example_renamed_status'
            self.registry.async_update_entity(entity.entity_id, new_entity_id=new_id)
            await self.hass.async_block_till_done()
            self.assertIsNone(entity.observer.payload)
            self.assertEqual(self.hass.states.get(new_id).state, 'unavailable')
            self.entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
            await self.hass.async_block_till_done()
            self.assertEqual(self.hass.states.get(new_id).state, 'clear')
            self.registry.async_update_entity(new_id, disabled_by=er.RegistryEntryDisabler.USER)
            await self.hass.async_block_till_done()
            self.assertFalse(entity.observer.active)
            self.assertFalse(entity.observer._listeners)
            self.assertIsNone(self.hass.states.get(new_id))
            service_call.assert_not_called()

    async def test_recorder_serializer_excludes_payload_and_error(self):
        observer = await self.start_observer()
        entity = sensor_module.HIOutputStatusSensor(self.entry.entry_id, observer)
        entity.hass = self.hass
        entity.entity_id = 'sensor.hi_example_output_status'
        entity.platform = SimpleNamespace(platform_name=DOMAIN, config_entry=self.entry)
        await entity.async_internal_added_to_hass()
        self.hass.states.async_set(entity.entity_id, entity.native_value,
            entity.extra_state_attributes, state_info=entity._state_info)
        event = Event(EVENT_STATE_CHANGED, {'new_state': self.hass.states.get(entity.entity_id)})
        recorded = json.loads(StateAttributes.shared_attrs_bytes_from_event(event, None))
        self.assertNotIn('payload', recorded)
        self.assertNotIn('error', recorded)
        self.assertIn('counts', recorded)
        self.assertIn('summary', recorded)

    async def test_optional_setup_exception_does_not_escape(self):
        added = []
        with patch.object(coordinator.OutputObserver, 'async_start', side_effect=RuntimeError('synthetic startup fault')):
            with self.assertLogs(sensor_module.__name__, level='ERROR'):
                await sensor_module.async_setup_observation(self.hass, self.entry, added.extend)
        self.assertEqual(added, [])
        self.assertNotIn('output_observer', self.hass.data[DOMAIN][self.entry.entry_id])


if __name__ == '__main__':
    unittest.main(verbosity=2)
