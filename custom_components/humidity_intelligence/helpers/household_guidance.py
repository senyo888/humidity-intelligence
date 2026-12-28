"""Window guidance from a current HI publication, narrowed to the permitted scope."""

import hashlib
import json
import math
import re
from dataclasses import dataclass, replace

from ..outdoor.physics import MAX_AGE, MAX_SPREAD
from .conversation import (
    CHECK,
    CHOICE_LABELS,
    coverage_note,
    group_sizes,
    mixed_answer,
    room_comparison,
    room_label,
    unique_groups,
    window_facts,
)


@dataclass(frozen=True)
class Reply:
    status: str
    reason: str
    answer: str


@dataclass(frozen=True)
class Summary(Reply):
    facts: dict


def yes(code, text):
    return Reply("answered", code, text)


DENIED = Reply("denied", "access", "I can’t share that information here.")
GAP = Reply(
    "unavailable",
    "insufficient",
    "HI doesn’t have enough verified information to advise on the windows.",
)
EXPIRED = Reply("unavailable", "expired", "This result is out of date. Please ask again.")
STALE = Reply(
    "unavailable", "stale_input", "HI can’t advise on the windows because a reading is out of date."
)
CHANGED = Reply("unavailable", "changed", "The situation has changed. Please ask again.")
ROOMS = " Check the advice for each room."
_NO_ROOM = Reply(
    "unavailable", "room_unavailable",
    "I can’t match that to a shared room. Can you give me its full name? "
    "HI’s Room names in explanations setting controls which rooms I can check.",
)


_READING_GAPS = {
    "unavailable": "A reading is unavailable.",
    "invalid": "A reading failed its checks.",
    "alignment": "The readings don’t line up in time or location.",
    "metadata": "HI needs more information about when or where a reading was taken.",
    "identity": "A sensor’s identity needs to be confirmed.",
    "mapping": "The sensor setup is incomplete.",
}
_EXPOSURE = "HI needs confirmation that the outdoor readings reflect the air coming into every room."


_ALIGNMENT = {
    "timing": (
        "The readings are too far apart in time.",
        f"HI needs the indoor and outdoor readings within {MAX_SPREAD // 60} minutes of each other.",
    ),
    "bridge": (
        "The bridge received the readings too far apart.",
        f"HI needs the bridge reports within {MAX_SPREAD // 60} minutes of each other.",
    ),
    "future": (
        "A reading has a time in the future.",
        "Check the source clock and wait for a fresh comparison.",
    ),
    "exposure": (
        "A temperature and humidity pair has different recorded locations.",
        "Check that each pair measures the same air and that its locations match.",
    ),
}

_CLOCKS = {
    "ha_report": (
        "HI checks verified reports. A new matching report can count even if the value is unchanged. "
        "A cached value alone cannot refresh it."
    ),
    "value_change": (
        "HI is timing numeric changes. Seeing the same value again doesn’t refresh that time. "
        "A new verified report can count when HI has matching reports for the full comparison."
    ),
}
_POSITIONS = {"conditional", "adverse", "steady", "uncertain"}


def _gap_code(row):
    """Rebuild only a coherent, bounded evaluator code. No display fields or timestamps."""
    gap = row.get("reading_gap")
    if not isinstance(gap, dict) or row.get("status") != "incomplete" or row.get("direction") is not None:
        return None
    side, channel = gap.get("side"), gap.get("channel")
    cause, issue, basis = gap.get("cause"), gap.get("issue"), gap.get("timing_basis")
    if (cause != row.get("cause") or side not in ("indoor", "outdoor", "comparison")
            or row.get("outdoor_qualified") is not (side != "outdoor")
            or basis != row.get("timing_basis") or basis not in ("physical_sample", "ha_report", "value_change")):
        return None
    if side == "comparison":
        if channel is not None or cause != "alignment" or issue not in ("timing", "bridge"):
            return None
    elif channel not in ("temperature", "humidity", "both"):
        return None
    if cause == "alignment":
        if (not isinstance(issue, str) or issue not in _ALIGNMENT or issue == "bridge" and basis != "ha_report"
                or side != "comparison" and issue != "future" and channel != "both"):
            return None
    elif cause == "metadata":
        if issue not in ("time", "location"):
            return None
    elif cause not in ("stale", "invalid", "unavailable", "identity", "mapping") or issue is not None:
        return None
    return {"side": side, "cause": cause, "timing_basis": basis,
            **({"channel": channel} if channel else {}), **({"issue": issue} if issue else {})}


