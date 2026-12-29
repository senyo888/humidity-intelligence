"""Verify source ownership, priority and freshness before projecting a household answer."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from time import monotonic

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.helpers import entity_registry as er

from .const import AIRING_ADVICE_PAUSED, ASSIST_ROOMS, DOMAIN, HOUSEHOLD_ROOMS, MCP_ROOMS
from .helpers.answers import QUESTIONS
from .helpers.attention import ATTENTION, attention
from .helpers.dashboard_help import BadgeQuery
from .helpers.equipment import configured_fans
from .helpers.environment import BADGE_SOURCES, BADGE_UNAVAILABLE, environment
from .helpers.conversation import HOLD_NOTICE, approved_names, plain_hold, room_label, room_matches
from .helpers.dashboard_topics import (
    CONTROL,
    MOVEMENT,
)
from .helpers.dashboard_topics import GUIDANCE as TOPIC
from .helpers.dashboard_topics import HUMIDIFICATION as HUMIDIFY
from .helpers.dashboard_topics import MONITORING as MONITOR
from .helpers.household_answers import PROJECT, missing
from .helpers.household_guidance import DENIED, EXPIRED, GAP, Reply, Summary, focus_room, guidance
from .helpers.output_binding import output_binding
from .helpers.stability import MOVEMENT_MAX_PUBLICATION_GAP_SECONDS
from .outdoor.sensor import NATIVE, current_gate
from .ui.revision import revision_metadata


class _Expired(ValueError):
    """A known publication is outside its validity interval."""


def _entry_record(registry, entry, domain, suffix):
    uid = f"hi_{entry.entry_id}_{suffix}"
    entity = registry.async_get_entity_id(domain, DOMAIN, uid)
    row = registry.async_get(entity) if entity else None
    if (
        row
        and row.config_entry_id == entry.entry_id
        and row.platform == DOMAIN
        and row.unique_id == uid
        and row.disabled_by is None
    ):
        return row
    return None


def _current_priority(api, name, rows):
    """Use only this entry's native signals as a veto, never as answer data."""
    registry = er.async_get(api.hass)

    def state(key):
        record = _entry_record(registry, api.entry, *NATIVE[key])
        return api.hass.states.get(record.entity_id) if record else None

    return state("co"), rows[1] if name == CONTROL else state("mode")


def _published(api, name, sources, *, priority=None):
    """Use exactly the same bound publication for live tool and dashboard reads."""
    keys = QUESTIONS[name].sources
    rows = [api.hass.states.get(eid) for eid in sources[: len(keys)]]
    now = datetime.now(UTC)
    if any(
        row is None
        or row.state in ("unknown", "unavailable")
        or row.attributes.get("restored")
        or row.last_reported > now
        for row in rows
    ):
        raise ValueError
    runtime = api.hass.data[DOMAIN][api.entry.entry_id]
    first = rows[0]
    attrs = first.attributes
    if keys[0] == "air_control_reason":
        completed = runtime["completed_control"]
        # A newer native emergency supersedes an otherwise valid ordinary
        # cycle. Household callers already pinned these states for delivery.
        if completed["mode"] != "co_emergency":
            co, mode = priority if priority is not None else _current_priority(api, name, rows)
            if (co and co.state == "on") or (mode and mode.state == "co_emergency"):
                raise ValueError
        if monotonic() >= completed["expires"]:
            raise _Expired
        if completed["reason"] != attrs["display_reason"] or (
            name == "hi_get_humidification" and completed["lanes"] != attrs["humidifier_status"]
        ):
            raise ValueError
    if keys[0] == "ventilation_guidance":
        expires, published = runtime["guidance_publication"]
        if first is not published or attrs[AIRING_ADVICE_PAUSED] is not api.entry.data.get(
            AIRING_ADVICE_PAUSED, False
        ):
            raise ValueError
        if now.timestamp() >= expires:
            raise _Expired
    if keys[0] == "diagnostics":
        stamp = datetime.fromisoformat(attrs["stability_score"]["published_at"])
        if (now - stamp).total_seconds() > MOVEMENT_MAX_PUBLICATION_GAP_SECONDS:
            raise _Expired
    return QUESTIONS[name].answer(rows, api.binding, now, runtime), first


