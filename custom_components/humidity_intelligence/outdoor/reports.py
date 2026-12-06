"""Match live channel-specific Zigbee reports to the registered HA readings."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
import hashlib
import json
import math
import re
from time import monotonic

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .model import channel
from .physics import MAX_AGE, finite


@dataclass(frozen=True)
class ReportSource:
    registry_id: str
    device_id: str
    topic: str
    role: str


@dataclass(frozen=True)
class ChangeSource:
    registry_id: str
    device_id: str | None
    role: str
    platform: str


def _observation(state, role):
    reading = channel(state, role)
    if reading is None or not finite(reading.value):
        return None
    unit, upper = ("°C", 50) if role == "temperature" else ("% RH", 100)
    if reading.unit != unit or not 0 <= reading.value <= upper:
        return None
    return reading.value, state.attributes.get("unit_of_measurement"), reading.exposure


def report_source(record, device, role):
    if not record or record.platform != "mqtt" or record.disabled_by or not device or record.device_id != device.id:
        return None
    if any(kind is not None and kind != role for kind in (record.device_class, record.original_device_class)):
        return None
    match = re.fullmatch(r"(0x[0-9a-f]{16})_" + role + r"_zigbee2mqtt", record.unique_id)
    if not match or ("mqtt", "zigbee2mqtt_" + match[1]) not in device.identifiers:
        return None
    token = hashlib.sha256(match[1].encode()).hexdigest()
    return ReportSource(record.id, device.id, f"hi/airing-reports/v1/{token}/{role}", role)


@dataclass(frozen=True)
class Receipt:
    value: float
    arrived: float
    order: tuple[int, int]


def parse_receipt(payload, arrived, since, previous):
    """Time the report at HA ingress and reject old, future or repeated bridge frames."""
    if not isinstance(payload, str) or len(payload) > 256:
        return None
    try:
        obj = json.loads(payload)
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict):
        return None
    value, ms, sequence = (obj.get(k) for k in ("value", "received_ms", "sequence"))
    if not finite(value) or type(ms) is not int or type(sequence) is not int or sequence <= 0:
        return None
    if not max(int(since * 1000), int((arrived - MAX_AGE) * 1000)) <= ms <= int(arrived * 1000):
        return None
    if previous and (ms, sequence) <= previous:
        return None
    return Receipt(value, arrived, (ms, sequence))


class ReportClock:
    """In-memory evidence, owned by one enabled guidance sensor and never restored."""

    def __init__(self, refresh):
        self.refresh = refresh
        self.sources = {}
        self.change_sources = {}
        self._baselines = {}
        self._changes = {}
        self._mqtt_connected = False
        self.receipts = {}
        self.order = {}
        self._outage = {}
        self._remove = []
        self._task = None
        self._ready = False
        self._since = 0.0

    def close(self):
        self.sources = {}
        self.change_sources = {}
        self._baselines.clear()
        self._changes.clear()
        self._mqtt_connected = False
        self.receipts.clear()
        self.order.clear()
        self._outage.clear()
        self._ready = False
        if self._task is not None:
            self._task.cancel()
            self._task = None
        for remove in self._remove:
            remove()
        self._remove.clear()

    def bind(self, hass, sources, change_sources=None):
        change_sources = change_sources or {}
        if sources != self.sources or change_sources != self.change_sources:
            self.close()
            self.sources = sources
            self.change_sources = change_sources
        needs_mqtt = sources or any(s.platform == "mqtt" for s in change_sources.values())
        if not needs_mqtt or self._ready or self._task is not None or "mqtt" not in hass.config.components:
            return
        self._task = hass.async_create_task(self._subscribe(hass, self.sources), eager_start=False)

    async def _subscribe(self, hass, sources):
        from homeassistant.components import mqtt

        remove = []
        by_topic = {v.topic: eid for eid, v in sources.items()}

        @callback
        def connection_changed(connected):
            if self.sources is not sources:
                return
            self.receipts.clear()
            self.order.clear()
            self._outage.clear()
            self._mqtt_connected = connected
            for eid, source in self.change_sources.items():
                if source.platform == "mqtt":
                    self._changes.pop(eid, None)
                    self._baselines.pop(eid, None)
            self._since = dt_util.utcnow().timestamp() if connected else math.inf
            self.refresh()

        @callback
        def received(message):
            if self.sources is not sources or message.retain or message.qos != 0 or not math.isfinite(self._since):
                return
            eid = by_topic.get(message.topic)
            if eid is None:
                return
            # HA MQTT exposes the original monotonic receipt time, even when the
            # event loop runs this callback later. Use the same conversion as HA.
            if not finite(message.timestamp):
                return
            lag = monotonic() - message.timestamp
            if not 0 <= lag <= MAX_AGE:
                return
            arrived = dt_util.utcnow().timestamp() - lag
            since = max(self._since, self._outage.get(eid, 0))
            receipt = parse_receipt(message.payload, arrived, since, self.order.get(eid))
            if receipt:
                self.receipts[eid] = receipt
                self.order[eid] = receipt.order
                self.refresh()

        try:
            self._mqtt_connected = mqtt.is_connected(hass)
            self._since = dt_util.utcnow().timestamp() if self._mqtt_connected else math.inf
            remove.append(mqtt.async_subscribe_connection_status(hass, connection_changed))
            for topic in by_topic:
                remove.append(await mqtt.async_subscribe(hass, topic, received, qos=0))
            self._remove = remove
            self._ready = True
            remove = []
        except (HomeAssistantError, KeyError):
            # MQTT may be setting up or unloading. Retry on the observer heartbeat.
            self.receipts.clear()
            self.order.clear()
            connection_changed(False)
        finally:
            for unsubscribe in remove:
                unsubscribe()
            if self._task is asyncio.current_task():
                self._task = None

    @staticmethod
    def _matches(source, receipt, reading):
        unit = "°C" if source.role == "temperature" else "% RH"
        return (reading is not None and reading.unit == unit
                and math.isclose(reading.value, receipt.value, abs_tol=1e-7, rel_tol=0))

    def _observe_change(self, entity_id, source, old_state, state, when):
        if source.platform == "mqtt" and (not self._mqtt_connected or when < self._since):
            return
        old = _observation(old_state, source.role)
        new = _observation(state, source.role)
        previous = self._baselines.get(entity_id)
        if previous and when < previous[1]:
            return
        # A first value, return from an outage, or unit/exposure change sets a
        # baseline. Only a subsequent numeric transition supplies a timestamp.
        if new is None:
            self._baselines.pop(entity_id, None)
            self._changes.pop(entity_id, None)
            return
        self._baselines[entity_id] = new, when
        if not previous or previous[0] != old or old is None or old[1:] != new[1:]:
            self._changes.pop(entity_id, None)
        elif new[0] != old[0]:
            self._changes[entity_id] = new, when

    def state_changed(self, entity_id, state, when, *, old_state=None):
        """Discard a superseded witness once, at the native HA state transition."""
        change_source = self.change_sources.get(entity_id)
        if change_source:
            self._observe_change(entity_id, change_source, old_state, state, when)
        source = self.sources.get(entity_id)
        if source is None:
            return
        reading = channel(state, source.role)
        if reading is None:
            self._outage[entity_id] = when
        receipt = self.receipts.get(entity_id)
        if receipt and receipt.arrived <= when and not self._matches(source, receipt, reading):
            self.invalidate(entity_id)

    def channel(self, entity_id, reading, *, basis, state):
        source = self.sources.get(entity_id)
        if source:
            reading = replace(reading, exposure=reading.exposure or source.device_id)
        if basis == "physical_sample":
            return reading
        if basis == "value_change":
            change = self._changes.get(entity_id)
            identity = self.change_sources.get(entity_id)
            matches = change and identity and _observation(state, identity.role) == change[0]
            exposure = reading.exposure or (identity.device_id if identity else None)
            return replace(reading, exposure=exposure or "", sample_s=change[1] if matches else None, bridge_s=None)
        receipt = self.receipts.get(entity_id)
        matches = source and receipt and self._matches(source, receipt, reading)
        return replace(reading, sample_s=receipt.arrived if matches else None,
                       bridge_s=receipt.order[0] / 1000 if matches else None)

    def invalidate(self, entity_id):
        self.receipts.pop(entity_id, None)

    def waiting_reason(self, entity_id):
        if entity_id not in self.sources:
            return "this source needs a physical sample time or a supported measurement report"
        if entity_id in self.order:
            return "waiting for the next matching Zigbee2MQTT measurement report"
        return ("waiting for a Zigbee2MQTT measurement report. For ventilation advice, check that "
                "the HI climate report listener on your existing bridge includes this device. "
                "If it does, wait for its next reading")
