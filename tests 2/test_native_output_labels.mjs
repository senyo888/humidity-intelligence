import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';

const paths = [
  'custom_components/humidity_intelligence/ui/cards/v2_mobile.yaml',
  'custom_components/humidity_intelligence/ui/cards/v2_tablet.yaml',
  'ui-gallery/default-v2-mobile-aq/card.yaml',
  'ui-gallery/default-v2-tablet-zone-1-cooking/card.yaml',
];
const entry = 'example-entry';
const coId = 'switch.example_co';
const activeCo = () => ({state: 'on', attributes: {hi_air_source: {entry, kind: 'co'}}});
function expression(path) {
  const source = fs.readFileSync(new URL('../' + path, import.meta.url), 'utf8');
  const card = source.indexOf('entity: input_boolean.air_control_output_expanded\n');
  assert.ok(card >= 0);
  const field = card + /^ +label:/m.exec(source.slice(card)).index;
  const alias = /^ +variables:\n +hi_co_active: \*(\w+)$/m.exec(source.slice(card, field));
  assert.ok(alias, path + ': missing Outputs CO variable');
  const anchor = source.indexOf('&' + alias[1] + ' |');
  assert.ok(anchor >= 0 && anchor < card, path + ': missing CO binding');
  const open = source.indexOf('[[[', anchor) + 3;
  const binding = source.slice(open, source.indexOf(']]]', open));
  const co = new Function('states', binding.replace('const fallback = {}; // HI CO binding',
    'const fallback = ' + JSON.stringify({entry, co: coId}) + ';'));
  const start = source.indexOf('[[[', field) + 3;
  const body = source.slice(start, source.indexOf(']]]', start));
  const ids = new Function('return ' + /const outputIds = (\[[^\n]+\]);/.exec(body)[1])();
  const evaluate = new Function('states', 'variables', body);
  return {body, ids, render: states => evaluate(states, {hi_co_active: co(states)})};
}
const labels = paths.map(path => ({path, ...expression(path)}));
test('all native label copies enforce the same boundary', () => {
  const normalise = body => body.trim().split('\n').map(line => line.trim()).join('\n');
  for (const label of labels) assert.equal(normalise(label.body), normalise(labels[0].body));
});
for (const {path, ids, render} of labels) {
  function output(state = 'on', attrs = {}) {
    return render({[ids[0]]: {state, attributes: {friendly_name: 'Ventilation', ...attrs}}});
  }
  test(path + ': every device text field stays text', () => {
    for (const field of ['friendly_name', 'preset_mode', 'state']) {
      const marker = '<em title="quoted" data-note=\'value\'>A & B</em>';
      const result = field === 'state' ? output(marker) : output('on', {[field]: marker});
      assert.doesNotMatch(result, /[<>]/);
      assert.match(result, /&lt;/); assert.match(result, /&gt;/);
      assert.match(result, /&amp;/); assert.match(result, /&quot;/); assert.match(result, /&#39;/);
    }
    assert.match(output('on', {friendly_name: '&lt;em&gt;literal&lt;/em&gt;'}), /&amp;lt;em&amp;gt;/);
  });
  test(path + ': Auto takes precedence over a retained percentage only for reported On', () => {
    for (const preset_mode of ['Auto', 'AUTO', 'auto']) {
      for (const percentage of [100, 66, undefined]) {
        const attrs = {preset_mode, percentage};
        assert.match(output('on', attrs), /Ventilation: AUTO/);
        assert.doesNotMatch(output('on', attrs), /%/);
        assert.match(output('off', attrs), /Ventilation: OFF/);
        assert.match(output('on', {...attrs, restored: true}), /UNKNOWN \(RESTORED\)/);
        assert.match(output('on', {...attrs, assumed_state: true}), /UNKNOWN \(ASSUMED\)/);
      }
    }
  });
  test(path + ': percentages require finite numbers and retain normal precedence', () => {
    for (const percentage of [0, 37.5, 100]) {
      assert.ok(output('on', {percentage, preset_mode: 'quiet'}).includes(`Ventilation: ${percentage}%`));
    }
    for (const percentage of ['<em>bad</em>', '50', NaN, Infinity, -Infinity, true, {}, []]) {
      const rendered = output('on', {percentage, preset_mode: 'quiet'});
      assert.ok(rendered.includes('Ventilation: QUIET'));
      assert.doesNotMatch(rendered, /<|>|NaN|Infinity|50%/);
    }
    assert.ok(output('on', {percentage: NaN}).includes('Ventilation: ON'));
  });
  test(path + ': missing, unavailable, off, and isolation status remain explicit', () => {
    assert.ok(output('unknown').includes('Ventilation: UNKNOWN'));
    assert.ok(output('unavailable').includes('Ventilation: UNAVAILABLE'));
    assert.ok(output('off', {percentage: 50}).includes('Ventilation: OFF'));
    assert.ok(output(null).includes('Ventilation: UNAVAILABLE'));
    assert.ok(render({}).includes('UNAVAILABLE'));
    const rendered = render({
      [ids[0]]: {state: 'on', attributes: {friendly_name: '  Fan & Filter  ', percentage: 0}},
      [coId]: activeCo(),
      'input_boolean.air_isolate_fan_outputs': {state: 'on'},
      'input_boolean.air_isolate_humidifier_outputs': {state: 'on'},
    });
    assert.ok(rendered.includes('Fan &amp; Filter: 0%'));
    assert.ok(rendered.endsWith(' • CO EMERGENCY • FAN ISO • HUM ISO'));
  });
  test(path + ': saved and optimistic values never present a current fan speed or switch state', () => {
    for (const [marker, label] of [['restored', 'RESTORED'], ['assumed_state', 'ASSUMED']]) {
      for (const state of ['on', 'off']) {
        const result = output(state, {[marker]: true, percentage: 100, preset_mode: 'boost'});
        assert.ok(result.includes(`Ventilation: UNKNOWN (${label})`));
        assert.doesNotMatch(result, /100%|BOOST|Ventilation: (ON|OFF)/);
      }
      assert.ok(output('unavailable', {[marker]: true}).includes('Ventilation: UNAVAILABLE'));
      assert.ok(output('on', {[marker]: false, percentage: 33}).includes('Ventilation: 33%'));
    }
  });
  test(path + ': CO follows either the published emergency or a verified switch', () => {
    const mode = {state: 'normal'};
    const states = {'sensor.air_control_mode': mode, 'input_boolean.air_co_emergency_active': {state: 'on'}};
    assert.doesNotMatch(render(states), /CO EMERGENCY/);
    states[coId] = activeCo();
    assert.match(render(states), / • CO EMERGENCY$/);
    for (const marker of [undefined, {entry: 'another-entry', kind: 'co'}, {entry, kind: 'alert'}]) {
      states[coId].attributes.hi_air_source = marker;
      assert.doesNotMatch(render(states), /CO EMERGENCY/);
    }
    states[coId] = activeCo();
    const sources = {entry, co: null};
    states['sensor.hi_diagnostics'] = {state: 'ok', attributes: {current_air_sources: sources}};
    assert.doesNotMatch(render(states), /CO EMERGENCY/);
    mode.state = 'co_emergency';
    assert.match(render(states), / • CO EMERGENCY$/);
    sources.co = coId;
    assert.equal(render(states).match(/CO EMERGENCY/g).length, 1);
    mode.state = 'unavailable';
    assert.match(render(states), / • CO EMERGENCY$/);
    delete states[coId];
    assert.doesNotMatch(render(states), /CO EMERGENCY/);
  });
}
