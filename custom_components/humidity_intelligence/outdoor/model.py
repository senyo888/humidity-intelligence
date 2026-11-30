"""Resolve inherited HI room roles and evaluate only aligned, qualified measurements."""

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from math import ceil, floor

from ..const import ROOM_SCOPED_ALERT_TRIGGERS
from .comfort import (airing_effect, humidity_path, incoming_estimate, room_options,
                      thermal_context, valid_temperature_band)
from .physics import MAX_AGE, MAX_SPREAD, Channel, Pair, compare, finite, vapour_bounds


@dataclass
class Room:
    label: str
    source_room: str
    channels: dict[str, set[str]] = field(default_factory=dict)
    particles: set[str] = field(default_factory=set)


def inventory(telemetry):
    """Keep incomplete rooms and distinguish identically named rooms on different levels."""
    if not isinstance(telemetry, (list, tuple)):
        raise ValueError("HI room inventory is invalid")
    if any(not isinstance(row, dict) for row in telemetry):
        raise ValueError("HI room inventory contains an invalid row")
    rooms = {}
    for row in telemetry:
        label = str(row.get("room") or "").strip()
        if not label:
            continue
        level = str(row.get("level") or "").strip()
        key = json.dumps([level.casefold(), label.casefold()], ensure_ascii=False)
        room = rooms.setdefault(key, Room(f"{label} · {level}" if level else label, label.casefold()))
        kind, entity = row.get("sensor_type"), row.get("entity_id")
        if kind == "pm25" and isinstance(entity, str):
            room.particles.add(entity)
        if (
            kind in ("temperature", "humidity")
            and isinstance(entity, str)
            and entity.startswith("sensor.")
        ):
            room.channels.setdefault(kind, set()).add(entity)
    return rooms


def _alert_room_keys(rooms, sources):
    """Match native moisture-alert origins to the same inherited humidity source."""
    keys = set()
    for trigger, source, room_name in sources:
        if trigger not in ROOM_SCOPED_ALERT_TRIGGERS or not source or not room_name:
            return set()
        named = [(key, room) for key, room in rooms.items() if room.source_room == room_name.strip().casefold()]
        # The native mould/condensation model groups both readings by room name.
        # A name shared across levels cannot verify which temperature it used.
        if trigger != "humidity_danger" and len(named) != 1:
            return set()
        matches = [key for key, room in named if source in room.channels.get("humidity", ())]
        if len(matches) != 1:
            return set()
        keys.add(matches[0])
    return keys


def sample_time(raw):
    if finite(raw):
        return raw
    if isinstance(raw, str):
        try:
            stamp = datetime.fromisoformat(raw)
            return stamp.timestamp() if stamp.utcoffset() is not None else None
        except (ValueError, OverflowError, OSError):
            pass
    return None


def channel(state, kind):
    if (
        state is None
        or state.attributes.get("restored")
        or state.attributes.get("assumed_state")
        or state.state in ("unavailable", "unknown")
    ):
        return None
    attrs = state.attributes
    unit = attrs.get("unit_of_measurement")
    try:
        value = float(state.state)
    except (ValueError, TypeError):
        return None
    if attrs.get("device_class") != kind:
        return None
    if kind == "temperature" and unit == "°F":
        value, unit = (value - 32) * 5 / 9, "°C"
    if kind == "humidity" and unit == "%":
        unit = "% RH"
    exposure = attrs.get("sample_exposure")
    if not isinstance(exposure, str):
        exposure = ""
    # The metadata contract uses °C or RH percentage points for uncertainty.
    return Channel(
        value,
        unit,
        exposure.strip(),
        sample_time(attrs.get("sampled_at")),
        attrs.get("sample_uncertainty"),
    )


ROLES = ("temperature", "humidity")


@dataclass(frozen=True)
class SourceGap:
    reason: str
    cause: str = "unavailable"
    channel: str = ""


def mapped_exposures(entity_ids, lookup):
    exposures = set()
    for entity_id in entity_ids:
        state = lookup(entity_id) if entity_id else None
        if state is None or isinstance(state, SourceGap):
            continue
        name = state.attributes.get("sample_exposure")
        if isinstance(name, str) and name.strip():
            exposures.add(name.strip())
    return exposures


