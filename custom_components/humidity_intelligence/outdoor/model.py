"""Resolve inherited HI room roles and evaluate only aligned, qualified measurements."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from fractions import Fraction

from ..const import ROOM_SCOPED_ALERT_TRIGGERS
from .comfort import (airing_effect, airing_temperature_caution, humidity_path, incoming_estimate,
                      outdoor_temperature_risk, room_options, temperature_hold_gap, temperature_hold_text, thermal_context,
                      valid_temperature_band)
from .combined import combined_read
from .response import Evidence, shared_opening_headline
from .physics import MAX_AGE, MAX_SPREAD, Channel, Pair, compare, displayed_rh, finite, measured_channels, timing_spread


@dataclass
class Room:
    label: str
    source_room: str
    channels: dict[str, set[str]] = field(default_factory=dict)
    particles: set[str] = field(default_factory=set)
    name: str = ""
    combined: bool = False
    members: dict[str, Room] = field(default_factory=dict)
    means: dict[str, str] = field(default_factory=dict)
    source_fields: dict[str, str] = field(default_factory=dict)
    mapping_issue: bool = False
    report_since: dict[str, float] = field(default_factory=dict)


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
        room = rooms.setdefault(key, Room(f"{label} · {level}" if level else label, label.casefold(), name=label))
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


def room_display_names(rooms):
    """Keep everyday names short and retain a unique label for every choice."""
    counts = Counter(room.source_room for room in rooms.values())
    labels = {key: room.name if room.name and counts[room.source_room] == 1 else room.label
              for key, room in rooms.items()}
    collisions = Counter(label.casefold() for label in labels.values())
    used = {"whole house"}
    for key, room in rooms.items():
        label = labels[key]
        if collisions[label.casefold()] > 1 or label.casefold() in used:
            label = room.label
        base = label
        suffix = 2
        while label.casefold() in used:
            label = f"{base} ({suffix})"
            suffix += 1
        labels[key] = label
        used.add(label.casefold())
    return labels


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
    exact_celsius = None
    if kind == "temperature" and finite(value) and unit in ("°C", "°F"):
        exact_celsius = Fraction(str(value))
        if unit == "°F":
            # Keep exact Celsius differences at the hot and cold limits, including recurring decimals.
            exact_celsius = (exact_celsius - 32) * 5 / 9
            value, unit = float(exact_celsius), "°C"
    if kind == "humidity" and unit == "%":
        unit = "% RH"
    exposure = attrs.get("sample_exposure")
    if not isinstance(exposure, str):
        exposure = ""
    return Channel(
        value,
        unit,
        exposure.strip(),
        sample_time(attrs.get("sampled_at")),
        exact_celsius=exact_celsius,
    )


ROLES = ("temperature", "humidity")


@dataclass(frozen=True)
class SourceGap:
    reason: str
    cause: str = "unavailable"
    channel: str = ""
    # A per-reading duration is local display evidence. Shared fault grouping uses the cause.
    timing_note: str = field(default="", compare=False)
    # A fixed code survives projection. Never parse the display text for an explanation.
    alignment: str | None = field(default=None, compare=False)
    missing: str | None = field(default=None, compare=False)


@dataclass
class RoomReading:
    pair: Pair | None
    gaps: list[SourceGap]
    observed: list
    basis: str
    members: tuple[str, ...] = ()


def elapsed_minutes(seconds):
    minutes = int(seconds // 60)
    return f"{'over ' if seconds > minutes * 60 else ''}{minutes} minutes"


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


def read_pair(sources, lookup, now, deadlines, missing, report_clock=None, *, basis="physical_sample"):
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
        if report_clock is not None:
            reading = report_clock.channel(entity_id, reading, basis=basis, state=state)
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
            gaps.append(SourceGap("exposure is unknown", "metadata", kind, missing="location"))
        stamp = reading.sample_s
        if not finite(stamp):
            reason = "physical sample time is unknown"
            if basis == "ha_report":
                reason = report_clock.waiting_reason(entity_id)
            elif basis == "value_change":
                reason = "waiting for a numeric value change in Home Assistant"
            gaps.append(SourceGap(reason, "metadata", kind, missing="time"))
        elif stamp > now:
            label = TIMING_LABEL[basis]
            gaps.append(SourceGap(f"{label} is in the future", "alignment", kind, alignment="future"))
        elif now - reading.oldest_stamp > MAX_AGE:
            label = TIMING_LABEL[basis]
            event = {"physical_sample": "was sampled", "value_change": "last changed",
                     "ha_report": "was reported to Home Assistant"}[basis]
            if basis == "ha_report" and reading.bridge_s is not None and reading.bridge_s < stamp:
                event = "was received at the bridge"
            age = elapsed_minutes(now - reading.oldest_stamp)
            note = f"{event} {age} earlier ({MAX_AGE // 60}-minute limit)."
            gaps.append(SourceGap(f"{label} expired (older than {MAX_AGE // 60} minutes)", "stale", kind, note))
        else:
            deadlines.append(reading.oldest_stamp + MAX_AGE + 0.000001)
    pair = Pair(*readings) if len(readings) == 2 else None
    if pair:
        t, h = readings
        if t.exposure and h.exposure and t.exposure != h.exposure:
            gaps.append(SourceGap("channels do not share a documented exposure", "alignment", alignment="exposure"))
        if all(finite(c.sample_s) for c in readings):
            if abs(t.sample_s - h.sample_s) > MAX_SPREAD:
                label = TIMING_LABEL[basis]
                gaps.append(SourceGap(f"channel {label} times span more than {MAX_SPREAD // 60} minutes",
                                      "alignment", alignment="timing"))
            elif basis == "ha_report" and abs(t.bridge_s - h.bridge_s) > MAX_SPREAD:
                gaps.append(SourceGap(f"bridge report times span more than {MAX_SPREAD // 60} minutes",
                                      "alignment", alignment="bridge"))
    return pair, gaps, list(observed.values())


CAPTIONS = {
    "conditional": "Window ventilation advised", "adverse": "Hold off on venting",
    "steady": "Humidity on target", "uncertain": "Moisture difference unclear",
    "mixed": "Advice varies by room", "incomplete": "Readings incomplete",
    "manual": "Manual control active", "co": "CO emergency active", "alert": "HI alert active",
    "priority": "Window advice on hold", "unknown": "Window advice unavailable", "user_paused": "Ventilation advice paused",
}

# The compact dashboard face has room for two short lines. The dialog retains
# the full caption, affected rooms, evidence and next steps.
FACE_LINES = {
    "conditional": ("Window ventilation advised", "Check outdoor conditions"),
    "adverse": ("Hold off on venting", "Check room humidity"),
    "steady": (CAPTIONS["steady"], "No need to vent"),
    "uncertain": ("No clear venting benefit", "Compare room readings"),
    "mixed": ("Advice varies by room", "Choose a room"),
    "incomplete": ("Review house coverage", "Check included rooms"),
    "manual": ("Manual control is on", "Ventilation advice paused"),
    "co": ("CO emergency active", "Follow the CO alert"),
    "alert": ("HI alert active", ""),
    "priority": ("Window advice on hold", ""),
    "user_paused": ("Ventilation advice paused", "Hold logo to resume"),
    "unknown": ("Window advice unavailable", "Waiting for HI status"),
}

GAP_HEADLINES = {
    "mapping": "Set up window advice",
    "identity": "Confirm the sensor",
    "unavailable": "Sensor reading unavailable",
    "stale": "Waiting for fresh readings",
    "metadata": "Sample details needed",
    "alignment": "Inconclusive readings",
    "invalid": "Check the sensor reading",
}

TEXT = {
    "conditional": "Outdoor moisture could move humidity toward target. Outdoor air quality and rain exposure are unmonitored. Check both before you vent the room.",
    "adverse": "Outdoor moisture could move humidity away from the active target.",
    "steady": "Humidity is within the target range. There’s no need to open a window for humidity control.",
    "uncertain": "The reported moisture levels are too similar to recommend opening a window.",
    "mixed": "Window advice depends on the room.",
    "incomplete": "A qualified comparison needs a complete indoor and outdoor pair.",
    "manual": "Manual control is active. Window advice is paused.",
    "co": "CO emergency protection is active. Follow the Current Air Control reason.",
    "alert": "See Current Air Control for HI’s response to this alert.",
    "priority": "Window advice is on hold. See the reason in Current Air Control.",
    "user_paused": "Ventilation advice is paused on all HI cards. Hold the logo to resume.",
    "unknown": "HI needs an up-to-date control status before it can give window advice.",
}


def _room_scope(rows):
    if len(rows) == 1:
        return rows[0].get("display_name") or rows[0]["room"]
    return f"{len(rows)} rooms"


def _name_includes_room(name, room):
    # "Garden" alone does not identify "Den".
    return re.search(rf"(?<!\w){re.escape(room)}(?!\w)", name, re.IGNORECASE) is not None


def _alert_opening_action(room, openings, open_here):
    """Name only a verified opening in the room where brief venting can help."""
    def room_suffix(name):
        return "" if _name_includes_room(name, room) else f" · {room}"

    reported_open = [o for o in openings if o["position"] == "open_confirmed"]
    if open_here:
        if len(reported_open) == 1:
            name = reported_open[0]["name"]
            return (f"{name} open{room_suffix(name)} · Recheck humidity before closing it",
                    f"{name} is open. Brief venting may help lower humidity")
        if reported_open:
            return (f"Openings in use in {room} · Recheck humidity before closing them",
                    "Openings are already in use. Brief venting may help lower humidity")
        return (f"Opening in use in {room} · Recheck humidity before closing it",
                "An opening is already in use. Brief venting may help lower humidity")
    if not openings:
        return f"Advice · Vent {room} briefly", "Brief venting may help lower humidity"
    if any(o["position"] != "closed" for o in openings):
        return f"Advice · Check openings in {room}", "Check which openings are already in use. Brief venting may help lower humidity"
    # A closed window is the first choice. A mapped exterior door is also an
    # option for brief corrective venting when there is no window to choose.
    opening = min(openings, key=lambda o: (o["kind"] != "window", o["name"].casefold()))
    name = opening["name"]
    return f"Advice · Open {name} briefly{room_suffix(name)}", f"Briefly opening {name} may help lower humidity"


def _opening_opportunity(rows):
    """Keep a minority room's opening advice visible on the compact face."""
    if all(row.get("window_action") == "open_another" for row in rows):
        another = all(any(o["position"] == "open_confirmed" and o["kind"] == "window" for o in row["openings"])
                      for row in rows)
        return ("Another window · " if another else "Window advised · ") + _room_scope(rows)
    return "Venting may help " + _room_scope(rows)