def _gap_answer(code, *, room, detail, unconfirmed, partial, structured, shortlist=None, intent=None):
    cause, side, basis = code["cause"], code["side"], code["timing_basis"]
    issue, channel = code.get("issue"), code.get("channel")
    kind = "temperature and humidity" if channel == "both" else channel
    location = f" in the {room}" if room and side == "indoor" else ""
    if room and not location:
        location = f" for the {room} comparison"
    readings = "indoor and outdoor readings" if side == "comparison" else f"{side} {kind}"
    subject = f"the {readings}{location}"
    lead = f"The {readings}{location}"
    verb = "are" if channel == "both" else "is"
    if cause == "alignment":
        problem = {
            "timing": f"{lead} are too far apart in time.",
            "bridge": f"The bridge received {subject} too far apart in time.",
            "future": f"{lead} {'have' if channel == 'both' else 'has'} a time in the future.",
            "exposure": f"{lead} have different recorded locations.",
        }[issue]
        step = _ALIGNMENT[issue][1]
    elif cause == "stale":
        problem = f"{lead} {verb} out of date."
        if detail == "conditions":
            fresh = "fresh temperature and humidity readings" if channel == "both" else f"a fresh {kind} reading"
            source = f"from the {room}" if side == "indoor" and room else f"{side}s"
            current = "ones are" if channel == "both" else "one is"
            problem = (f"HI needs {fresh} {source}{location if side == 'outdoor' else ''} "
                       f"because the current {current} out of date.")
        step = (f"All readings must be no more than {MAX_AGE // 60} minutes old "
                f"and within {MAX_SPREAD // 60} minutes of one another.")
    elif cause == "metadata":
        problem = f"HI can’t verify the {'location' if issue == 'location' else 'timing'} of {subject}."
        step = ("Each temperature and humidity pair must measure the same air." if issue == "location"
                else "HI needs timing evidence for all four readings.")
    else:
        problem = f"HI can’t use {subject}. " + _READING_GAPS[cause]
        step = "HI needs a complete, verified comparison."
    hold = "HI can’t advise on airing yet."
    if intent == "benefit":
        hold = "HI needs a valid comparison of indoor and outdoor air before it can suggest opening a window."
    elif intent == "closing":
        hold = "HI can’t tell whether closing a window would improve humidity."
    text = f"{problem} {step if detail else hold}"
    if shortlist:
        if not detail:
            text = f"{problem} HI can’t advise for the whole house. {shortlist}"
        elif cause == "metadata" and issue == "time":
            text = f"{problem} It needs verified times for all four readings before it can advise for the whole house."
        else:
            text += " HI can’t advise for the whole house yet."
    if detail and basis in _CLOCKS and (cause == "stale" or issue in ("timing", "bridge", "time")):
        text += " " + _CLOCKS[basis]
    if detail and shortlist:
        text += " " + shortlist
    if partial and not shortlist:
        text += " HI can still compare some rooms separately."
    if unconfirmed:
        text += " " + _EXPOSURE
    reason = "stale_input" if cause == "stale" else cause
    if structured:
        facts = {"reading_gap": code}
        if room:
            facts["room"] = room
        if partial:
            facts["partial"] = True
        if unconfirmed:
            facts["outdoor_coverage_unconfirmed"] = True
        return Summary("unavailable", reason, text, facts)
    return Reply("unavailable", reason, text)


def _incomplete(cause, facts, attrs, *, detail):
    """Keep the primary gap and any separate outdoor limitation from this publication."""
    unconfirmed = facts.get("outdoor_coverage_unconfirmed") is True
    if cause == "coverage":
        if unconfirmed:
            return Reply(
                "unavailable",
                "outdoor_unconfirmed",
                "Whole-house window advice is unavailable. "
                + _EXPOSURE
                + " Check any available room advice.",
            )
        return Reply(
            "unavailable",
            "coverage",
            "HI can’t advise on windows for the whole house because coverage is incomplete.",
        )
    value_change = cause == "metadata" and attrs.get("timing_basis") == "value_change"
    if cause == "alignment" and (issue := facts.get("alignment_issue")) in _ALIGNMENT:
        reason, step = _ALIGNMENT[issue]
        text = f"HI can’t advise on airing yet. {reason}"
        if detail:
            text += " " + step
        return Reply("unavailable", cause, text + (" " + _EXPOSURE if unconfirmed else ""))
    if cause == "stale":
        reply = STALE
    elif cause in _READING_GAPS:
        gap = _READING_GAPS[cause]
        if value_change:
            gap = "HI needs recent changes in readings from sensors with known locations."
        reply = Reply("unavailable", cause, "HI can’t advise on windows yet. " + gap)
    else:
        return GAP
    text = reply.answer
    if detail:
        text = _FOLLOW_UP_GAPS.get("value_change" if value_change else cause, text)
    return Reply(reply.status, reply.reason, text + (" " + _EXPOSURE if unconfirmed else ""))


_FOLLOW_UP_GAPS = {
    "value_change": (
        "Before HI can advise on airing, it needs recent changes in indoor and outdoor readings "
        "from known locations. An unchanged reading may be too old to compare."
    ),
    "metadata": "HI needs the time and location of the readings before it can compare indoor and outdoor air.",
    "alignment": (
        "HI can’t tell whether timing or location blocked the window comparison. "
        "It needs readings close together in time, with each pair measuring the same air."
    ),
    "stale": "A reading is out of date. HI needs a fresh indoor and outdoor comparison before it can advise on airing.",
    "unavailable": "A reading is unavailable. HI needs indoor and outdoor readings before it can advise on airing.",
}


def _precautions(rows, attrs, past):
    conditional = [r for r in rows if r["status"] == "conditional"]
    caveat = CHECK if conditional else ""
    if conditional:
        # Observations are bound to this publication. No reconstruction from
        # rounded graph points. Unknown overshoot retains conservative wording.
        if any(past.get(r["key"]) is True for r in conditional):
            caveat = " Humidity could go past the target, so recheck it while airing." + caveat
        elif any(past.get(r["key"]) is not False for r in conditional):
            caveat = (
                " Recheck humidity while airing. I can’t tell if it would go past the target." + caveat
            )
    if conditional and attrs["temperature_band"] is not None:
        low, high = attrs["temperature_band"]
        pairs = [(r["indoor"][0], r["comparison_outdoor_temperature"]
                  if "comparison_outdoor_temperature" in r else attrs["outdoor"][0]) for r in conditional]
        if any(outside < inside <= low for inside, outside in pairs):
            caveat += " A room at or below its temperature target could cool further."
        elif any(outside < inside <= low + 0.5 for inside, outside in pairs):
            caveat += " Watch the room temperature while airing."
        if any(outside > inside >= high for inside, outside in pairs):
            caveat += " A room at or above its temperature target could warm further."
    if any("saturation_note" in r for r in rows):
        caveat += " Check the condensation risk in the room guidance."
    return caveat


