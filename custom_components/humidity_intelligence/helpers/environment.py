"""Read existing HI badge publications. No controller decisions or output calls."""

from __future__ import annotations

import math
import time
from typing import NamedTuple

from homeassistant.auth.permissions.const import POLICY_READ

from ..const import DOMAIN
from ..outdoor.model import inventory, room_display_names, sample_time
from ..outdoor.physics import MAX_AGE, MAX_SPREAD
from .conversation import approved_names, room_label, room_matches
from .dashboard_help import BadgeQuery
from .household_guidance import DENIED, Reply, Summary
from .parsing import HUMIDITY_UNITS, risk_reading
from .seasonal import resolve_target_profile

BADGES = {
    "humidity": "house_humidity_state",
    "condensation": "worst_condensation_risk",
    "mould": "worst_mould_risk",
    "drift": "house_drift_7d",
}
_PAIRS = {"humidity": "house_avg_humidity", "mould": "worst_mould", "condensation": "worst_condensation"}
BADGE_SOURCES = (*BADGES.values(), *_PAIRS.values())
_LEVELS = {"OK": "low", "Watch": "watch", "Risk": "risk", "Danger": "danger"}
_BANDS = {"in_target": "within target", "above_target": "above target",
          "below_target": "below target", "high_risk": "in the high-risk band"}
BADGE_UNAVAILABLE = Reply("unavailable", "missing_badge", "HI has no verified reading for that badge yet.")
_NO_ROOM = Reply("unavailable", "room_unavailable", "I can’t verify that room here. Check the name and room sharing.")
_STALE = Reply("unavailable", "stale_input", "HI needs a fresh reading before it can report that result.")


class _MissingPair(ValueError):
    """Both grants and the roster match, but the required pair is no longer usable."""


class _Stale(ValueError):
    pass


def _fresh(state, now):
    if (not state or state.attributes.get("restored") or state.attributes.get("assumed_state")
            or state.state in {"unknown", "unavailable"}):
        raise ValueError
    timestamp = state.last_reported.timestamp()
    if timestamp > now:
        raise ValueError
    physical = state.attributes.get("sampled_at")
    if physical is not None:
        sample = sample_time(physical)
        if sample is None or sample > now:
            raise ValueError
        timestamp = min(timestamp, sample)
    if not 0 <= now - timestamp < MAX_AGE:
        raise _Stale
    return timestamp


def _authorised(reader, user, query):
    if not user:
        return True
    required = set(BADGE_SOURCES) if query.kind == "top" else {BADGES[query.kind]}
    if query.kind in _PAIRS:
        required.add(_PAIRS[query.kind])
    if query.room:
        required.add("ventilation_guidance")
    for suffix in required:
        prior = reader.records.get(suffix)
        current = reader._record("sensor", suffix)
        for rec in (prior, current):
            if rec and not user.permissions.check_entity(rec.entity_id, POLICY_READ):
                return False
    return True


def _source(reader, user, suffix, links):
    pinned = reader.records.get(suffix)
    current = reader._record("sensor", suffix)
    if user and any(row and not user.permissions.check_entity(row.entity_id, POLICY_READ)
                    for row in (pinned, current)):
        raise PermissionError
    if current is None or current is not pinned:
        raise ValueError
    state = reader.hass.states.get(current.entity_id)
    sensor = next((s for s in reader.runtime.get("core_sensors", ())
                   if s.entity_id == current.entity_id and s.unique_id == current.unique_id), None)
    if (not sensor or not state or state.last_updated < current.created_at
            or state.attributes.get("restored") or state.attributes.get("assumed_state")
            or state.state != str(sensor.native_value) and not (sensor.native_value is None and state.state == "unknown")):
        raise ValueError
    links.extend((current, sensor, state))
    return sensor, state


def _inputs(reader, sources, now, links, *, pair=False):
    """A changed input invalidates its old computation, even if the badge text is identical."""
    stamps = []
    for index, (eid, source) in enumerate(sources):
        if not eid or source is None or reader.hass.states.get(eid) is not source:
            raise ValueError
        kind = "temperature" if pair and index == 1 else "humidity"
        if pair:
            if risk_reading(source, kind) is None:
                raise ValueError
        else:
            unit = str(source.attributes.get("unit_of_measurement") or "").lower().replace(" ", "")
            if (unit and unit not in HUMIDITY_UNITS) or source.attributes.get("device_class") not in (None, kind):
                raise ValueError
        links.append(source)
        stamps.append(_fresh(source, now))
    if not stamps:
        raise ValueError
    return stamps