def read_pair(sources, lookup, now, deadlines, missing):
    """Name every affected channel and expire each observable sample independently."""
    readings = []
    observed = dict.fromkeys(ROLES)
    gaps = []
    for kind, candidates in zip(ROLES, sources, strict=True):
        if len(candidates) != 1:
            gap = missing if not candidates else SourceGap("mapping is ambiguous", "mapping")
            gaps.append(SourceGap(gap.reason, gap.cause, kind))
            continue
        entity_id = next(iter(candidates))
        state = lookup(entity_id)
        if isinstance(state, SourceGap):
            gaps.append(SourceGap(state.reason, state.cause, kind))
            continue
        if state is None:
            gaps.append(SourceGap("source is unavailable", "unavailable", kind))
            continue
        if state.attributes.get("restored"):
            gaps.append(SourceGap("restored reading needs a fresh sample", "unavailable", kind))
            continue
        if state.attributes.get("assumed_state"):
            gaps.append(SourceGap("assumed state needs a measured sample", "unavailable", kind))
            continue
        if state.state in ("unknown", "unavailable"):
            gaps.append(SourceGap(f"reading is {state.state}", "unavailable", kind))
            continue
        reading = channel(state, kind)
        if reading is None:
            gaps.append(SourceGap("invalid value or device class", "invalid", kind))
            continue
        readings.append(reading)
        upper = 50 if kind == "temperature" else 100
        unit = "°C" if kind == "temperature" else "% RH"
        if finite(reading.value) and reading.unit == unit:
            if (kind == "temperature" and reading.value >= -273.15) or 0 <= reading.value <= upper:
                observed[kind] = reading.value
        if reading.unit != unit:
            gaps.append(SourceGap("unit is missing or unsupported", "invalid", kind))
        if not finite(reading.value) or not 0 <= reading.value <= upper:
            gaps.append(SourceGap("value is outside the model range", "invalid", kind))
        if not reading.exposure:
            gaps.append(SourceGap("exposure is unknown", "metadata", kind))
        if not finite(reading.error) or reading.error < 0:
            gaps.append(SourceGap("measurement uncertainty is unknown", "metadata", kind))
        elif kind == "humidity" and reading.error > 100:
            gaps.append(SourceGap("uncertainty exceeds the RH range", "invalid", kind))
        elif (
            kind == "temperature"
            and finite(reading.value)
            and 0 <= reading.value <= upper
            and not reading.error <= reading.value <= upper - reading.error
        ):
            gaps.append(SourceGap("uncertainty extends outside the model range", "invalid", kind))
        stamp = reading.sample_s
        if not finite(stamp):
            gaps.append(SourceGap("physical sample time is unknown", "metadata", kind))
        elif stamp > now:
            gaps.append(SourceGap("physical sample time is in the future", "alignment", kind))
        elif now - stamp > MAX_AGE:
            gaps.append(SourceGap(f"sample expired (older than {MAX_AGE // 60} minutes)", "stale", kind))
        else:
            deadlines.append(stamp + MAX_AGE + 0.000001)
    pair = Pair(*readings) if len(readings) == 2 else None
    if pair:
        t, h = readings
        if t.exposure and h.exposure and t.exposure != h.exposure:
            gaps.append(SourceGap("channels do not share a documented exposure", "alignment"))
        if (
            all(finite(c.sample_s) for c in readings)
            and abs(t.sample_s - h.sample_s) > MAX_SPREAD
        ):
            gaps.append(SourceGap(f"channel sample times span more than {MAX_SPREAD // 60} minutes", "alignment"))
    return pair, gaps, list(observed.values())


CAPTIONS = {
    "conditional": "Check outdoor conditions", "adverse": "Airing less practical",
    "steady": "Airing can wait", "uncertain": "Moisture difference unclear",
    "mixed": "Advice varies by room", "incomplete": "Readings incomplete",
    "manual": "Manual control active", "co": "CO emergency active", "alert": "HI alert active",
    "priority": "Follow HI status", "unknown": "Ventilation guidance paused", "user_paused": "Airing advice paused",
}

