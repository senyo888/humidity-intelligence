/** Exercise generated button-card expressions without a network or HA connection. */
const assert = require('node:assert/strict');
const {panels, mapping, entry} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
for (const panel of panels) {
  const render = Object.fromEntries(Object.entries(panel).map(([key, source]) =>
    [key, new Function('states', 'variables', source.trim().slice(3, -3))]));
  const diag = mapping['sensor.hi_diagnostics'];
  const mode = mapping['sensor.air_control_mode'];
  const ids = {entry, co: mapping['input_boolean.air_co_emergency_active'], context: mapping['sensor.active_alert_context'],
    alerts: [mapping['input_boolean.air_alert_1_active']], deltas: ['sensor.hi_room_example_humidity_delta']};
  const source = (kind, state, attrs = {}) => ({state, attributes: {hi_air_source: {entry, kind}, ...attrs}});
  const data = {
    [mode]: {state:'normal'},
    [ids.context]: source('context', 'Example alert', {alert_telemetry: [{
      source:'configured_alert', source_summary:'Example alert', degraded:true,
      index:0, trigger_type:'humidity_danger',
    }]}),
    [ids.alerts[0]]: source('alert', 'on', {alert_index:1, trigger_type:'humidity_danger'}),
    [ids.deltas[0]]: source('delta', '3', {room:'Example'}),
    'switch.foreign': source('alert', 'on', {alert_index:2, trigger_type:'humidity_danger'}),
  };
  const states = new Proxy(data, {
    ownKeys() { throw Error('unexpected global discovery'); },
    get(target, id) { assert.notEqual(id, 'switch.foreign'); return target[id]; },
  });
  function read() {
    const vars = {hi_air_sources: render.sources(states, {}), hi_co_active: render.co(states, {})};
    return [render.status(states, vars), render.border(states, vars), render.humidity(states, vars)];
  }
  const outputLabel = () => render.outputLabel(states, {hi_co_active: render.outputCo(states, {})});
  const before = read();
  assert.match(before[0], /READY.*Warning · Example alert/s);
  assert.doesNotMatch(before[0], />ALERT</);
  assert.match(before[1], /229,231,235/);
  assert.match(before[2], /Example Δ.*\+3\.0%/s);
  const publish = live => {data[diag] = {state:'ok', attributes:{ui_revision:{entry}, current_air_sources:live}};};
  publish(ids);
  assert.deepEqual(read(), before);
  publish({...ids, context:null});
  assert.match(read()[0], />READY<.*>Warning</s);
  assert.doesNotMatch(read()[0], /Example alert|>ALERT</);
  publish(ids);
  const floor = mapping['input_boolean.air_aq_downstairs_active'];
  data[floor] = {state: 'on'};
  assert.deepEqual(read(), before);
  data[mode].state = 'air_quality';
  assert.match(read()[0], />AQ<.*>Warning · Example alert<.*>AQ Level 1</s);
  for (const invalid of ['not_alert', 'no alert', 'alert_unknown', 'unknown']) {
    data[mode].state = invalid;
    assert.equal(render.mode(states, {}), 'Unknown');
    assert.match(read()[0], />UNKNOWN</);
    assert.doesNotMatch(read()[0], /ALERT|Warning/);
    assert.match(read()[1], /148,163,184/);
  }
  data[mode].state = 'normal';
  const co = mapping['input_boolean.air_co_emergency_active'];
  assert.ok(co);
  data['input_boolean.air_co_emergency_active'] = {state: 'on'};
  data[co] = {state: 'on'};
  assert.doesNotMatch(outputLabel(), /CO EMERGENCY/);
  data[co] = source('co', 'on');
  assert.match(read()[0], /CO EMERGENCY/);
  assert.match(outputLabel(), /CO EMERGENCY/);
  data[mode].state = 'air_quality';
  assert.doesNotMatch(read()[0], /Warning|>AQ Level/);
  publish({...ids, co:null});
  assert.doesNotMatch(outputLabel(), /CO EMERGENCY/);
  data[mode].state = 'co_emergency';
  assert.match(read()[0], /CO EMERGENCY/);
  assert.match(outputLabel(), /CO EMERGENCY/);
  publish(ids);
  for (const modeValue of ['unavailable', 'unknown', 'telemetry_unavailable']) {
    data[mode].state = modeValue;
    assert.match(read()[0], /CO EMERGENCY/);
    assert.match(read()[1], /239,68,68/);
    data[co].state = 'off';
    assert.match(read()[1], modeValue === 'telemetry_unavailable' ? /245,158,11/ : /148,163,184/);
    data[co].state = 'on';
  }
  data[mode].state = 'normal';
  data[co].attributes.hi_air_source.entry = 'foreign';
  assert.doesNotMatch(read()[0], /CO EMERGENCY/);
  assert.doesNotMatch(outputLabel(), /CO EMERGENCY/);
  delete data[co];
  data['switch.moved_co'] = source('co', 'on');
  publish({...ids, co:'switch.moved_co'});
  assert.match(read()[0], /CO EMERGENCY/);
  assert.match(outputLabel(), /CO EMERGENCY/);
  publish(ids);
  data[mode].state = 'alert';
  const row = data[ids.context].attributes.alert_telemetry[0];
  assert.doesNotMatch(read()[0], /Example alert/);
  row.degraded = false;
  assert.match(read()[0], /ALERT.*Example alert/s);
  row.degraded = true;
  assert.doesNotMatch(read()[0], /Warning/);
  assert.match(read()[1], /239,68,68/);
  data[mode].state = 'global_gate';
  assert.match(read()[0], /GATE/);
  assert.doesNotMatch(read()[0], /Warning|Example alert/);
  assert.doesNotMatch(read()[1], /239,68,68/);
  data[mode].state = 'air_quality';
  const attrs = data[ids.context].attributes;
  const original = attrs.alert_telemetry;
  for (const stale of [{index:1}, {trigger_type:'mould_risk'}, {index:null},
                       {source:'built_in_risk_model'}, {source_summary:'Previous room'}, {degraded:false}]) {
    attrs.alert_telemetry = [{...original[0], ...stale}];
    assert.match(read()[0], /AQ.*Warning/s);
    assert.doesNotMatch(read()[0], /Example alert|Previous room|>ALERT</);
  }
  attrs.alert_telemetry = original;
  data[ids.alerts[0]].attributes.alert_index = 2;
  for (const held of ['co_emergency','global_gate','manual_override','disabled','paused','telemetry_unavailable']) {
    data[mode].state = held;
    assert.doesNotMatch(read()[0], /Warning|Example alert/);
    if (held === 'co_emergency') assert.match(read()[0], /CO EMERGENCY/);
  }
  data[ids.alerts[0]].attributes.alert_index = 1;
  data[mode].state = 'normal';
  data[ids.alerts[0]].state = 'off';
  assert.match(read()[0], /READY/);
  assert.doesNotMatch(read()[0], /Warning|Example alert/);
  data[ids.alerts[0]].state = 'on';
  data[ids.deltas[0]].state = 'unavailable';
  assert.doesNotMatch(read()[2], /Example Δ/);
  data[ids.deltas[0]].state = '3';
  assert.deepEqual(read(), before);
  const next = {entry, alerts:['switch.new'], deltas:['sensor.new'], context:'sensor.new_context'};
  publish(next);
  const empty = read();
  assert.match(empty[0], /READY/);
  assert.doesNotMatch(empty[2], /Example Δ/);
  data[next.alerts[0]] = data[ids.alerts[0]];
  data[next.deltas[0]] = data[ids.deltas[0]];
  data[next.context] = data[ids.context];
  assert.deepEqual(read(), before);
  publish({entry, context:null, alerts:[], deltas:[]});
  assert.deepEqual(read(), empty);
  for (const id of [ids.context, ...ids.alerts, ...ids.deltas]) {
    data[id] = structuredClone(data[id]);
    data[id].attributes.hi_air_source.entry = 'another-entry';
  }
  delete data[diag];
  assert.deepEqual(read(), empty);
  publish(ids);
  assert.deepEqual(read(), empty);
  publish(next);
  const foreign = data[diag].attributes;
  foreign.ui_revision.entry = 'foreign';
  foreign.config = {telemetry:[{sensor_type:'humidity',room:'Foreign',entity_id:'sensor.foreign'}],
    zones:{zone1:{enabled:true, rooms:['Foreign']}}};
  data['sensor.foreign'] = {state:'55'};
  assert.doesNotMatch(read()[2], /Foreign/);
  publish({...next, entry:'another-entry'});
  assert.deepEqual(read(), empty);
  publish({entry, alerts:[null, 123], deltas:[{}], context:[]});
  assert.deepEqual(read(), empty);
  publish(next);
  assert.deepEqual(read(), before);
  data[next.context].attributes.hi_air_source.kind = 'delta';
  assert.doesNotMatch(read()[0], /Example alert/);
  data[mode].state = 'unavailable';
  assert.match(read()[0], /UNKNOWN/);
  assert.match(read()[1], /148,163,184/);
}