def group_references(summary, attrs, past):
    """Chat-local comparisons only. No source keys, names or digests in the tool result."""
    facts = summary.facts
    counts = facts["room_counts"]
    unique = unique_groups(facts)
    shared = {name for group in facts["comparisons"] for name in group.get("rooms", ())}
    members = {}
    # Only two distinct, unambiguous singleton advice groups can be offered.
    # A spoken subgroup of a larger set must never be mistaken for a choice.
    pair = list(counts.values()).count(1) == 2 and group_sizes(facts)[1] == 2
    comparison = []
    for row in attrs["rooms"]:
        key = row["key"]
        size = counts[row["status"]]
        if not isinstance(key, str) or not key:
            return {}, None
        if not pair and size not in unique:
            continue
        item = room_comparison(row, past, lambda rows: _precautions(rows, attrs, past))
        # Bind the current reason and every caution to its own room, even
        # when two rooms exchange roles without changing the overall totals.
        member = [key, row.get("display_name"), room_label(row) in shared, item]
        key_data = json.dumps(member, sort_keys=True)
        if pair:
            comparison.append(key_data)
        if size in unique:
            members.setdefault(size, []).append(key_data)

    def digest(rows):
        return hashlib.sha256(json.dumps(sorted(rows)).encode()).digest()

    references = {size: digest(rows) for size, rows in members.items() if len(rows) == size}
    return references, digest(comparison) if pair else None


def _consistent_rooms(attrs):
    rows = attrs["rooms"]
    included, configured, qualified = (attrs.get(k) for k in ("included_rooms", "configured_rooms", "qualified_rooms"))
    return (rows and all(type(n) is int for n in (included, configured, qualified))
            and 0 <= qualified <= included == len(rows) <= configured
            and all(isinstance(r.get("key"), str) and r["key"] for r in rows)
            and len({r["key"] for r in rows}) == included
            and all(r["status"] in _POSITIONS or r["status"] == "incomplete" for r in rows)
            and sum(r["status"] in _POSITIONS for r in rows) == qualified)


def _independent_comparison(row, attrs):
    return (row.get("outdoor_qualified") is True and row.get("indoor")
            and row.get("timing_basis") in ("physical_sample", "ha_report", "value_change")
            and attrs.get("timing_basis") in ("mixed", row["timing_basis"])
            and (attrs["timing_basis"] != "mixed" or "comparison_outdoor_temperature" in row))


def _partial(facts, attrs, past, approved, room, detail, structured):
    """Keep the first house limitation separate from the requested room's own result."""
    rows = attrs["rooms"]
    cause = facts["why"]
    unconfirmed = facts.get("outdoor_coverage_unconfirmed") is True
    qualified = attrs.get("qualified_rooms")
    if not _consistent_rooms(attrs):
        return None
    if room and room in approved:
        row, = (r for r in rows if room_label(r) == room)
        if row["status"] != "incomplete":
            # A failed combined room can lack a single cause/channel. It
            # cannot supply or invalidate a separate room's comparison.
            if not _independent_comparison(row, attrs):
                return GAP
            answer = _qualified(row["status"], [row], attrs, past, approved)
            if not isinstance(answer, Summary):
                return GAP
            note = " Whole-house coverage is incomplete." + (" " + _EXPOSURE if unconfirmed else "")
            return replace(answer, facts={**answer.facts, "coverage_notice": note})
    failed = next((r for r in rows if r["status"] == "incomplete"), None)
    primary = _gap_code(failed) if failed else None
    if failed and (not room or room_label(failed) == room or room not in approved) and (
                   not primary or primary != attrs.get("reading_gap") or primary["cause"] != cause
                   or primary["timing_basis"] != attrs.get("timing_basis") and attrs.get("timing_basis") != "mixed"
                   or cause == "alignment" and primary["issue"] != facts.get("alignment_issue")):
        return None
    if not failed and (cause not in ("coverage", "unavailable") or "reading_gap" in attrs):
        return None
    partial = qualified > 0 and room is None
    if room:
        if room not in approved:
            # A station-wide gap still supports the legacy anonymous fallback.
            if primary and primary["side"] == "outdoor" and attrs.get("timing_basis") != "mixed":
                return None
            return _NO_ROOM
        code = _gap_code(row)
        if not code or attrs.get("timing_basis") not in ("mixed", code["timing_basis"]):
            return GAP
    else:
        if not primary:
            return None
        code = primary
        if (code["side"] != "outdoor" or attrs["timing_basis"] == "mixed") and room_label(failed) in approved:
            room = room_label(failed)
    shortlist = None
    closing_conditions = detail == "closing_conditions"
    if closing_conditions:
        detail = "conditions"
    if partial and (detail in {"benefit", "closing"} or closing_conditions) and not unconfirmed:
        # Keep the house hold. A room can independently support an airing
        # benefit or a reason to hold off, never a reported window position.
        status = "conditional" if detail == "benefit" else "adverse"
        candidates = [r for r in rows if r["status"] == status]
        if candidates and all(_independent_comparison(r, attrs) for r in candidates):
            result = _qualified(status, candidates, attrs, past, approved)
            if isinstance(result, Summary):
                groups = result.facts["comparisons"]
                if closing_conditions:
                    shortlist = _temperature_changes(groups, result.facts["precautions"])
                elif detail == "closing":
                    shortlist = _closing_context(groups)
                else:
                    names = [name for group in groups for name in group.get("rooms", ())]
                    shortlist = (f"Airing could help in {_places(names, len(candidates))}."
                                 + coverage_note(groups) + " " + result.facts["precautions"])
    if partial and detail == "closing" and not shortlist:
        shortlist = "HI can’t tell whether closing a window would improve humidity."
    # A named room with a gap or a house with no qualified rooms has no
    # shortlist. The requested action only changes how we explain the hold.
    intent = detail if detail in {"benefit", "closing"} else None
    return _gap_answer(code, room=room, detail=False if intent else detail, unconfirmed=unconfirmed,
                       partial=partial, structured=structured, shortlist=shortlist,
                       intent=None if partial else intent)