# The compact dashboard face has room for two short lines. The dialog retains
# the full caption, affected rooms, evidence and next steps.
FACE_LINES = {
    "conditional": ("Open windows may help", "Check outdoor conditions"),
    "adverse": ("Airing may not help", "Check room humidity"),
    "steady": ("Airing can wait", "Humidity is on target"),
    "uncertain": ("No clear airing benefit", "Compare room readings"),
    "mixed": ("Advice varies by room", "Choose a room"),
    "incomplete": ("Set up airing advice", "Review room coverage"),
    "manual": ("Manual control is on", "Airing advice paused"),
    "co": ("CO emergency active", "Follow the CO alert"),
    "alert": ("HI alert active", "Check Current Air Control"),
    "priority": ("Airing advice paused", "Check Current Air Control"),
    "user_paused": ("Airing advice paused", "Hold logo to resume"),
    "unknown": ("Airing advice paused", "Control status unavailable"),
}

GAP_HEADLINES = {
    "mapping": "Set up airing advice",
    "identity": "Confirm the sensor",
    "unavailable": "Sensor reading unavailable",
    "stale": "Waiting for fresh readings",
    "metadata": "Airing advice needs details",
    "alignment": "Readings don’t match up",
    "invalid": "Check the sensor reading",
}

TEXT = {
    "conditional": "Outdoor moisture could move humidity toward target. Outdoor air quality and opening conditions are unmonitored. Check both before considering a short airing.",
    "adverse": "Outdoor moisture could move humidity away from the active target.",
    "steady": "Humidity is in range. There is no humidity reason to air.",
    "uncertain": "The measurement ranges do not establish a clear moisture benefit.",
    "mixed": "The rooms give different answers.",
    "incomplete": "A qualified comparison needs a complete indoor and outdoor pair.",
    "manual": "Manual control is active. Airing prompts are paused.",
    "co": "CO emergency protection is active. Follow the Current Air Control reason.",
    "alert": "HI has an active environmental alert. Open Current Air Control for the alert and its source.",
    "priority": "HI has an active control decision or gate. Follow the Current Air Control reason.",
    "user_paused": "Airing advice is paused on all HI cards. Hold the logo to resume.",
    "unknown": "Ventilation guidance is waiting for current HI control evidence. Airing prompts are paused.",
}


def logo_presentation(result):
    """Choose the logo after room qualification and the native house-average check."""
    status = result["status"]
    headline, detail = result["face_headline"], result["face_detail"]
    tone = "grey"
    if status == "co" or result["cause"] == "alert":
        tone = "red"
    elif result["cause"] == "user_paused":
        tone = "purple"
    elif status not in {"priority", "manual", "unknown"}:
        counts = Counter(row["status"] for row in result["rooms"] if row["direction"] is not None)
        for verdict, colour in (("conditional", "gold"), ("steady", "blue"), ("adverse", "rust")):
            count = counts[verdict]
            whole = result["whole_house_qualified"] and status == verdict
            if not (count or whole):
                continue
            tone = colour
            if not whole:
                rooms = "1 room" if count == 1 else f"{count} rooms"
                if verdict == "conditional":
                    headline, detail = f"{rooms} may benefit", "Check outdoor conditions"
                else:
                    headline, detail = FACE_LINES[verdict][0], f"In {rooms}"
            break
    return {"logo_tone": tone, "logo_headline": headline, "logo_detail": detail}


GAP_LABEL = {"mapping": "sensor mapping needed", "identity": "sensor unconfirmed",
             "unavailable": "sensor unavailable", "stale": "samples stale",
             "metadata": "sample details missing", "alignment": "samples misaligned",
             "invalid": "reading unsupported"}
GAP_ACTION = {
    "mapping": "Review the temperature and humidity mappings in HI Sensors.",
    "identity": "Review the replacement indoor sensor in Ventilation guidance.",
    "unavailable": "Check the configured sensor in Home Assistant.",
    "stale": "Check when the provider last measured a fresh sample.",
    "metadata": "Check the missing sample attributes on the provider's Home Assistant entities.",
    "alignment": "Check the physical sample times and co-located exposures at the provider.",
    "invalid": "Check the reading, device class, unit and uncertainty at the provider.",
}


def gap_measurement(gaps):
    cause = gaps[0].cause
    roles = tuple(dict.fromkeys(gap.channel for gap in gaps if gap.cause == cause and gap.channel))
    return " and ".join(roles) or "temperature and humidity"


