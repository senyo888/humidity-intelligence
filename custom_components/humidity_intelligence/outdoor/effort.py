"""Entry-local observation of humidity extraction requests and reported fan operation."""
from collections import Counter, deque
from re import fullmatch

from ..adaptive_output.config_adapter import extract_configured
from ..helpers.reason_presentation import ReasonPresentationError, validate_display_reason


HOUR = 3600
MAX_GAP = 75


def mapped_fan(config):
    """Use a single identifiable fan; a generic switch does not identify an extractor."""
    try:
        rows = extract_configured({k: config[k] for k in ("zones", "aq") if k in config}, {})
    except ValueError:
        return None
    zone, aq = set(), set()
    for row in rows:
        if row["role_enabled"] and row["entity_id"].startswith("fan."):
            (aq if row["role"] == "aq" else zone).add(row["entity_id"])
    shared = zone & aq
    candidates = shared or (zone | aq)
    return next(iter(candidates)) if len(candidates) == 1 else None


def demand_cause(state):
    """Attribute an actual selected humidity request using the backend reason contract."""
    if state is None:
        return None
    try:
        reason = validate_display_reason(state.attributes.get("display_reason"))
    except ReasonPresentationError:
        return None
    if reason["truncated"]:
        return None
    family, variant = reason["family"], reason["variant"]
    if family == "manual" and variant == "manual_override":
        return "manual"
    if family == "co_emergency":
        return "co"
    if family == "air_quality":
        return "aq"
    if (family, variant) in {("normal", "monitoring"), ("normal", "alert_only_monitoring"),
                             ("disabled", "control_disabled"), ("pause", "active")}:
        return "off"
    if family == "normal" and variant == "monitoring_with_degraded_alert":
        if any(line["code"] in {"normal.no_higher_priority_lane", "normal.alert_only_monitoring"}
               for line in reason["lines"]):
            return "off"
    ventilation = [line for line in reason["lines"] if line["scope"] == "ventilation"]
    actions = [line for line in ventilation if line["role"] == "action"]
    if len(actions) != 1:
        return None
    action = actions[0]
    if (family, action["code"], action["truth"]) in {
        ("alert", "alert.output_unmapped", "unmapped"),
        ("gate", "gate.no_output_change", "blocked"),
        ("gate", "gate.output_reset_selected", "selected"),
        ("gate", "gate.output_reset_selected", "blocked"),
        ("zone", "zone.output_isolated", "blocked"),
        ("alert", "alert.output_isolated", "blocked"),
    }:
        return "off"
    why = [(line["code"], line["truth"]) for line in ventilation if line["role"] == "why"]
    humidity = (family == "alert" and variant == "humidity_danger") or (
        family == "zone" and why == [("zone.humidity_delta", "observed")]
    )
    aq_only = family == "zone" and why == [("zone.iaq_bad", "observed")]
    if (humidity or aq_only) and action["code"] == f"{family}.output_level_selected" and action["truth"] == "selected":
        args = action.get("args", {})
        level = args.get("output_level")
        count = args.get("output_count")
        if type(count) is int and count > 0 and isinstance(level, str) and fullmatch(r"(?:[1-9][0-9]?|100)%", level):
            return "aq" if aq_only else "humidity"
    return None


class _ObservedTime:
    """Credit only intervals closed by the next observation of the same source."""

    def __init__(self):
        self.binding = None
        self.last_at = None
        self.last_value = None
        # Coalesce constant readings. If a source chatters excessively, excess
        # old spans drop out of coverage instead of exhausting memory.
        self.spans = deque(maxlen=2048)

    def observe(self, now, binding, value):
        if self.binding is None and binding is not None:
            self.binding = binding
        if binding != self.binding or self.last_at is not None and now < self.last_at:
            self.spans.clear()
            self.last_at = None
        if self.binding is None or self.binding != binding:
            value = None
        if self.last_at is not None and 0 < now - self.last_at <= MAX_GAP and self.last_value is not None:
            start = self.last_at
            if self.spans and self.spans[-1][1:] == (start, self.last_value):
                start = self.spans.pop()[0]
            self.spans.append((start, now, self.last_value))
        self.last_at, self.last_value = now, value
        cutoff = now - HOUR
        while self.spans and self.spans[0][1] <= cutoff:
            self.spans.popleft()
        totals = Counter()
        for start, end, category in self.spans:
            totals[category] += end - max(start, cutoff)
        return totals


def _source(hass, record):
    if record is None:
        return None, None
    key = (record.id, record.config_entry_id, record.device_id)
    entry = hass.config_entries.async_get_entry(record.config_entry_id) if record.config_entry_id else None
    state = hass.states.get(record.entity_id)
    if (record.disabled_by or entry is None or entry.state.value != "loaded" or state is None
            or state.last_updated < record.created_at or state.state in ("unavailable", "unknown", "")
            or state.attributes.get("restored") or state.attributes.get("assumed_state")):
        return key, None
    return key, state


class EffortWindow:
    """One rolling hour from this loaded observer; each measure has its own gaps."""

    def __init__(self, config):
        self.fan_entity_id = mapped_fan(config)
        self._fan = _ObservedTime()
        self._demand = _ObservedTime()
        self._reason = None
        self._cause = None

    def observe(self, hass, entry_id, reason_id, now, registry):
        reason = registry.async_get(reason_id) if reason_id else None
        if reason and (reason.platform != "humidity_intelligence" or reason.config_entry_id != entry_id
                       or reason.unique_id != f"hi_{entry_id}_air_control_reason"):
            reason = None
        reason_key, state = _source(hass, reason)
        if state is not self._reason:
            self._reason, self._cause = state, demand_cause(state)
        demand = self._demand.observe(now, reason_key, self._cause)
        fan = registry.async_get(self.fan_entity_id) if self.fan_entity_id else None
        fan_key, reported = _source(hass, fan if fan and fan.device_id and fan.config_entry_id else None)
        value = reported.state if reported and reported.state in ("on", "off") else None
        operation = self._fan.observe(now, fan_key, value)
        return {
            "ending_at": now,
            "demand": {"active_seconds": demand["humidity"], "observed_seconds": sum(demand.values())},
            "fan": {"active_seconds": operation["on"], "observed_seconds": sum(operation.values())},
            "context_seconds": {cause: demand[cause] for cause in ("manual", "co", "aq")},
        }