def _thermal_detail(side, held):
    """Scope the indoor alternative to rooms with a useful in-band projection."""
    fit = [row for row in held if row.get("thermal_outcome") == "fit"]
    closer = [row for row in held if row.get("thermal_outcome") == "closer"]
    action = "Warming" if side == "cold" else "Cooling"
    if fit and closer:
        first = "1 room" if len(fit) == 1 else f"{len(fit)} rooms"
        return f"{action} could bring humidity into range in {first} and closer in {len(closer)} more"
    if fit:
        return f"{action} could bring humidity into range in {_room_scope(fit)}"
    if closer:
        return f"{action} could bring humidity closer to target in {_room_scope(closer)}"
    return ""


def _majority_logo(verdict, matches, result):
    total = len(result["rooms"])
    n = len(matches)
    if verdict == "temperature_target":
        return "grey", "Check temperature target", "Indoor comfort range needed", ""
    if verdict == "uncertain":
        detail = FACE_LINES["uncertain"][1] if n == total else _room_scope(matches)
        return "grey", FACE_LINES["uncertain"][0], detail, ""
    tone = {"conditional": "gold", "adverse": "rust", "steady": "blue", "watching": "teal"}[verdict]
    headline = FACE_LINES[verdict][0] if verdict != "watching" else shared_opening_headline(matches)
    detail = _room_scope(matches)
    thermal = ""
    if verdict == "adverse":
        holds = Counter(row.get("temperature_hold") for row in matches)
        shared = next((side for side in ("cold", "hot") if holds[side] * 2 > total), None)
        if shared:
            headline = "Cold limits venting" if shared == "cold" else "Heat limits venting"
            thermal = _thermal_detail(shared, [row for row in matches if row.get("temperature_hold") == shared])
        if shared and holds[shared] < n:
            detail = f"{holds[shared]} of {total} rooms"
        if n > 1 and all(row.get("humidity_position") == "high" for row in matches):
            # Other rooms can also be above target. Only report a complete count
            # when each included room actually supplied a qualified comparison.
            high = sum(row.get("humidity_position") == "high" for row in result["rooms"])
            detail = (f"{high} of {total} rooms above target" if result["qualified_rooms"] == total
                      else f"{high} rooms confirmed above target")
            if shared and high != holds[shared]:
                detail = f"{holds[shared]} of {total} rooms affected · {detail}"
    elif verdict == "steady":
        if n == total and result["whole_house_qualified"]:
            detail = FACE_LINES["steady"][1]
        elif n > 1:
            headline = "Most rooms on target" if n != total else "Rooms on target"
            detail = f"{n} of {total} rooms on target"
    elif verdict == "conditional" and all(row.get("window_action") == "open_another" for row in matches):
        headline = shared_opening_headline(matches)
    return tone, headline, detail, thermal


