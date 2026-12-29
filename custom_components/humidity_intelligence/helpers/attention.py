"""Resident room observations and separate, completed response evidence."""
from __future__ import annotations

import time
from collections import defaultdict

from ..outdoor.physics import MAX_SPREAD
from .conversation import HOLD_NOTICE, plain_hold
from .dashboard_help import BadgeQuery
from .dashboard_topics import CONTROL
from .environment import _STALE, _Stale, _authorised, _fresh, _one, _room, _roster
from .equipment import configured_fans, selected_function
from .household_answers import brief_decision
from .household_guidance import DENIED, Reply, Summary

_CONDITIONS = {
    "rooms_mould": ("mould",),
    "rooms_condensation": ("condensation",),
    "rooms_risk": ("mould", "condensation"),
}
ATTENTION = frozenset((*_CONDITIONS, "equipment"))
_MISSING = Reply("unavailable", "room_unavailable",
                 "I can’t verify current risk readings for rooms shared here.")
_SKEW = Reply("unavailable", "alignment",
              "The room readings are too far apart in time to compare. HI needs a fresh set.")


# The device in a question supplies vocabulary only. It cannot prove a mapping.
_FUNCTIONS = {
    "dehumidifier": "A dehumidifier removes moisture. A humidifier adds it.",
    "humidifier": "A humidifier adds moisture. Drying requires a different function.",
    "ioniser": "An ioniser setting tells us nothing about moisture removal.",
    "purifier": "A purifier’s filter traps particles. Filtration alone can’t dry a room.",
    "extractor": "Extraction moves air outside. Its drying effect depends on the replacement air.",
    "fan": "A fan can move air without removing moisture.",
}


def _join(names):
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]


def _explanation(kinds, groups, incomplete, detail, *, invite):
    # Keep the severity order. Combine adjacent bands only for the exact
    # same set of approved rooms, including ties across conditions.
    lines = []
    by_band = defaultdict(list)
    for row in groups:
        by_band[row["risk"], tuple(row["rooms"])].append(row["condition"])
    previous = None
    for (level, names), conditions in by_band.items():
        band = {"danger": "Danger", "risk": "Risk", "watch": "Watch", "low": "low risk"}[level]
        phrase = f"{band} for {_join(conditions)}"
        if names == previous:
            lines[-1] += " and " + phrase
        else:
            verb = "is" if len(names) == 1 else "are"
            lines.append(f"{_join(names)} {verb} rated {phrase}")
        previous = names
    lines = [line + "." for line in lines]
    if not lines:
        lines.append(f"{' and '.join(kinds).capitalize()} risk is low in the shared rooms I could check.")
    if incomplete:
        lines.append("Some shared readings couldn’t be verified.")
    if groups or detail:
        if "mould" in kinds and "condensation" in kinds:
            lines.append("These ratings can’t confirm mould growth or surface moisture.")
        elif "mould" in kinds:
            lines.append("HI cannot confirm mould growth.")
        else:
            lines.append("HI cannot confirm water on surfaces.")
        if detail:
            if "mould" in kinds:
                lines.append("HI checks humidity and how close the air is to its dew point. Look for persistent dampness.")
            if "condensation" in kinds:
                lines.append("As air approaches its dew point, moisture can collect on cold windows and walls.")
        elif invite:
            lines.append("Ask about a specific room.")
    return " ".join(lines)


def _observations(reader, user, query, detail):
    """Check individual grants before ranking. No aggregate count or inferred alert."""
    kinds = _CONDITIONS[query.kind]
    if not all(_authorised(reader, user, BadgeQuery(k)) for k in kinds):
        return DENIED, ()
    roster = _roster(reader)
    # Withdraw a queued comparison if priority changes before the next
    # guidance refresh. These references never enter the room projection.
    links = reader._priority_witness()
    if user:
        links.append(user.permissions)
    grouped = defaultdict(list)
    now = time.time()
    times = []
    incomplete = stale = refused = False
    for name in ([query.room] if query.room else sorted(roster[2])):
        local = []
        try:
            target = _room(reader, user, name, local, roster)
            if not target:
                incomplete = True
                continue
            name = target.name
        except PermissionError:
            refused = True
            continue
        except (AttributeError, KeyError, ValueError, TypeError, OverflowError):
            incomplete = True
            continue
        comparison = []
        results = {}
        for kind in kinds:
            try:
                result = _one(reader, user, BadgeQuery(kind, name), local, now, target, comparison)
            except PermissionError:
                return DENIED, ()
            except _Stale:
                stale = True
                continue
            except (AttributeError, KeyError, ValueError, TypeError, OverflowError):
                continue
            if isinstance(result, Summary):
                results[kind] = result.facts["risk"]
        if len(results) != len(kinds):
            incomplete = True
            # A verified warning stands alone. A single low rating cannot
            # establish that both conditions are low.
            if not results or all(level == "low" for level in results.values()):
                continue
        if len(comparison) != len(results) or any(pair != comparison[0] for pair in comparison):
            incomplete = True
            continue
        links.extend(local)
        times.extend(comparison[0][1])
        for kind, level in results.items():
            if query.room or level != "low":
                grouped[level, kind].append(name)
    if not times:
        if stale:
            return _STALE, ()
        return (DENIED if refused and not incomplete else _MISSING), ()
    if max(times) - min(times) > MAX_SPREAD:
        return _SKEW, ()
    groups = [{"condition": kind, "risk": risk, "rooms": grouped[risk, kind]}
              for risk in ("danger", "risk", "watch", "low") for kind in kinds if (risk, kind) in grouped]
    text = _explanation(kinds, groups, incomplete, detail, invite=not query.room and not query.with_control)
    return Summary("answered", "room_risks", text,
                   {"focus": "room_risks", "scope": "room" if query.room else "shared_rooms", "conditions": list(kinds),
                    "groups": groups, "incomplete": incomplete}), tuple(links)


