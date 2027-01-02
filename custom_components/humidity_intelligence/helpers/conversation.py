"""Small, typed explanations of one publication. No HA reads or control logic."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

CHECK = " Check outdoor air quality and whether rain could get in first."


# Never interpolate arbitrary text from a sensor, contact, room label or model.
# Recognise everyday spaces and their numbered or qualified variants. All
# labels require a separate owner selection for the output channel.
_ROOM = re.compile(
    r"(?:(?:front|back|rear|main|master|guest|spare|family|downstairs|upstairs|"
    r"ground floor|first floor|second floor|north|east|south|west|small|large|home) ){0,2}"
    r"(?:living room|dining room|family room|sitting room|drawing room|utility room|"
    r"bedroom|bathroom|kitchen|diner|office|study|hall|hallway|landing|"
    r"playroom|nursery|lounge|conservatory|garden room|garage|loft|attic|basement|"
    r"cellar|workshop|studio|gym|cloakroom|toilet|wc|en suite|ensuite|laundry|"
    r"porch|utility|shower room|snug|room)(?: [1-9][0-9]?)?"
)
_PART = re.compile(rf"\b{_ROOM.pattern}\b")
_SPOKEN_PART = rf"{_PART.pattern}(?: (?:one|two|three|four|five|six|seven|eight|nine|ten)\b)?"
ROOM_MENTION = re.compile(rf"{_SPOKEN_PART}(?: (?:(?:and|slash|plus) )?{_SPOKEN_PART})*")
_JOIN = re.compile(r" *(?:[/&+\-]|and) *| ")


def room_label(row):
    """Build a label from complete room categories, never arbitrary sensor text."""
    name = row.get("display_name")
    if not isinstance(name, str) or not name.isascii() or len(name) > 96:
        return None
    name = " ".join(name.lower().split())
    parts = []
    end = 0
    for part in _PART.finditer(name):
        # Spoken punctuation often becomes just a space. Consume every
        # character, including directional qualifiers and room numbers.
        if not (_JOIN.fullmatch(name[end:part.start()]) if parts else part.start() == 0):
            return None
        parts.append("WC" if part[0] == "wc" else part[0].title())
        end = part.end()
    if not parts or end != len(name) or len(set(parts)) != len(parts):
        return None
    if len(parts) > 1 and "Room" in parts:
        return None
    label = "/".join(parts)
    return label if len(label) <= 48 else None


def room_matches(name, labels):
    """Check the complete roster before applying sharing. Hidden names still block collisions."""
    if not name:
        return []
    names = [label for label in labels if label]
    if name in names:
        return [label for label in names if label == name]
    # An explicit combination cannot fall back to one of its members.
    return [label for label in names if name in label.split("/")]


def room_connectors(text):
    """Keep a conjunction inside one possible label out of topic splitting."""
    return ROOM_MENTION.sub(
        lambda m: re.sub(r" (?:and|slash|plus) ", " ", m[0]), text
    )


def room_choices(rows, channel):
    """Bind each option to the exact HI room and label, separately per channel."""
    names = Counter(room_label(row) for row in rows)
    choices = {}
    for row in rows:
        name = room_label(row)
        key = row.get("key")
        if not name or names[name] != 1 or not isinstance(key, str) or not key:
            continue
        binding = json.dumps([channel, key, row["display_name"]]).encode()
        choices[hashlib.sha256(binding).hexdigest()] = name
    return choices


def approved_names(rows, channel, options):
    allowed = options.get(channel, ())
    if not isinstance(allowed, (list, tuple)):
        return frozenset()
    return frozenset(name for key, name in room_choices(rows, channel).items() if key in allowed)


def room_comparison(row, past, precautions):
    """Decision and cautions for one member, independent of readings and ordering."""
    status = row["status"]
    item = {
        "advice": status,
        "humidity": {"high": "above_target", "low": "below_target", "in": "in_range"}[
            row["humidity_position"]
        ],
        "airing_effect": row["direction"],
    }
    if note := precautions([row]).strip():
        item["precautions"] = note
    if hold := row.get("temperature_hold"):
        item["temperature_hold"] = hold
    if row.get("temperature_target_needed"):
        item["temperature_target_needed"] = True
    if row.get("reading_source"):
        item["partial_area"] = True
    basis = row.get("timing_basis")
    if ((basis == "ha_report" and row.get("report_timing") == "aligned")
            or (basis == "value_change" and row.get("change_timing") == "aligned")):
        item["timing_basis"] = basis
    if "saturation_note" in row:
        item["check_condensation"] = True
    if status == "conditional":
        risk = past.get(row["key"])
        item["could_pass_target"] = risk if type(risk) is bool else None
    return item


def window_facts(rows, approved, caveat, past, precautions):
    """Group only validated evaluator codes. Never reinterpret rounded readings."""
    counts = Counter()
    groups = {}
    for row in rows:
        status = row["status"]
        counts[status] += 1
        item = room_comparison(row, past, precautions)
        group = groups.setdefault(tuple(item.items()), {**item, "count": 0})
        group["count"] += 1
        name = room_label(row)
        if name and name in approved:
            group.setdefault("rooms", []).append(name)
    return {
        "room_counts": dict(counts),
        "comparisons": list(groups.values()),
        "precautions": caveat.strip(),
    }


def adverse_reasons(counts, groups):
    """Count the distinct reasons spoken within the hold-off group."""
    reasons = Counter()
    for group in groups:
        if group["advice"] != "adverse":
            continue
        if hold := group.get("temperature_hold"):
            reason = f"the outdoor air is too {hold} for airing"
        elif group["humidity"] == "in_range":
            reason = "airing could take humidity out of range"
        else:
            position = "above" if group["humidity"] == "above_target" else "below"
            direction = "lower" if group["airing_effect"] == "lower" else "raise"
            effect = (
                "take it further from target"
                if counts.get("conditional")
                else f"{direction} it further"
            )
            reason = f"humidity is already {position} target and airing could {effect}"
        reasons[reason] += group["count"]
    return reasons


def group_sizes(facts):
    """Do not resolve a total that also describes a different subgroup."""
    counts, groups = facts["room_counts"], facts["comparisons"]
    sizes = Counter(counts.values())
    for group in groups:
        if group["count"] != counts[group["advice"]]:
            sizes[group["count"]] += 1
    reasons = adverse_reasons(counts, groups)
    if len(reasons) > 1:
        sizes.update(reasons.values())
    return sizes


def unique_groups(facts):
    sizes = group_sizes(facts)
    return {n: code for code, n in facts["room_counts"].items() if sizes[n] == 1}


def adverse_sentences(reasons):
    return " ".join(
        f"In {count} {'room' if count == 1 else 'rooms'}, {reason}."
        for reason, count in reasons.items()
    )


def coverage_note(groups, advice=None):
    """Partial sensor coverage is independent of which room names can be shared."""
    selected = [g for g in groups if advice is None or g["advice"] == advice]
    partial = sum(g["count"] for g in selected if g.get("partial_area"))
    if not partial:
        return ""
    total = sum(g["count"] for g in selected)
    if total == 1:
        return " Readings for this room are partial."
    if total == partial:
        if total == 2:
            return " Both rooms have partial readings."
        return f" All {total} rooms have partial readings."
    if advice is None:
        return f" HI has partial readings for {partial} of the {total} rooms."
    return f" HI has partial readings for {partial} of these {total} rooms."


def mixed_answer(counts, groups):
    """Qualify distinct holds so a temperature limit cannot sound house-wide."""
    parts = []
    if not counts.get("conditional"):
        parts.append("HI isn’t recommending opening windows right now.")
    for key, singular, plural in (
        ("steady", "is already within", "are already within"),
        ("adverse", "", ""),
        ("conditional", "could benefit from airing", "could benefit from airing"),
        ("uncertain", "has no clear benefit from airing", "have no clear benefit from airing"),
    ):
        if n := counts.get(key):
            action = singular if n == 1 else plural
            if key == "steady":
                action += " the humidity target"
            if key == "adverse":
                reasons = adverse_reasons(counts, groups)
                if len(reasons) > 1:
                    parts.append(f"{n} rooms have different reasons to hold off on airing.")
                parts.append(adverse_sentences(reasons))
            else:
                parts.append(f"{n} {'room' if n == 1 else 'rooms'} {action}.")
            parts[-1] += coverage_note(groups, key)
    return " ".join(parts)


def collecting_progress(status, reason, facts):
    """Collection is a positive observation even though no score exists yet."""
    if status != "unavailable" or reason != "collecting" or not isinstance(facts, dict):
        return False
    valid, needed = facts.get("valid_samples"), facts.get("required_samples")
    return (facts.keys() <= {"comparison", "valid_samples", "required_samples", "remaining_samples"}
            and facts.get("comparison") == "unavailable" and type(valid) is int and type(needed) is int
            and 0 <= valid < needed <= 432)


PANEL_FOCUS = frozenset({
    "panel", "zone1", "zone2", "zones", "aq", "alerts", "ready", "ready_alerts", "notification",
    "humidity_alert", "mould_alert", "condensation_alert",
})


def plain_hold(reply):
    """Allow a focused reply only for the fully recognised automatic hold."""
    f = getattr(reply, "facts", {})
    return (
        reply.status == "answered" and reply.reason == "automatic_hold"
        and f.get("family") == "hold" and f.get("attention") == "hold"
        and f.get("operation") == "unconfirmed"
        and f.get("limits") == [{"scope": "system", "category": "blocked"}]
        and all(f.get(k) is False for k in (
            "alerts_only", "unmatched_alert", "manual_alert", "co_exception", "emergency_response_selected"
        ))
        and f.get("panel") == {
            "triggers": [], "selected_zone": None, "zone_checks": ["not_assessed", "not_assessed"],
            "air_quality": "not_assessed", "moisture_alerts": None, "visual_request": "unknown",
            "notification_delivery": "unconfirmed",
        }
    )


HOLD_NOTICE = "Automatic control was on hold."


def delivery(reply):
    """Ask clients to preserve the fallback on sensitive or degraded answers."""
    facts = getattr(reply, "facts", {})
    if not facts:
        return "preserve"
    if collecting_progress(reply.status, reply.reason, facts):
        return "explain"
    if facts.get("focus") == "temperature_effect":
        # A single fully shared estimate may be explained with its notice.
        # A summary must not lose an anonymous room or mix up opposing effects.
        effects = facts["effects"]
        if len(effects) != 1 or any(code.endswith("_crossing") or len(group["rooms"]) != group["count"]
                                    for code, group in effects.items()):
            return "preserve"
    readings = facts.get("badges", {"reading": facts})
    if any(row.get("risk") in {"watch", "risk", "danger"} or row.get("band") == "high_risk"
           or row.get("incomplete") for row in readings.values()):
        return "preserve"
    # Only the unassessed demand can be paraphrased. The hold stays mandatory.
    if (facts.get("focus") in {"zone1", "zone2", "aq"} and plain_hold(reply)
            and facts.get("notice") == HOLD_NOTICE and reply.answer.endswith(HOLD_NOTICE)):
        return "explain"
    # Only a focused, validated panel projection can separate its notice
    # from the surrounding answer. A generic control alert stays protected.
    panel = facts.get("panel", {})
    focused_alert = (
        facts.get("family") == "moisture_alert" and facts.get("attention") == "critical"
        and facts.get("focus") in PANEL_FOCUS
        and bool(facts.get("notice")) and facts["notice"] in reply.answer
        and not facts.get("emergency_response_selected") and not facts.get("alerts_only")
    )
    comparison = facts.get("comparison")
    comparisons = facts.get("comparisons", ())
    groups = [comparison] if isinstance(comparison, dict) else comparisons
    # A writer listing only visible names can silently undercount a mixed list.
    naming = facts.get("focus") == "rooms" or any(g.get("rooms") for g in comparisons)
    if (
        any(group.get("temperature_hold") or group.get("temperature_target_needed")
            or group.get("partial_area") for group in groups)
        or (naming and any(len(g.get("rooms", ())) < g["count"] for g in comparisons))
        # Preserve both the direction and the need for a fresh comparison.
        or facts.get("focus") in {"conditions", "missing_reports", "room_risks", "room_response", "equipment"}
        or facts.get("precautions", "") not in ("", CHECK.strip())
        or (facts.get("focus") == "rooms" and "unnamed" in facts)
        or reply.status != "answered"
        or reply.reason in {"co", "moisture_alert", "hold", "paused", "cold", "hot"}
        or facts.get("family") in {"hold", "co_emergency", "unavailable"}
        or (not focused_alert and (facts.get("family") == "moisture_alert"
                                   or panel.get("visual_request") == "requested"
                                   or facts.get("attention") == "critical"))
        or "co_warning" in panel.get("triggers", ())
        or facts.get("manual_alert")
        or facts.get("unmatched_alert")
        or facts.get("co_exception")
        or facts.get("attention") == "degraded"
        or facts.get("limits")
        or facts.get("recorded_warning")
        or facts.get("incomplete")
        or (
            "report_counts" in facts
            and facts.get("focus") != "report_count"
            and (
                facts.get("coverage") != "complete" or facts.get("attention")
                or facts.get("pending") or facts.get("context_incomplete")
            )
        )
        or facts.get("attempt_error")
        or facts.get("limitations")
        or facts.get("partial")
        or (facts.get("family") == "monitoring" and facts.get("focus") != "last_decision"
            and facts.get("focus") not in PANEL_FOCUS)
        or "safety" in facts.get("attention", ())
    ):
        return "preserve"
    return "explain"


def normalise(text):
    """Keep every alphanumeric qualifier, including spoken and Unicode room numbers."""
    text = "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text)
    return " ".join(re.findall(r"[^\W_]+|×", text.casefold()))


def words(text):
    text = normalise(text)
    text = re.sub(r"^(?:hey |hi )?bella +", "", text).removeprefix("please ")
    text = text.removesuffix(" please")
    if text in {"what about now", "how about now"}:
        return "what about now"
    return (
        text.removesuffix(" at the moment")
        .removesuffix(" at the minute")
        .removesuffix(" right now")
        .removesuffix(" just now")
        .removesuffix(" now")
        .removesuffix(" please")
    )


# Only repair distinctive words in a complete question. Never delete or
# approximate numbers, direction, negation, timing, or a room qualifier.
_VOCABULARY = frozenset(
    "stability score windows window ventilation humidity intelligence humidification humidifier "
    "airing reporting reported outputs output monitoring remaining collected samples sample "
    "available guidance opening progress change changed changes needed temperature "
    "condensation notification notifications".split()
)
_ROOM_WORDS = frozenset(
    "living dining family sitting drawing utility bedroom bathroom kitchen office study hallway "
    "landing playroom nursery lounge conservatory garden garage attic basement cellar workshop "
    "studio cloakroom toilet ensuite laundry porch shower".split()
)


def one_edit(left, right):
    """Insertion, deletion, substitution or a single transposition."""
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) > len(right):
        left, right = right, left
    i = next((i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1]), len(left))
    if len(left) < len(right):
        return left[i:] == right[i + 1:]
    return left[i + 1:] == right[i + 1:] or (
        left[i:i + 2] == right[i:i + 2][::-1] and left[i + 2:] == right[i + 2:]
    )


def _repair(token, vocabulary):
    if len(token) < 5 or not token.isalpha() or token in vocabulary:
        return token
    matches = [w for w in vocabulary if w[0] == token[0] and one_edit(token, w)]
    return matches[0] if len(matches) == 1 else token


def question_words(text):
    query = room_connectors(re.sub(r"\bh i\b", "hi", words(text)))
    # A store, a scope or a chore need not be a score.
    return " ".join(
        _repair(w, _VOCABULARY) if w != "charge" and (len(w) >= 6 or "stabil" in query) else w
        for w in query.split()
    )


def spoken_room(name):
    """Return a recognised category, never a best guess among disclosed names."""
    name = re.sub(r"^(?:the|our|my|in the|in my) ", "", name)
    name = re.sub(r"^(living|dining|sitting|utility)room\b", r"\1 room", name)
    numbers = "zero one two three four five six seven eight nine ten".split()
    name = " ".join(str(numbers.index(word)) if word in numbers else word for word in name.split())
    name = re.sub(r"\b(?:slash|plus)\b", "/", name)
    if not name.isascii() or name.endswith("s"):
        return None
    direct = room_label({"display_name": name})
    if direct:
        return direct
    tokens = name.split()
    fixed = [_repair(w, _ROOM_WORDS) for w in tokens]
    if sum(a != b for a, b in zip(tokens, fixed)) != 1:
        return None
    return room_label({"display_name": " ".join(fixed)})


_ROOM_REQUEST = re.compile(
    r"(?:would (?:airing|ventilating) (?:out )?(.+) help"
    r"|(?:why )?(?:should (?:i|we)|do (?:i|we) need to|is it worth) "
    r"(?:air|ventilate|airing|ventilating) (?:out )?(.+)"
    r"|(?:why )?(?:should|could|can|shall|do) (?:i|we) (?:need to )?(?:open|crack) "
    r"(?:(?:the|a|my|our|some|any|all) )?windows? (?:in|for) (.+)"
    r"|(?:why )?(?:should|could|can|shall|do) (?:i|we) (?:need to )?(?:open|crack) (.+) windows?"
    r"|(?:would|could) (?:opening (?:the |a )?windows?|airing|fresh air) (?:help (?:in|with)|in) (.+?)(?: help)?"
    r"|(?:does|would|could) (.+?) (?:need|benefit from|use) (?:some )?(?:airing|ventilation|fresh air|a window open)"
    r"|(?:(?:can|could) you (?:give me |check )?)?(?:(?:what s|what is|any|give me) (?:the )?)?"
    r"(?:window advice|ventilation advice|airing advice|ventilation guidance|windows?|humidity|airing) (?:in|for) (.+)"
    r"|(?:how s|hows|how is|what s|what is) (?:the )?(?:humidity|air) (?:like )?in (.+)"
    r"|(?:why )?(?:is (?:hi|humidity intelligence) (?:recommending|advising against)|"
    r"does (?:hi|humidity intelligence) recommend) (?:ventilation|airing|opening (?:the )?windows?) (?:in|for) (.+)"
    r"|(?:how humid is|how damp is|how dry is|how do things look in|how are things in|"
    r"how are we doing in|do i need to air out|is there anything i should do in) (.+)"
    r"|is (.+?) (?:too )?(?:humid|damp|dry)"
    r"|(?:what if (?:i|we) open|what would happen if (?:i|we) opened) (?:the |a )?(.+) windows?"
    r"|(?:would|could) opening (?:the |a )?(.+) windows? help"
    r"|(?:how s|hows|how is|what s happening in|what s going on in|tell me about|check|"
    r"what s it like in|how is it in|how s it in|could you check|can you check) (?P<check>.+?)(?: doing| looking)?"
    r"|(?:what about|how about|any advice (?:on|for)|what should (?:i|we) do about) "
    r"(?:the )?(?:windows?|airing|ventilation) (?:in|for) (.+)"
    r"|(?:is (?:now|it) a good time to|would it help to) (?:air|ventilate) (.+)"
    r"|(?:is (?:now|it) a good time to|would it help to) open (?:the |a )?windows? in (.+)"
    r"|(?P<topic>.+) (?:window advice|ventilation advice|airing advice|humidity|windows?))"
)


def room_question(text, *, contextual=False):
    """Unknown explicit scopes must never fall back to whole-house advice."""
    query = question_words(text)
    if query in {"should i air it", "should i air it out", "should we air it", "should we air it out"}:
        return None
    if query in {"would airing out help", "would airing help", "should i air out", "should we air out"}:
        return None
    if re.search(r"\b(?:yesterday|earlier|ago|last|overnight|tomorrow|used to|did|was|were|history|since)\b", query):
        return None
    match = _ROOM_REQUEST.fullmatch(query)
    if match:
        name = next(v for v in match.groups() if v)
        if match.lastgroup == "topic" and re.search(r"\b(?:which|what|should|open|close|why|the|a|we|i)\b", name):
            return None
        # A determiner of "windows" is not a place. Keep the entire qualifier
        # for "any study windows" and "any windows in <place>".
        if name in {"any", "some", "all", "my", "our"} and query.endswith((f"{name} windows", f"{name} window")):
            return None
        if name.removeprefix("the ") in {"the", "a", "house", "home", "flat", "a bit", "out"}:
            return None
        resolved = spoken_room(name)
        if resolved:
            return resolved
        # A generic check-in (including a fan or the score) needs another
        # resolver. A window request for an unknown room stays scoped.
        if match.lastgroup == "check" and (
            contextual or re.search(r"\b(?:room|bedroom|bathroom|kitchen|study|office|lounge|garage)\b", name)
        ):
            return "unrecognised"
        if match.lastgroup in {"check", "topic"}:
            return None
        return "unrecognised"
    if contextual:
        follow = re.fullmatch(
            r"(?:(?:and |but )?(?:what|how) about (?!now$)|and |i meant? |in |instead )?(.+?)(?: instead)?", query
        )
        if follow and (room := spoken_room(follow[1])):
            return room
        if re.fullmatch(r"(?:what|how) about (?!now$).+", query):
            return "unrecognised"
    return None


def airing_list(text):
    """Requests for the current set of rooms that could benefit."""
    return bool(re.fullmatch(
        r"(?:(?:which|what) rooms? (?:should (?:i|we) (?:air|ventilate)|"
        r"(?:would|could|might) benefit (?:from airing|from fresh air)|need(?:s)? (?:airing|fresh air))"
        r"|where (?:should|could|can) (?:i|we) (?:open (?:a |the )?windows?|air|let (?:some )?fresh air in)"
        r"|where (?:would|could) airing help"
        r"|(?:(?:should|could|can|shall) (?:i|we) (?:open|crack)|"
        r"does (?:hi|humidity intelligence) (?:advise|recommend) opening) any windows?)", question_words(text)
    ))


def count_focus(text):
    """Classify a count question. Short forms require a preceding topic."""
    query = question_words(text)
    if re.fullmatch(
        r"(?:(?:can|could) you tell me )?(?:how many|what number of) "
        r"(?:of them |(?:of )?(?:our |my |the )?(?:monitored |mapped )?(?:outputs|devices) )?"
        r"(?:are |have )?(?:(?:actually|still|currently) )?(?:reporting|reported|checking in|online)", query
    ):
        return "reports" if re.search(r"\b(outputs|devices)\b", query) else "report_followup"
    # Match a whole quantity request. Keep names, negation and time qualifiers
    # out of this grammar so they cannot silently become a house-wide read.
    query = re.sub(r"^(?:can|could|would) you (?:please )?(?:tell me |check )?", "",
                   query.removeprefix("and "))
    score = r"(?:(?:a|the|our|my) )?(?:stability )?score"
    goal = (rf"(?:for {score}(?: to be ready)?|to get {score}"
            rf"|(?:until|before) (?:(?:we|i) (?:get|have) )?{score}(?: is ready)?)")
    actor = rf"(?:{score}|hi|humidity intelligence)"
    need = (rf"(?:(?:do (?:we|i|you|hi)|does {actor}) (?:still )?(?:need|have)"
            rf"|(?:have (?:we|you)|has {actor}) (?:already )?(?:got|collected)(?: so far)?"
            r"|are (?:we )?(?:still )?(?:short|away|left|remaining|needed|missing)"
            r"|left|remaining|needed|to go)")
    quantity = r"(?:how many|how much)(?: more)?(?: valid)?(?: samples?| readings?)?"
    if re.fullmatch(quantity + r" (?:does it (?:still )?need|(?:till|until|before) it(?: s| is) ready)", query):
        return "count"  # Requires an immediately preceding score turn.
    if re.fullmatch(rf"{quantity}(?: {need})?(?: {goal}| {score})?", query):
        if "score" in query or "sample" in query:
            return "score_count"
        return "count"
    return None


CHOICE_LABELS = {
    "cold": "the one where it’s too cold outside",
    "hot": "the one where it’s too hot outside",
    "conditional": "the one where airing could help",
    "steady": "the one already in range",
    "adverse": "the one where HI advises holding off",
    "uncertain": "the one with no clear benefit from airing",
}
_CHOICE_ECHOES = {words(label).removeprefix("the "): code for code, label in CHOICE_LABELS.items()}


def choice_reply(text):
    """Only complete replies to a room comparison. Never parse commands as choices."""
    query = re.sub(r"^(?:(?:what|how) about |i mean |and )?(?:the )?", "", words(text))
    return {
        **_CHOICE_ECHOES,
        "both": "both",
        "other one": "other",
        "other room": "other",
        "other": "other",
        "both of them": "both",
        "both rooms": "both",
        "cold one": "cold",
        "one that s too cold": "cold",
        "one where it s too cold": "cold",
        "hot one": "hot",
        "one that s too hot": "hot",
        "one where it s too hot": "hot",
        "one that could benefit from airing": "conditional",
        "one that could benefit": "conditional",
        "one where airing might help": "conditional",
        "one in range": "steady",
        "one where i should wait": "adverse",
        "one where i should hold off": "adverse",
        "one with no clear benefit": "uncertain",
    }.get(query)


def group_size(text):
    match = re.search(r"\b([0-9]+|one|two|three|four|five|six|seven|eight|nine|ten)\b", words(text))
    if not match:
        return None
    word = match.group()
    return (
        int(word)
        if word.isdigit()
        else [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
        ].index(word)
    )


# Match a complete request. An extra room, time range, negation or action
# must never be discarded to make an old subject fit a new question.
_EXPLANATION = re.compile(
    r"(?:(?:can|could|would) you (?:please )?)?"
    r"(?:(?:explain|expalin|clarify)(?: (?:that|this|it|why|what you mean|"
    r"(?:your|the) (?:answer|advice|recommendation|decision|reasoning|reasons?)(?: for that)?))?"
    r"|tell me (?:why|your reason)|elaborate(?: on that)?"
    r"|(?:what is|what s|whats) (?:the|your) (?:reason|explanation)(?: for that)?)"
    r"(?: in more detail| to me)?"
)


def asks_for_explanation(text):
    """Recognise a request for detail without inferring its subject."""
    return _EXPLANATION.fullmatch(words(text)) is not None


def follow_up(text):
    text = re.sub(r"^(?:and|so|then)\b[,\s]+", "", text.strip(), flags=re.I)
    if words(text) in {
        "what about the latest change",
        "how much on the last update",
        "what was the latest change",
        "what about the last update",
    }:
        return "latest"
    if re.fullmatch(r"why (?:right )?now[?!. ]*", text.strip().lower()):
        return None
    query = question_words(text)
    if (quantity := count_focus(text)) in {"report_followup", "count"}:
        return quantity
    if query in {
        "how long to go", "how far off are we", "how close is it", "are we there yet",
        "how close are we", "how many more", "how many more samples", "how many do we need",
        "how far along are we", "how long until it s ready", "is it ready", "is it ready yet", "do we have one yet",
    }:
        return "progress"
    if query in {"should we air it", "should we air it out",
                 "should i open the windows there", "should we open the windows there",
                 "should i air it", "should i air it out", "what about there", "how about there"}:
        return "there"
    if query in {"where else", "which ones", "which rooms exactly"}:
        return "rooms"
    if room_question(text, contextual=True):
        return "room"
    if re.fullmatch(
        r"(?:which|what) (?:[0-9]+ |one |two |three |four |five |six |seven |eight |nine |ten )?(?:rooms?|ones?)|which are they",
        query,
    ):
        return "rooms"
    if query in {"why there", "why that room"}:
        return "there"
    if re.fullmatch(r"why (?:those|these)(?: (?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten))?(?: rooms?)?", query):
        return "reasons"
    if query in {
        "what would have to change", "what has to change", "what would make a difference",
        "what would help there", "when should i open it", "what would change that",
        "what would need to change",
        "what needs to change",
        "when would it help",
        "what would make it a good time to open them",
        "what would help",
    }:
        return "conditions"
    if asks_for_explanation(text) or re.fullmatch(
        r"(?:what|which (?:reading|result)) (?:led to|explains?|caused|prompted|would change) "
        r"(?:that|this|your)(?: conclusion| decision| advice| result| recommendation)?"
        r"|(?:(?:can|could|would) (?:i have|you (?:give me|go into)) )?"
        r"(?:a (?:bit|little) )?more details?(?: on (?:this|that|it))?"
        r"|what (?:is|s) missing"
        r"|why (?:can t|cannot) (?:hi|you) (?:advise|give advice)", query
    ) or query in {
        "why",
        "why is that",
        "why not",
        "tell me more about that", "why there though", "why is that the case",
        "why do you say that", "why not there", "why would that help", "what makes you say that",
        "tell me more",
        "what does that mean",
        "go on",
        "say more",
        "anything else",
        "what else should i know",
        "can you tell me more",
        "what about now",
        "how come",
        "what changed",
    }:
        return "detail"
    return None


@dataclass(frozen=True)
class WindowFocus:
    room: str | None
    detail: str | None
    count: int | None


def window_change(text):
    """A present question about conditions for airing, with optional room scope."""
    query = question_words(text)
    if re.search(r"\b(?:yesterday|earlier|last|tomorrow|later|tonight|and|or|then|also|since|ago)\b", query):
        return None
    return re.fullmatch(
        r"what (?:needs|has|would need|would have) to change (?:before|so) "
        r"(?:i|we) (?:can |could )?open (?:(?:the|a|our|my) )?windows?(?: (?:in|for) (.+))?", query
    )


def window_focus(text, *, contextual=False, previous_room=None, previous_count=None):
    if change := window_change(text):
        room = (spoken_room(change[1]) or "unrecognised") if change[1] else None
        return WindowFocus(room, "conditions", None)
    if airing_list(text):
        return WindowFocus(None, "benefit", None)
    detail = follow_up(text) if contextual else None
    room = room_question(text, contextual=contextual)
    if room and question_words(text).startswith(("why ", "how ", "what s the humidity", "what is the humidity")):
        detail = "detail"
    if previous_room and (detail == "there" or (not room and detail in {"detail", "conditions"})):
        room = previous_room
    count = group_size(text) if detail in {"rooms", "reasons"} else None
    if detail in {"rooms", "reasons", "detail", "conditions"} and not room and count is None:
        count = previous_count
    return WindowFocus(room, detail, count)