@dataclass(frozen=True)
class TemperatureFocus:
    """Indoor RH projections use the same publication and grants as airing."""

    explain: bool = False
    only_on_gap: bool = False


_EFFECTS = {
    "warming_fit": "Warming {where} could bring relative humidity down into range.",
    "warming_closer": "Warming {where} could lower relative humidity towards target.",
    "warming_crossing": "Warming {where} could bring humidity closer but leave it below target.",
    "cooling_fit": "Cooling {where} could bring relative humidity up into range.",
    "cooling_closer": "Cooling {where} could raise relative humidity towards target.",
    "cooling_crossing": "Cooling {where} could bring humidity closer but leave it above target.",
    "in_range": "Humidity is already on target in {where}.",
    "no_improvement": "HI found no temperature change within the comfort range that would improve humidity in {where}.",
}


def _places(names, count):
    places = [f"the {name}" for name in names]
    if count > len(names):
        other = " other" if names else ""
        n = count - len(names)
        places.append(f"{n}{other} room" + ("s" if n != 1 else ""))
    return " and ".join((", ".join(places[:-1]), places[-1])) if len(places) > 1 else places[0]


def _temperature_effect(attrs, approved, room, focus):
    """Only project HI's classified results. Never parse card prose or estimate from raw readings."""
    if not _consistent_rooms(attrs):
        return GAP
    if room and room not in approved:
        return _NO_ROOM
    rows = [r for r in attrs["rooms"] if not room or room_label(r) == room]
    if not attrs.get("temperature_band"):
        return Reply("unavailable", "temperature_target", "HI needs an indoor temperature target for this estimate.")
    groups = {}
    for row in rows:
        effect = row.get("temperature_effect")
        if room and (row.get("partial_indoor") or row.get("reading_source")):
            if focus.explain:
                return Reply("unavailable", "indoor_readings",
                             f"HI could use readings from only part of the {room}. Humidity can vary across the area, "
                             "so HI needs temperature and humidity from each part at about the same time.")
            return Reply("unavailable", "indoor_readings",
                         f"Only part of the {room} has usable readings. "
                         "HI needs matched temperature and humidity readings from each part to estimate the effect.")
        if not effect or row.get("partial_indoor") or row.get("reading_source"):
            continue
        if (effect not in _EFFECTS or not row.get("indoor")
                or row.get("timing_basis") not in ("physical_sample", "ha_report", "value_change")
                or attrs.get("timing_basis") not in ("mixed", row["timing_basis"])):
            return GAP
        if row["status"] == "incomplete":
            # The outdoor pair or the timing *between* the pairs can
            # fail without invalidating an independent indoor estimate.
            gap = _gap_code(row)
            if not gap or gap["side"] not in {"comparison", "outdoor"}:
                continue
        else:
            position = row.get("humidity_position")
            if (row.get("cause") or "reading_gap" in row or position not in ("in", "high", "low")
                    or (effect == "in_range") != (position == "in")
                    or effect.startswith("warming_") and position != "high"
                    or effect.startswith("cooling_") and position != "low"):
                return GAP
        group = groups.setdefault(effect, {"count": 0, "rooms": []})
        group["count"] += 1
        if (name := room_label(row)) in approved:
            group["rooms"].append(name)
    checked = sum(group["count"] for group in groups.values())
    if not checked:
        where = f" in the {room}" if room else ""
        if focus.explain:
            return Reply("unavailable", "indoor_readings",
                         f"Relative humidity depends on temperature. To estimate how it would change{where}, "
                         "HI needs temperature and humidity readings from the same air, "
                         f"no more than {MAX_AGE // 60} minutes old and within {MAX_SPREAD // 60} minutes of each other.")
        return Reply("unavailable", "indoor_readings",
                     f"HI needs a current, matched indoor temperature and humidity pair{where} to estimate that.")

    lines = [_EFFECTS[effect].format(where=_places(groups[effect]["rooms"], groups[effect]["count"]))
             for effect in _EFFECTS if effect in groups]
    facts = {"focus": "temperature_effect", "effects": groups, "checked": checked}
    if room:
        facts["room"] = room
    elif checked < attrs["configured_rooms"]:
        facts["partial"] = True
        lines.append(f"HI could assess {checked} of {attrs['configured_rooms']} configured rooms.")
    if any(code.startswith(("warming_", "cooling_")) for code in groups) or focus.explain:
        if focus.explain:
            notice = ("For the same amount of water vapour, warmer air has lower relative humidity "
                      "and cooler air has higher relative humidity. HI only compares temperatures in your comfort range.")
        else:
            notice = "That assumes a temperature within your comfort range and no change in water vapour."
        if focus.explain or any(code.startswith("cooling_") for code in groups):
            notice += " Air conditioning can also remove moisture."
        facts["notice"] = notice
        lines.append(notice)
    return Summary("answered", "temperature_effect", " ".join(lines), facts)