def _equipment_answer(query, purpose):
    """Start with the function the resident asked about, without asserting ownership."""
    if query.kind != "equipment":
        return ""
    device = "ioniser" if query.device_question == "ionizer" else query.device_question
    if purpose == "filtration" and device in {"fan", "purifier"}:
        return "Filtration alone can’t dry a room."
    return _FUNCTIONS.get(device, "")


def _short_answer(query, facts, decision, rooms, explanation):
    """Answer the question first. General device questions can defer the lane to detail."""
    choice, warning = decision
    filtration = facts["function"] == "filtration"
    parts = []
    if query.with_control:
        if query.room:
            parts.append("HI can’t confirm whether it assessed that room for a boost.")
        parts.extend((rooms.answer, choice))
    elif explanation:
        parts.append(explanation)
    elif not filtration:
        parts.append("HI can’t verify what this equipment does.")
    if filtration:
        parts.append("HI selected equipment designed to filter particles.")
    # Air quality, mould and condensation triggers matter to a resident asking
    # what a fan can help with, even if a different alert was also recorded.
    triggers = facts["decision"].get("panel", {}).get("triggers", ())
    if not query.with_control and any(k != "humidity_delta" for k in triggers):
        parts.append(choice)
    if warning:
        parts.append(warning)
    if query.with_control and facts["decision"]["family"] == "monitoring":
        parts.append("HI can’t tell whether a fan ran.")
    elif query.with_control and not query.room and not filtration:
        parts.append("The readings don’t tell us which room prompted that choice. "
                     "Equipment function, room coverage, operation and drying remain unverified.")
    else:
        if query.with_control and not query.room:
            parts.append("HI can’t confirm which room prompted that choice.")
        if filtration or (not query.with_control and not explanation):
            parts.append("HI can’t confirm which rooms it serves, whether it ran or whether it dried the air.")
        else:
            parts.append("I can’t confirm what the equipment does, which rooms it serves "
                         "or whether it ran or dried the air.")
    return " ".join(parts)


def _fan_answer(reader, user, query, control, refs):
    """A fresh report is a separate fact from the selected response or its cause."""
    from homeassistant.auth.permissions.const import POLICY_READ
    from homeassistant.helpers import device_registry as dr

    from ..outdoor.effort import _source

    links = list(refs)
    facts = {"focus": "equipment", "decision": control.facts, "decision_reason": control.reason,
             "operation": "unconfirmed", "exclusive_control": "unconfirmed"}
    if query.device_question == "fan_control":
        lead = "HI can’t verify exclusive fan control or who started a fan."
    elif user is None:
        lead = "This shared answer covers HI’s decision. Check Outputs for individual fan reports."
    else:
        ids = configured_fans(reader)
        if not all(user.permissions.check_entity(eid, POLICY_READ) for eid in ids):
            return DENIED, ()
        if not ids or ids != tuple(reader.fan_rows):
            return Reply("unavailable", "fan_reports_unavailable",
                         f"{control.answer} I can’t verify the mapped fans. Check Outputs."), tuple(links)
        count = 0
        links.append(user.permissions)
        now = time.time()
        for eid in ids:
            row = reader.registry.async_get(eid)
            if not row or row is not reader.fan_rows[eid] or not row.device_id:
                return Reply("unavailable", "fan_reports_unavailable",
                             f"{control.answer} I can’t verify the current fan mappings."), tuple(links)
            device = dr.async_get(reader.hass).async_get(row.device_id)
            if not device or device.disabled_by or row.config_entry_id != device.config_entry_id:
                return Reply("unavailable", "fan_reports_unavailable",
                             f"{control.answer} I can’t verify the fan device."), tuple(links)
            _, state = _source(reader.hass, row)
            if state is None or state.state not in ("on", "off"):
                return Reply("unavailable", "fan_reports_unavailable",
                             f"{control.answer} A fan report is missing or uncertain."), tuple(links)
            try:
                _fresh(state, now)
            except _Stale:
                return Reply("unavailable", "stale_input",
                             f"{control.answer} HI needs a fresher fan report."), tuple(links)
            links.extend((row, device, state))
            count += state.state == "on"
        facts["fan_reports"] = {"on": count, "total": len(ids), "basis": "home_assistant_state"}
        lead = (f"Home Assistant reports {count} of {len(ids)} mapped fan outputs on, including any purifiers in that group. "
                "That doesn’t prove airflow or who started them.")
    decision_first = (query.device_question == "fan_control" or control.facts["family"] in
                      {"moisture_alert", "hold"} or control.facts.get("panel", {}).get("moisture_alerts"))
    text = f"{control.answer} {lead}" if decision_first else f"{lead} {control.answer}"
    return Summary("answered", "equipment", text, facts), tuple(links)