def gap_heading(location, gaps):
    """The short caption and source line identify guidance, location and affected readings."""
    cause = gaps[0].cause
    role_label = gap_measurement(gaps)
    if cause == "metadata":
        return "Ventilation guidance needs sample details", f"{location} {role_label}"
    if cause == "mapping" and any(gap.reason == "sensor role has no mapping" for gap in gaps):
        noun = "mapping" if role_label in ("temperature", "humidity") else "mappings"
        return "Ventilation guidance setup required", f"{location} {role_label} {noun}"
    label = GAP_LABEL[cause]
    if role_label in ("temperature", "humidity"):
        label = role_label + " " + label.removeprefix("sensor ")
    return f"{location} {label}", f"Ventilation guidance · {location.lower()} {role_label}"


def gap_detail(location, gaps):
    """Name shared missing evidence once for matching channels and rooms."""
    channels = {}
    for gap in gaps:
        channels.setdefault(gap.channel, []).append(gap.reason)
    groups = {}
    for channel, reasons in channels.items():
        groups.setdefault(tuple(reasons), []).append(channel)
    lines = []
    for reasons, channels in groups.items():
        kinds = " and ".join(filter(None, channels))
        text = ", ".join(reasons)
        lines.append(f"{kinds} — {text}" if kinds else text)
    return f"{location}: {'. '.join(lines)}." if lines else ""


