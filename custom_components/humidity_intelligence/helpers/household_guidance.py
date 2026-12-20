"""Safe whole-house window guidance from an already validated HI publication."""

import hashlib
import json
import re
from dataclasses import dataclass, replace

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


_READING_GAPS = {
    "unavailable": "A reading is unavailable.",
    "invalid": "A reading failed its checks.",
    "alignment": "The readings don’t line up in time or location.",
    "metadata": "HI needs more information about when or where a reading was taken.",
    "identity": "A sensor’s identity needs to be confirmed.",
    "mapping": "The sensor setup is incomplete.",
}
_EXPOSURE = "HI needs confirmation that the outdoor readings reflect the air coming into every room."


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
    "alignment": "HI can’t advise on airing until the indoor and outdoor readings line up in time and location.",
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
        outside = attrs["outdoor"][0]
        if any(outside < r["indoor"][0] <= low for r in conditional):
            caveat += " A room at or below its temperature target could cool further."
        elif any(outside < r["indoor"][0] <= low + 0.5 for r in conditional):
            caveat += " Watch the room temperature while airing."
        if any(outside > r["indoor"][0] >= high for r in conditional):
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


def guidance(facts, attrs, past, *, approved=(), detail=False):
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
    if position == "incomplete":
        return _incomplete(cause, facts, attrs, detail=detail)
    if not facts["house_qualified"] or paused:
        return GAP
    rows = attrs["rooms"]
    if not rows or len(rows) != attrs["qualified_rooms"] or len({r["key"] for r in rows}) != len(rows):
        return GAP
    if len(rows) != attrs["included_rooms"] or len(rows) != attrs["configured_rooms"]:
        return GAP
    positions = {r["status"] for r in rows}
    if not positions <= {"conditional", "adverse", "steady", "uncertain"}:
        return GAP
    if position != ("mixed" if len(positions) > 1 else next(iter(positions))):
        return GAP
    # Validate positions independently of wording. A favourable direction
    # must agree with the published need, even when the verdict was a hold.
    for r in rows:
        need, change = r.get("humidity_position"), r.get("direction")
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
    return Reply(
        "unavailable", "room_unavailable",
        "I can’t match that to a room I can share here. Try its name on the HI card or ask for whole-house advice.",
    )


def _conditions(group):
    if hold := group.get("temperature_hold"):
        return (
            f"The outdoor air is too {hold}. HI needs a new comparison without that temperature hold."
        )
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
            if len(groups) > 2:
                if hold := group.get("temperature_hold"):
                    step = f"it’s too {hold} outside. HI needs that hold to clear."
                elif group["advice"] == "steady":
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
