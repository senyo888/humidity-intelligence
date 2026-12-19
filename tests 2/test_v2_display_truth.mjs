import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const files = [
  'custom_components/humidity_intelligence/ui/cards/v2_mobile.yaml',
  'custom_components/humidity_intelligence/ui/cards/v2_tablet.yaml',
  'ui-gallery/default-v2-mobile-aq/card.yaml',
  'ui-gallery/default-v2-tablet-zone-1-cooking/card.yaml',
];
function expression(source, entity, key) {
  const card = source.indexOf(`entity: ${entity}\n`);
  const match = new RegExp(`^ +${key}:`, 'm').exec(source.slice(card));
  const field = match ? card + match.index : -1;
  assert.ok(card >= 0 && field > card);
  const start = source.indexOf('[[[', field) + 3;
  const end = source.indexOf(']]]', start);
  return new Function('entity', 'states', 'variables', source.slice(start, end));
}
for (const file of files) {
  const source = fs.readFileSync(path.join(root, file), 'utf8');
  test(`${file}: AQ emphasis follows the decision even with an active floor helper`, () => {
    const card = source.split('name: AQ\n')[1].split('- type: custom:button-card')[0];
    const styles = [...card.matchAll(/\[\[\[([\s\S]*?)\]\]\]/g)]
      .filter(([, body]) => body.includes('const active =') && body.includes('const red ='))
      .map(([, body]) => new Function('entity', 'states', 'variables', body));
    assert.equal(styles.length, 5);
    const render = (state, on, co = false) => styles.map(fn => fn({state}, {
      'input_boolean.air_aq_upstairs_active': {state: on ? 'on' : 'off'},
      'input_boolean.air_aq_downstairs_active': {state: on ? 'on' : 'off'},
    }, {hi_co_active: co}));
    const idle = render('normal', false);
    assert.deepEqual(render('normal', true), idle);
    assert.deepEqual(render('cooking', true), idle);
    assert.deepEqual(render('air_quality', false), render('air_quality', true));
    assert.notDeepEqual(render('air_quality', false), idle);
    assert.deepEqual(render('air_quality', true, true), render('co_emergency', false));
  });
  test(file + ': AQ levels only describe a selected AQ response and yield to CO', () => {
    const status = expression(source, 'sensor.air_control_mode', 'status');
    const mode = {state: 'air_quality'};
    const states = {
      'sensor.air_control_mode': mode,
      'input_boolean.air_aq_downstairs_active': {state: 'on'},
      'input_boolean.air_aq_upstairs_active': {state: 'on'},
    };
    const render = (co = false) => status(mode, states, {hi_co_active: co, hi_air_sources: {alerts: []}});
    assert.match(render(), />AQ<.*>AQ Downstairs<.*>AQ Upstairs</s);
    assert.match(render(true), />CO EMERGENCY</);
    assert.doesNotMatch(render(true), />AQ /);
    for (const state of ['normal', 'alert', 'co_emergency', 'global_gate', 'disabled', 'unavailable']) {
      mode.state = state;
      assert.doesNotMatch(render(), />AQ /, state);
    }
    mode.state = 'air_quality';
    states['input_boolean.air_aq_downstairs_active'].state = 'off';
    assert.match(render(), />AQ Upstairs</);
    assert.doesNotMatch(render(), />AQ Downstairs</);
    delete states['input_boolean.air_aq_upstairs_active'];
    assert.match(render(), />AQ</);
    assert.doesNotMatch(render(), />AQ /);
  });
  for (const kind of ['condensation', 'mould']) {
    test(`${file}: ${kind} reads live severity independently of the room label`, () => {
      const room = 'sensor.worst_room_' + kind;
      const severity = room + '_risk';
      const stamped = source.replaceAll('__HI_UI_REVISION_STAMP__', '{"entry":"example-entry"}');
      const render = expression(stamped, room, 'hi_risk');
      const states = {[room]: {state:'Unavailable', attributes:{risk:'Danger'}}, [severity]: {state:'OK'}};
      assert.equal(render(undefined, states), 'Danger');
      const marker = {entry:'example-entry', kind, room:'unavailable'};
      states[room].state = 'unavailable';
      states[severity] = {state:'Danger', attributes:{source_room_marker:marker}};
      assert.equal(render(undefined, states), 'Danger');
      for (const mismatch of [{entry:'another-entry'}, {kind:'other'}, {room:'unknown'}]) {
        states[severity].attributes.source_room_marker = {...marker, ...mismatch};
        assert.equal(render(undefined, states), 'Unavailable');
      }
      states[severity].attributes.source_room_marker = marker;
      states[severity].state = 'Watch';
      assert.equal(render(undefined, states), 'Unavailable');
      states[severity].state = 'unavailable';
      assert.equal(render(undefined, states), 'Unavailable');
      states[severity].state = 'OK';
      states[room].state = 'unknown';
      assert.equal(render(undefined, states), 'Unknown');
      delete states[room];
      assert.equal(render(undefined, states), 'Unavailable');
      states[room] = {state:'Test room', attributes:{risk:'Watch'}};
      delete states[severity];
      assert.equal(render(undefined, states), 'Watch');
    });
  }
  test(`${file}: humidity chips use the real high-risk boundary and fail neutral without it`, () => {
    const field = source.indexOf('        humidity: |');
    const start = source.indexOf('[[[', field) + 3;
    const end = source.indexOf(']]]', start);
    assert.ok(field >= 0 && end > start);
    const humidity = new Function('states', 'variables', source.slice(start, end));
    const render = states => humidity(states, {hi_air_sources:{deltas:[], diagnostics:true}});
    const states = {
      'sensor.house_average_humidity': {state:'65'},
      'sensor.house_humidity_target_low': {state:'50'},
      'sensor.house_humidity_target_high': {state:'60'},
      'sensor.hi_diagnostics': {attributes:{config:{slope:{show_humidity_chips:true}}}},
      'sensor.house_humidity_state': {attributes:{high_risk:64}},
    };
    assert.match(render(states), /--cv:#ef4444/);
    for (const value of [undefined, null, '', '64bad', Infinity, 'NaN', 59, 101]) {
      states['sensor.house_humidity_state'].attributes.high_risk = value;
      const html = render(states);
      assert.doesNotMatch(html, /--cv:#ef4444|--cv:#facc15|--cv:#4ade80/);
      assert.match(html, /65%/);
    }
    states['sensor.house_humidity_target_season'] = {attributes:{high_risk:'64'}};
    assert.match(render(states), /--cv:#ef4444/);
  });
  test(`${file}: humidity rejects absent, malformed and nonfinite evidence`, () => {
    const reading = expression(source, 'sensor.house_average_humidity', 'hi_humidity');
    const face = expression(source, 'sensor.house_average_humidity', 'state_display');
    const render = entity => face(entity, {}, { hi_humidity: reading(entity, {}) });
    assert.equal(render(undefined), '—%');
    for (const state of ['', 'unknown', 'unavailable', '52x', 'Infinity', 'NaN', '1e999']) {
      assert.equal(render({ state }), '—%', state);
    }
    assert.equal(render({ state: ' 52.6 ' }), '53%');
    assert.equal(render({ state: '0' }), '0%');
  });
  for (const [entity, on, off] of [
    ['input_boolean.air_control_enabled', 'ARMED', 'DISABLED'],
    ['input_boolean.air_control_manual_override', 'MANUAL', 'AUTO'],
  ]) {
    test(`${file}: ${entity} distinguishes absent states without toggling`, () => {
      const render = expression(source, entity, 'state_display');
      const action = expression(source, entity, 'tap_action');
      for (const [state, text] of [['on', on], ['off', off], ['unknown', 'UNKNOWN'], ['unavailable', 'UNAVAILABLE'], ['bad', 'UNAVAILABLE']]) {
        assert.equal(render({ state }), text);
        assert.equal(action({ state }), ['on', 'off'].includes(state) ? 'toggle' : 'none');
      }
      assert.equal(render(undefined), 'UNAVAILABLE');
      assert.equal(action(undefined), 'none');
    });
  }
  test(`${file}: humidity context reports evidence, never operating advice`, () => {
    const render = expression(source, 'sensor.air_control_mode', 'label');
    const states = {
      'sensor.house_humidity_target_low': { state: '40' },
      'sensor.house_humidity_target_high': { state: '60' },
      'sensor.house_humidity_target_season': { state: 'summer' },
    };
    for (const mode of ['co_emergency', 'manual_override', 'disabled', 'global_gate', 'normal']) {
      for (const [state, text] of [['30', 'Below'], ['50', 'Within'], ['70', 'Above'], ['unavailable', 'Unavailable']]) {
        states['sensor.house_average_humidity'] = { state };
        states['sensor.air_control_mode'] = { state: mode };
        const label = render(undefined, states);
        assert.ok(label.includes(`Humidity: ${text}`));
        assert.doesNotMatch(label, /ventilate|humidify|reduce extraction|keep steady/);
      }
    }
  });
  test(`${file}: malformed or inverted target evidence never gets a position`, () => {
    const render = expression(source, 'sensor.air_control_mode', 'label');
    const base = {
      'sensor.house_humidity_target_low': { state: '40' },
      'sensor.house_humidity_target_high': { state: '60' },
      'sensor.house_average_humidity': { state: '50' },
      'sensor.house_humidity_target_season': { state: 'unknown' },
    };
    for (const key of ['sensor.house_humidity_target_low', 'sensor.house_humidity_target_high', 'sensor.house_average_humidity']) {
      for (const state of ['Infinity', '1e999', '50x', '', 'unavailable']) {
        const label = render(undefined, { ...base, [key]: { state } });
        assert.ok(label.includes('Humidity: Unavailable.'));
        assert.ok(label.includes('(Seasonal)'));
        assert.doesNotMatch(label, /Below|Within|Above|Infinity|NaN/);
      }
    }
    assert.ok(render(undefined, { ...base, 'sensor.house_humidity_target_low': { state: '70' } }).includes('Humidity: Unavailable.'));
  });
  test(`${file}: output summary uses resolved identities and observed states`, () => {
    const label = expression(source, 'input_boolean.air_control_output_expanded', 'label');
    const render = (entity, states) => label(entity, states, {hi_co_active:false});
    const states = {
      'fan.kitchen_air': { state: 'on', attributes: { friendly_name: 'Study fan', percentage: 35 } },
      'fan.living_room_air': { state: 'off', attributes: { friendly_name: 'Bedroom fan' } },
      'fan.upstairs_air': { state: 'unavailable', attributes: {} },
    };
    assert.equal(render(undefined, states), 'Study fan: 35% • Bedroom fan: OFF • fan.upstairs_air: UNAVAILABLE');
    assert.equal(render(undefined, {}), 'fan.kitchen_air: UNAVAILABLE • fan.living_room_air: UNAVAILABLE • fan.upstairs_air: UNAVAILABLE');
    delete states['fan.living_room_air'];
    assert.ok(render(undefined, states).includes('fan.living_room_air: UNAVAILABLE'));
    assert.doesNotMatch(source, /name: (Kitchen|Living room|Upstairs) purifier/);
  });
}
