"""An optional read-only observer. Its listeners belong exclusively to this sensor."""
from __future__ import annotations

from collections import Counter
import logging
from datetime import datetime, timedelta, timezone
from math import isfinite
from time import monotonic

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_point_in_utc_time, async_track_state_change_event
from homeassistant.util import dt as dt_util

from ..const import AIRING_ADVICE_PAUSED, DOMAIN
from ..helpers.air_quality import parse_aq_value
from ..helpers.reason_presentation import ReasonPresentationError, validate_display_reason
from ..helpers.seasonal import resolve_target_profile, resolve_temperature_comfort_profile
from ..ui.revision import revision_metadata
from .combined import combined_inventory
from .config import EFFORT_VIEWS, SECTION, system_effort_views
from .effort import EffortWindow
from .membership import exclusions
from .openings import OpeningObserver
from .response import WindowResponse
from .reports import ChangeSource, ReportClock, report_source
from .model import ROLES, SourceGap, _alert_room_keys, evaluate, inventory, logo_presentation

_LOGGER = logging.getLogger(__name__)

# Registry identities for this entry's own control observations.
NATIVE = {
    "mode": ("sensor", "air_control_mode"), "reason": ("sensor", "air_control_reason"),
    "manual": ("switch", "input_air_control_manual_override"),
    "co": ("switch", "input_air_co_emergency_active"),
    "enabled": ("switch", "input_air_control_enabled"),
    "pause": ("sensor", "timer_air_control_pause"),
    "house_t": ("sensor", "house_avg_temperature"), "house_h": ("sensor", "house_avg_humidity"),
}
_MECHANICAL_DECISIONS = {
    ("cooking", "zone", "zone1"), ("bathroom", "zone", "zone2"),
    ("air_quality", "air_quality", "trigger_active"), ("air_quality", "air_quality", "run_window_active"),
}


def _control_state(states, key):
    state = states.get(key)
    if state and not state.attributes.get("restored") and state.state not in ("unknown", "unavailable"):
        return state.state
    return None


def current_gate(states, *, alert_only=False, completed=None):
    """Allow resident advice only when native status and the configured mode agree."""
    def value(key):
        return _control_state(states, key)

    reason = states.get("reason")
    display = reason.attributes.get("display_reason") if value("reason") else None
    if not isinstance(display, dict) or display.get("schema") != "hi.reason.v1":
        display = {}
    mode, family = value("mode"), display.get("family")
    if value("co") == "on" or mode == "co_emergency" or family == "co_emergency":
        return "co"
    if value("co") != "off" or not mode:
        return "unknown"
    try:
        reason = validate_display_reason(display)
    except ReasonPresentationError:
        return "unknown"
    if mode == family == "alert" or any(
        line["code"] in {"alert.manual_observation", "alert.degraded_candidate_not_selected"}
        for line in reason["lines"]
    ):
        return "alert"
    if not alert_only:
        if value("enabled") == "off" or value("pause") == "active":
            return "priority"
        if value("manual") not in ("on", "off") or value("enabled") != "on" or value("pause") != "idle":
            return "unknown"
    if reason["truncated"]:
        return "unknown"
    witness = (mode, family, reason["variant"])
    if alert_only:
        allowed = witness == ("normal", "normal", "alert_only_monitoring")
    elif value("manual") == "on":
        allowed = witness == ("manual_override", "manual", "manual_override")
    elif witness == ("global_gate", "gate", "presence_away"):
        # The gate still owns equipment. Only the completed engine observation
        # can allow the existing comparison, never a display string on its own.
        expires = completed.get("expires") if isinstance(completed, dict) else None
        until = completed.get("window_comparison_until") if isinstance(completed, dict) else None
        allowed = (
            type(expires) in (int, float) and isfinite(expires) and monotonic() < expires
            and type(until) in (int, float) and isfinite(until) and dt_util.now().timestamp() < until
            and completed.get("mode") == mode and completed.get("reason") == reason
            and reason["attention"] == "hold"
            and any(line["code"] == "gate.presence_no_present_source" and line["truth"] == "observed"
                    for line in reason["lines"])
            and not any(states[key].attributes.get("assumed_state")
                        for key in ("mode", "reason", "enabled", "manual", "pause", "co"))
        )
    else:
        allowed = witness == ("normal", "normal", "monitoring") or witness in _MECHANICAL_DECISIONS
    return None if allowed else "priority"