def evaluate(
    rooms,
    excluded,
    outdoor_ids,
    representative,
    lookup,
    now,
    *,
    profile,
    gate,
    unassigned=(),
    unresolved_exclusions=0,
    temperature_band=None,
    alert_sources=(),
):
    """Produce one bounded-by-configuration snapshot and the next physical expiry."""
    rh_band = (profile.low, profile.high)
    temperature_band = list(temperature_band) if valid_temperature_band(temperature_band) else None
    selected = {k: r for k, r in rooms.items() if k not in excluded}
    alert_rooms = _alert_room_keys(rooms, alert_sources) if gate == "alert" else set()
    corrective = []
    counts = Counter(
        e
        for room in rooms.values()
        for values in room.channels.values()
        for e in values
    )
    counts.update(unassigned)
    deadlines = []
    outdoor, out_gaps, observed_outdoor = read_pair(
        [(eid,) if eid else () for eid in outdoor_ids],
        lookup,
        now,
        deadlines,
        SourceGap("configured source is missing from the entity registry", "unavailable"),
    )
    out_bounds = vapour_bounds(outdoor) if not out_gaps else None
    if any(counts[e] for e in outdoor_ids if e):
        out_gaps.append(SourceGap("outdoor source also mapped indoors", "mapping"))
    pairs, reasons, observed_rooms = {}, {}, {}
    for key, room in rooms.items():
        roles = [room.channels.get(role, ()) for role in ROLES]
        pair, gaps, observed_rooms[key] = read_pair(
            roles,
            lookup,
            now,
            deadlines if key in selected else [],
            SourceGap("sensor role has no mapping", "mapping"),
        )
        if pair:
            pairs[key] = pair
        if any(counts[e] != 1 for values in roles for e in values):
            gaps.append(SourceGap("indoor source reused across roles or rooms", "mapping"))
        reasons[key] = gaps
    indoor_exposures = {key: mapped_exposures((e for ids in room.channels.values() for e in ids), lookup)
                        for key, room in rooms.items()}
    exposures = Counter(name for names in indoor_exposures.values() for name in names)
    shared_exposures = mapped_exposures(outdoor_ids, lookup).intersection(exposures)
    if shared_exposures:
        out_gaps.append(SourceGap("outdoor exposure also mapped indoors", "mapping"))
    results = []
    house_estimates = []
    grouped_rooms = {}
    for key, room in selected.items():
        pair = pairs.get(key)
        indoor_gaps = reasons[key]
        if any(exposures[name] > 1 for name in indoor_exposures[key]):
            indoor_gaps.append(SourceGap("indoor exposure mapped to multiple rooms", "mapping"))
        if shared_exposures.intersection(indoor_exposures[key]) or any(
            e in outdoor_ids for ids in room.channels.values() for e in ids
        ):
            indoor_gaps.append(SourceGap("room source or exposure also mapped outdoors", "mapping"))
        indoor_bounds = vapour_bounds(pair) if pair and not indoor_gaps else None
        direction = None
        room_gaps = list(indoor_gaps)
        if not (indoor_gaps or out_gaps):
            direction, detail = compare(pair, outdoor, indoor_bounds, out_bounds)
            if direction is None:
                room_gaps.append(SourceGap(detail.rstrip("."), "alignment"))
        if room_gaps:
            grouped_rooms.setdefault(tuple(room_gaps), []).append(room.label)
        gaps = [*out_gaps, *room_gaps]
        cause = gaps[0].cause if gaps else None
        location = "Outdoor" if out_gaps else "Indoor"
        readings = None
        if pair and not indoor_gaps:
            readings = [pair.temperature.value, pair.humidity.value]
        status = "incomplete"
        evidence = " ".join(part for part in (gap_detail("Outdoor", out_gaps),
                                               gap_detail(room.label, room_gaps)) if part)
        comparison = "A moisture estimate needs a qualified indoor and outdoor comparison."
        equivalent_range = None
        airing = evidence or comparison
        if direction:
            need, impact, equivalent = humidity_path(pair, out_bounds, rh_band, direction)
            status = {"toward": "conditional", "past": "conditional", "away": "adverse",
                      "steady": "steady", "uncertain": "uncertain"}[impact]
            equivalent_range = [min(100, floor(equivalent[0] * 10) / 10), min(100, ceil(equivalent[1] * 10) / 10)]
            estimate = incoming_estimate(pair, equivalent)
            comparison = (estimate + " if it exchanges no moisture as its temperature changes. "
                          "The resulting room humidity depends on how much air mixes.")
            house_estimates.append(f"{room.label} · {estimate}.")
            airing = airing_effect(need, impact)
            moisture = {"lower": "Outdoor air contains less water vapour than this room.",
                        "higher": "Outdoor air contains more water vapour than this room.",
                        "overlap": "Indoor and outdoor water vapour ranges overlap."}[direction]
            evidence = (moisture + " "
                        f"Indoor measurement uncertainty is ±{pair.temperature.error:g} °C and ±{pair.humidity.error:g} RH points.")
        if key in alert_rooms and direction == "lower" and status == "conditional":
            caution = " Continued airing could take humidity below target." if impact == "past" else ""
            corrective.append({"key": key, "room": room.label,
                               "text": f"A short airing may help lower humidity in {room.label} during this alert. "
                                       f"Check outdoor air quality and opening conditions first.{caution} Recheck humidity after airing."})
        qualified_indoor = pair if indoor_bounds else None
        thermal = thermal_context(qualified_indoor, outdoor if direction else None, temperature_band)
        if qualified_indoor and temperature_band:
            thermal += " Warming and cooling estimates assume unchanged water vapour. Air conditioning can also remove moisture."
        caption, source = CAPTIONS[gate or status], "Ventilation guidance · Indoor and outdoor moisture"
        if cause and not gate:
            caption, source = gap_heading(location, out_gaps or room_gaps)
            if not out_gaps:
                source += " · " + room.label
        options, option_summary = room_options(qualified_indoor, indoor_bounds, rh_band, temperature_band,
                                               airing, TEXT[gate] if gate else None)
        results.append({
            "key": key, "room": room.label, "direction": direction, "indoor": readings,
            "status": "priority" if gate in ("alert", "user_paused") else gate or status, "cause": gate or cause,
            "caption": caption, "source": source,
            "reason": TEXT[gate] if gate else (evidence + " " + GAP_ACTION[cause] if cause else TEXT[status]),
            "evidence": evidence, "observed_indoor": observed_rooms[key],
            "equivalent": equivalent_range, "comparison": comparison, "thermal": thermal,
            "options": options, "option_summary": option_summary,
        })
    qualified = sum(row["direction"] is not None for row in results)
    whole = bool(rooms and representative and not unassigned and not unresolved_exclusions
                 and len(selected) == len(rooms) == qualified)
    states = {row["status"] for row in results}
    status = "incomplete"
    if whole:
        status = next(iter(states)) if len(states) == 1 else "mixed"
    if gate:
        status = gate
    caption = CAPTIONS[status]
    face_headline, face_detail = FACE_LINES[status]
    if status == "adverse":
        directions = {row["direction"] for row in results}
        if directions == {"lower"}:
            face_detail = "Rooms could get drier"
        elif directions == {"higher"}:
            face_detail = "Rooms could get damper"
    reason = TEXT[status]
    cause = gate
    source = "Ventilation guidance · Indoor and outdoor moisture"
    if not gate and not whole:
        summaries = [gap_detail("Outdoor", out_gaps)] if out_gaps else []
        first = out_gaps or next(iter(grouped_rooms), ())
        for problems, labels in grouped_rooms.items():
            location = ", ".join(labels)
            if len(labels) == len(selected) and len(labels) > 1:
                location = f"All {len(labels)} included rooms ({location})"
            summaries.append(gap_detail(location, problems))
        if first:
            cause = first[0].cause
            location = "Outdoor" if out_gaps else "Indoor"
            caption, source = gap_heading(location, first)
            face_headline = GAP_HEADLINES[cause]
            measurement = gap_measurement(first).replace(" and ", " & ")
            face_detail = f"{location} {measurement}"
            if not out_gaps:
                labels = grouped_rooms[first]
                scope = ", ".join(labels) if len(labels) < 3 else f"{len(labels)} affected rooms"
                source += " · " + scope
            causes = dict.fromkeys(gap.cause for problems in (out_gaps, *grouped_rooms) for gap in problems)
            summaries.extend(GAP_ACTION[item] for item in causes)
        else:
            cause = "coverage"
            if unassigned:
                face_detail = "Assign sensors to rooms"
            elif excluded or unresolved_exclusions:
                face_detail = "Review excluded rooms"
            elif not representative:
                face_detail = "Confirm outdoor coverage"
            caption, source = "House coverage incomplete", "Ventilation guidance · House coverage"
        if not rooms:
            if not first:
                cause, caption = "mapping", "Ventilation guidance setup required"
                source = "Indoor temperature and humidity · Room mappings"
                face_headline, face_detail = "Set up airing advice", "Choose indoor sensors"
            summaries.append("Assign temperature and humidity sources to rooms in HI Sensors.")
        if excluded or unresolved_exclusions:
            names = [room.label for key, room in rooms.items() if key in excluded]
            if names:
                summaries.append("Excluded rooms: " + ", ".join(names) + ".")
            if unresolved_exclusions:
                summaries.append("A saved room exclusion is unmapped.")
            summaries.append("Review the room exclusions in Ventilation guidance for whole-house coverage.")
        if unassigned:
            summaries.append("Assign each indoor temperature and humidity source to a room in HI Sensors.")
        if not representative:
            summaries.append("Confirm in Ventilation guidance whether the outdoor exposure represents the house.")
        reason = " ".join(summaries)
    if status == "mixed":
        reason += " " + "; ".join(row["room"] + " — " + CAPTIONS[row["status"]] for row in results) + "."
    if whole:
        comparison = (" ".join(house_estimates)
                      + " These estimates are for incoming air at each room's temperature. Final room humidity depends on mixing.")
    else:
        comparison = (f"{qualified} of {len(rooms)} configured rooms have a qualified indoor and outdoor comparison. "
                      "A house estimate needs representative coverage in every room.")
    alert_airing = None
    if corrective:
        summary = (corrective[0]["text"] if len(corrective) == 1 else
                   f"A short airing may help {len(corrective)} affected rooms. Choose a room for details. "
                   "Check outdoor air quality and opening conditions first.")
        alert_airing = {"rooms": corrective, "text": summary}
    return {
        "alert_airing": alert_airing,
        # Saved schema-1 cards recognise priority as a veto on room options.
        "status": "priority" if status in ("alert", "user_paused") else status, "cause": cause,
        "caption": caption, "source": source, "reason": reason,
        "face_headline": face_headline, "face_detail": face_detail,
        "temperature_band": temperature_band, "observed_outdoor": observed_outdoor,
        "outdoor_evidence": (gap_detail("Outdoor", out_gaps) if out_gaps else
                             f"The outdoor pair has aligned samples with uncertainty of ±{outdoor.temperature.error:g} °C "
                             f"and ±{outdoor.humidity.error:g} RH points."),
        "comparison": comparison,
        "target_band": [profile.low, profile.high],
        "target": f"{profile.label} · {profile.low:g}–{profile.high:g}% RH",
        "outdoor": [outdoor.temperature.value, outdoor.humidity.value] if outdoor and not out_gaps else None,
        "configured_rooms": len(rooms), "included_rooms": len(selected), "qualified_rooms": qualified,
        "rooms": results, "whole_house_qualified": whole,
    }, min(deadlines, default=None)