def _closing_name(name):
    """Use the mapped contact name naturally in a sentence."""
    common = {"The", "My", "Our", "Your", "Front", "Back", "Side", "Upper", "Lower", "Patio", "Garden",
              "Exterior", "Kitchen", "Bathroom", "Bedroom", "Window", "Door", "East", "West", "North", "South"}
    label = " ".join(word.lower() if word in common else word for word in name.split())
    first = label.partition(" ")[0]
    if first.casefold() in {"the", "my", "our", "your"} or first.endswith(("’s", "'s")):
        return label
    return f"the {label}"


def _closing_reason(row):
    if row.get("temperature_hold"):
        return row["airing_note"]
    if row["direction"] == "lower":
        return ("Venting could push humidity below target" if row["humidity_position"] == "in"
                else "Venting could dry the room further")
    return ("Venting could push humidity above target" if row["humidity_position"] == "in"
            else "Venting could raise humidity further")


def _closing_logo(closing):
    rooms = {row["key"]: row for row, _ in closing}
    names = [_closing_name(opening["name"]) for _, opening in closing]
    if len(names) == 1:
        row, opening = closing[0]
        room = _room_scope([row])
        detail = _closing_reason(row)
        if not _name_includes_room(opening["name"], room):
            detail += f" · {room}"
        return f"Consider closing {names[0]}", detail
    named_pair = len(names) == 2 and names[0].casefold() != names[1].casefold()
    if named_pair:
        headline = f"Consider closing {names[0]} and {names[1]}"
    else:
        headline = f"Consider closing {len(names)} openings"
    parts = []
    for key, row in rooms.items():
        room = _room_scope([row])
        labels = [o["name"] for r, o in closing if r["key"] == key]
        reason = _closing_reason(row)
        if len(rooms) > 1:
            reason = f"{room} · {reason}"
        elif not all(_name_includes_room(label, room) for label in labels):
            reason += f" · {room}"
        if not named_pair or len(rooms) > 1:
            reason += f" ({', '.join(labels)})"
        parts.append(reason)
    return headline, " / ".join(parts)


def logo_presentation(result):
    """Summarize included guidance rooms while preserving the separate house verdict."""
    status = result["status"]
    headline, detail = result["face_headline"], result["face_detail"]
    tone = "grey"
    thermal = ""
    if status == "co" or result["cause"] == "alert":
        tone = "red"
        if status != "co" and result.get("alert_airing"):
            detail = result["alert_airing"].get("detail", detail)
    elif result["cause"] == "user_paused":
        tone = "purple"
    elif status not in {"priority", "manual", "unknown"}:
        rooms = result["rooms"]
        qualified = [row for row in rooms if row["direction"] is not None]
        closing = [(row, opening) for row in qualified if row.get("window_action") == "consider_closing"
                   for opening in row["openings"] if opening["position"] == "open_confirmed"]
        if closing:
            tone = "rust"
            headline, detail = _closing_logo(closing)
        elif qualified:
            groups = {}
            for row in qualified:
                verdict = row["status"]
                if row.get("window_action") in ("watching", "improving"):
                    verdict = "watching"
                elif verdict == "uncertain" and row.get("temperature_target_needed"):
                    verdict = "temperature_target"
                if verdict in ("conditional", "adverse", "steady", "watching", "uncertain", "temperature_target"):
                    groups.setdefault(verdict, []).append(row)
            majority = next((key for key, matches in groups.items() if len(matches) * 2 > len(rooms)), None)
            if majority:
                tone, headline, detail, thermal = _majority_logo(majority, groups[majority], result)
            elif len(qualified) < len(rooms):
                headline = "Limited room coverage"
                detail = f"{len(qualified)} of {len(rooms)} rooms ready"
            elif groups:
                headline, detail = FACE_LINES["mixed"]
            if majority != "conditional" and groups.get("conditional"):
                detail = _opening_opportunity(groups["conditional"])
            elif majority != "adverse" and groups.get("adverse"):
                detail = "Hold off · " + _room_scope(groups["adverse"])
    return {"logo_tone": tone, "logo_headline": headline, "logo_detail": detail,
            **({"logo_thermal_detail": thermal} if thermal else {})}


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
    "invalid": "Check the reading, device class and unit at the provider.",
}


