// Optional Zigbee2MQTT 2.14 adapter. Add only the local device tokens you want to observe.
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';

const DEVICES = new Set([]);
const RETRY_MS = 30_000;
const MAX_RECENT = 256; // One full 8-bit transaction cycle per device and measurement.
const roles = new Map([
    ['msTemperatureMeasurement', 'temperature'],
    ['msRelativeHumidity', 'humidity'],
]);

export default class ClimateReports {
    constructor(_zigbee, mqtt, _state, _publishEntityState, eventBus) {
        this.mqtt = mqtt;
        this.eventBus = eventBus;
        this.sequence = 0;
        this.recent = new Map();
    }

    start() {
        this.eventBus.onDeviceMessage(this, async ({type, device, endpoint, cluster, data, meta}) => {
            const role = roles.get(cluster);
            if (type !== 'attributeReport' || endpoint.ID !== 1 || !role || !this.mqtt.isConnected()) return;
            const raw = data?.measuredValue;
            if (!Number.isInteger(raw) || (role === 'humidity' ? raw < 0 || raw > 10000 : raw < -27315 || raw > 32767)) return;
            const token = createHash('sha256').update(device.ieeeAddr.toLowerCase()).digest('hex');
            if (!DEVICES.has(token)) return;
            const topic = token + '/' + role;
            const transaction = meta?.zclTransactionSequenceNumber;
            if (Number.isInteger(transaction)) {
                const now = performance.now();
                // A retry can arrive after another transaction. A duplicate never
                // extends the retry interval or renews the measurement in HA.
                const reports = this.recent.get(topic) ?? new Map();
                for (const [key, seen] of reports) {
                    if (now - seen < RETRY_MS) break;
                    reports.delete(key);
                }
                const key = transaction + '/' + raw;
                if (reports.has(key)) return;
                if (reports.size >= MAX_RECENT) reports.delete(reports.keys().next().value);
                reports.set(key, now);
                this.recent.set(topic, reports);
            }
            await this.mqtt.publish(topic, JSON.stringify({
                value: raw / 100, received_ms: Date.now(), sequence: ++this.sequence,
            }), {baseTopic: 'hi/airing-reports/v1', clientOptions: {qos: 0, retain: false}, skipLog: true});
        });
    }

    stop() {
        this.eventBus.removeListeners(this);
        this.recent.clear();
    }
}