def _roster(reader):
    telemetry = reader.entry.options.get("telemetry", reader.entry.data.get("telemetry", []))
    rooms = inventory(telemetry)
    names = room_display_names(rooms)
    configured = [{"key": key, "display_name": label} for key, label in names.items()]
    return rooms, names, approved_names(configured, reader.channel, reader.entry.options)


class _RoomTarget(NamedTuple):
    source: str
    sensors: tuple[str, str]
    name: str


def _room(reader, user, name, links, roster=None):
    # A canonical name alone grants nothing. Match both the current guidance
    # roster and the individual telemetry mapping, never a combined room.
    record = reader._record("sensor", "ventilation_guidance")
    if not record or record is not reader.guide:
        return None
    if user and not user.permissions.check_entity(record.entity_id, POLICY_READ):
        raise PermissionError
    rooms, names, allowed = roster or _roster(reader)
    requested = name
    matches = room_matches(name, (room_label({"display_name": label}) for label in names.values()))
    if len(matches) != 1 or matches[0] not in allowed:
        return None
    name = matches[0]
    targets = [key for key, label in names.items() if room_label({"display_name": label}) == name]
    if len(targets) != 1:
        return None
    key = targets[0]
    room = rooms[key]
    if sum(r.source_room == room.source_room for r in rooms.values()) != 1:
        return None
    guidance = reader.entry.options.get("ventilation_guidance", reader.entry.data.get("ventilation_guidance", {}))
    pins = guidance.get("indoor_registry_ids", {})
    ids = []
    for kind in ("humidity", "temperature"):
        choices = room.channels.get(kind, ())
        if len(choices) != 1:
            return None
        eid, = choices
        if user and not user.permissions.check_entity(eid, POLICY_READ):
            raise PermissionError
        ids.append(eid)
    published = reader.runtime.get("guidance_publication")
    state = reader.hass.states.get(record.entity_id)
    if (not published or not state or state is not published[1] or not math.isfinite(published[0])
            or published[0] <= time.time() or state.attributes.get("restored")):
        return None
    rows = state.attributes["rooms"]
    if (requested != name and state.attributes.get("configured_rooms") != len(rows)
            or room_matches(requested, map(room_label, rows)) != [name]
            or name not in approved_names(rows, reader.channel, reader.entry.options)):
        return None
    row, = (r for r in rows if room_label(r) == name)
    if key != row["key"] or names[key] != row["display_name"]:
        return None
    for eid in ids:
        if sum(eid in r.channels.get(k, ()) for r in rooms.values() for k in ("humidity", "temperature")) != 1:
            raise _MissingPair
        binding = reader.registry.async_get(eid)
        sample = reader.hass.states.get(eid)
        if (not binding or binding.id != pins.get(eid) or binding.platform == DOMAIN or binding.disabled_by
                or not sample or sample.last_updated < binding.created_at):
            raise _MissingPair
        links.extend((binding, sample))
    links.extend((record, published, state))
    return _RoomTarget(room.source_room, tuple(ids), name)