def gap_measurement(gaps):
    cause = gaps[0].cause
    roles = tuple(dict.fromkeys(gap.channel for gap in gaps if gap.cause == cause and gap.channel))
    return " and ".join(roles) or "temperature and humidity"


def comparison_gap(gaps, side, basis):
    """Describe the first failed check without exporting prose or attributing a spread to one input."""
    first = gaps[0]
    issue = first.alignment or first.missing
    code = {"cause": first.cause, "side": side, "timing_basis": basis}
    if issue:
        code["issue"] = issue
    if first.channel:
        roles = {g.channel for g in gaps if g.cause == first.cause and (g.alignment or g.missing) == issue}
        code["channel"] = "both" if roles.issuperset(ROLES) else first.channel
    elif side != "comparison" and first.alignment in ("timing", "bridge", "exposure"):
        code["channel"] = "both"
    return code


def room_gap_note(location, gaps):
    """Name the first blocking reading and its cause in the room overview."""
    cause = gaps[0].cause
    matching = [gap for gap in gaps if gap.reason == gaps[0].reason]
    channel = gap_measurement(matching)
    reading = ("Outdoor " + channel) if location == "Outdoor" else channel.capitalize()
    if cause == "mapping":
        return ("Set up " if gaps[0].reason == "sensor role has no mapping" else "Check ") + reading.lower()
    if cause == "stale":
        return reading + " out of date"
    if cause == "unavailable":
        return reading + " unavailable"
    if cause == "alignment":
        return "Readings inconclusive"
    if cause == "metadata":
        if gaps[0].reason == "exposure is unknown":
            return "Check the sensor location for " + reading.lower()
        if "numeric value change" in gaps[0].reason:
            measurement = f"{location.lower()} {channel}"
            if channel in ROLES:
                return f"Waiting for a fresh {measurement} reading"
            return f"Waiting for fresh {measurement} readings"
        return "Waiting for " + reading.lower() + " timing"
    return "Check " + reading.lower() + " sensor"


def room_airing_note(status, direction, need):
    """Explain the qualified window advice in the space of a table cell."""
    if status == "conditional":
        return "May bring down humidity" if direction == "lower" else "May bring up humidity"
    if status == "adverse":
        if need == "low":
            return "Could get even drier"
        if need == "high":
            return "Could get even damper"
        return "Could get too dry" if direction == "lower" else "Could get too damp"
    return "Already in target" if status == "steady" else "Little moisture difference"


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


TIMING_LABEL = {"physical_sample": "sample", "ha_report": "HA report", "value_change": "value change"}
CHANGE_TIMING_TEXT = {
    "waiting": "Based on value changes. Waiting for a numeric change on each of the four readings.",
    "stale": "Based on value changes. At least one reading last changed over 15 minutes ago.",
    "misaligned": f"Based on value changes. The four readings last changed more than {MAX_SPREAD // 60} minutes apart.",
    "aligned": f"Based on value changes. All four readings changed within the last 15 minutes and within {MAX_SPREAD // 60} minutes of each other.",
}
REPORT_TIMING_TEXT = {
    "waiting": "Waiting for all four measurement reports to reach Home Assistant.",
    "stale": "One or more measurement reports are over 15 minutes old at the bridge or Home Assistant.",
    "misaligned": f"The four HA measurement reports arrived more than {MAX_SPREAD // 60} minutes apart.",
    "delayed": f"The four reports arrived together at HA, but their bridge receipt times are over {MAX_SPREAD // 60} minutes apart.",
    "aligned": f"All four HA measurement reports arrived within {MAX_SPREAD // 60} minutes of each other and within the last 15 minutes.",
}


def timing_status(room, outdoor, now, basis):
    """Describe timing independently of the resulting window advice."""
    if not room or not outdoor:
        return "waiting"
    readings = measured_channels(room, outdoor)
    times = [c.sample_s for c in readings]
    if not all(finite(t) and t <= now for t in times):
        return "waiting"
    if now - min(c.oldest_stamp for c in readings) > MAX_AGE:
        return "stale"
    return timing_spread(readings, basis)


def has_sample_times(pair):
    return pair is not None and all(finite(c.sample_s) for c in (pair.temperature, pair.humidity))


def timing_details(basis, now, room_name, indoor, outdoor):
    """Explain failed age and spread checks using the clock actually selected for this room."""
    room_scope = f"room “{room_name}”"
    details = [f"{gap.channel.capitalize()} in {room_scope} {gap.timing_note}" for gap in indoor[1] if gap.timing_note]
    details.extend(f"Outdoor {gap.channel} {gap.timing_note}" for gap in outdoor[1] if gap.timing_note)
    if details:
        return details
    scopes, channels = [], []
    for scope, (pair, _) in ((room_scope, indoor), ("outdoors", outdoor)):
        if has_sample_times(pair) and all(
            c.sample_s <= now and now - c.oldest_stamp <= MAX_AGE for c in measured_channels(pair)
        ):
            scopes.append(scope)
            channels.extend(measured_channels(pair))
    if not channels:
        return []
    where = " and ".join(scopes)
    events = {"physical_sample": "Sample times", "value_change": "Value changes",
              "ha_report": "Home Assistant report times"}
    clocks = [(events[basis], [c.sample_s for c in channels])]
    if basis == "ha_report" and all(finite(c.bridge_s) for c in channels):
        clocks.append(("Bridge report times", [c.bridge_s for c in channels]))
    for event, times in clocks:
        spread = max(times) - min(times)
        if spread > MAX_SPREAD:
            details.append(f"{event} for {where} were {elapsed_minutes(spread)} apart ({MAX_SPREAD // 60}-minute limit).")
    return details