def _corrective_alert_sources(states, engine, alert_only):
    """Use only the completed decision that raised this alert or observed these candidates."""
    sources = getattr(engine, "guidance_alert_sources", ())
    reason = states["reason"].attributes["display_reason"]
    if not sources or reason["truncated"]:
        return ()
    mode = _control_state(states, "mode")
    if not alert_only and (_control_state(states, "enabled") != "on" or _control_state(states, "pause") != "idle"
                           or _control_state(states, "manual") != ("on" if mode == "manual_override" else "off")):
        return ()
    if mode == reason["family"] == "alert":
        return sources if reason["variant"] == sources[0][0] else ()
    codes = {line["code"] for line in reason["lines"]}
    witness = mode, reason["family"], reason["variant"]
    if not alert_only and witness == ("manual_override", "manual", "manual_override"):
        return sources if "alert.manual_observation" in codes else ()
    degraded = (witness == ("normal", "normal", "monitoring_with_degraded_alert")
                or (not alert_only and witness in _MECHANICAL_DECISIONS))
    return sources if degraded and "alert.degraded_candidate_not_selected" in codes else ()


def _history_binding(hass, record, role, entry_id, *, outdoor_id=None):
    """Bound history to the verified registry identity, independently of sample freshness."""
    if record is None or record.disabled_by or record.domain != "sensor":
        return None
    if outdoor_id is None:
        if (record.platform != DOMAIN or record.config_entry_id != entry_id
                or record.unique_id != f"hi_{entry_id}_house_avg_{role}"):
            return None
    elif record.id != outdoor_id or record.platform == DOMAIN or record.config_entry_id == entry_id:
        return None

    # Recorder keeps existing data on an entity-ID rename collision. The registry
    # has no rename-only timestamp, so a later edit also shortens the safe window.
    bound_at = max(record.created_at, record.modified_at)
    state = hass.states.get(record.entity_id)
    reported_class = None
    if state and state.last_updated >= bound_at:
        reported_class = state.attributes.get("device_class")
    classes = (record.device_class, record.original_device_class, reported_class)
    if any(kind is not None and kind != role for kind in classes):
        return None
    # The canonical house RH sensor has an exact HI identity and no device class.
    if outdoor_id is not None and role not in classes:
        return None
    since = bound_at.timestamp()
    if not isfinite(since) or since <= 0:
        # Legacy HA migrations used the Unix epoch for unknown registry dates.
        return None
    return {"entity_id": record.entity_id, "since": since}


def _house_reading(state, kind):
    if not state or state.attributes.get("restored"):
        return None
    try:
        value = float(state.state)
    except (ValueError, TypeError):
        return None
    unit = state.attributes.get("unit_of_measurement")
    if kind == "temperature" and unit == "°F":
        value, unit = (value - 32) * 5 / 9, "°C"
    if not isfinite(value) or unit != ("°C" if kind == "temperature" else "%"):
        return None
    if (kind == "humidity" and not 0 <= value <= 100) or (kind == "temperature" and not 0 <= value <= 50):
        return None
    return round(value, 1)


@callback
def setup_guidance(hass, entry, add, section):
    unique = f"hi_{entry.entry_id}_ventilation_guidance"
    if isinstance(section, dict) and all(isinstance(section.get(k), str) and section[k] for k in ROLES):
        add([VentilationGuidance(entry, unique, section)])
    elif section == {}:
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, unique)
        record = registry.async_get(entity_id) if entity_id else None
        if record and record.config_entry_id == entry.entry_id:
            registry.async_remove(entity_id)