def attention(reader, user, query, *, detail=False):
    if not query.with_control and query.kind != "equipment":
        return _observations(reader, user, query, detail or query.detail)

    fan_question = query.device_question in {"fan_reports", "fan_control"}
    control, refs = reader._read(user, CONTROL, fan_context=fan_question)
    if (control.status != "answered" or control.facts["family"] == "co_emergency"
            or "co_warning" in control.facts.get("panel", {}).get("triggers", ())):
        return control, refs
    if fan_question:
        return _fan_answer(reader, user, query, control, refs)
    links = list(refs)
    purpose = "unknown"
    selected = control.facts["family"] in {"moisture_alert", "zone", "air_quality"}
    if selected:
        purpose = selected_function(reader, user, reader.runtime["completed_control"], links)
    facts = {"focus": "equipment", "decision": control.facts, "decision_reason": control.reason,
             "function": purpose, "coverage": "unverified", "drying": "unverified"}
    rooms = None
    if query.with_control:
        rooms, witness = _observations(reader, user, query, detail or query.detail)
        if rooms.status != "answered":
            if rooms.status == "denied":
                return DENIED, ()
            return Reply("unavailable", rooms.reason, f"{control.answer} {rooms.answer}"), tuple(links)
        links.extend(witness)
        facts.update(focus="room_response", observations=rooms.facts)
    explanation = _equipment_answer(query, purpose)
    if plain_hold(control) and query.kind == "equipment" and explanation and not query.with_control:
        if detail or query.detail:
            context = ("A fan can help water evaporate, but that moisture stays indoors unless it’s "
                       "collected or carried outside." if query.device_question == "fan" else
                       f"{explanation} That describes the device type.")
            text = (f"{HOLD_NOTICE} {context} HI can’t verify what equipment ran, which room it "
                    "served or whether moisture fell.")
        else:
            text = f"{HOLD_NOTICE} {explanation} HI can’t confirm it ran or dried this room."
        return Summary("answered", "equipment", text, facts), tuple(links)
    if not (detail or query.detail) and (brief := brief_decision(control)):
        text = _short_answer(query, facts, brief, rooms, explanation)
        return Summary("answered", facts["focus"], text, facts), tuple(links)

    parts = [control.answer]
    if rooms:
        parts.append(rooms.answer)
        parts.append("HI can’t confirm whether it assessed that room for a boost." if query.room else
                     "HI can’t confirm which room prompted the decision.")
    if purpose == "filtration":
        parts.append("The selected equipment is designed to filter particles. "
                     "HI can’t confirm which rooms it serves or any drying.")
    elif query.kind == "equipment" or selected:
        parts.append("HI can’t verify the equipment’s function, room coverage or drying.")
    if explanation:
        parts.append(explanation)
        if detail or query.detail:
            if query.device_question == "fan":
                parts.append("Circulating air can help water evaporate, but the moisture stays indoors "
                             "unless it leaves with the air or is collected. HI has no verified drying result here.")
            else:
                parts.append("That describes the device type. HI has no further evidence of moisture removal here.")
    elif query.kind == "equipment" and (detail or query.detail):
        parts.append("A fan moves air, a filter traps particles and a dehumidifier removes moisture.")
    return Summary("answered", facts["focus"], " ".join(parts), facts), tuple(links)