REPORT_GAP_ACTION = {
    **GAP_ACTION,
    "metadata": "Check the measurement report source and the location of the sensor.",
    "stale": "Wait for a new temperature or humidity report from the device.",
    "alignment": "Wait for reports closer together and check that each pair shares an exposure.",
}


CHANGE_GAP_ACTION = {
    **GAP_ACTION,
    "metadata": "Check the sensor locations and wait for a numeric change on each reading.",
    "stale": "Wait for the older reading to change again.",
    "alignment": "Wait for the four readings to change closer together and check their sensor locations.",
}
TIMING_ACTIONS = {"physical_sample": GAP_ACTION, "ha_report": REPORT_GAP_ACTION, "value_change": CHANGE_GAP_ACTION}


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
    report_clock=None,
    registry_devices=None,
    change_devices=None,
    corrective_members=None,
    response_samples=None,
    open_locations=None,
    room_openings=None,
    decision_pending=False,
):
    """Produce one bounded-by-configuration snapshot and the next physical expiry."""
    rh_band = (profile.low, profile.high)
    temperature_band = list(temperature_band) if valid_temperature_band(temperature_band) else None
    selected = {k: r for k, r in rooms.items() if k not in excluded}
    # Resolve membership before judging drying benefit. A stale alert source still
    # belongs to its room, including when another member supplies a group reading.
    affected = set()
    origins = set()
    if gate == "alert" and alert_sources:
        inherited = {member: origin for key, room in rooms.items()
                     for member, origin in (room.members or {key: room}).items()}
        origins = _alert_room_keys(inherited, alert_sources)
        affected = {key for key, room in rooms.items() if key in origins or origins.intersection(room.members)}
    alert_rooms = affected if corrective_members is None else corrective_members.keys()
    corrective = []
    counts = Counter(
        e
        for room in rooms.values()
        for values in room.channels.values()
        for e in values
    )
    counts.update(unassigned)
    deadlines = []
    station_roles = [(eid,) if eid else () for eid in outdoor_ids]
    station_gap = SourceGap("configured source is missing from the entity registry", "unavailable")
    room_gap = SourceGap("sensor role has no mapping", "mapping")
    stations = {}

    def station_for(basis):
        if basis not in stations:
            stations[basis] = read_pair(station_roles, lookup, now, deadlines, station_gap, report_clock, basis=basis)
        return stations[basis]

    station, _, observed_outdoor = station_for("physical_sample")
    def read_room(room, room_lookup):
        roles = [room.channels.get(role, ()) for role in ROLES]
        def read(basis):
            return read_pair(roles, room_lookup, now, deadlines, room_gap, report_clock, basis=basis)

        pair, gaps, observed = read("physical_sample")
        # Select a complete stronger clock before checking its age or spread.
        basis = "physical_sample"
        if report_clock is not None and not (has_sample_times(pair) and has_sample_times(station)):
            basis = "ha_report"
            station_reports = station_for(basis)[0]
            pair, gaps, _ = read(basis)
            if not (has_sample_times(pair) and has_sample_times(station_reports)):
                channels = [*roles, *station_roles]
                if all(ids and all(e in report_clock.change_sources for e in ids) for ids in channels):
                    basis = "value_change"
                    station_for(basis)
                    pair, gaps, _ = read(basis)
        return RoomReading(pair, gaps, observed, basis)

    readings_by_room = {}
    for key, room in selected.items():
        reading = (combined_read(room, lookup, read_room, station_for, now) if room.combined
                   else read_room(room, lookup))
        if any(counts[e] != 1 for values in room.channels.values() for e in values):
            reading.gaps.append(SourceGap("indoor source reused across roles or rooms", "mapping"))
        readings_by_room[key] = reading
    room_clocks = {key: reading.basis for key, reading in readings_by_room.items()}
    bases = set(room_clocks.values())
    if not bases:
        bases.add("ha_report" if report_clock is not None and not has_sample_times(station) else "physical_sample")
    station_basis = next(b for b in TIMING_LABEL if b in bases)
    station_for(station_basis)
    timing_basis = "mixed" if len(bases) > 1 else station_basis
    indoor_exposures = {key: mapped_exposures((e for ids in room.channels.values() for e in ids), lookup)
                        for key, room in rooms.items()}
    devices = dict(registry_devices or {})
    if change_devices and "value_change" in bases:
        change_inputs = {eid for key, room in selected.items() if room_clocks[key] == "value_change"
                         for ids in room.channels.values() for eid in ids}
        change_inputs.update(outdoor_ids)
        relevant = {change_devices[eid] for eid in change_inputs if eid in change_devices}
        devices.update((eid, uid) for eid, uid in change_devices.items() if uid in relevant)
    for key, room in rooms.items():
        indoor_exposures[key].update(devices[e] for values in room.channels.values() for e in values if e in devices)
    exposures = Counter(name for names in indoor_exposures.values() for name in names)
    exposures.update({devices[e] for e in unassigned if e in devices})
    shared_exposures = mapped_exposures(outdoor_ids, lookup).intersection(exposures)
    shared_exposures.update(devices[e] for e in outdoor_ids if e in devices and devices[e] in exposures)
    for _, gaps, _ in stations.values():
        if any(counts[e] for e in outdoor_ids if e):
            gaps.append(SourceGap("outdoor source also mapped indoors", "mapping"))
        if shared_exposures:
            gaps.append(SourceGap("outdoor exposure also mapped indoors", "mapping"))
    results = []
    display_names = room_display_names(rooms)
    house_estimates = []
    temperature_holds = Counter()
    grouped_rooms = {}
    for key, room in selected.items():
        other_alert_room = bool(affected) and key not in affected
        room_gate = None if other_alert_room else gate
        basis = room_clocks[key]
        outdoor, out_gaps, _ = stations[basis]
        gap_action = TIMING_ACTIONS[basis]
        reading = readings_by_room[key]
        pair, indoor_gaps = reading.pair, reading.gaps
        if any(exposures[name] > 1 for name in indoor_exposures[key]):
            indoor_gaps.append(SourceGap("indoor exposure mapped to multiple rooms", "mapping"))
        if shared_exposures.intersection(indoor_exposures[key]) or any(
            e in outdoor_ids for ids in room.channels.values() for e in ids
        ):
            indoor_gaps.append(SourceGap("room source or exposure also mapped outdoors", "mapping"))
        direction = None
        room_gaps = list(indoor_gaps)
        timing = None
        if basis != "physical_sample":
            timing = timing_status(pair, outdoor, now, basis)
            timing_text = CHANGE_TIMING_TEXT if basis == "value_change" else REPORT_TIMING_TEXT
            if len(reading.members) > 1:
                timing_text = {key: text.replace("the four readings", "the readings").replace(" four ", " ")
                               for key, text in timing_text.items()}
            if timing in ("misaligned", "delayed"):
                room_gaps.append(SourceGap(timing_text[timing].rstrip("."), "alignment",
                                           alignment="bridge" if timing == "delayed" else "timing"))
        if not (room_gaps or out_gaps):
            direction, detail = compare(pair, outdoor)
            if direction is None:
                room_gaps.append(SourceGap(detail.rstrip("."), "alignment", alignment="timing"))
        if timing_basis == "mixed" and out_gaps:
            grouped_rooms.setdefault(("Outdoor", tuple(out_gaps)), []).append(room.label)
        if room_gaps:
            grouped_rooms.setdefault(("Indoor", tuple(room_gaps)), []).append(room.label)
        gaps = [*out_gaps, *room_gaps]
        cause = gaps[0].cause if gaps else None
        location = "Outdoor" if out_gaps else "Indoor"
        qualified_indoor = pair if not indoor_gaps and (not room.combined or reading.members) else None
        readings = [pair.temperature.value, pair.humidity.value] if qualified_indoor else None
        status = "incomplete"
        evidence = " ".join(part for part in (gap_detail("Outdoor", out_gaps),
                                               gap_detail(room.label, room_gaps)) if part)
        comparison = "A moisture estimate needs a qualified indoor and outdoor comparison."
        equivalent_range = None
        saturation_note = None
        airing = evidence or comparison
        airing_note = None
        temperature_risk = None
        temperature_hold = False
        held_side = None
        openings = (room_openings or {}).get(key, ())
        open_here = key in (open_locations or ()) or any(o["position"] == "open_confirmed" for o in openings)
        if direction:
            need, impact, equivalent = humidity_path(pair, outdoor, rh_band, direction)
            status = {"toward": "conditional", "past": "conditional", "away": "adverse",
                      "steady": "steady", "uncertain": "uncertain"}[impact]
            # Schema 1 cards expect two endpoints. A point estimate has equal endpoints.
            estimate_rh = min(100, displayed_rh(equivalent))
            equivalent_range = [estimate_rh, estimate_rh]
            if equivalent >= 100:
                saturation_note = "At saturation. Condensation possible."
            elif estimate_rh == 100:
                saturation_note = "Just below saturation"
            estimate = incoming_estimate(pair, equivalent)
            comparison = (estimate + " if it exchanges no moisture as its temperature changes. "
                          "The resulting room humidity depends on how much air mixes.")
            house_estimates.append(f"{room.label} · {estimate}.")
            airing = airing_effect(need, impact)
            airing_note = room_airing_note(status, direction, need)
            # A confirmed moisture alert has its own room-specific drying advice below.
            temperature_risk = outdoor_temperature_risk(
                pair.temperature.exact_celsius, outdoor.temperature.exact_celsius, temperature_band)
            temperature_hold = not room_gate and status == "conditional" and temperature_risk is not None
            if temperature_hold:
                gap = temperature_hold_gap(temperature_risk, pair.humidity.value, rh_band[1],
                                           opening_in_use=open_here and temperature_band is not None)
                if abs(pair.temperature.exact_celsius - outdoor.temperature.exact_celsius) > gap:
                    temperature_holds[temperature_risk, gap] += 1
                    held_side = temperature_risk if temperature_band else None
                    status = "adverse" if temperature_band else "uncertain"
                    airing_note = f"Outdoor air is too {temperature_risk}" if temperature_band else "Temperature target unavailable"
                    airing = temperature_hold_text(temperature_risk, temperature_band, gap)
                else:
                    airing_note = "Watch room temperature"
                    airing += " The room is already cool. Keep an eye on its temperature while venting."
            moisture = {"lower": "Outdoor air contains less water vapour than this room.",
                        "higher": "Outdoor air contains more water vapour than this room.",
                        "overlap": "Indoor and outdoor moisture levels are similar."}[direction]
            evidence = moisture + " This estimate uses the reported temperature and humidity."
        if timing:
            evidence = timing_text[timing] + " " + evidence
        origin_members = origins.intersection(room.members) or (corrective_members or {}).get(key, set())
        missing_alert_origin = not origin_members.issubset(reading.members)
        confirmed_origin = key in alert_rooms and (not room.combined or key in (corrective_members or {}))
        helps_alert = confirmed_origin and not missing_alert_origin and direction == "lower" and status == "conditional"
        temperature_caution = airing_temperature_caution(pair, outdoor, temperature_band) if direction else ""
        if helps_alert:
            caution = " Keeping a window open could take humidity below target." if impact == "past" else ""
            near_limit = temperature_band and temperature_risk
            if temperature_caution:
                caution += " " + temperature_caution
            elif near_limit:
                caution += " This could cool the room." if temperature_risk == "cold" else " This could warm the room above target."
            recheck = "temperature and humidity" if near_limit else "humidity"
            action, instruction = _alert_opening_action(display_names[key], openings, open_here)
            check = "Check outdoor conditions." if open_here else "Check outdoor air quality and opening conditions first."
            corrective.append({"key": key, "room": room.label, "action": action,
                               "text": f"{instruction} in {room.label} during this alert. "
                                       f"{check}{caution} Recheck {recheck} after venting."})
        if (response_samples is not None and direction and status == "conditional"
                and temperature_risk is None and (not room_gate or decision_pending)):
            response_samples[key] = Evidence.from_pairs(pair, outdoor, impact == "past", reading.members)
        thermal = thermal_context(qualified_indoor, outdoor if direction else None, temperature_band)
        if qualified_indoor and temperature_band:
            thermal += " Warming and cooling estimates assume unchanged water vapour. Air conditioning can also remove moisture."
        caption, source = CAPTIONS[room_gate or status], "Ventilation guidance · Indoor and outdoor moisture"
        if temperature_hold and not temperature_band:
            caption = airing_note
        if room_gate == "alert":
            if helps_alert:
                airing_note = "Opening in use · Recheck humidity" if open_here else "Venting briefly may help"
            elif cause:
                airing_note = room_gap_note(location, out_gaps or room_gaps)
            elif missing_alert_origin:
                airing_note = "The current comparison does not cover the area with the alert"
            elif key in affected or key in alert_rooms:
                airing_note = ("Humidity on target · No drying advised" if need == "in" else
                               "Venting is unlikely to help this alert")
            else:
                airing_note = "No confirmed venting benefit for this alert"
        elif room_gate:
            airing_note = CAPTIONS[room_gate]
        elif cause:
            airing_note = room_gap_note(location, out_gaps or room_gaps)
            caption, source = gap_heading(location, out_gaps or room_gaps)
            if not out_gaps:
                source += " · " + room.label
        if temperature_caution and not temperature_hold and (not room_gate or helps_alert):
            airing_note += ". " + temperature_caution
            airing += " " + temperature_caution
        options, option_summary, outcomes, effect = room_options(
            qualified_indoor, rh_band, temperature_band, airing, TEXT[room_gate] if room_gate else None
        )
        thermal_outcome = None
        if (held_side == "cold" and need == "high"
                and abs(pair.temperature.exact_celsius - Fraction(str(temperature_band[0]))) <= Fraction("0.4")):
            thermal_outcome = outcomes.get("warming")
        elif (held_side == "hot" and need == "low"
              and abs(pair.temperature.exact_celsius - Fraction(str(temperature_band[1]))) <= Fraction("0.3")):
            thermal_outcome = outcomes.get("cooling")
        room_reason = TEXT[room_gate or status]
        if not room_gate and cause:
            room_reason = evidence + " " + gap_action[cause]
        elif temperature_hold:
            room_reason = airing
        reading_source = None
        if reading.members and direction and len(reading.members) < len(room.members):
            reading_source = ", ".join(room.members[member].label for member in reading.members)
            scope_note = f"Based on temperature and humidity from {reading_source}."
            evidence = scope_note + " " + evidence
            room_reason += " " + scope_note
            house_estimates[-1] += " " + scope_note
        clock_notes = timing_details(basis, now, display_names[key], (pair, room_gaps), (outdoor, out_gaps)) if gaps else []
        gap = None
        if gaps and not gate:
            if out_gaps:
                gap = comparison_gap(out_gaps, "outdoor", basis)
            elif not indoor_gaps:
                gap = comparison_gap(room_gaps, "comparison", basis)
            elif not room.combined:
                # Failed members of a combined room can have different clocks.
                gap = comparison_gap(indoor_gaps, "indoor", basis)
        results.append({
            "timing_basis": basis, "outdoor_qualified": not out_gaps,
            # A different clock may leave the house station unavailable. Bind
            # the temperature used for precautions to this qualified comparison.
            **({"comparison_outdoor_temperature": outdoor.temperature.value}
               if timing_basis == "mixed" and direction else {}),
            **({"reading_gap": gap} if gap else {}),
            **({"change_timing" if basis == "value_change" else "report_timing": timing} if timing else {}),
            "key": key, "room": room.label, "direction": direction, "indoor": readings,
            "display_name": display_names[key],
            **({"reading_source": reading_source} if reading_source else {}),
            "airing_note": airing_note,
            **({"alert_scope": "other_room" if other_alert_room else "affected_room"} if affected else {}),
            **({"humidity_position": need} if direction else {}),
            **({"temperature_hold": held_side} if held_side else {}),
            **({"thermal_outcome": thermal_outcome} if thermal_outcome in ("fit", "closer") else {}),
            **({"temperature_effect": effect} if effect and not gate else {}),
            **({"partial_indoor": True} if effect and not gate and reading.members
               and len(reading.members) < len(room.members) else {}),
            **({"temperature_target_needed": True} if temperature_hold and not temperature_band else {}),
            **({"timing_details": clock_notes} if clock_notes else {}),
            "status": "priority" if room_gate in ("alert", "user_paused") else room_gate or status, "cause": room_gate or cause,
            "caption": caption, "source": source,
            "reason": room_reason,
            "evidence": evidence, "observed_indoor": reading.observed,
            "equivalent": equivalent_range, "comparison": comparison, "thermal": thermal,
            **({"saturation_note": saturation_note} if saturation_note else {}),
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
    alignment = None
    primary_gap = None
    source = "Ventilation guidance · Indoor and outdoor moisture"
    outdoor, station_gaps, _ = stations[station_basis]
    out_gaps = [] if timing_basis == "mixed" else station_gaps
    if not gate and not whole:
        summaries = [gap_detail("Outdoor", out_gaps)] if out_gaps else []
        side, first = ("Outdoor", tuple(out_gaps)) if out_gaps else next(iter(grouped_rooms), ("Indoor", ()))
        for (group_side, problems), labels in grouped_rooms.items():
            location = ", ".join(labels)
            if len(labels) == len(selected) and len(labels) > 1:
                location = f"All {len(labels)} included rooms ({location})"
            if group_side == "Outdoor":
                location = "Outdoor for " + location
            summaries.append(gap_detail(location, problems))
        if first:
            cause = first[0].cause
            if out_gaps:
                primary_gap = comparison_gap(out_gaps, "outdoor", station_basis)
            else:
                # Grouping follows evaluation order, including per-room outdoor clocks.
                failed = next(row for row in results if row["status"] == "incomplete")
                primary_gap = failed.get("reading_gap")
            if cause == "alignment":
                alignment = first[0].alignment
            location = side
            caption, source = gap_heading(location, first)
            face_headline = GAP_HEADLINES[cause]
            measurement = gap_measurement(first).replace(" and ", " & ")
            face_detail = f"{location} {measurement}"
            if not out_gaps:
                labels = grouped_rooms[(side, first)]
                scope = ", ".join(labels) if len(labels) < 3 else f"{len(labels)} affected rooms"
                source += " · " + scope
            causes = dict.fromkeys(gap.cause for problems in (out_gaps, *(gaps for _, gaps in grouped_rooms)) for gap in problems)
            actions = TIMING_ACTIONS.get(timing_basis, GAP_ACTION)
            summaries.extend(actions[item] for item in causes)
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
                face_headline, face_detail = "Set up window advice", "Choose indoor sensors"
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
        directions = {row["direction"] for row in results}
        reason = {
            frozenset({"lower"}): "Outdoor air holds less moisture than the air in each room. Whether that helps depends on the room’s humidity.",
            frozenset({"higher"}): "Outdoor air holds more moisture than the air in each room. Whether that helps depends on the room’s humidity.",
        }.get(frozenset(directions), "The moisture difference depends on the room.")
    if not gate and whole and temperature_holds:
        all_held = sum(temperature_holds.values()) == len(results)
        if all_held and not temperature_band:
            caption = "Temperature target unavailable"
            face_headline, face_detail = "Check temperature target", "Indoor comfort range needed"
            reason = "HI needs the indoor temperature target to assess how venting could warm or cool each room."
        elif all_held and len({side for side, gap in temperature_holds}) == 1:
            side, gap = next(iter(temperature_holds))
            face_detail = "Colder outdoor air" if side == "cold" else "Warmer outdoor air"
            if len(temperature_holds) == 1:
                reason = temperature_hold_text(side, temperature_band, gap, whole_house=True)
            else:
                reason = ("Each room is near or below its minimum temperature. "
                          "Colder outdoor air could cool every room further.")
        else:
            face_detail = "Check room conditions"
            reason = "Window advice varies with room temperature and humidity. Check each room’s advice."
    house_note = reason
    house_caption = None
    if status == "incomplete" and results and qualified < len(results):
        if qualified:
            house_caption = f"{qualified} of {len(results)} rooms ready"
            house_note = "You can use the advice for rooms with current, comparable readings."
        elif out_gaps:
            house_note = room_gap_note("Outdoor", out_gaps) + "."
        else:
            house_note = "HI is waiting for readings it can compare with outdoors."
    elif status == "conditional":
        house_note = "Outdoor air could bring humidity closer to target. Check air quality and rain before opening windows."
    if whole:
        comparison = (" ".join(house_estimates)
                      + " These estimates are for incoming air at each room's temperature. Final room humidity depends on mixing.")
    else:
        comparison = (f"{qualified} of {len(rooms)} configured rooms have a qualified indoor and outdoor comparison. "
                      "A house estimate needs representative coverage in every room.")
    alert_airing = None
    if corrective:
        summary = (corrective[0]["text"] if len(corrective) == 1 else
                   f"Venting briefly may help {len(corrective)} affected rooms. Choose a room for details. "
                   "Check outdoor air quality and opening conditions first.")
        detail = corrective[0]["action"]
        if len(corrective) == 2:
            detail += f" · Also check {display_names[corrective[1]['key']]}"
        elif len(corrective) > 2:
            detail += f" · Also check {len(corrective) - 1} other rooms"
        alert_airing = {"rooms": corrective, "text": summary, "detail": detail}
    if timing_basis == "ha_report":
        reason += " HI checks verified measurement reports when a physical sample time is missing."
    elif timing_basis == "value_change":
        reason += " Based on value changes observed by Home Assistant."
    elif timing_basis == "mixed":
        reason += " Timing varies by room. Select a room to see which clock it uses."
    pair_label = {"physical_sample": "samples", "ha_report": "measurement reports", "value_change": "value changes"}[station_basis]
    return {
        "timing_basis": timing_basis,
        "alert_airing": alert_airing,
        # Saved schema-1 cards recognise priority as a veto on room options.
        "status": "priority" if status in ("alert", "user_paused") else status, "cause": cause,
        **({"alignment_issue": alignment} if alignment else {}),
        **({"reading_gap": primary_gap} if primary_gap else {}),
        # Keep this independent of the first reading gap. Both can apply after startup.
        **({"outdoor_coverage_unconfirmed": True} if status == "incomplete" and not representative else {}),
        "caption": caption, "source": source, "reason": reason, "house_note": house_note,
        **({"house_caption": house_caption} if house_caption else {}),
        "face_headline": face_headline, "face_detail": face_detail,
        "temperature_band": temperature_band, "observed_outdoor": observed_outdoor,
        "outdoor_evidence": ("Based on reports received by Home Assistant. " if station_basis == "ha_report" else "") +
                            (gap_detail("Outdoor", station_gaps) if station_gaps else
                             f"The outdoor temperature and humidity have aligned {pair_label}."),
        "comparison": comparison,
        "target_band": [profile.low, profile.high],
        "target": f"{profile.label} · {profile.low:g}–{profile.high:g}% RH",
        "outdoor": [outdoor.temperature.value, outdoor.humidity.value] if outdoor and not station_gaps else None,
        "configured_rooms": len(rooms), "included_rooms": len(selected), "qualified_rooms": qualified,
        "rooms": results, "whole_house_qualified": whole,
    }, min(deadlines, default=None)