class Publications:
    """Pin HI registry rows at opt-in. Keep private identities out of the projection."""

    def __init__(self, hass, entry, *, channel=HOUSEHOLD_ROOMS):
        self.channel = channel
        self.hass, self.entry = hass, entry
        self.binding = revision_metadata(entry.entry_id)["entry"]
        self.runtime = hass.data[DOMAIN][entry.entry_id]
        self.registry = er.async_get(hass)
        self.records = {q: self._record("sensor", q) for t in QUESTIONS for q in QUESTIONS[t].sources}
        self.records.update({k: self._record("sensor", k) for k in BADGE_SOURCES})
        self.fan_rows = {eid: self.registry.async_get(eid) for eid in configured_fans(self)}
        self.fan_devices = {}
        if self.fan_rows and channel == ASSIST_ROOMS:
            from homeassistant.helpers import device_registry as dr

            devices = dr.async_get(hass)
            self.fan_devices = {eid: devices.async_get(row.device_id) for eid, row in self.fan_rows.items()
                                if row and row.device_id}
        self.guide = self.records["ventilation_guidance"]
        self._status_sensor = getattr(self.runtime.get("output_observer"), "status_sensor", None)

    def _record(self, domain, suffix):
        return _entry_record(self.registry, self.entry, domain, suffix)

    def _bound_source(self, suffix):
        """Follow the same Output Status registry ID across in-place changes only."""
        pinned = self.records[suffix]
        current = self._record("sensor", suffix)
        if current is pinned and (suffix != "output_status" or not self._status_sensor):
            return current
        if (suffix == "output_status" and pinned and current and pinned.id == current.id
                and pinned.device_id == current.device_id
                and pinned.config_subentry_id == current.config_subentry_id):
            # _record also verifies the entry, domain, unique ID and enabled state.
            # Preserve the immutable opt-in pin. Delivery witnesses use the new
            # row object so even a name change invalidates an in-flight answer.
            observer = self.runtime.get("output_observer")
            sensor = self._status_sensor() if self._status_sensor else None
            if (sensor is not None and sensor.observer is observer
                    and observer.status_sensor is self._status_sensor
                    and sensor.registry_entry is current and sensor.entity_id == current.entity_id):
                return current
        return None

    def _check_access(self, user, topic):
        if user is None:
            return True
        permissions = user.permissions
        for suffix in QUESTIONS[topic].sources:
            if suffix == "output_status" and (bound := self._bound_source(suffix)):
                if not permissions.check_entity(bound.entity_id, POLICY_READ):
                    return False
                continue
            prior = self.records[suffix]
            if prior is None or not permissions.check_entity(prior.entity_id, POLICY_READ):
                return False
            current = self._record("sensor", suffix)
            if current and not permissions.check_entity(current.entity_id, POLICY_READ):
                return False
        if topic == HUMIDIFY:
            cycle = self.runtime.get("completed_control") or {}
            for eid, _ in cycle.get("output_ids", ()):
                if not permissions.check_entity(eid, POLICY_READ):
                    return False
        return True

    def _priority_witness(self):
        # These values remain internal. They invalidate queued answers on changes.
        links = []
        for name in ("co", "mode", "reason", "manual", "enabled", "pause"):
            record = self._record(*NATIVE[name])
            links.extend([record, self.hass.states.get(record.entity_id) if record else None])
        return links

    def _other(self, user, topic, *, detail=False, include_score=False, fan_context=False):
        primary = []
        links = []
        for suffix in QUESTIONS[topic].sources:
            rec = self._bound_source(suffix)
            if not rec:
                return missing(topic), ()
            primary.append(rec.entity_id)
            links.extend([rec, self.hass.states.get(rec.entity_id)])
        guard = self._priority_witness()
        links.extend(guard)
        if user:
            links.append(user.permissions)
        if topic in (CONTROL, HUMIDIFY):
            cycle = self.runtime.get("completed_control")
            if not cycle or not math.isfinite(cycle["expires"]):
                return missing(topic), ()
            links.append(cycle)
            if topic == HUMIDIFY:
                output_ids = cycle.get("output_ids")
                if not cycle.get("lanes") or not isinstance(output_ids, tuple):
                    return missing(topic), ()
                if len({eid for eid, _ in output_ids}) != len(output_ids):
                    return missing(topic), ()
                for eid, binding in output_ids:
                    if binding is None or binding != output_binding(self.hass, eid):
                        return missing(topic), ()
                    links.extend([self.registry.async_get(eid), self.hass.states.get(eid)])
        elif topic == MOVEMENT:
            links.append(self.runtime.get("stability_published"))
        elif topic == MONITOR:
            observer = self.runtime.get("output_observer")
            if not observer or not observer.active:
                return missing(topic), ()
            links.extend([observer, observer.payload])
        facts, source = _published(self, topic, tuple(primary), priority=(guard[1], guard[3]))
        if (topic == MOVEMENT and include_score and user is not None
                and self.channel == ASSIST_ROOMS and facts["status"] in {"available", "baseline"}):
            # _score already matched this exact display value to the publication,
            # reading and comparison. Never infer it from movement or a raw sensor.
            facts["display_score"] = source.attributes["stability_score"]["score"]["display_score"]
        if topic == HUMIDIFY:
            # An enabled lane without a mapping exits before HI evaluates demand.
            for name, lane in source.attributes["humidifier_status"]["lanes"].items():
                if lane.get("failure_category") == "no_outputs":
                    if lane["output_count"] != 0:
                        return missing(topic), ()
                    facts["lanes"][name]["demand"] = "not_established"
                    facts["lanes"][name]["no_mapping"] = True
        # Select wording only after the same access checks and projection.
        if (fan_context and topic == CONTROL and facts["response"] != "co_emergency"
                and "co_warning" not in facts.get("panel", {}).get("triggers", ())):
            return PROJECT[topic](facts, fan_context=True), tuple(links)
        if topic == MONITOR and user is not None and self.channel == ASSIST_ROOMS:
            return PROJECT[topic](facts, detail=detail, notices=True), tuple(links)
        if detail and topic in (HUMIDIFY, MONITOR):
            return PROJECT[topic](facts, detail=True), tuple(links)
        return PROJECT[topic](facts), tuple(links)

    def _read(self, user, topic, *, detail=False, include_score=False, fan_context=False, room=None):
        # Authorise before observing even the presence or freshness of evidence.
        try:
            valid = self._check_access(user, topic)
        except Exception:  # noqa: BLE001 - fail closed at the disclosure boundary
            valid = False
        if not valid:
            return DENIED, ()
        if topic != TOPIC:
            return self._other(user, topic, detail=detail, include_score=include_score, fan_context=fan_context)
        record = self._record("sensor", "ventilation_guidance")
        if record is not self.guide or not record:
            return GAP, ()
        publication = self.runtime.get("guidance_publication")
        if not publication or not math.isfinite(publication[0]):
            return GAP, ()
        facts, state = _published(self, TOPIC, (record.entity_id,))
        return self.window(user, facts, state, detail=detail, room=room)

    def window(self, user, facts, state, *, detail=False, room=None):
        """Project one permitted publication, including the current native priority gates."""
        record = self.guide
        publication = self.runtime.get("guidance_publication")
        if (
            not record
            or state.entity_id != record.entity_id
            or not publication
            or publication[1] is not state
            or not math.isfinite(publication[0])
        ):
            return GAP, ()
        # Never let an old recommendation outrun the live priority or pause.
        seen = {}
        links = []
        for k, (domain, suffix) in NATIVE.items():
            if k in {"house_h", "house_t"}:
                continue
            row = self._record(domain, suffix)
            seen[k] = self.hass.states.get(row.entity_id) if row else None
            links.extend((row, seen[k]))
        gate = current_gate(
            seen, alert_only=self.runtime.get("config", {}).get("alert_only_mode") is True,
            completed=self.runtime.get("completed_control"),
        )
        paused = self.entry.data.get(AIRING_ADVICE_PAUSED, False)
        if paused is True and gate not in ("co", "alert"):
            gate = "user_paused"
        attrs = state.attributes
        expected = {
            "co": ("co", "follow_co_alert"),
            "alert": ("priority", "check_moisture_alert"),
            "priority": ("priority", "control_takes_priority"),
            "user_paused": ("user_paused", "advice_on_hold"),
        }
        if gate is not None and (
            gate not in expected
            or gate != attrs["cause"]
            or expected[gate] != (facts["whole_house"], facts.get("why"))
        ):
            return GAP, ()
        if gate is None and (
            (attrs["status"] != "incomplete" and attrs["cause"] is not None)
            or attrs["status"]
            not in {"conditional", "adverse", "mixed", "steady", "uncertain", "incomplete"}
        ):
            return GAP, ()
        if gate in (None, "alert"):
            engine = self.runtime.get("automation_engine")
            if (
                not engine
                or engine.guidance_decision_status() != "current"
                or seen["mode"].state != self.runtime.get("runtime_mode")
                or seen["reason"].attributes.get("display_reason")
                != self.runtime.get("runtime_display_reason")
            ):
                return GAP, ()
        hints = self.runtime.get("guidance_overshoot")
        if hints and hints[0] is not publication:
            hints = None
        permission = user.permissions if user else None
        approved = ()
        selected_row = None
        if gate is None and not paused:
            rows = attrs["rooms"]
            approved = approved_names(rows, self.channel, self.entry.options)
            if room and room not in approved and attrs.get("configured_rooms") == len(rows):
                matches = room_matches(room, map(room_label, rows))
                if len(matches) == 1 and matches[0] in approved:
                    room = matches[0]
                    selected_row = next(r for r in rows if room_label(r) == room)
                elif len(matches) > 1 and all(name in approved for name in matches):
                    prompt = ("Which room do you mean, " + " or ".join(matches) + "?"
                              if len(matches) <= 4 else "Which room do you mean? Please use its full name.")
                    return Reply("unavailable", "clarify", prompt), (publication, record, state, hints, permission, None)
        answer = guidance(facts, attrs, hints[1] if hints else {}, approved=approved,
                          detail=detail, room=room, structured=self.channel == MCP_ROOMS)
        if selected_row is not None:
            # Resolve the short form before the caller applies the original
            # focus. Only the authorised complete label may leave this read.
            answer = focus_room(answer, room, "detail" if detail is True else detail)
        return answer, (
            publication,
            record,
            state,
            hints,
            permission,
            *links,
            selected_row,
        )

    def read(self, user, topic, *, detail=False, include_score=False, check_in=False, room=None, fan_context=False):
        try:
            if isinstance(topic, BadgeQuery):
                if topic.kind in ATTENTION:
                    return attention(self, user, topic, detail=detail)
                return environment(self, user, topic, detail=detail)
            result, refs = self._read(user, topic, detail=detail, include_score=include_score, room=room,
                                      fan_context=fan_context)
            if check_in and topic == CONTROL and plain_hold(result):
                badges, links = environment(self, user, BadgeQuery("top"))
                if isinstance(badges, Summary):
                    return Summary("answered", result.reason, f"{HOLD_NOTICE} {badges.answer}",
                                   {**result.facts, **badges.facts, "focus": "last_decision"}), refs + links
                # A denied or missing optional summary cannot hide the permitted control result.
                return Summary("answered", result.reason, HOLD_NOTICE + " HI didn’t assess either zone. "
                               "I can’t give a household summary here.",
                               {**result.facts, "focus": "last_decision"}), refs
            if check_in and topic == CONTROL and result.status == "answered" and result.reason == "monitoring":
                facts = result.facts
                if (facts["attention"] == "neutral" and not facts["alerts_only"] and not facts["limits"]
                        and not facts["unmatched_alert"] and not facts["manual_alert"]
                        and not facts.get("panel", {}).get("moisture_alerts")
                        and facts.get("panel", {}).get("visual_request") != "requested"):
                    badges, links = environment(self, user, BadgeQuery("top"))
                    if isinstance(badges, Summary):
                        return Summary("answered", "monitoring",
                                       f"HI was monitoring conditions at its last check. {badges.answer}",
                                       {**facts, **badges.facts, "focus": "last_decision"}), refs + links
            return result, refs
        except _Expired:
            return EXPIRED, ()
        except Exception:  # noqa: BLE001 - fail closed at the disclosure boundary
            # A local adapter failure carries no source, error detail or stale reply.
            if isinstance(topic, BadgeQuery):
                return BADGE_UNAVAILABLE, ()
            return (GAP if topic == TOPIC else missing(topic)), ()