def guidance(facts, attrs, past, *, approved=(), detail=False, room=None, structured=False):
    """Use fixed codes of the same publication. No private quantities enter prose."""
    position, cause = facts["whole_house"], facts.get("why")
    paused = facts["paused"]
    routine = " Routine window advice is paused." if paused else " Routine window advice is on hold."
    if not facts["house_qualified"]:
        routine += " The window comparison is incomplete."
    if position == "co" and cause == "follow_co_alert":
        return yes(
            "co",
            "HI recorded a CO emergency. Follow the CO alert. This is not a current alarm check."
            + routine,
        )
    if cause == "check_moisture_alert":
        state = "paused" if paused else "on hold"
        text = f"HI recorded a moisture alert. Window advice is {state}. Check Current Air Control."
        if not facts["house_qualified"]:
            text += " The window comparison is incomplete."
        if facts.get("before_venting"):
            text += " Before airing, check outdoor air quality and rain exposure."
        return yes("moisture_alert", text)
    if position in {"manual", "user_paused", "priority"}:
        return yes(
            "paused" if paused else "hold",
            "HI has paused window advice."
            if paused
            else "HI has put routine window advice on hold. Check Current Air Control for the reason.",
        )
    if isinstance(detail, TemperatureFocus):
        if not detail.only_on_gap:
            return _temperature_effect(attrs, approved, room, detail)
        # A target list normally keeps the qualified airing comparisons.
        # When the house comparison fails, an independent indoor result
        # can still establish in-range humidity from this same publication.
        if position == "incomplete" and not room and not paused:
            indoor = _temperature_effect(attrs, approved, None, detail)
            if isinstance(indoor, Summary):
                return replace(indoor, facts={**indoor.facts, "airing_incomplete": True,
                                             "configured": attrs["configured_rooms"]})
            if indoor.reason == "indoor_readings":
                return Reply("unavailable", "indoor_readings",
                             "HI needs a current, complete indoor reading before it can list rooms on target.")
        detail = False
    if position == "incomplete":
        if result := _partial(facts, attrs, past, approved, room, detail, structured):
            return result
        return _incomplete(cause, facts, attrs, detail=detail)
    if not facts["house_qualified"] or paused:
        return GAP
    rows = attrs["rooms"]
    if not rows or len(rows) != attrs["qualified_rooms"] or len({r["key"] for r in rows}) != len(rows):
        return GAP
    if len(rows) != attrs["included_rooms"] or len(rows) != attrs["configured_rooms"]:
        return GAP
    return _qualified(position, rows, attrs, past, approved)


def _qualified(position, rows, attrs, past, approved):
    """Validate both complete house comparisons and independently qualified single rooms."""
    positions = {r["status"] for r in rows}
    if not positions <= _POSITIONS:
        return GAP
    if position != ("mixed" if len(positions) > 1 else next(iter(positions))):
        return GAP
    # Validate positions independently of wording. A favourable direction
    # must agree with the published need, even when the verdict was a hold.
    for r in rows:
        need, change = r.get("humidity_position"), r.get("direction")
        basis = r.get("timing_basis")
        if ("reading_gap" in r or r.get("cause") is not None or r.get("outdoor_qualified", True) is not True
                or basis == "ha_report" and r.get("report_timing") != "aligned"
                or basis == "value_change" and r.get("change_timing") != "aligned"):
            return GAP
        if "comparison_outdoor_temperature" in r:
            temp = r["comparison_outdoor_temperature"]
            if attrs.get("timing_basis") != "mixed" or type(temp) not in (float, int) or not math.isfinite(temp):
                return GAP
        if need not in {"high", "low", "in"} or change not in {"higher", "lower", "overlap"}:
            return GAP
        helpful = (need, change) in {("high", "lower"), ("low", "higher")}
        if r["status"] == "conditional" and (not helpful or r.get("temperature_hold")):
            return GAP
        if r["status"] == "adverse" and (
            change == "overlap" or helpful != bool(r.get("temperature_hold"))
        ):
            return GAP
        if r.get("temperature_hold") and (
            r["status"] != "adverse" or r["temperature_hold"] not in {"cold", "hot"}
        ):
            return GAP
        if r["status"] == "steady" and need != "in":
            return GAP
        if r.get("window_action") == "consider_closing" and r["status"] != "adverse":
            return GAP

    def precautions(selected):
        return _precautions(selected, attrs, past)

    caveat = precautions(rows)
    details = window_facts(rows, approved, caveat, past, precautions)
    for group in details["comparisons"]:
        group["explanation"] = _reason(group)

    def explain(code, text):
        # Mixed answers qualify each advice group separately.
        if code != "mixed" and (note := coverage_note(details["comparisons"])):
            text = text.removesuffix(ROOMS) + note
        return Summary("answered", code, text, details)

    if position == "mixed":
        return explain("mixed", mixed_answer(details["room_counts"], details["comparisons"]) + caveat)
    if position == "steady":
        return explain(
            "steady",
            "HI sees no need to air for humidity control. The reported humidity is in the target range."
            + caveat
            + ROOMS,
        )
    if position == "uncertain":
        if all(r.get("temperature_target_needed") is True and
               (r["humidity_position"], r["direction"]) in {("low", "higher"), ("high", "lower")}
               for r in rows):
            return explain("uncertain", _conditions(details["comparisons"][0]) + caveat + ROOMS)
        return GAP
    causes = {(r.get("temperature_hold"), r["direction"]) for r in rows}
    holds = {h for h, _ in causes}
    if not holds <= {None, "cold", "hot"} or any(d not in {"lower", "higher"} for _, d in causes):
        return GAP
    if position == "conditional" and holds != {None}:
        return GAP
    if any(r.get("temperature_target_needed") for r in rows):
        return GAP
    if position == "adverse" and holds in ({"cold"}, {"hot"}):
        side = next(iter(holds))
        return explain(side, "HI found it too " + side + " outside to recommend airing." + caveat + ROOMS)
    if len(causes) > 1 or len({r["humidity_position"] for r in rows}) > 1:
        prefix = (
            "Airing could help in different ways."
            if position == "conditional"
            else "HI advises holding off."
        )
        return explain("different_reasons", prefix + " The reasons differ by room." + ROOMS + caveat)
    if position == "adverse" and rows[0]["humidity_position"] == "in":
        return explain(
            "leave_range",
            "HI advises holding off. Humidity is in range and airing could take it outside the target."
            + caveat
            + ROOMS,
        )
    direction = next(iter(causes))[1]
    change = "lower" if direction == "lower" else "raise"
    if position == "conditional":
        return explain(
            "help_" + change,
            "Outside air could " + change + " humidity towards target." + caveat + ROOMS,
        )
    return explain(
        "worsen_" + change,
        "HI advises holding off. Outside air could "
        + change
        + " humidity further away from target."
        + caveat
        + ROOMS,
    )


