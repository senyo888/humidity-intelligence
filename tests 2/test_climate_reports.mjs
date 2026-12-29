import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {performance} from 'node:perf_hooks';
import test from 'node:test';

import ClimateReports from '../tools/zigbee2mqtt/hi-climate-reports.mjs';

test('interleaved retries expire independently for each device, measurement and value', async (t) => {
    let now = 0;
    t.mock.method(performance, 'now', () => now);
    const devices = ['0', '1'].map(digit => '0x' + digit.repeat(16));
    const tokens = devices.map(ieee => createHash('sha256').update(ieee).digest('hex'));
    const source = await readFile(new URL('../tools/zigbee2mqtt/hi-climate-reports.mjs', import.meta.url), 'utf8');
    const configured = source.replace('new Set([])', 'new Set(' + JSON.stringify(tokens) + ')');
    const {default: Listener} = await import('data:text/javascript,' + encodeURIComponent(configured));
    const packets = [];
    let receive;
    const bus = {
        onDeviceMessage(_owner, handler) { receive = handler; },
        removeListeners() { receive = undefined; },
    };
    const mqtt = {isConnected: () => true, publish: (topic, payload) => packets.push([topic, JSON.parse(payload)])};
    const listener = new Listener(null, mqtt, null, null, bus);
    const send = (id, raw = 2000, cluster = 'msTemperatureMeasurement', ieeeAddr = devices[0]) => receive({
        type: 'attributeReport', device: {ieeeAddr}, endpoint: {ID: 1}, cluster,
        data: {measuredValue: raw}, meta: {zclTransactionSequenceNumber: id},
    });
    listener.start();
    for (const id of [253, 254, 253, 255, 0]) await send(id);
    assert.deepEqual(packets.map(([, packet]) => packet.sequence), [1, 2, 3, 4]);
    now = 1000;
    await send(253, 2100);
    await send(253, 2000, 'msRelativeHumidity');
    await send(253, 2000, 'msTemperatureMeasurement', devices[1]);
    assert.deepEqual(packets.slice(4).map(([key, packet]) => [key, packet.value]), [
        [tokens[0] + '/temperature', 21], [tokens[0] + '/humidity', 20], [tokens[1] + '/temperature', 20],
    ]);
    now = 29_999;
    await send(253);
    assert.equal(packets.length, 7);
    now = 30_000;
    await send(253);
    await send(253, 2100);
    assert.equal(packets.length, 8);
    listener.stop();
    listener.start();
    await send(253);
    assert.equal(packets.length, 9);
    listener.stop();
});

test('only enabled, individual measurements advance a channel; retries and cached messages do not', async () => {
    const ieee = '0x' + '0'.repeat(16);
    const token = createHash('sha256').update(ieee).digest('hex');
    const source = await readFile(new URL('../tools/zigbee2mqtt/hi-climate-reports.mjs', import.meta.url), 'utf8');
    const configured = source.replace('new Set([])', `new Set(['${token}'])`);
    const {default: EnabledListener} = await import('data:text/javascript,' + encodeURIComponent(configured));
    const packets = [];
    let connected = true;
    const mqtt = {isConnected: () => connected, publish: (...args) => packets.push(args)};
    let handler;
    const bus = {
        onDeviceMessage(_owner, receive) { handler = receive; },
        removeListeners() { handler = undefined; },
    };
    const measurement = {
        device: {ieeeAddr: ieee}, type: 'attributeReport', cluster: 'msTemperatureMeasurement',
        endpoint: {ID: 1}, data: {measuredValue: 2000}, meta: {zclTransactionSequenceNumber: 21},
    };
    const disabled = new ClimateReports(null, mqtt, null, null, bus);
    disabled.start();
    await handler(measurement);
    disabled.stop();
    assert.equal(handler, undefined);
    assert.equal(packets.length, 0);

    const listener = new EnabledListener(null, mqtt, null, null, bus);
    listener.start();
    for (const override of [
        {type: 'readResponse'}, {endpoint: {ID: 2}}, {cluster: 'msOccupancySensing'},
        {data: {temperature: 20}}, {data: {measuredValue: -32768}},
        {cluster: 'msRelativeHumidity', data: {measuredValue: 65535}},
        {device: {ieeeAddr: '0x' + '1'.repeat(16)}},
    ]) await handler({...measurement, ...override});
    connected = false;
    await handler(measurement);
    connected = true;
    assert.equal(packets.length, 0);
    await handler(measurement);
    await handler(measurement);
    await handler({...measurement, meta: {zclTransactionSequenceNumber: 22}});
    await handler({...measurement, cluster: 'msRelativeHumidity', data: {measuredValue: 5500}});
    const values = packets.map(([topic, payload, options]) => {
        assert.deepEqual(options.clientOptions, {qos: 0, retain: false});
        assert.equal(options.baseTopic, 'hi/airing-reports/v1');
        const report = JSON.parse(payload);
        assert.ok(Number.isSafeInteger(report.received_ms));
        return [topic, report.value, report.sequence];
    });
    assert.deepEqual(values, [[token + '/temperature', 20, 1], [token + '/temperature', 20, 2],
                              [token + '/humidity', 55, 3]]);
    listener.stop();
    assert.equal(handler, undefined);
});
