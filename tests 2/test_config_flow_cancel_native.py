"""Cancel/return transaction regressions with native Home Assistant flow schemas.

Run directly in a supported HA environment, separately from stub-based tests:
    python 'tests 2/test_config_flow_cancel_native.py'
No integration setup, live target, or device services are used.
"""
import copy
from functools import partial
import gc
import importlib
from pathlib import Path
import sys
import tempfile
import time
from types import MappingProxyType, ModuleType, SimpleNamespace
import unittest
import weakref
from unittest.mock import AsyncMock, patch

from homeassistant import core as ha_core
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.helpers import (
    area_registry, device_registry, entity_registry, issue_registry, label_registry,
)

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = '_hi_cancel_native'
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT / 'custom_components/humidity_intelligence')]
sys.modules[PACKAGE] = package
config_flow = importlib.import_module(PACKAGE + '.config_flow')
HA_INSTANCES = []


def tearDownModule():
    """Collect stopped fixture cycles before extension modules are finalized.

    orjson.Fragment retained in cycles can crash during interpreter shutdown in
    the pinned native environment. This is fixture cleanup, not an upstream fix;
    see docs/config-flow-testing.md for the independent reproducer and limits.
    """
    # Registry singleton caches otherwise own stopped instances until module
    # destruction. Clear only the native registries used by this isolated suite.
    for registry in (
        area_registry, device_registry, entity_registry, issue_registry, label_registry,
    ):
        # Older supported HA versions also cache the device registry; newer
        # getters may read hass.data directly and expose no singleton cache.
        clear_cache = getattr(registry.async_get, 'cache_clear', None)
        if callable(clear_cache):
            clear_cache()
    gc.collect()
    if any(reference() is not None for reference in HA_INSTANCES):
        raise AssertionError('Native flow fixture retained a Home Assistant instance')
    HA_INSTANCES.clear()


