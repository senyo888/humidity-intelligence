// Optional Zigbee2MQTT 2.14 adapter. Add only the local device tokens you want to observe.
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';

const DEVICES = new Set([]);
const roles = new Map([
    ['msTemperatureMeasurement', 'temperature'],
    ['msRelativeHumidity', 'humidity'],
]);

export default class ClimateReports {
    constructor(_zigbee, mqtt, _state, _publishEntityState, eventBus) {
        this.mqtt = mqtt;
        this.eventBus = eventBus;
        this.sequence = 0;
        this.lastTransaction = new Map();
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
                const previous = this.lastTransaction.get(topic);
                // A short retry window allows for the device's 8-bit counter wrapping.
                if (previous?.id === transaction && previous.raw === raw && now - previous.seen < 30000) return;
                this.lastTransaction.set(topic, {id: transaction, raw, seen: now});
            }
            await this.mqtt.publish(topic, JSON.stringify({
                value: raw / 100, received_ms: Date.now(), sequence: ++this.sequence,
            }), {baseTopic: 'hi/airing-reports/v1', clientOptions: {qos: 0, retain: false}, skipLog: true});
        });
    }

    stop() {
        this.eventBus.removeListeners(this);
        this.lastTransaction.clear();
    }
}