class VentilationGuidance(SensorEntity):
    _attr_name = "HI Ventilation guidance"
    _attr_icon = "mdi:weather-windy"
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({EFFORT_VIEWS, "effort", "pm25", "rooms", "outdoor", "indoor", "reason", "house_note", "house_caption", "entry", "target", "caption",
                                       "observed_outdoor", "outdoor_evidence", "comparison", "source", "face_headline", "face_detail",
                                       "logo_tone", "logo_headline", "logo_detail", "logo_thermal_detail", "alert_airing", "history_sources"})

    def __init__(self, entry, unique, section):
        self._entry = entry
        self._attr_unique_id = unique
        self._section = section
        self._config = {**entry.data, **entry.options}
        self._openings = OpeningObserver()
        self._response = WindowResponse()
        self._effort = EffortWindow(self._config)
        self._reports = ReportClock(self._refresh)
        self._particle_pins = {}
        self._binding = revision_metadata(entry.entry_id)["entry"]
        self._watch = set()
        self._pins = set()
        self._fault = False
        self._unwatch = self._cancel_timer = None
        self._active = False

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self._active = True
        self.hass.data[DOMAIN][self._entry.entry_id]["ventilation_guidance_evaluated"] = self._refresh
        self.async_on_remove(self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._registry_changed))
        self.async_on_remove(self.hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, self._device_changed))
        self._refresh()

    async def async_will_remove_from_hass(self):
        self._active = False
        self._reports.close()
        if self._cancel_timer:
            self._cancel_timer()
        if self._unwatch:
            self._unwatch()
        data = self.hass.data[DOMAIN].get(self._entry.entry_id, {})
        data.pop("ventilation_guidance_evaluated", None)
        data.pop("ventilation_guidance_summary", None)
        data.pop("guidance_publication", None)
        data.pop("guidance_overshoot", None)
        await super().async_will_remove_from_hass()

    @callback
    def _registry_changed(self, event):
        changed = event.data.get("entity_id")
        record = er.async_get(self.hass).async_get(changed) if changed else None
        if (changed in self._watch or event.data.get("old_entity_id") in self._watch
                or (record and (record.config_entry_id == self._entry.entry_id or record.id in self._pins))):
            identity_fields = {"unique_id", "device_id", "config_entry_id", "platform", "disabled_by"}
            if event.data.get("action") in ("remove", "create") or identity_fields.intersection(event.data.get("changes", {})):
                self._response.stages.clear()
            self._refresh()

    @callback
    def _device_changed(self, event):
        if any(source.device_id == event.data["device_id"] for source in self._reports.sources.values()):
            self._refresh()

    @callback
    def _state_changed(self, event):
        self._reports.state_changed(event.data["entity_id"], event.data.get("new_state"), event.time_fired.timestamp(),
                                    old_state=event.data.get("old_state"))
        self._refresh()

    @callback
    def _refresh(self, *_):
        if not self._active:
            return
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None
        runtime = self.hass.data[DOMAIN][self._entry.entry_id]
        runtime.pop("guidance_publication", None)
        runtime.pop("guidance_overshoot", None)
        self._overshoot = {}
        self._expires = None
        current_section = self._entry.options.get(SECTION, self._entry.data.get(SECTION)) or {}
        try:
            self._observe()
        except Exception:
            # This optional observer must withdraw its previous advice even if
            # a provider or stored configuration violates its input contract.
            if not self._fault:
                _LOGGER.exception("Ventilation guidance observation unavailable")
            self._response.stages.clear()
            try:
                self._cancel_timer = async_track_point_in_utc_time(
                    self.hass, self._refresh, dt_util.utcnow() + timedelta(minutes=1))
            except Exception:
                # Withdraw stale advice even if only a source event can recover it.
                if not self._fault:
                    _LOGGER.exception("Ventilation guidance retry unavailable")
            self._fault = True
            self._attr_native_value = "unknown"
            self._attr_extra_state_attributes = {"schema": 1, "entry": self._binding, "status": "unknown",
                                                 "face_headline": "Window advice unavailable", "face_detail": "Check HI status",
                                                 "caption": "Ventilation guidance unavailable", "reason": "Source data could not be read.", "rooms": [],
                                                 "history_sources": {role: {"house": None, "outdoor": None} for role in ROLES}}
            self.hass.data[DOMAIN][self._entry.entry_id]["ventilation_guidance_summary"] = {"status": "unknown"}
        else:
            self._fault = False
        self._attr_extra_state_attributes[AIRING_ADVICE_PAUSED] = self._entry.data.get(AIRING_ADVICE_PAUSED, False)
        if self._attr_extra_state_attributes[AIRING_ADVICE_PAUSED] is not False:
            self._attr_extra_state_attributes.pop("alert_airing", None)
        self._attr_extra_state_attributes[EFFORT_VIEWS] = system_effort_views(current_section)
        self.async_write_ha_state()
        if self._expires is not None and self.entity_id:
            runtime["guidance_publication"] = (self._expires, self.hass.states.get(self.entity_id))
            runtime["guidance_overshoot"] = (runtime["guidance_publication"], self._overshoot)

    def _observe(self):
        reg = er.async_get(self.hass)
        rows = self._config.get("telemetry", [])
        pins = self._section.get("indoor_registry_ids", {})
        self._pins = set(pins.values()) | {self._section[k] for k in ROLES}
        station = {role: reg.async_get(self._section[role]) for role in ROLES}
        outdoor = [row.entity_id if row and row.id == self._section[role] else None for role, row in station.items()]
        # Indoor role mappings remain owned by HI. A missing or reused mapped ID
        # must be repaired in Sensors before it can qualify a new comparison.
        inherited = inventory(rows)
        rooms = combined_inventory(inherited, self._section, reg, self.hass)
        sources = {item.get("entity_id") for item in rows if item.get("sensor_type") in ROLES}
        native = {key: reg.async_get_entity_id(domain, DOMAIN, f"hi_{self._entry.entry_id}_{suffix}")
                  for key, (domain, suffix) in NATIVE.items()}
        particle_sources = {row["entity_id"] for row in rows if row.get("sensor_type") == "pm25" and row.get("entity_id")}
        watch = (sources | particle_sources | set(outdoor) | set(native.values()) | {self._effort.fan_entity_id}) - {None, self.entity_id}
        self._openings.bind(self._section, inherited, reg, self.hass.states)
        for key, room in rooms.items():
            if room.combined:
                items = [(origin.label, opening) for member, origin in room.members.items()
                         for opening in self._openings.rooms.get(member, ())]
                names = Counter(item["name"].casefold() for _, item in items)
                self._openings.rooms[key] = [
                    {**item, "name": f"{item['name']} · {member}"} if names[item["name"].casefold()] > 1 else item
                    for member, item in items]
                watch.update(room.means.values())
        self._pins.update(group[role][0] for group in self._section.get("combined_rooms", {}).values() for role in ROLES)
        self._pins.update(self._openings.pins)
        watch.update(record.entity_id for pin in self._openings.pins
                     if (record := reg.async_get(pin)) and record.id == pin and record.domain == "binary_sensor")
        runtime = self.hass.data[DOMAIN][self._entry.entry_id]
        engine = runtime.get("automation_engine")
        if engine:
            watch.update(engine.guidance_sources)
            watch.discard(self.entity_id)
        registry_devices = {}
        devices = dr.async_get(self.hass)
        # An excluded room or unsupported companion entity can still be an
        # alias of the same physical device. Identity checks need no subscription.
        all_pins = {**pins, **{eid: self._section[role] for role, eid in zip(ROLES, outdoor) if eid}}
        for eid, pin in all_pins.items():
            record = reg.async_get(eid)
            if record and record.id == pin and record.device_id:
                registry_devices[eid] = record.device_id
        raw_skipped, unresolved = exclusions(inherited, self._section, reg)
        skipped = {k for k, r in rooms.items() if k in raw_skipped or raw_skipped.intersection(r.members)}
        report_inputs = [(eid, role, pins.get(eid)) for key, room in rooms.items() if key not in skipped
                         for role, eids in room.channels.items() for eid in eids]
        report_inputs.extend((eid, role, self._section[role]) for role, eid in zip(ROLES, outdoor) if eid)
        bindings, change_sources = {}, {}
        for eid, role, pin in report_inputs:
            record = reg.async_get(eid)
            if (not record or record.id != pin or record.disabled_by or record.platform == DOMAIN
                    or record.domain != "sensor"
                    or any(kind not in (None, role) for kind in (record.device_class, record.original_device_class))):
                continue
            change_sources[eid] = ChangeSource(record.id, record.device_id, role, record.platform)
            if record.device_id:
                source = report_source(record, devices.async_get(record.device_id), role)
                if source:
                    bindings[eid] = source
        self._reports.bind(self.hass, bindings, change_sources)
        physical_devices = {source.device_id for source in bindings.values()}
        report_devices = {eid: uid for eid, uid in registry_devices.items() if uid in physical_devices}
        if watch != self._watch:
            if self._unwatch:
                self._unwatch()
            self._watch = watch
            self._unwatch = async_track_state_change_event(self.hass, sorted(watch), self._state_changed) if watch else None

        def lookup(entity_id):
            record = reg.async_get(entity_id)
            if not record or record.disabled_by or record.platform == DOMAIN:
                return SourceGap("source is unavailable or disabled")
            if entity_id in sources and record.id != pins.get(entity_id):
                return SourceGap("indoor source identity is unconfirmed", "identity")
            state = self.hass.states.get(entity_id)
            return state if state and state.last_updated >= record.created_at else None

        states = {key: self.hass.states.get(eid) if eid else None for key, eid in native.items()}
        now = dt_util.utcnow()
        completed = runtime.get("completed_control")
        gate = current_gate(states, alert_only=self._config.get("alert_only_mode") is True, completed=completed)
        paused = self._entry.data.get(AIRING_ADVICE_PAUSED, False)
        decision_pending = False
        if gate in (None, "alert"):
            status = engine.guidance_decision_status() if engine else "unavailable"
            consistent = (states["mode"].state == runtime.get("runtime_mode")
                          and states["reason"].attributes.get("display_reason") == runtime.get("runtime_display_reason"))
            # Both ordinary and alert cycles can temporarily await the native decision.
            # Existing room stages may bridge that gap silently, subject to their evidence deadline.
            decision_pending = paused is False and consistent and status == "pending"
            if status != "current" or not consistent:
                gate = "unknown"
        if paused is not False and gate not in ("alert", "co"):
            gate = "user_paused" if paused is True else "unknown"
        indoor = [_house_reading(states["house_t"], "temperature"), _house_reading(states["house_h"], "humidity")]
        temperature = resolve_temperature_comfort_profile(self._config)
        evaluation = dict(
            unassigned=[row.get("entity_id") for row in rows if row.get("sensor_type") in ROLES and not row.get("room")],
            unresolved_exclusions=len(unresolved), profile=resolve_target_profile(self._config),
            report_clock=self._reports, registry_devices=report_devices, change_devices=registry_devices, gate=gate,
            temperature_band=(temperature.low, temperature.high),
            alert_sources=_corrective_alert_sources(states, engine, self._config.get("alert_only_mode") is True)
            if gate == "alert" and paused is False else (),
        )
        inputs = outdoor, self._section.get("representative") is True, lookup, now.timestamp()
        corrective_members = None
        if evaluation["alert_sources"] and self._section.get("combined_rooms"):
            # A room average alone cannot establish that venting helps the originating sensor.
            individual, _ = evaluate(inherited, raw_skipped, *inputs, **evaluation)
            confirmed = {r["key"] for r in (individual["alert_airing"] or {}).get("rooms", [])}
            corrective_members = {key: set() for key in confirmed.intersection(rooms)}
            origins = _alert_room_keys(inherited, evaluation["alert_sources"])
            for key, room in rooms.items():
                affected = origins.intersection(room.members)
                if affected and affected <= confirmed:
                    corrective_members[key] = affected
        response_samples = {}
        result, deadline = evaluate(rooms, skipped, *inputs, **evaluation, corrective_members=corrective_members,
                                    response_samples=response_samples, room_openings=self._openings.rooms,
                                    decision_pending=decision_pending)
        if result["whole_house_qualified"] and None in indoor:
            missing = "humidity" if indoor[1] is None else "temperature"
            result.update(comparison=f"A house estimate needs the native house {missing} average and representative room coverage.",
                          whole_house_qualified=False)
            if not gate:
                result.update(status="incomplete", cause="unavailable", caption=f"House {missing} unavailable",
                              face_headline="House reading unavailable", face_detail=f"Average indoor {missing}",
                              source=f"Ventilation guidance · Native house {missing} average",
                              house_note=f"The house {missing} average is unavailable. You can still check individual rooms.",
                              reason=f"The native house {missing} average is unavailable. Check the individual rooms.")
        self._openings.annotate(result["rooms"])
        # Keep only the evaluator's existing caution, bound to this publication.
        self._overshoot = {key: sample.overshoot for key, sample in response_samples.items()}
        self._response.update(result, response_samples, now.timestamp(), decision_pending=decision_pending)
        result.update(logo_presentation(result))
        history = {}
        indoor_ids = {row.get("entity_id") for row in rows}
        for role, house_key in (("temperature", "house_t"), ("humidity", "house_h")):
            house = reg.async_get(native[house_key]) if native[house_key] else None
            outside = station[role]
            if outside and (outside.entity_id in indoor_ids or outdoor.count(outside.entity_id) > 1):
                outside = None
            history[role] = {
                "house": _history_binding(self.hass, house, role, self._entry.entry_id),
                "outdoor": _history_binding(self.hass, outside, role, self._entry.entry_id, outdoor_id=self._section[role]),
            }
        result["history_sources"] = history
        result["temperature_centre"] = (temperature.low + temperature.high) / 2
        result.update(schema=1, entry=self._binding,
                      indoor=indoor)
        # Particle readings provide context only. Never treat missing sources as clean air.
        particle_rooms = {}
        for room in rooms.values():
            for entity_id in room.particles:
                particle_rooms[entity_id] = particle_rooms.get(entity_id, 0) + 1

        def particles(entity_ids, *, room_scope=False):
            values = []
            for entity_id in entity_ids:
                record = reg.async_get(entity_id)
                reading = self.hass.states.get(entity_id)
                if not record:
                    break
                identity = self._particle_pins.setdefault(entity_id, record.id)
                if (record.id != identity or record.disabled_by or not reading
                        or reading.attributes.get("restored") or reading.attributes.get("assumed_state")
                        or (reading.attributes.get("device_class") or record.original_device_class) not in (None, "pm25")
                        or (room_scope and particle_rooms.get(entity_id) != 1)
                        or reading.last_updated < record.created_at):
                    break
                value, _ = parse_aq_value("pm25", reading.state, reading.attributes.get("unit_of_measurement"))
                if value is None:
                    break
                values.append(value)
            complete = bool(values) and len(values) == len(entity_ids)
            return {"configured": bool(entity_ids), "value": sum(v / len(values) for v in values) if complete else None}

        result["pm25"] = particles(particle_sources)
        for row in result["rooms"]:
            row["pm25"] = particles(rooms[row["key"]].particles, room_scope=True)
        result["effort"] = self._effort.observe(self.hass, self._entry.entry_id, native["reason"], now.timestamp(), reg)
        summary = {k: result[k] for k in ("status", "configured_rooms", "included_rooms", "qualified_rooms", "whole_house_qualified")}
        self.hass.data[DOMAIN][self._entry.entry_id]["ventilation_guidance_summary"] = summary
        heartbeat = now.timestamp() + 60
        if gate is None and states["mode"].state == "global_gate":
            heartbeat = min(heartbeat, completed["window_comparison_until"],
                            now.timestamp() + max(0, completed["expires"] - monotonic()))
        expires = min(deadline, heartbeat) if deadline else heartbeat
        self._cancel_timer = async_track_point_in_utc_time(
            self.hass, self._refresh, datetime.fromtimestamp(expires, timezone.utc))
        self._expires = expires
        self._attr_native_value = result["status"]
        self._attr_extra_state_attributes = result