def focus_room(reply, name, detail=None):
    """Select an approved comparison only after all household and safety checks."""
    if not name or reply.status != "answered" or not isinstance(reply, Summary):
        return reply
    if "comparisons" not in reply.facts:
        return reply
    for group in reply.facts["comparisons"]:
        if name not in group.get("rooms", ()):
            continue
        details = {k: v for k, v in group.items() if k not in {"rooms", "count", "precautions"}}
        line = _reason(details)
        details["explanation"] = line
        facts = {"room": name, "comparison": details, "precautions": group.get("precautions", "")}
        if detail in {"there", "detail", "conditions"}:
            position = {
                "above_target": "above target",
                "below_target": "below target",
                "in_range": "in range",
            }[group["humidity"]]
            facts["focus"] = detail
            if group["humidity"] != "in_range":
                line = f"Humidity is {position}. " + line
            if detail == "conditions":
                line = _conditions(details)
                if group.get("partial_area") and group["advice"] != "conditional":
                    line += " Only part of this area supplied readings."
                facts["condition"] = line
                details.pop("explanation", None)
                if group["advice"] == "adverse" and not group.get("temperature_hold"):
                    details.pop("advice", None)
            if clock := _CLOCKS.get(group.get("timing_basis")):
                line += " " + clock
        if note := reply.facts.get("coverage_notice"):
            line += note
            facts["incomplete"] = True
        return Summary(
            "answered",
            "room_guidance",
            " ".join(x for x in (name + ".", line, facts["precautions"]) if x),
            facts,
        )
    matches = [
        label for g in reply.facts["comparisons"] for label in g.get("rooms", ())
        if name in {"Bedroom", "Bathroom", "Office", "Study"} and name in label.split()
    ]
    if 1 < len(matches) <= 4:
        return Reply("unavailable", "clarify", "Which do you mean, " + " or ".join(matches) + "?")
    return _NO_ROOM


def _conditions(group):
    if hold := group.get("temperature_hold"):
        change = "Warmer" if hold == "cold" else "Cooler"
        return f"It’s too {hold} outside. {change} outdoor air could clear the temperature hold."
    if group["advice"] == "conditional":
        return _reason(group)
    if group["advice"] == "uncertain":
        if group.get("temperature_target_needed"):
            return "HI needs a temperature target to assess whether airing would help."
        return "HI needs a clear benefit from airing before it can recommend it."
    return {
        "below_target": "Humidity is below target. Airing would need to bring it up instead of drying the room further.",
        "above_target": "Humidity is above target. Airing would need to bring it down instead of adding moisture.",
        "in_range": "Humidity is already in range. Airing could help if humidity moved out of range and outdoor air could bring it back.",
    }[group["humidity"]]


def _partial_notice(group):
    if group.get("count", 1) > 1:
        return " Only part of each area supplied readings."
    return " Only part of this area supplied readings."


def _reason(group):
    hold = group.get("temperature_hold")
    if hold:
        line = f"HI advises holding off because the outdoor air is too {hold}."
    elif group["advice"] == "steady":
        line = "Humidity is in range. HI sees no need to air for humidity control."
    elif group["advice"] == "uncertain":
        line = (_conditions(group) if group.get("temperature_target_needed")
                else "HI cannot establish a benefit from airing.")
    else:
        direction = "lower" if group["airing_effect"] == "lower" else "raise"
        if group["advice"] == "conditional":
            line = f"Airing could {direction} humidity towards target."
        elif group["humidity"] == "in_range":
            line = "HI advises holding off. Airing could take humidity out of range."
        else:
            line = f"HI advises holding off. Airing could {direction} humidity further from target."
    if group.get("partial_area"):
        line += _partial_notice(group)
    return line


def other_choice(reply, previous):
    """Only a freshly revalidated pair with one prior selection has an other."""
    options = [g for g in reply.facts["comparisons"] if g["count"] == 1]
    chosen = [g for g in options if previous in (g["advice"], g.get("temperature_hold"))]
    if previous and len(options) == 2 and len(chosen) == 1:
        other = next(g for g in options if g is not chosen[0])
        return other.get("temperature_hold") or other["advice"]
    return "pending"


def compare_pair(reply, selection, detail):
    """Resolve a checked pair by reason, or explain both without picking a room."""
    options = sorted(
        (g for g in reply.facts["comparisons"] if g["count"] == 1),
        key=lambda g: g["advice"],
    )
    chosen = [
        g for g in options
        if selection in ("both", g["advice"], g.get("temperature_hold"))
    ]
    if not chosen:
        first, second = (CHOICE_LABELS[g.get("temperature_hold") or g["advice"]] for g in options)
        return Reply(
            "unavailable", "clarify",
            f"Do you mean {first}, {second}, or both?",
        ), "identify" if detail == "rooms" else "pending"
    current = Summary(
        "answered", "mixed", "",
        {"comparisons": chosen, "room_counts": {g["advice"]: 1 for g in chosen}},
    )
    focus = detail if detail in {"rooms", "conditions"} else "reasons"
    return focus_group(current, focus, None, paired=True), selection