def _risk(reader, user, query, state, snapshot, now, links, target, comparison=None):
    kind, room = query.kind, target.name if query.room else None
    # A failed sibling pair can suppress the aggregate. A named, independently
    # pinned room may still answer from its own publication in this snapshot.
    partial = room and state.state == "Unknown"
    if state.state not in _LEVELS and not partial:
        return BADGE_UNAVAILABLE
    _, source = _source(reader, user, _PAIRS[kind], links)
    if partial and source.state != "Unknown":
        return BADGE_UNAVAILABLE
    if (source.attributes.get("risk") != state.state or not source.state.strip()
            or source.attributes.get("profile") != state.attributes.get("profile")):
        return BADGE_UNAVAILABLE
    if source.state in ("unknown", "unavailable"):
        marker = state.attributes.get("source_room_marker")
        if marker != {"kind": kind, "entry": reader.binding, "room": source.state}:
            return BADGE_UNAVAILABLE
        if not 0 <= now - source.last_reported.timestamp() < MAX_AGE:
            raise _Stale
    else:
        _fresh(source, now)
    if room:
        snapshot = [item for item in snapshot if item[0].strip().casefold() == target.source
                    and tuple(eid for eid, _ in item[2]) == target.sensors]
        if len(snapshot) != 1:
            return _NO_ROOM
    profile = resolve_target_profile({**reader.entry.data, **reader.entry.options})
    if profile.key != state.attributes.get("profile"):
        return BADGE_UNAVAILABLE
    reported = []
    incomplete = stale = False
    for _, metrics, sources in snapshot:
        if metrics.profile != profile:
            return BADGE_UNAVAILABLE
        if any(eid and reader.hass.states.get(eid) is not previous for eid, previous in sources):
            return BADGE_UNAVAILABLE
        value = getattr(metrics, kind + "_risk")
        if value not in _LEVELS:
            incomplete = True
            continue
        # Never substitute a tied room for the published source or turn
        # partial coverage into a household all-clear.
        required = bool(room) or metrics.name == source.state or _LEVELS[state.state] == "low"
        try:
            stamps = _inputs(reader, sources, now, links, pair=True)
        except _Stale:
            if required:
                raise
            incomplete = stale = True
            continue
        if max(stamps) - min(stamps) > MAX_SPREAD:
            if required:
                return BADGE_UNAVAILABLE
            incomplete = True
            continue
        if not 0 < metrics.humidity <= 100:
            return BADGE_UNAVAILABLE
        if not math.isfinite(metrics.temperature) or not math.isfinite(metrics.spread):
            return BADGE_UNAVAILABLE
        reported.append((metrics.name, value))
    if not reported:
        return BADGE_UNAVAILABLE
    level = reported[0][1] if room else state.state
    if not room and (source.state, level) not in reported:
        return BADGE_UNAVAILABLE
    risk = _LEVELS[level]
    subject = f"{kind.title()} risk in the {room}" if room else f"The highest reported {kind} risk"
    text = f"{subject} is low." if risk == "low" else f"{subject} is in the {level} band."
    factors = {}
    if room:
        row = snapshot[0][1]
        factors["humidity_band"] = row.humidity_band
        factors["near_dew_point"] = row.condensation_risk in ("Watch", "Risk", "Danger")
        text += f" Humidity is {_BANDS[row.humidity_band]}."
        if factors["near_dew_point"]:
            text += " Air temperature is close to the dew point."
        if comparison is not None:
            comparison.append((row, stamps))
    if risk != "low":
        text += (" Check for persistent dampness and compare the room’s airing advice." if kind == "mould"
                 else " Check cold windows and surfaces for moisture.")
    notice = "HI cannot confirm mould growth." if kind == "mould" else "HI cannot confirm water on a surface."
    text += " " + notice
    if risk == "low":
        factors["notice"] = notice
    if incomplete:
        text += (" Some room readings are stale. Coverage is incomplete." if stale else
                 " Some rooms lack a usable pair of readings.")
    return Summary("answered", kind, text, {"risk": risk, "incomplete": incomplete, **factors,
                   **({"room": room} if room else {"scope": "highest_reported"})})


def _one(reader, user, query, links, now, target, comparison=None):
    kind = query.kind
    sensor, state = _source(reader, user, BADGES[kind], links)
    snapshot = sensor.answer_snapshot
    if not snapshot:
        return BADGE_UNAVAILABLE
    links.append(snapshot)
    if kind in ("drift", "humidity") and any(
        reader.hass.states.get(eid) is not previous for eid, previous in snapshot
    ):
        return BADGE_UNAVAILABLE
    if kind == "drift" and state.state == "unknown":
        reason = state.attributes.get("dependency_status")
        if reason == "history_not_ready":
            return Reply("unavailable", "history", "HI is still collecting history for the seven-day comparison.")
        if state.attributes.get("repair_required") is True:
            return Reply("unavailable", "setup", "HI needs its seven-day statistics helper checked.")
        return Reply("unavailable", "drift_gap", "HI needs a current house average and a usable seven-day mean.")
    _fresh(state, now)
    if kind in ("mould", "condensation"):
        return _risk(reader, user, query, state, snapshot, now, links, target, comparison)
    _inputs(reader, snapshot, now, links)
    if any(not 0 <= float(s.state) <= 100 for _, s in snapshot):
        return BADGE_UNAVAILABLE
    if kind == "humidity":
        _, average = _source(reader, user, "house_avg_humidity", links)
        _fresh(average, now)
        rh = float(average.state)
        if not 0 <= rh <= 100 or rh != state.attributes.get("humidity") or average.attributes.get("unit_of_measurement") != "%":
            return BADGE_UNAVAILABLE
        profile = resolve_target_profile({**reader.entry.data, **reader.entry.options})
        if (state.attributes.get("profile") != profile.key
                or state.attributes.get("target_low") != profile.low
                or state.attributes.get("target_high") != profile.high
                or state.attributes.get("high_risk") != profile.high_risk):
            return BADGE_UNAVAILABLE
        band = _BANDS[state.state]
        return Summary("answered", kind, f"House humidity is {rh:g}% RH, {band}.",
                       {"humidity_percent": rh, "band": state.state})
    delta = float(state.state)
    if not -100 <= delta <= 100:
        return BADGE_UNAVAILABLE
    side = "above" if delta > 0 else "below"
    text = ("House humidity matches its seven-day average." if delta == 0 else
            f"House humidity is {abs(delta):g} percentage point{'s' if abs(delta) != 1 else ''} "
            f"{side} its seven-day average.")
    return Summary("answered", "drift", text, {"difference_pp": delta, "reference_days": 7})