class NativeCancelTests(unittest.IsolatedAsyncioTestCase):
    async def stop_hass(self, hass):
        """Finish writes and release the test-owned thread-local HA reference."""
        try:
            if hass.state is not ha_core.CoreState.stopped:
                await hass.async_stop(force=True)
        finally:
            # HA's native test fixtures also reset this per-thread reference.
            if ha_core.async_get_hass_or_none() is hass:
                ha_core._hass.__dict__.clear()
            if getattr(self, 'hass', None) is hass:
                self.hass = None

    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.hass = HomeAssistant(self.temp.name)
        HA_INSTANCES.append(weakref.ref(self.hass))
        # This fixture never starts HA. force=True runs its shutdown lifecycle
        # even in not_running state, before the temporary storage is removed.
        self.addAsyncCleanup(self.stop_hass, self.hass)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        await self.hass.config_entries.async_initialize()
        setup = getattr(device_registry, "async_setup", None)
        if setup is not None:
            setup(self.hass)
        await device_registry.async_load(self.hass)
        await entity_registry.async_load(self.hass)
        await area_registry.async_load(self.hass)
        self.sensor = dict(entity_id='sensor.example_humidity', sensor_type='humidity',
                           level='level1', room='Example room', friendly_name='Example room')
        self.entry = SimpleNamespace(data={'telemetry': [self.sensor]}, options={})

    def flow(self, options=False):
        if options:
            flow = config_flow.HumidityIntelligenceOptionsFlow(self.entry)
        else:
            flow = config_flow.HumidityIntelligenceConfigFlow()
            flow._telemetry = [copy.deepcopy(self.sensor)]
            flow._data['telemetry'] = flow._telemetry
            flow._data['telemetry_edit_index'] = 0
        flow.hass = self.hass
        return flow

    def outdoor_pair(self):
        registry = entity_registry.async_get(self.hass)
        return {role: registry.async_get_or_create('sensor', 'example', 'outside_' + role)
                for role in ('temperature', 'humidity')}

    async def test_presence_requires_an_entity_before_staging_gate_changes(self):
        original = {'enabled': True, 'entities': ['person.example'], 'present_states': ['home']}
        self.entry.data['presence_gate'] = copy.deepcopy(original)
        for options in (False, True):
            with self.subTest(options=options):
                flow = self.flow(options)
                step = flow.async_step_options_gates if options else flow.async_step_gates
                staged = flow._options if options else flow._data
                if not options:
                    staged['presence_gate'] = copy.deepcopy(original)
                before = copy.deepcopy(staged)
                form = await step()
                submission = form['data_schema']({
                    'enable_presence_gate': True, 'presence_entities': [], 'alert_only_mode': True,
                    'show_advanced_options': {'engine_interval_minutes': 3},
                })
                error = await step(submission)
                self.assertEqual(error['errors'], {'presence_entities': 'presence_entities_required'})
                self.assertEqual(staged, before)
                self.assertEqual(self.entry.data['presence_gate'], original)
                retry = error['data_schema']({'show_advanced_options': {}})
                self.assertTrue(retry['enable_presence_gate'])
                self.assertTrue(retry['alert_only_mode'])
                self.assertEqual(retry['presence_entities'], [])
                self.assertEqual(retry['show_advanced_options']['engine_interval_minutes'], 3)
                retry = error['data_schema']({'presence_entities': ['person.example']})
                self.assertNotIn('show_advanced_options', retry)
                mapping = await step(retry)
                self.assertEqual(mapping['step_id'], 'options_presence_states' if options else 'presence_states')
                self.assertEqual(mapping['data_schema']({})['present_states'], ['home'])
                self.assertEqual(staged['engine_interval_minutes'], 3)

    async def test_setup_custom_ranges_keep_entered_values_until_the_pair_is_valid(self):
        for mode, low, high, invalid, valid, error_key in (
            ('target_profile', 'custom_target_low', 'custom_target_high', (55, 54), (48, 60), 'humidity_range_invalid'),
            ('temperature_comfort_mode', 'temperature_comfort_custom_low', 'temperature_comfort_custom_high',
             (22, 22), (19, 23), 'temperature_range_invalid'),
        ):
            with self.subTest(mode=mode):
                flow = self.flow()
                before = copy.deepcopy(flow._data)
                form = await flow.async_step_gates()
                error = await flow.async_step_gates(form['data_schema']({
                    mode: 'custom', 'enable_time_gate': True, 'start_time': '08:30:00',
                    'show_advanced_options': {low: invalid[0], high: invalid[1], 'engine_interval_minutes': 3},
                }))
                self.assertEqual(error['errors'], {'base': error_key})
                self.assertEqual(flow._data, before)
                self.assertFalse(error['data_schema'].schema['show_advanced_options'].options['collapsed'])
                omitted = error['data_schema']({})
                self.assertNotIn('show_advanced_options', omitted)
                error = await flow.async_step_gates(omitted)
                self.assertEqual(error['errors'], {'base': error_key})
                self.assertEqual(flow._data, before)
                retry = error['data_schema']({'show_advanced_options': {}})
                advanced = retry['show_advanced_options']
                self.assertEqual((advanced[low], advanced[high]), invalid)
                self.assertEqual(advanced['engine_interval_minutes'], 3)
                self.assertEqual(retry[mode], 'custom')
                self.assertEqual(retry['start_time'], '08:30:00')
                advanced.update({low: valid[0], high: valid[1]})
                result = await flow.async_step_gates(retry)
                self.assertEqual(result['step_id'], 'telemetry')
                self.assertEqual((flow._data[low], flow._data[high]), valid)
                self.assertEqual(flow._data['engine_interval_minutes'], 3)

    async def test_setup_sensor_forward_and_zones_back_follow_temperature_inventory(self):
        for with_temperature in (False, True):
            with self.subTest(with_temperature=with_temperature):
                flow = self.flow()
                if with_temperature:
                    flow._telemetry.append(dict(self.sensor, entity_id='sensor.example_temperature', sensor_type='temperature'))
                sensors = await flow.async_step_telemetry()
                choices = next(iter(sensors['data_schema'].schema.values())).config['options']
                next_label = next(choice['label'] for choice in choices if choice['value'] == 'done')
                self.assertEqual(next_label, 'Continue to temperature change settings' if with_temperature else 'Continue to zones')
                next_page = await flow.async_step_telemetry({'action': 'done'})
                if with_temperature:
                    self.assertEqual(next_page['step_id'], 'slope')
                    next_page = await flow.async_step_slope({'slope_mode': 'none'})
                self.assertEqual(next_page['step_id'], 'zones')
                back = next_page['menu_options'][-1]
                self.assertEqual(back, 'zones_back' if with_temperature else 'telemetry')
                self.assertEqual((await getattr(flow, 'async_step_' + back)())['step_id'],
                                 'slope' if with_temperature else 'telemetry')

    async def test_retired_clock_preferences_disappear_on_save(self):
        from homeassistant import config_entries
        sensors = self.outdoor_pair()
        for legacy in (True, False):
            with self.subTest(legacy=legacy):
                station = {role: record.id for role, record in sensors.items()}
                old = {**station, 'use_ha_report_times': legacy, 'system_effort_views': []}
                entry = ConfigEntry(domain='humidity_intelligence', version=1,
                    minor_version=config_flow.HumidityIntelligenceConfigFlow.MINOR_VERSION,
                    title='Example HI', source='user', unique_id=None, discovery_keys=MappingProxyType({}),
                    subentries_data=[], data={'telemetry': [self.sensor]}, options={'ventilation_guidance': old})
                manager = self.hass.config_entries
                manager._entries[entry.entry_id] = entry
                with patch.object(config_entries, '_async_get_flow_handler', return_value=config_flow.HumidityIntelligenceConfigFlow):
                    root = await manager.options.async_init(entry.entry_id)
                post = partial(manager.options.async_configure, root['flow_id'])
                await post({'next_step_id': 'options_sensors'})
                form = await post({'action': 'ventilation_guidance'})
                self.assertNotIn('use_ha_report_times', {str(k) for k in form['data_schema'].schema})
                await post({role: record.entity_id for role, record in sensors.items()})
                await post({'next_step_id': 'options_done'})
                saved = entry.options['ventilation_guidance']
                self.assertNotIn('use_ha_report_times', saved)
                self.assertEqual(saved['system_effort_views'], [])
                self.assertEqual(saved['temperature'], station['temperature'])

    async def test_guidance_options_exit_and_save_without_adding_an_indoor_sensor(self):
        from homeassistant import config_entries

        sensors = self.outdoor_pair()
        station = {role: record.entity_id for role, record in sensors.items()}
        entry = ConfigEntry(domain='humidity_intelligence', version=1,
            minor_version=config_flow.HumidityIntelligenceConfigFlow.MINOR_VERSION,
            title='Example HI', source='user', unique_id=None, discovery_keys=MappingProxyType({}),
            subentries_data=[], data={'telemetry': [self.sensor]}, options={'custom_target_low': 48})
        manager = self.hass.config_entries
        manager._entries[entry.entry_id] = entry
        for action in ('save', 'back', 'disable'):
            with self.subTest(action=action):
                before = dict(entry.options)
                with patch.object(config_entries, '_async_get_flow_handler',
                                  return_value=config_flow.HumidityIntelligenceConfigFlow):
                    root = await manager.options.async_init(entry.entry_id)
                post = partial(manager.options.async_configure, root['flow_id'])
                await post({'next_step_id': 'options_sensors'})
                await post({'action': 'ventilation_guidance'})
                if action == 'save':
                    invalid = await post({'temperature': station['temperature']})
                    self.assertIn('humidity', invalid['errors'])
                settings = await post(station if action == 'save' else {'action': action})
                self.assertEqual(settings['step_id'], 'init')
                self.assertIn('options_done', settings['menu_options'])
                await post({'next_step_id': 'options_sensors'})
                await post({'action': 'add'})
                self.assertIn('entity_id', (await post({}))['errors'])
                sensors_menu = await post({'action': 'back'})
                self.assertEqual(sensors_menu['step_id'], 'options_telemetry')
                settings = await post({})
                self.assertEqual(settings['step_id'], 'init')
                self.assertEqual(dict(entry.options), before)
                self.assertEqual((await post({'next_step_id': 'options_done'}))['type'], 'create_entry')
                guidance = entry.options['ventilation_guidance']
                if action == 'save':
                    self.assertNotIn('use_ha_report_times', guidance)
                if action == 'disable':
                    self.assertEqual(guidance, {})
                else:
                    self.assertEqual(guidance['temperature'], sensors['temperature'].id)
                    self.assertEqual(guidance['humidity'], sensors['humidity'].id)
                self.assertEqual(entry.options['custom_target_low'], 48)
                self.assertEqual(entry.data['telemetry'], [self.sensor])
                self.assertNotIn('telemetry', entry.options)

    async def test_no_aq_backtrack_to_sensors_and_finish_once(self):
        """Back from Alerts must let someone add the missing AQ sensor."""
        from homeassistant import config_entries

        manager = self.hass.config_entries
        with patch.object(config_entries, '_async_get_flow_handler',
                          return_value=config_flow.HumidityIntelligenceConfigFlow):
            page = await manager.flow.async_init('humidity_intelligence', context={'source': 'user'})
        post = partial(manager.flow.async_configure, page['flow_id'])

        async def step(target, **values):
            result = await post(values)
            self.assertEqual(result.get('step_id'), target, (values, result.get('errors')))
            self.assertFalse(result.get('errors'))
            return result

        await step('gates')
        await step('telemetry')
        await step('telemetry_add', action='add')
        await step('telemetry', action='save', entity_id=self.sensor['entity_id'],
                   sensor_type='humidity', room='Study', level='level1')
        await step('zones', action='done')
        await step('humidifiers', next_step_id='zones_done')
        await step('aq_skip', next_step_id='humidifiers_done')
        await step('alerts')
        empty = await step('aq_skip', next_step_id='alerts_back')
        self.assertIn('action', empty['data_schema'].schema)
        await step('humidifiers', action='back')
        await step('zones', next_step_id='humidifiers_back')
        await step('telemetry', next_step_id='telemetry')
        await step('telemetry_add', action='add')
        await step('telemetry', action='save', entity_id='sensor.example_co2',
                   sensor_type='co2', room='Study', level='level1')
        await step('zones', action='done')
        await step('humidifiers', next_step_id='zones_done')
        aq = await step('aq', next_step_id='humidifiers_done')
        self.assertIn('aq_level1', aq['menu_options'])
        await step('humidifiers', next_step_id='aq_back')
        await step('aq', next_step_id='humidifiers_done')
        await step('alerts', next_step_id='aq_done')
        await step('aq', next_step_id='alerts_back')
        await step('alerts', next_step_id='aq_done')
        await step('ui_install', next_step_id='alerts_done')
        self.assertEqual(manager.async_entries('humidity_intelligence'), [])
        with patch.object(manager, 'async_setup', return_value=True):
            saved = await post({})
        self.assertEqual(saved['type'], 'create_entry')
        self.assertEqual([t['sensor_type'] for t in saved['result'].data['telemetry']], ['humidity', 'co2'])
        self.assertEqual(len(manager.async_entries('humidity_intelligence')), 1)
        self.assertFalse(manager.flow.async_progress())

    async def test_temperature_navigation_back_preserves_confirmed_settings(self):
        from homeassistant import config_entries

        manager = self.hass.config_entries
        with patch.object(config_entries, '_async_get_flow_handler',
                          return_value=config_flow.HumidityIntelligenceConfigFlow):
            page = await manager.flow.async_init('humidity_intelligence', context={'source': 'user'})
        post = partial(manager.flow.async_configure, page['flow_id'])
        await post({})
        await post({})
        await post({'action': 'add'})
        await post({'action': 'save', 'entity_id': 'sensor.example_temperature',
                    'sensor_type': 'temperature', 'room': 'Study', 'level': 'level1'})
        self.assertEqual((await post({'action': 'done'}))['step_id'], 'slope')
        self.assertEqual((await post({'slope_mode': 'skip'}))['step_id'], 'zones')
        trend = await post({'next_step_id': 'zones_back'})
        self.assertEqual(trend['data_schema']({})['slope_mode'], 'skip')
        retry = await post({'slope_mode': 'user_provided'})
        self.assertIn('slope_sensors', retry['errors'])
        sensors = await post({'slope_mode': 'user_provided', 'action': 'back'})
        self.assertEqual(sensors['step_id'], 'telemetry')
        resumed = await post({'action': 'done'})
        self.assertEqual(resumed['data_schema']({})['slope_mode'], 'skip')
        self.assertEqual((await post({}))['step_id'], 'zones')
        manager.flow.async_abort(page['flow_id'])
        self.assertFalse(manager.flow.async_progress())
        self.assertEqual(manager.async_entries('humidity_intelligence'), [])

    async def test_temperature_navigation_replacement_requires_a_new_provider(self):
        from homeassistant import config_entries

        with patch.object(config_entries, '_async_get_flow_handler',
                          return_value=config_flow.HumidityIntelligenceConfigFlow):
            page = await self.hass.config_entries.flow.async_init('humidity_intelligence', context={'source': 'user'})
        post = partial(self.hass.config_entries.flow.async_configure, page['flow_id'])
        await post({})
        await post({})
        await post({'action': 'add'})
        await post({'action': 'save', 'entity_id': 'sensor.first', 'sensor_type': 'temperature',
                    'room': 'Study', 'level': 'level1'})
        await post({'action': 'done'})
        await post({'slope_mode': 'user_provided', 'show_advanced_options': {'slope_sensors': ['sensor.trend']}})
        await post({'next_step_id': 'zones_back'})
        self.assertEqual((await post({}))['step_id'], 'zones')
        await post({'next_step_id': 'zones_back'})
        await post({'action': 'back'})
        await post({'action': 'manage'})
        await post({'action': 'edit', 'selection': '0'})
        await post({'action': 'save', 'entity_id': 'sensor.second', 'sensor_type': 'temperature',
                    'room': 'Kitchen', 'level': 'level2'})
        trend = await post({'action': 'done'})
        self.assertEqual(trend['step_id'], 'slope')
        retry = await post({})
        self.assertEqual(retry['step_id'], 'slope')
        self.assertIn('slope_sensors', retry['errors'])
        valid = await post({'show_advanced_options': {'slope_sensors': ['sensor.new_trend']}})
        self.assertEqual(valid['step_id'], 'zones')
        await post({'next_step_id': 'zones_done'})
        await post({'next_step_id': 'humidifiers_done'})
        await post({})
        await post({'next_step_id': 'alerts_done'})
        with patch.object(self.hass.config_entries, 'async_setup', return_value=True):
            finished = await post({})
        slope = finished['result'].data['slope']
        self.assertEqual(slope['bindings'], {'sensor.second': 'sensor.new_trend'})
        self.assertNotIn('sensor.trend', slope['provided_sensors'])

    async def test_setup_temperature_sources_follow_inventory_until_explicitly_selected(self):
        first, second = 'sensor.kitchen', 'sensor.study'
        for advanced, expected in ((None, [first, second]), ({}, [first, second]),
                                   ({'slope_sources': [first]}, [first]),
                                   ({'slope_sources': ['sensor.external']}, ['sensor.external'])):
            with self.subTest(advanced=advanced):
                flow = self.flow()
                flow._telemetry.append(dict(self.sensor, entity_id=first, room='Kitchen', sensor_type='temperature'))
                page = await flow.async_step_telemetry_done()
                fields = {} if advanced is None else {'show_advanced_options': advanced}
                await flow.async_step_slope(page['data_schema'](fields))
                back = await flow.async_step_zones_back()
                await flow.async_step_slope(back['data_schema']({'action': 'back'}))
                await flow.async_step_telemetry_add({
                    'action': 'save', 'entity_id': second, 'room': 'Study',
                    'sensor_type': 'temperature', 'level': 'level1',
                })
                page = await flow.async_step_telemetry_done()
                await flow.async_step_slope(page['data_schema']({}))
                self.assertEqual(flow._data['slope']['source_entities'], expected)

    async def test_temperature_navigation_override_and_multiple_sources(self):
        flow = self.flow()
        sensors = [dict(self.sensor, entity_id='sensor.' + name, room=name, sensor_type='temperature')
                   for name in ('study', 'kitchen')]
        flow._telemetry = copy.deepcopy(sensors)
        for mode in ('hi_calculates', 'user_provided'):
            custom = {'slope_mode': mode, 'slope_sources': ['sensor.external'],
                      'slope_sensors': ['sensor.trend'], 'show_temperature_chips': False}
            self.assertEqual((await flow.async_step_slope(custom))['step_id'], 'zones')
            saved = copy.deepcopy(flow._data['slope'])
            returned = await flow.async_step_zones_back()
            self.assertEqual((await flow.async_step_slope(returned['data_schema']({})))['step_id'], 'zones')
            self.assertEqual(saved, flow._data['slope'])
        for change in ('remove', 'move'):
            flow._telemetry = copy.deepcopy(sensors)
            await flow.async_step_slope({'slope_mode': 'user_provided',
                                         'slope_sensors': ['sensor.study_trend', 'sensor.kitchen_trend'],
                                         'slope_sources': ['sensor.study', 'sensor.kitchen']})
            self.assertEqual(len(flow._data['slope']['bindings']), 2)
            if change == 'remove':
                flow._telemetry.pop()
            else:
                flow._telemetry[0].update(level='level2', room='Office')
            step = await flow.async_step_slope()
            result = await flow.async_step_slope(step['data_schema']({}))
            self.assertIn('slope_sensors', result.get('errors') or {})

    async def test_temperature_navigation_advanced_reassignment_needs_exact_confirmation(self):
        for options in (False, True):
            with self.subTest(options=options):
                flow = self.flow(options)
                step = flow.async_step_options_slope if options else flow.async_step_slope
                target = flow._options if options else flow._data
                rows = [dict(self.sensor, sensor_type='temperature', entity_id='sensor.' + name, room=name)
                        for name in ('study', 'kitchen')]
                if options:
                    self.entry.data['telemetry'] = rows
                else:
                    flow._telemetry = rows

                def values(source):
                    return {'slope_mode': 'user_provided', 'show_advanced_options': {
                        'slope_sources': [source], 'slope_sensors': ['sensor.trend']}}

                await step(values('sensor.study'))
                before = copy.deepcopy(target['slope'])
                form = await step()
                self.assertNotIn('confirm_trend', form['data_schema'].schema)
                moved = values('sensor.kitchen')
                review = await step(form['data_schema'](moved))
                self.assertIn('confirm_trend', review['data_schema'].schema)
                self.assertEqual(target['slope'], before)
                other = dict(values('sensor.external'), confirm_trend=True)
                changed = await step(review['data_schema'](other))
                self.assertIn('confirm_trend', changed['data_schema'].schema)
                self.assertEqual(target['slope'], before)
                saved = await step(changed['data_schema'](other))
                self.assertEqual(saved['step_id'], 'init' if options else 'zones')
                self.assertEqual(target['slope']['bindings'], {'sensor.external': 'sensor.trend'})
                self.assertNotIn('confirm_trend', target['slope'])

    async def test_implicit_legacy_sources_only_require_review_for_a_moved_provider(self):
        runtime = importlib.import_module(PACKAGE + '.sensors.slope')
        source, trend = 'sensor.study_temperature', 'sensor.trend'
        self.entry.data['telemetry'] = [
            dict(self.sensor, sensor_type='temperature', entity_id=source, room='Study')
        ]
        for sources in ({}, {'source_entities': []}):
            with self.subTest(sources=sources):
                self.entry.options = {'slope': dict(mode='user_provided', provided_sensors=[trend], **sources)}
                self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], {source: trend})
                flow = self.flow(True)
                step = flow.async_step_options_slope
                page = await step()
                result = await step(page['data_schema']({'show_advanced_options': {}}))
                self.assertEqual(result['step_id'], 'init')
                self.assertEqual((await flow.async_step_options_done())['data']['slope']['bindings'], {source: trend})

                flow = self.flow(True)
                step = flow.async_step_options_slope
                page = await step()
                changed = {'show_advanced_options': {'slope_sources': ['sensor.new_temperature']}}
                review = await step(page['data_schema'](changed))
                self.assertEqual(review['errors']['base'], 'review_trend_pairing')
                self.assertNotIn('bindings', flow._options['slope'])

    async def test_adding_temperature_preserves_implicit_legacy_sources_on_reload(self):
        runtime = importlib.import_module(PACKAGE + '.sensors.slope')
        sources = ['sensor.example_a', 'sensor.example_b']
        trends = ['sensor.study_trend', 'sensor.kitchen_trend']
        self.entry.data['telemetry'] = [
            dict(self.sensor, sensor_type='temperature', entity_id=eid, room=name)
            for eid, name in zip(sources, ('Study', 'Kitchen'), strict=True)
        ]
        self.entry.options = {'slope': dict(mode='user_provided', provided_sensors=trends)}
        expected = dict(zip(sources, trends, strict=True))
        self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], expected)
        flow = self.flow(True)
        await flow.async_step_options_telemetry_add({
            'action': 'save', 'sensor_type': 'temperature', 'entity_id': 'sensor.example_c',
            'room': 'Hall', 'level': 'level1',
        })
        self.entry.options = (await flow.async_step_options_done())['data']
        self.assertEqual(len(self.entry.options['telemetry']), 3)
        self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], expected)

    async def test_legacy_room_swap_requires_review_even_with_the_same_sources(self):
        sources = ['sensor.example_a', 'sensor.example_b']
        trends = ['sensor.study_trend', 'sensor.kitchen_trend']
        self.entry.data['telemetry'] = [
            dict(self.sensor, sensor_type='temperature', entity_id=eid, room=name)
            for eid, name in zip(sources, ('Study', 'Kitchen'), strict=True)
        ]
        self.entry.options = {'slope': dict(mode='user_provided', source_entities=sources,
                                            provided_sensors=trends)}
        for via_form in (False, True):
            flow = self.flow(True)
            for index, room in enumerate(('Kitchen', 'Study')):
                await flow.async_step_options_telemetry_manage({'selection': str(index), 'action': 'edit'})
                await flow.async_step_options_telemetry_edit({'action': 'save', 'room': room})
            if via_form:
                step = flow.async_step_options_slope
                page = await step()
                review = await step(page['data_schema']({'show_advanced_options': {}}))
                self.assertEqual(review['errors']['base'], 'review_trend_pairing')
                self.assertNotIn('bindings', self.entry.options['slope'])
                await step(review['data_schema']({'show_advanced_options': {}, 'confirm_trend': True}))
            saved = (await flow.async_step_options_done())['data']
            expected = trends[::-1] if via_form else trends
            self.assertEqual(saved['slope']['bindings'], dict(zip(sources, expected, strict=True)))

    async def test_options_deleting_trend_source_cannot_reassign_on_save_or_reopen(self):
        runtime = importlib.import_module(PACKAGE + '.sensors.slope')
        a, b, trend = 'sensor.example_a', 'sensor.example_b', 'sensor.example_trend'
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                self.entry.data['telemetry'] = [
                    dict(self.sensor, sensor_type='temperature', entity_id=source, room=room)
                    for source, room in ((a, 'Study'), (b, 'Kitchen'))
                ]
                slope = {'mode': 'user_provided', 'source_entities': [a], 'provided_sensors': [trend]}
                if not legacy:
                    slope['bindings'] = {a: trend}
                self.entry.options = {'slope': slope}
                self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], {a: trend})
                flow = self.flow(True)
                await flow.async_step_options_telemetry_manage({'selection': '0', 'action': 'delete'})
                self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], {a: trend})
                self.entry.options = (await flow.async_step_options_done())['data']
                self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], {})
                reopened = self.flow(True)
                step = reopened.async_step_options_slope
                page = await step()
                review = await step(page['data_schema']({'show_advanced_options': {}}))
                self.assertIn('confirm_trend', review['data_schema'].schema)
                self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], {})
                done = await step(review['data_schema']({'show_advanced_options': {}, 'confirm_trend': True}))
                self.assertEqual(done['step_id'], 'init')
                self.entry.options = (await reopened.async_step_options_done())['data']
                self.assertEqual(runtime.build_slope_entities(self.hass, self.entry)[2], {b: trend})

    def room_grants(self):
        self.entry.entry_id = 'example'
        rooms = [{'key': 'one', 'display_name': 'Study'}, {'key': 'two', 'display_name': 'Kitchen'}]
        runtime = {'guidance_publication': (time.time() + 90, SimpleNamespace(attributes={'rooms': rooms}))}
        self.hass.data[config_flow.DOMAIN] = {self.entry.entry_id: runtime}
        self.entry.options = {
            channel: list(config_flow.room_choices(rooms, channel))[:1] for channel in config_flow.ROOM_OPTIONS
        }
        return runtime, rooms

    async def test_room_grants_require_the_displayed_choices_before_replacement(self):
        for change in ('withdraw', 'rename'):
            with self.subTest(change=change):
                runtime, rooms = self.room_grants()
                flow = self.flow(True)
                page = await flow.async_step_options_answer_rooms()
                submitted = page['data_schema']({})
                if change == 'withdraw':
                    runtime.pop('guidance_publication')
                else:
                    rooms[0]['display_name'] = 'Hall'
                result = await flow.async_step_options_answer_rooms(submitted)
                self.assertEqual(result['reason'], 'answer_access_changed')
                self.assertEqual(flow._options, self.entry.options)
                self.assertFalse(flow._submitted_access)

    async def test_unavailable_room_form_cannot_clear_hidden_grants(self):
        runtime, _ = self.room_grants()
        runtime.pop('guidance_publication')
        flow = self.flow(True)
        page = await flow.async_step_options_answer_rooms()
        await flow.async_step_options_answer_rooms(page['data_schema']({}))
        self.assertFalse(flow._submitted_access)
        saved = (await flow.async_step_options_done())['data']
        self.assertEqual(saved, self.entry.options)

    async def test_remove_one_room_grant_without_current_guidance(self):
        for unavailable in ("missing", "expired", "empty"):
            with self.subTest(unavailable=unavailable):
                runtime, rows = self.room_grants()
                if unavailable == "missing":
                    runtime.pop("guidance_publication")
                elif unavailable == "empty":
                    rows.clear()
                else:
                    runtime["guidance_publication"] = (time.time() - 1, runtime["guidance_publication"][1])
                flow = self.flow(True)
                schema = (await flow.async_step_options_answer_rooms())["data_schema"]
                for channel in config_flow.ROOM_OPTIONS:
                    remove, = schema.schema[channel].config["options"]
                    self.assertNotIn("Study", str(remove))
                    self.assertNotIn("Kitchen", str(remove))
                await flow.async_step_options_answer_rooms(schema({channel: [remove["value"]]}))
                saved = (await flow.async_step_options_done())["data"]
                self.assertEqual(saved, {**self.entry.options, channel: []})

    async def test_unshareable_names_require_explicit_withdrawal_for_each_route(self):
        _, rooms = self.room_grants()
        for room in rooms:
            room['display_name'] = 'Private label'
        flow = self.flow(True)
        page = await flow.async_step_options_answer_rooms()
        await flow.async_step_options_answer_rooms(page['data_schema']({}))
        self.assertFalse(flow._submitted_access)
        self.assertEqual((await flow.async_step_options_done())['data'], self.entry.options)

        flow = self.flow(True)
        page = await flow.async_step_options_answer_rooms()
        channel = config_flow.ROOM_OPTIONS[0]
        field = page['data_schema'].schema[channel]
        remove, = field.config['options']
        self.assertNotIn('Private label', str(remove))
        await flow.async_step_options_answer_rooms(page['data_schema']({channel: [remove['value']]}))
        saved = (await flow.async_step_options_done())['data']
        self.assertEqual(saved, {**self.entry.options, channel: []})

    async def test_partial_roster_replaces_only_edited_destinations(self):
        approved_names = importlib.import_module(PACKAGE + '.helpers.conversation').approved_names
        _, rooms = self.room_grants()
        changed, untouched, hidden = config_flow.ROOM_OPTIONS
        for channel in (changed, untouched):
            self.entry.options[channel] = list(config_flow.room_choices(rooms, channel))
        missing = rooms.pop(0)
        flow = self.flow(True)
        page = await flow.async_step_options_answer_rooms()
        await flow.async_step_options_answer_rooms(page['data_schema']({changed: []}))
        saved = (await flow.async_step_options_done())['data']
        self.assertEqual(saved, {**self.entry.options, changed: []})
        self.assertFalse(approved_names(rooms, hidden, saved))
        rooms.append(missing)
        self.assertEqual(approved_names(rooms, hidden, saved), {'Study'})
        self.assertEqual(approved_names(rooms, untouched, saved), {'Study', 'Kitchen'})
        self.assertFalse(approved_names(rooms, changed, saved))

    async def test_partial_roster_allows_explicit_removal_of_only_missing_names(self):
        _, rooms = self.room_grants()
        mixed, hidden, untouched = config_flow.ROOM_OPTIONS
        self.entry.options[mixed] = list(config_flow.room_choices(rooms, mixed))
        rooms.pop(0)
        flow = self.flow(True)
        schema = (await flow.async_step_options_answer_rooms())['data_schema']
        edit = schema({})
        for channel in (mixed, hidden):
            available = config_flow.room_choices(rooms, channel)
            actions = [item for item in schema.schema[channel].config['options'] if item['value'] not in available]
            remove, = actions
            self.assertNotIn('Study', str(remove))
            edit[channel].append(remove['value'])
        await flow.async_step_options_answer_rooms(schema(edit))
        saved = (await flow.async_step_options_done())['data']
        self.assertEqual(saved, {mixed: list(config_flow.room_choices(rooms, mixed)),
                                 hidden: [], untouched: self.entry.options[untouched]})

    async def test_partial_roster_cannot_restore_concurrently_withdrawn_access(self):
        edited, untouched, _ = config_flow.ROOM_OPTIONS
        for withdrawn in (edited, untouched):
            with self.subTest(withdrawn=withdrawn):
                _, rooms = self.room_grants()
                self.entry.options[untouched] = list(config_flow.room_choices(rooms, untouched))
                rooms.pop(0)
                flow = self.flow(True)
                schema = (await flow.async_step_options_answer_rooms())['data_schema']
                selection = list(config_flow.room_choices(rooms, edited))
                await flow.async_step_options_answer_rooms(schema({edited: selection}))
                self.entry.options = {**self.entry.options, withdrawn: []}
                result = await flow.async_step_options_done()
                if withdrawn == edited:
                    self.assertEqual(result['reason'], 'answer_access_changed')
                else:
                    self.assertEqual(result['data'], {**self.entry.options, edited: selection})

    async def test_room_grants_follow_choices_across_refresh_and_allow_explicit_clearing(self):
        runtime, rooms = self.room_grants()
        flow = self.flow(True)
        page = await flow.async_step_options_answer_rooms()
        runtime['guidance_publication'] = (time.time() + 90, SimpleNamespace(attributes={'rooms': rooms[::-1]}))
        channel = config_flow.ROOM_OPTIONS[0]
        await flow.async_step_options_answer_rooms(page['data_schema']({channel: []}))
        saved = (await flow.async_step_options_done())['data']
        self.assertEqual(saved, {**self.entry.options, channel: []})
        flow = self.flow(True)
        page = await flow.async_step_options_answer_rooms()
        cleared = {key: [] for key in config_flow.ROOM_OPTIONS}
        await flow.async_step_options_answer_rooms(page['data_schema'](cleared))
        self.assertEqual((await flow.async_step_options_done())['data'], cleared)

    async def test_navigation_requires_confirmation_for_hidden_level_drafts(self):
        for move in (True, False):
            flow = self.flow()
            aq = dict(self.sensor, entity_id='sensor.example_co2', sensor_type='co2', level='level2')
            flow._telemetry.append(aq)
            await flow.async_step_humidifiers()
            await flow.async_step_humidifier_level2({'enabled': True, 'outputs': ['switch.example']})
            await flow.async_step_aq_level2({'enabled': True, 'outputs': ['fan.example'], 'triggers': ['co2_high']})
            await flow.async_step_aq_thresholds({'threshold_co2_high': 1200})
            if move:
                aq['level'] = 'level1'
            else:
                flow._telemetry.remove(aq)
            await flow.async_step_humidifiers()
            page = await flow.async_step_alerts_done()
            self.assertIn('level_review', page['data_schema'].schema)
            self.assertEqual((await flow.async_step_ui_install({'level_review': 'back'}))['step_id'], 'telemetry')
            self.assertTrue(flow._data['aq']['level2']['enabled'])
            self.assertTrue(flow._data['humidifiers']['level2']['enabled'])
            page = await flow.async_step_alerts_done()
            saved = await flow.async_step_ui_install(page['data_schema']({'level_review': 'discard'}))
            self.assertEqual(saved['data']['levels'], ['level1'])
            self.assertNotIn('level2', saved['data']['aq'])
            self.assertNotIn('level2', saved['data']['humidifiers'])

    async def test_options_destinations_return_without_implicit_save(self):
        """Use HA's own dispatch and validation for every top-level options route."""
        from homeassistant import config_entries

        entry = ConfigEntry(domain='humidity_intelligence', version=1,
            minor_version=config_flow.HumidityIntelligenceConfigFlow.MINOR_VERSION,
            title='Example HI', source='user', unique_id=None, discovery_keys=MappingProxyType({}),
            subentries_data=[], data={'telemetry': [self.sensor]}, options={})
        manager = self.hass.config_entries
        manager._entries[entry.entry_id] = entry

        async def start():
            with patch.object(config_entries, '_async_get_flow_handler',
                              return_value=config_flow.HumidityIntelligenceConfigFlow):
                return await manager.options.async_init(entry.entry_id)

        root = await start()
        post = partial(manager.options.async_configure, root['flow_id'])
        done = {'options_sensors', 'options_zones', 'options_humidifiers', 'options_aq', 'options_alerts'}
        for route in root['menu_options']:
            if route == 'options_done':
                continue
            with self.subTest(route=route):
                page = await post({'next_step_id': route})
                self.assertNotEqual(page.get('step_id'), 'init')
                values = {'action': 'done'} if route in done else {}
                if route == 'options_output_observation':
                    values = {'next_step_id': 'options_output_cancel'}
                elif route == 'options_mcp':
                    values = {'mcp_read_only': True}
                returned = await post(values)
                self.assertEqual(returned.get('step_id'), 'init', returned.get('errors'))
                self.assertEqual(returned['menu_options'], root['menu_options'])
                self.assertEqual(entry.options, {})
        manager.options.async_abort(root['flow_id'])
        self.assertFalse(manager.options.async_progress())
        self.assertEqual(entry.options, {})
        for enabled in (True, False):
            root = await start()
            post = partial(manager.options.async_configure, root['flow_id'])
            page = await post({'next_step_id': 'options_mcp'})
            self.assertEqual(page['data_schema']({})['mcp_read_only'], not enabled)
            await post({'mcp_read_only': enabled, 'mcp_shared': True})
            self.assertEqual(entry.options.get('mcp_read_only', False), not enabled)
            self.assertEqual((await post({'next_step_id': 'options_done'}))['type'], 'create_entry')
            self.assertEqual(entry.options, {'mcp_read_only': enabled, 'mcp_shared': enabled})
            self.assertFalse(manager.options.async_progress())

    async def test_first_setup_keeps_guidance_until_first_sensor_and_final_save(self):
        from homeassistant import config_entries

        sensors = self.outdoor_pair()
        station = {role: record.entity_id for role, record in sensors.items()}
        manager = self.hass.config_entries
        with patch.object(config_entries, '_async_get_flow_handler',
                          return_value=config_flow.HumidityIntelligenceConfigFlow):
            welcome = await manager.flow.async_init('humidity_intelligence', context={'source': 'user'})
        post = partial(manager.flow.async_configure, welcome['flow_id'])
        await post({})
        await post({})
        await post({'action': 'ventilation_guidance'})
        picker = await post(station)
        self.assertEqual(picker['step_id'], 'telemetry')
        self.assertEqual(picker['data_schema']({})['action'], 'add')
        await post({})
        picker = await post({'action': 'back'})
        self.assertEqual(picker['step_id'], 'telemetry')
        await post({'action': 'add'})
        picker = await post({'action': 'save', 'entity_id': self.sensor['entity_id'],
                             'sensor_type': 'humidity', 'room': self.sensor['room']})
        self.assertEqual(picker['data_schema']({})['action'], 'done')
        await post({'action': 'ventilation_guidance'})
        self.assertEqual((await post({}))['step_id'], 'telemetry')
        self.assertEqual((await post({}))['step_id'], 'zones')
        await post({'next_step_id': 'zones_done'})
        await post({'next_step_id': 'humidifiers_done'})
        await post({})
        await post({'next_step_id': 'alerts_done'})
        # Entry loading is outside the wizard. Keep the real HA entry creation.
        with patch.object(manager, 'async_setup', return_value=True):
            finished = await post({})
        self.assertEqual(finished['type'], 'create_entry')
        saved = finished['result'].data
        self.assertEqual([row['entity_id'] for row in saved['telemetry']], [self.sensor['entity_id']])
        for role, record in sensors.items():
            self.assertEqual(saved['ventilation_guidance'][role], record.id)

    async def test_zone_thresholds_share_the_selected_zone_and_wait_for_final_save(self):
        from homeassistant import config_entries

        original = {
            "enabled": False, "level": "level1", "rooms": ["Example room"], "ui_label": "Cooking",
            "outputs": ["fan.example"], "output_level": 66, "boost_output_level": "100%",
            "triggers": ["legacy", "humidity_high"], "thresholds": {
                "humidity_high": "7", "mould_risk": 8, "legacy": "keep",
            }, "legacy_key": 8,
        }
        entry = ConfigEntry(domain="humidity_intelligence", version=1,
            minor_version=config_flow.HumidityIntelligenceConfigFlow.MINOR_VERSION,
            title="Example HI", source="user", unique_id=None, discovery_keys=MappingProxyType({}),
            subentries_data=[], data={"telemetry": [self.sensor], "zones": {"zone1": {"enabled": True}}},
            options={"zones": {"zone2": copy.deepcopy(original)}, "level_labels": {"level1": "Lower"}})
        manager = self.hass.config_entries
        manager._entries[entry.entry_id] = entry
        with patch.object(config_entries, "_async_get_flow_handler",
                          return_value=config_flow.HumidityIntelligenceConfigFlow):
            root = await manager.options.async_init(entry.entry_id)
        post = partial(manager.options.async_configure, root["flow_id"])
        picker = await post({"next_step_id": "options_zones"})
        choice = next(iter(picker["data_schema"].schema.values()))
        self.assertEqual([opt["value"] for opt in choice.config["options"]],
                         ["zone2", "zone1", "level_labels", "done"])
        self.assertIn("Lower", choice.config["options"][0]["label"])
        await post({"action": "zone2"})
        # A populated Advanced section includes old values and unselected controls.
        advanced = {"threshold_humidity_high": "7", "threshold_mould_risk": "8",
                    "threshold_condensation_risk": "", "threshold_air_quality_bad": "63"}
        result = await post({"show_advanced_options": {**advanced, "threshold_humidity_high": "NaN"}})
        self.assertIn("threshold_humidity_high", result["errors"])
        await post({"show_advanced_options": advanced})
        self.assertEqual(entry.options["zones"], {"zone2": original})
        await post({"action": "level_labels"})
        await post({"level1_label": "Lower", "level2_label": "Upper"})
        await post({"action": "done"})
        await post({"next_step_id": "options_done"})
        self.assertEqual(entry.options["zones"], {"zone2": {**original, "thresholds": {
            **original["thresholds"], "air_quality_bad": 63}}})
        self.assertEqual(entry.data["zones"], {"zone1": {"enabled": True}})

    async def test_zone_empty_slot_discard_trigger_defaults_and_unreadable_limits(self):
        other = {"enabled": False, "level": "level1", "thresholds": {"legacy": 21}}
        self.entry.data["zones"] = {"zone1": copy.deepcopy(other)}
        flow = self.flow(True)
        self.assertEqual((await flow.async_step_options_zone_edit({"enabled": True}))["step_id"], "options_zones")
        empty = await flow.async_step_options_zones({"action": "zone2"})
        cancel = empty["data_schema"]({"action": "back", "enabled": True,
                                      "show_advanced_options": {"threshold_humidity_high": "999"}})
        await flow.async_step_options_zone_edit(cancel)
        self.assertNotIn("zones", flow._options)
        empty = await flow.async_step_options_zones({"action": "zone2"})
        # Submitting default values also keeps a truly empty slot empty.
        await flow.async_step_options_zone_edit(empty["data_schema"]({"show_advanced_options": {}}))
        self.assertNotIn("zones", flow._options)
        empty = await flow.async_step_options_zones({"action": "zone2"})
        changes = empty["data_schema"]({"triggers": ["humidity_high", "air_quality_bad"],
                                        "show_advanced_options": {"threshold_air_quality_bad": "67.5"}})
        await flow.async_step_options_zone_edit(changes)
        zone = flow._options["zones"]["zone2"]
        self.assertFalse(zone["enabled"])
        self.assertEqual(zone["level"], "level2")
        self.assertEqual(zone["thresholds"], {"humidity_high": 5, "air_quality_bad": 67.5})
        self.assertEqual(flow._options["zones"]["zone1"], other)
        await flow.async_step_options_cancel_confirm({"action": "close"})
        self.assertEqual(self.entry.data["zones"], {"zone1": other})
        self.assertEqual(self.entry.options, {})

        self.entry.data["zones"]["zone1"]["thresholds"] = ["old format"]
        flow = self.flow(True)
        editor = await flow.async_step_options_zones({"action": "zone1"})
        result = await flow.async_step_options_zone_edit(editor["data_schema"]({
            "show_advanced_options": {"threshold_mould_risk": "2"}}))
        self.assertEqual(result["errors"]["base"], "unrecognised_zone_thresholds")
        self.assertNotIn("zones", flow._options)
        self.assertEqual(self.entry.data["zones"]["zone1"]["thresholds"], ["old format"])

    async def test_unreadable_zone_data_cannot_be_activated_by_enabling_or_adding_outputs(self):
        for stored, update in (
            ({"enabled": False, "outputs": ["fan.example"]}, {"enabled": True}),
            ({"enabled": True, "outputs": []}, {"outputs": ["fan.example"]}),
        ):
            for corruption, error in (
                ({"thresholds": ["old format"]}, "unrecognised_zone_thresholds"),
                ({"triggers": ["humidity_high", {"old": "format"}]}, "unrecognised_zone_settings"),
            ):
                with self.subTest(stored=stored, corruption=corruption):
                    zone = {"triggers": ["humidity_high"], **stored, **corruption}
                    self.entry.data["zones"] = {"zone2": copy.deepcopy(zone)}
                    flow = self.flow(True)
                    form = await flow.async_step_options_zones({"action": "zone2"})
                    failed = await flow.async_step_options_zone_edit(form["data_schema"](update))
                    self.assertEqual(failed["errors"]["base"], error)
                    self.assertNotIn("zones", flow._options)
                    self.assertEqual(self.entry.data["zones"]["zone2"], zone)

        self.entry.data["zones"]["zone2"] = {
            "enabled": True, "triggers": ["humidity_high"], "outputs": ["fan.example"], "thresholds": ["old"],
        }
        flow = self.flow(True)
        form = await flow.async_step_options_zones({"action": "zone2"})
        with self.assertNoLogs(config_flow._LOGGER, level="WARNING"):
            await flow.async_step_options_zone_edit(form["data_schema"]({"enabled": False}))
        self.assertEqual(flow._options["zones"]["zone2"], {**self.entry.data["zones"]["zone2"], "enabled": False})

    async def test_zone_activation_repairs_only_missing_selected_thresholds(self):
        other = {"enabled": False, "thresholds": {"legacy": 12}}
        for before, update in (
            ({"enabled": False, "outputs": ["fan.example"]}, {"enabled": True}),
            ({"enabled": True, "outputs": []}, {"outputs": ["fan.example"]}),
        ):
            zone = {**before, "triggers": ["humidity_high", "mould_risk", "legacy"],
                    "thresholds": {"mould_risk": "3", "legacy": 7}}
            self.entry.data["zones"] = {"zone1": other, "zone2": zone}
            flow = self.flow(True)
            form = await flow.async_step_options_zones({"action": "zone2"})
            await flow.async_step_options_zone_edit(form["data_schema"](update))
            self.assertEqual(flow._options["zones"]["zone2"]["thresholds"],
                             {"humidity_high": 5, "mould_risk": "3", "legacy": 7})
            self.assertEqual(flow._options["zones"]["zone1"], other)
            self.assertNotIn("humidity_high", zone["thresholds"])
            self.assertEqual(self.entry.options, {})

    async def test_zone_legacy_outputs_require_explicit_confirmation(self):
        for legacy in ("fan.example", ["fan.example", None], ["fan.example", "fan.example"]):
            with self.subTest(outputs=legacy):
                zone = {"enabled": False, "outputs": legacy, "triggers": ["humidity_high"]}
                self.entry.data["zones"] = {"zone2": zone}
                flow = self.flow(True)
                form = await flow.async_step_options_zones({"action": "zone2"})
                omitted = form["data_schema"]({"show_advanced_options": {"ui_label": "Kitchen"}})
                self.assertNotIn("outputs", omitted)
                await flow.async_step_options_zone_edit(omitted)
                self.assertEqual(flow._options["zones"]["zone2"]["outputs"], legacy)
                form = await flow.async_step_options_zones({"action": "zone2"})
                rejected = await flow.async_step_options_zone_edit(form["data_schema"]({"enabled": True}))
                self.assertEqual(rejected["errors"]["outputs"], "confirm_zone_outputs")
                form = await flow.async_step_options_zones({"action": "zone2"})
                submitted = form["data_schema"]({"enabled": True, "outputs": ["fan.example"]})
                await flow.async_step_options_zone_edit(submitted)
                saved = flow._options["zones"]["zone2"]
                self.assertEqual(saved["outputs"], ["fan.example"])
                self.assertEqual(saved["thresholds"]["humidity_high"], 5)
                self.assertEqual(zone["outputs"], legacy)
        self.entry.data["zones"] = {"zone2": {"outputs": ["fan.example"]}}
        flow = self.flow(True)
        form = await flow.async_step_options_zones({"action": "zone2"})
        self.assertEqual(form["data_schema"]({})["outputs"], ["fan.example"])

    async def test_zone_activating_an_invalid_saved_threshold_requires_repair(self):
        for trigger, raw, repaired in (
            ("humidity_high", "old limit", 5),
            ("humidity_high", "NaN", 5),
            ("humidity_high", -2, 5),
            ("condensation_risk", None, 4),
            ("mould_risk", True, 1),
            ("air_quality_bad", 100, 70),
        ):
            with self.subTest(trigger=trigger, raw=raw):
                zone = {"enabled": False, "outputs": ["fan.example"], "triggers": [trigger],
                        "thresholds": {trigger: raw, "legacy": 18}}
                self.entry.data["zones"] = {"zone2": zone}
                flow = self.flow(True)
                form = await flow.async_step_options_zones({"action": "zone2"})
                await flow.async_step_options_zone_edit(form["data_schema"]({
                    "show_advanced_options": {"ui_label": "Named zone"}}))
                self.assertEqual(flow._options["zones"]["zone2"]["thresholds"], zone["thresholds"])
                form = await flow.async_step_options_zones({"action": "zone2"})
                rejected = await flow.async_step_options_zone_edit(form["data_schema"]({"enabled": True}))
                self.assertEqual(rejected["errors"][f"threshold_{trigger}"], "zone_activation_threshold")
                self.assertEqual(rejected["errors"]["base"], "zone_activation_threshold")
                self.assertFalse(flow._options["zones"]["zone2"]["enabled"])
                fixed = rejected["data_schema"]({"enabled": True, "show_advanced_options": {
                    f"threshold_{trigger}": str(repaired)}})
                await flow.async_step_options_zone_edit(fixed)
                saved = flow._options["zones"]["zone2"]
                self.assertTrue(saved["enabled"])
                self.assertEqual(saved["thresholds"], {trigger: repaired, "legacy": 18})
                self.assertIsInstance(saved["thresholds"][trigger], float)
                self.assertEqual(zone["thresholds"][trigger], raw)

        # Adding a trigger to a runnable zone also activates its dormant threshold.
        self.entry.data["zones"] = {"zone2": {
            "enabled": True, "outputs": ["fan.example"], "triggers": ["mould_risk"],
            "thresholds": {"mould_risk": 2, "humidity_high": -6},
        }}
        flow = self.flow(True)
        form = await flow.async_step_options_zones({"action": "zone2"})
        rejected = await flow.async_step_options_zone_edit(form["data_schema"]({
            "triggers": ["humidity_high", "mould_risk"]}))
        self.assertEqual(rejected["errors"]["threshold_humidity_high"], "zone_activation_threshold")
        self.assertEqual(flow._options, {})

    async def test_aq_activation_reviews_missing_limits_before_persisting(self):
        from homeassistant import config_entries

        valid = {"co_warning": "40", "legacy": 3}
        for before, update in (
            ({"enabled": False, "outputs": ["fan.example"]}, {"enabled": True}),
            ({"enabled": True, "outputs": []}, {"outputs": ["fan.example"]}),
        ):
            lane = {**before, "triggers": ["co2_high", "co_warning"], "thresholds": dict(valid)}
            entry = ConfigEntry(domain="humidity_intelligence", version=1, minor_version=0,
                title="Example HI", source="user", unique_id=None, discovery_keys=MappingProxyType({}),
                subentries_data=[], data={"aq": {"level1": lane}}, options={})
            manager = self.hass.config_entries
            manager._entries[entry.entry_id] = entry
            with patch.object(config_entries, "_async_get_flow_handler",
                              return_value=config_flow.HumidityIntelligenceConfigFlow):
                root = await manager.options.async_init(entry.entry_id)
            post = partial(manager.options.async_configure, root["flow_id"])
            await post({"next_step_id": "options_aq"})
            await post({"action": "level1"})
            review = await post(update)
            self.assertEqual(review["step_id"], "options_aq_thresholds")
            self.assertEqual({str(k) for k in review["data_schema"].schema}, {"action", "threshold_co2_high"})
            await post({"action": "back"})
            self.assertEqual(entry.options, {})
            await post(update)
            await post({"action": "confirm", "threshold_co2_high": "1350"})
            self.assertEqual(entry.options, {})
            await post({"action": "done"})
            await post({"next_step_id": "options_done"})
            saved = entry.options["aq"]["level1"]
            self.assertTrue(saved["enabled"])
            self.assertEqual(saved["thresholds"], {**valid, "co2_high": 1350})
            self.assertEqual(entry.data["aq"]["level1"], lane)

    async def test_malformed_aq_limits_block_activation_and_isolate_existing_lane(self):
        engine_class = importlib.import_module(PACKAGE + ".automations.engine").HIAutomationEngine
        for threshold_map in ([], ["legacy"], None):
            dormant = {"enabled": False, "outputs": ["fan.example"], "triggers": ["co2_high"],
                       "thresholds": threshold_map}
            active = {**dormant, "enabled": True}
            self.entry.data["aq"] = {"level1": dormant}
            flow = self.flow(True)
            form = await flow.async_step_options_aq({"action": "level1"})
            blocked = await flow.async_step_options_aq_edit(form["data_schema"]({"enabled": True}))
            self.assertEqual(blocked["step_id"], "options_aq_thresholds_unavailable")
            self.assertNotIn("aq", flow._options)
            self.assertEqual(dormant["thresholds"], threshold_map)
            # A persisted bad lane must not interrupt decision-making for the next level.
            self.entry.data.update({
                "telemetry": [{"entity_id": "sensor.example_co2", "sensor_type": "co2", "level": "level2"}],
                "aq": {"level1": active, "level2": {**active, "thresholds": {"co2_high": 1200}}},
            })
            self.entry.entry_id = "example"
            self.hass.states.async_set("sensor.example_co2", "1500", {"unit_of_measurement": "ppm"})
            engine = engine_class(self.hass, self.entry)
            with patch.object(engine, "_start_aq") as start:
                self.assertEqual(engine._aq_trigger_evaluation("level1", active)[0], [])
                fired, details = await engine._handle_aq()
                self.assertTrue(fired)
                self.assertEqual([detail["level"] for detail in details], ["level2"])
                self.assertEqual(start.await_count, 1)
            flow = self.flow(True)
            form = await flow.async_step_options_aq({"action": "level1"})
            await flow.async_step_options_aq_edit(form["data_schema"]({"enabled": False}))
            self.assertFalse(flow._options["aq"]["level1"]["enabled"])
            self.assertEqual(flow._options["aq"]["level1"]["thresholds"], threshold_map)

    async def test_voc_editor_preserves_unreadable_rows_and_fields_on_valid_edits(self):
        index = importlib.import_module(PACKAGE + ".helpers.voc_index")
        current = {"source_key": "12345678-1234-4234-9234-123456789012",
                   "entity_id": "sensor.example_index", "label": "Monitor", "future": {"retained": True}}
        self.entry.data["voc_index_sources"] = [None, {"future": 8}, current]
        flow = self.flow(True)
        form = await flow.async_step_options_telemetry({"action": "voc_index"})
        choices = next(iter(form["data_schema"].schema.values())).config["options"]
        self.assertEqual([c["value"] for c in choices], [current["source_key"], "add", "done"])
        self.assertTrue(flow._uses_index_provider("sensor.example_index"))
        await flow.async_step_voc_index({"source": current["source_key"]})
        await flow.async_step_voc_index_edit({**current, "label": "Renamed", "action": "save"})
        expected = [None, {"future": 8}, {**current, "label": "Renamed"}]
        self.assertEqual(flow._options["voc_index_sources"], expected)
        self.assertNotIn("future", index.configured_sources(expected)[0])
        await flow.async_step_options_telemetry_add({
            "action": "save", "sensor_type": "temperature", "entity_id": "sensor.example_temperature",
            "room": "Example room", "level": "level1",
        })
        self.assertEqual(flow._options["telemetry"][-1]["entity_id"], "sensor.example_temperature")
        await flow.async_step_voc_index({"source": current["source_key"]})
        await flow.async_step_voc_index_edit({"action": "save", "entity_id": "sensor.new_index", "label": "New"})
        rebound = flow._options["voc_index_sources"][-1]
        self.assertNotEqual(rebound["source_key"], current["source_key"])
        self.assertEqual(rebound["future"], current["future"])
        await flow.async_step_voc_index({"source": rebound["source_key"]})
        await flow.async_step_voc_index_edit({"action": "delete"})
        self.assertEqual(flow._options["voc_index_sources"], [None, {"future": 8}])
        # Removing a record must not resurrect a shadowed duplicate with a different provider.
        second = {"source_key": "22345678-1234-4234-9234-123456789012",
                  "entity_id": "sensor.other_index", "label": "Second"}
        # The duplicate could also displace the second valid record, leaving the same count.
        self.entry.data["voc_index_sources"] = [current, {**current, "entity_id": second["entity_id"]}, second]
        flow = self.flow(True)
        await flow.async_step_voc_index({"source": current["source_key"]})
        blocked = await flow.async_step_voc_index_edit({"action": "delete"})
        self.assertEqual(blocked["errors"]["base"], "voc_index_conflicting_rows")
        self.assertEqual(flow._options, {})
        self.entry.data["voc_index_sources"] = {"future": 9}
        flow = self.flow(True)
        blocked = await flow.async_step_voc_index_edit({"action": "save", "entity_id": "sensor.new", "label": "New"})
        self.assertEqual(blocked["errors"]["base"], "voc_index_unreadable_rows")
        self.assertEqual(flow._options, {})

    async def test_profile_edits_preserve_legacy_aliases_gates_and_dormant_limits(self):
        seasonal = importlib.import_module(PACKAGE + ".helpers.seasonal")
        self.entry.data.update({
            "target_profile_mode": "custom", "target_custom": {"low": "43.5", "high": "57.5"},
            "time_gate": {"enabled": True}, "presence_gate": {"enabled": False}, "alert_only_mode": True,
            "zones": {"zone2": {"enabled": False}},
        })
        self.entry.options = {"temperature_comfort_mode": "auto"}
        before = copy.deepcopy(self.entry.data)
        flow = self.flow(True)
        form = await flow.async_step_options_thresholds()
        populated = form["data_schema"]({"humidity_targets": {}, "temperature_comfort": {}})
        self.assertEqual(populated["humidity_targets"], {
            "target_profile": "custom", "custom_target_low": 43.5, "custom_target_high": 57.5,
        })
        await flow.async_step_options_thresholds(populated)
        self.assertEqual(flow._options, self.entry.options)
        populated["temperature_comfort"] = {
            "temperature_comfort_mode": "custom", "temperature_comfort_custom_low": 18.5,
            "temperature_comfort_custom_high": 22,
        }
        await flow.async_step_options_thresholds(form["data_schema"](populated))
        self.assertEqual(flow._options, populated["temperature_comfort"])
        self.assertEqual(seasonal.resolve_target_profile(flow._effective_config()), seasonal.resolve_target_profile(before))

        for selected in ("winter", "custom"):
            form = await flow.async_step_options_thresholds()
            submission = form["data_schema"]({"humidity_targets": {"target_profile": selected}, "temperature_comfort": {}})
            await flow.async_step_options_thresholds(submission)
            self.assertEqual(seasonal.resolve_target_profile(flow._effective_config()).key, selected)
        self.assertEqual(self.entry.options, {"temperature_comfort_mode": "auto"})
        self.assertEqual(self.entry.data, before)
        saved = await flow.async_step_options_done()
        self.assertEqual(saved["data"], {**populated["temperature_comfort"], "target_profile": "custom", "alerts": []})

    async def test_dormant_legacy_profile_limits_require_repair_before_custom_activation(self):
        for group, mode, low, high, valid_low, valid_high in (
            ("humidity_targets", "target_profile", "custom_target_low", "custom_target_high", 45, 55),
            ("temperature_comfort", "temperature_comfort_mode", "temperature_comfort_custom_low",
             "temperature_comfort_custom_high", 19, 21),
        ):
            for bad in (99, "old"):
                with self.subTest(group=group, bad=bad):
                    self.entry.options = {mode: "auto", low: valid_low, high: bad}
                    flow = self.flow(True)
                    form = await flow.async_step_options_thresholds()
                    self.assertTrue(form["description_placeholders"]["range_notes"])
                    populated = form["data_schema"]({group: {}})
                    self.assertNotIn(high, populated[group])
                    await flow.async_step_options_thresholds(populated)
                    self.assertEqual(flow._options, self.entry.options)
                    populated[group][mode] = "custom"
                    error = await flow.async_step_options_thresholds(populated)
                    self.assertTrue(error["errors"])
                    self.assertEqual(flow._options, self.entry.options)
                    populated[group][high] = valid_high
                    await flow.async_step_options_thresholds(error["data_schema"](populated))
                    self.assertEqual(flow._options, {mode: "custom", low: valid_low, high: valid_high})
                    self.assertEqual(self.entry.options[high], bad)

    async def test_profile_invalid_pair_is_atomic_and_existing_incomplete_custom_can_remain_unedited(self):
        self.entry.options = {"target_profile": "custom", "custom_target_low": 48}
        flow = self.flow(True)
        form = await flow.async_step_options_thresholds()
        fields = form["data_schema"]({"humidity_targets": {}, "temperature_comfort": {}})
        self.assertNotIn("custom_target_high", fields["humidity_targets"])
        fields["temperature_comfort"]["temperature_comfort_mode"] = "custom"
        await flow.async_step_options_thresholds(fields)
        self.assertNotIn("custom_target_high", flow._options)
        saved = copy.deepcopy(flow._options)
        error = await flow.async_step_options_thresholds(form["data_schema"]({
            "temperature_comfort": {"temperature_comfort_mode": "auto"},
            "humidity_targets": {"custom_target_low": 55, "custom_target_high": 54},
        }))
        self.assertEqual(error["errors"]["base"], "humidity_range_invalid")
        self.assertEqual(flow._options, saved)

    async def test_dependency_forms_leave_legacy_lovelace_migration_to_core(self):
        from homeassistant.components.lovelace import LovelaceData
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        from homeassistant.components.lovelace.resources import ResourceStorageCollection

        legacy = {"views": [], "resources": [{"type": "module", "url": "/local/card-mod.js"}]}
        dashboard = SimpleNamespace(async_load=AsyncMock(return_value=copy.deepcopy(legacy)),
                                    async_save=AsyncMock())
        resources = ResourceStorageCollection(self.hass, dashboard)
        self.hass.data[LOVELACE_DATA] = LovelaceData(
            resource_mode="storage", dashboards={}, resources=resources, yaml_dashboards={}
        )
        with (
            patch.object(resources, "async_load", wraps=resources.async_load) as load,
            patch.object(type(resources.store), "async_load", AsyncMock(return_value=None)) as read,
            patch.object(type(resources.store), "async_save", AsyncMock()) as save,
        ):
            setup = await self.flow().async_step_alerts_done()
            options = await self.flow(True).async_step_options_dependencies()
            load.assert_not_called()
            read.assert_not_called()
            save.assert_not_called()
            dashboard.async_load.assert_not_called()
            dashboard.async_save.assert_not_called()
            self.assertFalse(resources.loaded)
            self.assertEqual(dashboard.async_load.return_value, legacy)
            for form in (setup, options):
                self.assertIn("Not inspectable", form["description_placeholders"]["dependencies"])

            # Core's own first load migrates these declarations. HI can now read them.
            await resources.async_get_info()
            options = await self.flow(True).async_step_options_dependencies()
            self.assertIn("card-mod: Installed", options["description_placeholders"]["dependencies"])
            load.assert_awaited_once()
            read.assert_awaited_once()
            save.assert_awaited_once()
            dashboard.async_load.assert_awaited_once()
            dashboard.async_save.assert_awaited_once_with({"views": []})

    async def test_setup_and_later_options_present_the_same_uninspectable_addons(self):
        from homeassistant import data_entry_flow

        flow = self.flow()
        form = await flow.async_step_alerts_done()
        later = await self.flow(True).async_step_options_dependencies()
        compact = form["description_placeholders"]["dependencies"]
        detailed = later["description_placeholders"]["dependencies"]
        for dep in importlib.import_module(PACKAGE + ".const").DEPENDENCIES:
            self.assertIn(dep["name"], compact)
            self.assertIn(dep["name"], detailed)
        self.assertIn("Not inspectable", compact)
        self.assertIn("Not inspectable", detailed)
        self.assertNotIn("https://", compact)
        self.assertIn("https://", detailed)
        for layouts in ([], ["v2_mobile"], ["v2_tablet"]):
            result = await flow.async_step_ui_install(form["data_schema"]({"ui_layouts": layouts, "skip": True}))
            self.assertEqual(result["type"], data_entry_flow.FlowResultType.CREATE_ENTRY)
            self.assertEqual(result["data"]["ui_layouts"], layouts)
            self.assertTrue(result["data"]["skip_dependencies"])

    async def test_all_six_callers_return_to_origin_and_preserve_unsubmitted_fields(self):
        for options in (False, True):
            prefix = 'options_' if options else ''
            for suffix in ('add', 'manage', 'edit'):
                with self.subTest(options=options, form=suffix):
                    flow = self.flow(options)
                    step = prefix + 'telemetry_' + suffix
                    confirm = getattr(flow, 'async_step_' + prefix + 'cancel_confirm')
                    values = {'selection': '0'} if suffix == 'manage' else {
                        'entity_id': 'sensor.example_other', 'room': 'Draft room',
                        'level': 'level2', 'sensor_type': 'temperature'}
                    before = copy.deepcopy(flow._options if options else flow._data)
                    result = await getattr(flow, 'async_step_' + step)({'action': 'cancel', **values})
                    self.assertEqual(result['step_id'], prefix + 'cancel_confirm')
                    result = await confirm({'action': 'return'})
                    self.assertEqual(result['step_id'], step)
                    fields = {key.schema: key for key in result['data_schema'].schema}
                    for key, value in values.items():
                        self.assertEqual(fields[key].description['suggested_value'], value)
                    self.assertNotEqual(fields['action'].default(), 'cancel')
                    action = result['data_schema'].schema[fields['action']]
                    self.assertEqual(action.config['mode'], 'list')
                    self.assertEqual(flow._options if options else flow._data, before)
                    self.assertEqual(self.entry.options, {})
                    self.assertEqual(self.entry.data['telemetry'], [self.sensor])

    async def test_return_keeps_nested_advanced_draft_finish_alone_emits_saved_options(self):
        flow = self.flow(True)
        result = await flow.async_step_options_slope({
            'slope_mode': 'hi_calculates',
            'show_advanced_options': {'slope_sources': ['sensor.example_temperature'],
                                      'slope_sensors': [], 'show_temperature_chips': True}})
        self.assertEqual(result['step_id'], 'init')
        staged = copy.deepcopy(flow._options)
        self.assertEqual(staged['slope']['source_entities'], ['sensor.example_temperature'])
        self.assertTrue(staged['slope']['show_temperature_chips'])
        await flow.async_step_options_telemetry_edit({'action': 'cancel', 'room': 'Draft room'})
        await flow.async_step_options_cancel_confirm({'action': 'return'})
        self.assertEqual(flow._options, staged)
        self.assertEqual(self.entry.options, {})
        await flow.async_step_options_telemetry_edit({'action': 'save', 'room': 'Draft room'})
        self.assertEqual(self.entry.data['telemetry'][0]['room'], 'Example room')
        self.assertEqual(self.entry.options, {})
        result = await flow.async_step_options_done()
        self.assertEqual(result['type'], 'create_entry')
        self.assertEqual(result['data']['slope'], staged['slope'])
        self.assertEqual(result['data']['telemetry'][0]['room'], 'Draft room')

    async def test_close_discards_staged_changes_and_reopen_uses_saved_values(self):
        self.entry.options = {'slope': {'mode': 'none', 'source_entities': [],
                                        'show_temperature_chips': False}}
        saved = copy.deepcopy(self.entry.options)
        flow = self.flow(True)
        await flow.async_step_options_slope({
            'slope_mode': 'hi_calculates',
            'show_advanced_options': {'slope_sources': ['sensor.example_temperature'],
                                      'show_temperature_chips': True}})
        await flow.async_step_options_telemetry_add({'action': 'cancel'})
        result = await flow.async_step_options_cancel_confirm({'action': 'close'})
        self.assertEqual(result['type'], 'abort')
        self.assertEqual(result['reason'], 'user_cancelled')
        self.assertEqual(self.entry.options, saved)
        self.assertEqual(self.flow(True)._options, saved)
        setup = self.flow()
        await setup.async_step_telemetry_edit({'action': 'cancel', 'room': 'Draft room'})
        self.assertEqual((await setup.async_step_cancel_confirm({'action': 'close'}))['type'], 'abort')
        self.assertEqual(setup._data['telemetry'][0]['room'], 'Example room')

    async def test_unknown_destination_cannot_invoke_save(self):
        for options in (False, True):
            flow = self.flow(options)
            prefix = 'options_' if options else ''
            flow._cancel_return_step = 'options_done'
            result = await getattr(flow, 'async_step_' + prefix + 'cancel_confirm')({'action': 'return'})
            self.assertEqual(result['step_id'], prefix + 'telemetry')
            self.assertEqual(self.entry.options, {})

    async def test_aq_additions_back_retry_and_save_through_native_manager(self):
        from homeassistant import config_entries

        telemetry = [
            {'sensor_type': 'voc', 'level': None},
            {'sensor_type': 'pm25', 'level': 'level2'},
        ]
        sibling = {'enabled': True, 'triggers': ['co2_high'], 'thresholds': {'co2_high': 1450}}
        lane = {'enabled': False, 'triggers': ['iaq_bad', 'legacy'], 'outputs': [],
                'run_duration': 30, 'output_level': 'auto',
                'thresholds': {'pm25_high': '41', 'legacy': 19}}
        entry = ConfigEntry(domain='humidity_intelligence', version=1,
            minor_version=config_flow.HumidityIntelligenceConfigFlow.MINOR_VERSION,
            title='Example HI', source='user', unique_id=None, discovery_keys=MappingProxyType({}),
            subentries_data=[], data={'telemetry': telemetry, 'aq': {'level1': sibling, 'level2': lane}},
            options={})
        manager = self.hass.config_entries
        manager._entries[entry.entry_id] = entry
        # Only package discovery is substituted. HA dispatches, validates and saves the flow.
        with patch.object(config_entries, '_async_get_flow_handler',
                          return_value=config_flow.HumidityIntelligenceConfigFlow):
            root = await manager.options.async_init(entry.entry_id)
        post = partial(manager.options.async_configure, root['flow_id'])
        await post({'next_step_id': 'options_aq'})
        await post({'action': 'level2'})
        additions = {'triggers': ['iaq_bad', 'pm25_high', 'co2_high']}
        review = await post(additions)
        self.assertEqual(review['step_id'], 'options_aq_thresholds')
        self.assertIn('41', review['description_placeholders']['threshold_sources'])
        # Even an invalid number must not block Back or save the pending selection.
        back = await post({'action': 'back', 'threshold_co2_high': '9999', 'threshold_pm25_high': ''})
        self.assertEqual(back['step_id'], 'options_aq_edit')
        trigger_key = next(k for k in back['data_schema'].schema if k.schema == 'triggers')
        self.assertEqual(trigger_key.default(), ['iaq_bad'])
        await post(additions)
        invalid = await post({'action': 'confirm', 'threshold_co2_high': 'NaN', 'threshold_pm25_high': '42'})
        self.assertIn('threshold_co2_high', invalid['errors'])
        await post({'action': 'confirm', 'threshold_co2_high': '1200', 'threshold_pm25_high': '42'})
        await post({'action': 'done'})
        await post({'next_step_id': 'options_output_observation'})
        await post({'next_step_id': 'options_output_cancel'})
        self.assertEqual(dict(entry.options), {})
        await post({'next_step_id': 'options_done'})
        self.assertEqual(entry.options['aq']['level1'], sibling)
        levels = entry.options['aq']['level2']
        self.assertFalse(levels['enabled'])
        self.assertEqual(levels['triggers'], ['iaq_bad', 'legacy', 'pm25_high', 'co2_high'])
        self.assertEqual(levels['thresholds'], {'pm25_high': 42, 'co2_high': 1200, 'legacy': 19})
        self.assertEqual(entry.data['aq']['level2'], lane)
        self.assertEqual(entry.data['telemetry'], telemetry)
        self.assertNotIn('output_observation', entry.options)

    async def test_aq_missing_and_legacy_values_require_explicit_repair(self):
        saved = {'iaq_bad': '72', 'voc_bad': 1200, 'legacy': 123}
        self.entry.options = {'aq': {'level2': {
            'triggers': ['iaq_bad', 'voc_bad', 'co_warning'], 'thresholds': copy.deepcopy(saved)}}}
        flow = self.flow(True)
        editor = await flow.async_step_options_aq({'action': 'level2'})
        payload = editor['data_schema']({'show_advanced_options': {'threshold_iaq_bad': 'NaN'}})
        self.assertTrue((await flow.async_step_options_aq_edit(payload))['errors'])
        self.assertEqual(flow._section('aq', {})['level2']['thresholds'], saved)
        editor = await flow.async_step_options_aq_edit()
        ordinary = editor['data_schema']({'show_advanced_options': {}})
        result = await flow.async_step_options_aq_edit(ordinary)
        self.assertEqual(result['step_id'], 'options_aq')
        self.assertEqual(flow._options['aq']['level2']['thresholds'], saved)
        editor = await flow.async_step_options_aq({'action': 'level2'})
        request = editor['data_schema']({'show_advanced_options': {'set_thresholds': ['voc_bad']}})
        review = await flow.async_step_options_aq_edit(request)
        self.assertIn('1200', review['description_placeholders']['threshold_sources'])
        self.assertIn('outside the editable range', review['description_placeholders']['threshold_sources'])
        await flow.async_step_options_aq_thresholds({'action': 'confirm', 'threshold_voc_bad': '650'})
        self.assertEqual(flow._options['aq']['level2']['thresholds'], {**saved, 'voc_bad': 650})
        await flow.async_step_options_cancel_confirm({'action': 'close'})
        self.assertEqual(self.entry.options['aq']['level2']['thresholds'], saved)

    async def test_aq_level_routes_and_abandoned_review(self):
        setup = self.flow()
        setup._telemetry = [{'sensor_type': 'voc'}, {'sensor_type': 'co', 'level': 'unknown'}]
        self.assertEqual((await setup.async_step_aq())['step_id'], 'aq_skip')
        setup._telemetry.append({'sensor_type': 'co2', 'level': 'level2'})
        menu = await setup.async_step_aq()
        self.assertEqual(menu['menu_options'], ['aq_level2', 'aq_done', 'aq_back'])
        self.entry.data['aq'] = {'level1': {'thresholds': {'co2_high': 1000}},
                                 'legacy-level': {'triggers': ['co2_high']}}
        self.entry.data['telemetry'] = copy.deepcopy(setup._telemetry)
        flow = self.flow(True)
        self.assertEqual((await flow.async_step_options_aq_edit({'remove_lane': True}))['step_id'], 'options_aq')
        await flow.async_step_options_aq({'action': 'level2'})
        await flow.async_step_options_aq_edit({'triggers': ['co_warning']})
        another = self.flow(True)
        self.assertEqual((await another.async_step_options_aq_thresholds({'action': 'confirm'}))['step_id'], 'options_aq')
        await flow.async_step_options_aq({'action': 'legacy-level'})
        self.assertEqual((await flow.async_step_options_aq_thresholds({'action': 'confirm'}))['step_id'], 'options_aq')
        self.assertEqual(flow._options, {})
        await flow.async_step_options_aq({'action': 'legacy-level'})
        await flow.async_step_options_aq_edit({'remove_lane': True})
        self.assertEqual(flow._options['aq'], {'level1': {'thresholds': {'co2_high': 1000}}})
        self.assertIn('legacy-level', self.entry.data['aq'])

    async def test_aq_review_preserves_a_changed_lane_and_unrecognised_thresholds(self):
        self.entry.data['aq'] = {'level2': {'triggers': ['voc_bad'], 'thresholds': {'voc_bad': 400}}}
        flow = self.flow(True)
        await flow.async_step_options_aq({'action': 'level2'})
        await flow.async_step_options_aq_edit({'triggers': ['voc_bad', 'co2_high']})
        self.entry.data['aq']['level2']['thresholds']['voc_bad'] = 550
        result = await flow.async_step_options_aq_thresholds({'action': 'confirm', 'threshold_co2_high': '1200'})
        self.assertEqual(result['step_id'], 'options_aq')
        self.assertEqual(flow._options, {})
        self.entry.data['aq']['level2']['thresholds'] = ['old format']
        await flow.async_step_options_aq({'action': 'level2'})
        result = await flow.async_step_options_aq_edit({'triggers': ['voc_bad', 'co2_high']})
        self.assertEqual(result['step_id'], 'options_aq_thresholds_unavailable')
        await flow.async_step_options_aq_thresholds_unavailable({})
        self.assertEqual(flow._options, {})
        self.assertEqual(self.entry.data['aq']['level2']['thresholds'], ['old format'])

    async def test_custom_meaning_main_save_persists_and_reopens_from_native_entry_store(self):
        """Exercise HI Save changes and HA's real finish/persistence boundary."""
        manager = ConfigEntries(self.hass, {})
        self.hass.config_entries = manager
        await manager.async_initialize()
        registry = entity_registry.async_get(self.hass)
        output = registry.async_get_or_create('fan', 'test', 'example_output',
                                              suggested_object_id='example_output')
        source = registry.async_get_or_create('sensor', 'test', 'example_filter',
                                              suggested_object_id='example_filter')
        entry = ConfigEntry(domain='humidity_intelligence', version=1, minor_version=1,
            title='Example HI', source='user', unique_id=None, discovery_keys=MappingProxyType({}),
            subentries_data=[], data={'zones': {'zone1': {'outputs': [output.entity_id]}}}, options={})
        # Register only fixture custody: no integration setup or device calls.
        manager._entries[entry.entry_id] = entry
        flow = config_flow.HumidityIntelligenceOptionsFlow(entry)
        flow.hass = self.hass
        flow.handler = entry.entry_id
        await flow.async_step_options_output_add({'output': output.entity_id,
            'source': source.entity_id, 'semantic': '__add_custom__', 'rule': 'enum_active_values'})
        await flow.async_step_options_output_meaning_edit({'name': 'Check media',
            'classification': 'replace_filter', 'instructions': 'Inspect using the device manual.'})
        await flow.async_step_options_output_rule({'active_values': ['replace'], 'clear_values': ['clear']})
        self.assertEqual(dict(entry.options), {})
        self.assertEqual(flow._observation()['custom_meanings'], {})
        await flow.async_step_options_output_confirm({'confirm': True})
        await flow.async_step_options_output_back()
        staged = copy.deepcopy(flow._options['output_observation'])
        self.assertEqual(dict(entry.options), {})
        ident = next(iter(staged['custom_meanings']))
        self.assertEqual(staged['confirmations'][0]['custom_meaning_id'], ident)

        # This is the actual main-menu Save changes step, followed by HA's
        # unmodified options-flow manager which commits its CREATE_ENTRY result.
        result = await flow.async_step_options_done()
        self.assertEqual(result['type'], 'create_entry')
        self.assertEqual(dict(entry.options), {})
        await manager.options.async_finish_flow(flow, result)
        self.assertEqual(entry.options['output_observation'], staged)
        # Shutdown must flush HA's scheduled save to disk. A fresh HA instance
        # cannot reuse the original instance's in-memory storage cache.
        await self.stop_hass(self.hass)
        restarted_hass = HomeAssistant(self.temp.name)
        HA_INSTANCES.append(weakref.ref(restarted_hass))
        self.addAsyncCleanup(self.stop_hass, restarted_hass)
        reloaded = ConfigEntries(restarted_hass, {})
        restarted_hass.config_entries = reloaded
        await reloaded.async_initialize()
        persisted = reloaded.async_get_known_entry(entry.entry_id)
        self.assertIsNot(persisted, entry)
        reopened = config_flow.HumidityIntelligenceOptionsFlow(persisted)
        reopened.hass = restarted_hass
        self.assertEqual(reopened._observation(), staged)
        self.assertEqual(reopened._observation()['custom_meanings'][ident]['instructions'],
                         'Inspect using the device manual.')
        self.assertEqual(reopened._observation()['confirmations'][0]['active_values'], ['replace'])
        self.assertEqual(reopened._observation()['confirmations'][0]['source_identity'],
                         staged['confirmations'][0]['source_identity'])


if __name__ == '__main__':
    unittest.main()