def focus_group(reply, focus, size, *, paired=False):
    """Describe current groups, never bind a historical count to a room."""
    if (
        focus not in {"rooms", "reasons", "conditions", "detail"}
        or not isinstance(reply, Summary)
        or reply.status != "answered"
        or "comparisons" not in reply.facts
    ):
        return reply
    groups = reply.facts["comparisons"]
    if size is not None:
        code = unique_groups(reply.facts).get(size)
        if not code:
            return Reply(
                "unavailable",
                "clarify",
                "That number doesn’t identify a single group. Ask for the current window advice.",
            )
        groups = [g for g in groups if g["advice"] == code]
    parts = []
    for group in groups:
        n = group["count"]
        heading = f"{n} room" + ("s" if n != 1 else "")
        if paired:
            heading = "This room" if len(groups) == 1 else ("One room" if not parts else "The other room")
        if focus == "rooms":
            names = group.get("rooms", [])
            if names:
                heading = ", ".join(names)
                if n > len(names):
                    heading += f" and {n - len(names)} more"
            else:
                heading += " (name not shared)" if paired else " with no names shared"
        status = {
            "steady": "in range",
            "adverse": "hold off on airing",
            "conditional": "airing could help",
            "uncertain": "benefit uncertain",
        }[group["advice"]]
        if focus == "rooms":
            if paired:
                parts.append(f"{heading} — " + group["explanation"])
            elif names and size is not None and len(names) == n and len(groups) == 1:
                parts.append(" and ".join(names) + ".")
            else:
                parts.append(f"{heading} — {status}.")
        elif focus == "conditions":
            step = _conditions(group)
            if len(groups) > 2 and not group.get("temperature_hold"):
                if group["advice"] == "steady":
                    step = "already in range. There’s no humidity reason to air."
                elif group["advice"] == "adverse":
                    step = {
                        "above_target": "humidity is high. Airing would need to lower it.",
                        "below_target": "humidity is low. Airing would need to raise it.",
                        "in_range": "airing could take humidity out of range.",
                    }[group["humidity"]]
            if group.get("partial_area") and "Only part" not in step:
                step += _partial_notice(group)
            parts.append(f"{heading} — " + step)
        else:
            position = {
                "above_target": "above target",
                "below_target": "below target",
                "in_range": "in range",
            }[group["humidity"]]
            reason = _reason(group)
            if group["humidity"] != "in_range":
                reason = f"Humidity is {position}. " + reason
            parts.append(f"{heading} — {reason}")
        if not paired and focus == "rooms" and (group.get("temperature_hold") or group.get("partial_area")):
            parts.append(group["explanation"])
    if focus == "conditions":
        parts.append("HI needs a fresh comparison before the advice can change.")
    if focus in {"conditions", "detail"} and len(bases := {g.get("timing_basis") for g in groups}) == 1:
        if clock := _CLOCKS.get(next(iter(bases))):
            parts.append(clock)
    # An airing precaution can apply to several groups. Preserve each distinct sentence once.
    cautions = " ".join(
        dict.fromkeys(
            sentence
            for g in groups
            for sentence in re.split(r"(?<=\.) +", g.get("precautions", ""))
            if sentence
        )
    )
    if cautions:
        parts.append(cautions)
    facts = {"focus": focus, "comparisons": groups, "precautions": cautions}
    if size is None:
        facts["room_counts"] = reply.facts["room_counts"]
    elif (
        focus == "rooms"
        and not cautions
        and not any(
            group.get("temperature_hold")
            or group.get("temperature_target_needed")
            or group.get("partial_area")
            for group in groups
        )
    ):
        # A request for names alone should not prompt another airing lecture.
        names = [name for group in groups for name in group.get("rooms", ())]
        facts = {"focus": focus, "rooms": names, "count": size, "unnamed": size - len(names)}
    return Summary("answered", "room_comparison", " ".join(parts), facts)


def humidity_rooms(reply, position):
    """Filter a current authorised comparison by humidity, independent of airing advice."""
    if not isinstance(reply, Summary) or reply.status != "answered":
        return reply
    if "comparisons" in reply.facts:
        matches = [g for g in reply.facts["comparisons"] if g["humidity"] == position]
        count = sum(g["count"] for g in matches)
        names = [name for g in matches for name in g.get("rooms", ())]
    elif position == "in_range" and reply.reason == "temperature_effect":
        # A qualified indoor estimate remains useful if outdoor data is missing.
        # No other temperature effect establishes a unique humidity position.
        matches = []
        group = reply.facts["effects"].get("in_range", {})
        count, names = group.get("count", 0), group.get("rooms", [])
    else:
        return reply
    band = {"in_range": "within", "above_target": "above", "below_target": "below"}[position]
    if not count:
        text = f"No rooms in the current comparison are {band} the humidity target."
    else:
        hidden = count - len(names)
        if names:
            listing = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
            if hidden:
                text = f"Of the {count} rooms {band} the humidity target, I can name {listing}."
                text += " One name isn’t shared here." if hidden == 1 else f" {hidden} names aren’t shared here."
            else:
                text = f"{listing} {'is' if count == 1 else 'are'} {band} the humidity target."
        else:
            lead = "One room is" if count == 1 else f"{count} rooms are"
            text = f"{lead} {band} the humidity target. No names are shared here."
        text += coverage_note(matches)
        # A room can be in range even when airing could take it outside
        # the band. Keep such qualifications attached to the right rooms.
        for g in matches:
            if g["advice"] != "steady":
                why = g["explanation"]
                if not why.startswith("HI "):
                    why = why[:1].lower() + why[1:]
                text += f" For {_places(g.get('rooms', []), g['count'])}, {why}"
        notes = dict.fromkeys(g["precautions"] for g in matches if g.get("precautions"))
        if notes:
            text += " " + " ".join(notes)
    facts = {"focus": "rooms", "humidity": position, "rooms": names, "count": count, "unnamed": count - len(names)}
    if "comparisons" in reply.facts:
        facts["comparisons"] = matches
    elif reply.facts.get("airing_incomplete"):
        checked, configured = reply.facts["checked"], reply.facts["configured"]
        facts.update(checked=checked, configured=configured, partial=checked < configured, airing_incomplete=True)
        text += (f" HI could check indoor humidity in {checked} of {configured} rooms."
                 " Whole-house airing advice is still unavailable.")
    elif reply.facts.get("partial"):
        facts["partial"] = True
        text += " HI could only assess some rooms."
    return Summary("answered", "room_comparison", text, facts)