def environment(reader, user, query, *, detail=False):
    """Read only the requested evidence. A summary cannot bypass a denied badge."""
    now = time.time()
    links = [user.permissions] if user else []
    try:
        if not _authorised(reader, user, query):
            return DENIED, ()
        target = _room(reader, user, query.room, links) if query.room else None
        if query.room and not target:
            return _NO_ROOM, ()
    except PermissionError:
        return DENIED, ()
    except _MissingPair:
        return _NO_ROOM, ()
    except (AttributeError, ValueError, KeyError, TypeError):
        return BADGE_UNAVAILABLE, ()
    answers = {}
    for key in (BADGES if query.kind == "top" else (query.kind,)):
        try:
            answer = _one(reader, user, BadgeQuery(key, query.room), links, now, target)
        except PermissionError:
            return DENIED, ()
        except _Stale:
            answer = _STALE
        except (AttributeError, TypeError, KeyError, ValueError, OverflowError):
            answer = BADGE_UNAVAILABLE
        answers[key] = answer
    if query.kind != "top":
        if (detail or query.detail) and answer.status == "answered":
            step = {
                "humidity": "HI compares the house average with the current humidity profile. Individual rooms can differ.",
                "drift": "This is a difference in percentage points. Compare it with the humidity target to judge the change.",
                "mould": "HI uses humidity and proximity to the dew point. Check whether the room is staying damp.",
                "condensation": "The risk falls as the gap between the temperature and the dew point widens.",
            }[query.kind]
            answer = Summary("answered", answer.reason, answer.answer + " " + step, answer.facts)
        return answer, tuple(links)
    facts = {k: v.facts for k, v in answers.items() if isinstance(v, Summary)}
    if not facts:
        return (_STALE if _STALE in answers.values() else BADGE_UNAVAILABLE), ()
    parts = []
    if "humidity" in facts:
        parts.append(answers["humidity"].answer)
    if "drift" in facts:
        comparison = answers["drift"].answer
        parts.append(comparison.replace("House humidity ", "That ", 1) if "humidity" in facts else comparison)
    risks = ("mould", "condensation")
    if all(k in facts and not facts[k]["incomplete"] for k in risks):
        mould, condensation = (facts[k]["risk"] for k in risks)
        if mould == condensation == "low":
            parts.append("Reported mould and condensation risks are both low.")
        else:
            if mould == condensation:
                parts.append(f"The highest mould and condensation risks are both in the {mould.title()} band.")
            else:
                parts.append(f"Highest risk levels are {mould.title()} for mould and {condensation.title()} for condensation.")
            checks = []
            if mould != "low":
                checks.append("persistent dampness")
            if condensation != "low":
                checks.append("moisture on cold surfaces")
            parts.append("Check for " + " and ".join(checks) + ".")
            parts.append("HI cannot confirm mould growth or surface moisture.")
    else:
        parts.extend(answers[k].answer for k in risks if k in facts)
    for key, result in answers.items():
        if key not in facts:
            parts.append(f"{key.title()} unavailable. {result.answer}")
    incomplete = len(facts) != len(BADGES) or any(row.get("incomplete") for row in facts.values())
    return Summary("answered", "environment", " ".join(parts),
                   {"badges": facts, "incomplete": incomplete}), tuple(links)