def _temperature_changes(groups, precautions):
    """Explain current temperature limits separately from the house timing gap."""
    held = [g for g in groups if g.get("temperature_hold")]
    if not held:
        return None
    parts = []
    for hold in dict.fromkeys(g["temperature_hold"] for g in held):
        change = "warmer" if hold == "cold" else "cooler"
        parts.append(f"Where it’s too {hold} to air, {change} outdoor air could lift that limit.")
    if any(g.get("partial_area") for g in held):
        parts.append("HI could use readings from only part of a combined area.")
    parts.append("HI would need to compare the readings again.")
    if precautions:
        parts.append(precautions)
    return " ".join(parts)


def _closing_context(groups):
    """Describe only verified reasons to stop airing. Never reverse an opening recommendation."""
    parts = []
    for group in groups:
        if group["advice"] != "adverse":
            continue
        where = _places(group.get("rooms", ()), group["count"])
        parts.append(f"In {where}, " + _reason(group))
        if group.get("precautions") and group["precautions"] not in parts:
            parts.append(group["precautions"])
    if not parts:
        return "HI can’t establish that closing a window would improve humidity."
    return " ".join(parts + ["HI can’t confirm which windows are open here."])


def closing_answer(reply):
    """Keep the closing limitation together with the authorised room evidence."""
    if reply.status != "answered" or not isinstance(reply, Summary):
        return reply
    if reply.reason == "room_guidance":
        note = ("HI can’t confirm whether a window is open here."
                if reply.facts["comparison"]["advice"] == "adverse"
                else "HI can’t establish that closing a window would improve humidity.")
        return yes(reply.reason, f"{reply.answer} {note}")
    if groups := reply.facts.get("comparisons"):
        return yes("room_comparison", _closing_context(groups))
    return reply


def _benefit(reply):
    """Only list conditional rooms. Never imply other rooms should be aired."""
    if not isinstance(reply, Summary) or reply.status != "answered" or "comparisons" not in reply.facts:
        return reply
    groups = [g for g in reply.facts["comparisons"] if g["advice"] == "conditional"]
    if not groups:
        return reply
    n = sum(g["count"] for g in groups)
    if n == 1 and groups[0].get("rooms"):
        return focus_room(reply, groups[0]["rooms"][0], "detail")
    scoped = Summary("answered", "room_comparison", "", {"comparisons": groups, "room_counts": {"conditional": n}})
    return focus_group(scoped, "rooms", None)


def shortlist_conditions(reply, intent):
    """Explain a fresh house filter without offering unrelated rooms or prior counts."""
    if not isinstance(reply, Summary) or not reply.facts.get("comparisons"):
        return gated_conditions(reply)
    closing = intent == "closing"
    advice = "adverse" if closing else "conditional"
    groups = [g for g in reply.facts["comparisons"] if g["advice"] == advice]
    if not groups:
        if closing:
            return yes("room_comparison", "HI can’t establish that closing a window would improve humidity. "
                       "It would need a comparison showing a reason to hold off on airing.")
        return yes("room_comparison", "HI needs a fresh comparison showing that airing could bring humidity "
                   "closer to target. No room currently qualifies.")
    counts = {advice: sum(g["count"] for g in groups)}
    scoped = replace(reply, facts={"comparisons": groups, "room_counts": counts})
    text = focus_group(scoped, "conditions", None).answer
    if closing:
        text += " HI can’t confirm which windows are open here."
    return yes("room_comparison", text)


def gated_conditions(reply):
    """Keep the published warning ahead of the next prerequisite for advice."""
    if reply.status != "answered":
        return reply
    step = {
        "moisture_alert": "HI needs a fresh comparison once the alert no longer takes priority.",
        "hold": "HI needs the hold to clear and a fresh comparison before it can advise.",
        "paused": "HI needs advice to resume and a fresh comparison before it can help.",
    }.get(reply.reason)
    return replace(reply, answer=f"{reply.answer} {step}") if step else reply


def focus_window(reply, focus):
    if focus.detail == "conditions" and reply.reason in {"moisture_alert", "hold", "paused"}:
        return gated_conditions(reply)
    if focus.detail == "benefit":
        return _benefit(reply)
    if focus.room:
        return focus_room(reply, focus.room, focus.detail)
    if focus.detail == "there" and hasattr(reply, "facts"):
        return Reply("unavailable", "clarify", "Which room do you mean?")
    return focus_group(reply, focus.detail, focus.count)
