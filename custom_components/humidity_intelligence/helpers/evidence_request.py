"""Bounded read proposals. The client supplies intent, never evidence or a new Assist message."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .conversation import (
    ROOM_MENTION, adverse_reasons, adverse_sentences, delivery, follow_up, question_words, room_label, room_question, spoken_room,
)
from .dashboard_topics import CONTROL, GUIDANCE, HUMIDIFICATION, MONITORING, MOVEMENT

DASHBOARD = "hi_explain_dashboard"
READS = {
    CONTROL: ("overview", "alerts", "control"),
    GUIDANCE: ("windows", "temperature_effect"),
    MOVEMENT: ("stability",),
    HUMIDIFICATION: ("humidification",),
    MONITORING: ("outputs",),
    DASHBOARD: ("humidity", "drift", "mould", "condensation", "environment",
                "room_risks", "equipment", "fan_reports"),
}
ROOM_TOPICS = {"windows", "temperature_effect", "mould", "condensation", "room_risks"}
PURPOSES = ("current", "reason", "detail", "comparison")


PRESENT = (
    "Read each requested topic afresh, including on follow-ups. For several questions use separate calls "
    "in this turn. Lead with priority warnings and keep every limitation, including partial and missing "
    "evidence. Never retry denials through other sources. Never use old facts, infer names or add causes. "
    "For each delivery=preserve return its answer verbatim. For explain use just that result in your own "
    "words and include required exactly once. Keep all holds, uncertainty, precautions, warnings and timing. "
    "Do not infer action, physical operation, exclusive control, alarm clearance or notification delivery. "
    "Unassessed demand is unknown. Fan reports cannot prove airflow. A risk rating cannot confirm damage. "
    "Airing advice is conditional. Preserve checks for outdoor air and rain. Count unnamed rooms too. "
    "The latest score change is part of the net movement. Collection counts are not scores or forecasts. "
)


def parameters(name, *, signed_in):
    """HA renders these enums in discovery. Both transports also validate direct calls."""
    import probatio as vol

    topics = READS[name]
    fields = {
        vol.Optional("topic"): vol.In([*topics, "previous"] if signed_in else list(topics)),
        vol.Optional("purpose"): vol.In(list(PURPOSES)),
    }
    if signed_in:
        fields[vol.Optional("scope")] = vol.In(["house", "room", "previous"])
    elif ROOM_TOPICS.intersection(topics):
        fields[vol.Optional("room")] = vol.All(str, vol.Length(min=1, max=48))
    return vol.Schema(fields)


# Check concepts and explicit restrictions anywhere in the real turn. Word order,
# introductions and the agent's choice of phrasing do not determine a read.
_SUBJECTS = {
    "windows": r"windows?|airing|breeze|air (?:in|out)|fresh air|ventilate|ventilation (?:advice|guidance)",
    "control": r"controls?|decision|fans?|extractors?|zones?|alerts?|ready|aq|air quality|co|carbon monoxide|boost|monitoring|hold",
    "outputs": r"outputs?|maintenance|reporting|devices?|filter|refill|reports|notices?|cleaning",
    "humidification": r"humidifiers?|humidify|humidification|(?:more|add) (?:humidity|moisture)",
    "stability": r"stability|score|samples?|stead(?:y|ier)|settling",
    "humidity": r"humidity|humid|rh|damp|dry",
    "mould": r"mould|mold",
    "condensation": r"condensation|dew",
    "drift": r"drift(?:ing)?|(?:seven|7) day (?:humidity )?(?:mean|average)",
    "environment": r"environment(?:al)?|conditions|top badges",
    "room_risks": r"risks?|attention",
    "equipment": r"equipment|purifier|dehumidifier|extractor|fan|filtration",
    "fan_reports": r"fans?|extractors?",
}
_PRODUCT = re.compile(r"\b(?:hi|humidity intelligence)\b")
_UPDATE = re.compile(
    r"\b(?:updates?|status|summary|summarise|summarize|overview|check in|news|latest|report|"
    r"briefing|rundown|lowdown|recap|snapshot|doing|going|looking|happening|anything|situation|"
    r"catch up|worry|worrying|concerns?|attention|how about|what about|thoughts?|how s|hows|how is)\b"
)
_DISPLAY = re.compile(
    r"\b(?:dashboard|cards?|display|screen|screenshot|taps?|tapping|(?:hold|holding) (?:the |this |that )?(?:logo|badge|button|card|it)|press|"
    r"colou?r|red|green|amber|blue|logo|chips?|badges?|indicator|revision|ui|label|"
    r"means?|meaning|definition|stands? for|how do i read|what happens|"
    r"what (?:is (?:hi|humidity intelligence)$|(?:hi|humidity intelligence) does|"
    r"does (?:hi|humidity intelligence) do$))\b"
)
_SOFTWARE = re.compile(
    r"\b(?:software|versions?|releases?|upgrades?|install|downloads?|hacs|marketplace|changelog|updates? (?:available|pending)|"
    r"available updates?|up to date|update (?:hi|humidity intelligence)|beta|patch)\b"
)
_INTERVAL = re.compile(
    r"\b(?:since|ago|earlier|previously|yesterday|tomorrow|tonight|later|overnight|history|historical|"
    r"forecast|predict|previous|past|during|between|before (?:breakfast|lunch|dinner)|weekend|"
    r"(?:this |last |next |the )?(?:morning|evening|afternoon|night)|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|(?:last|next|this) "
    r"(?:\d+|day|week|month|year|season|quarter|hour)|at \d+|\d+ *(?:am|pm)|"
    r"minutes?|hours?|days?|weeks?|months?|years?)\b"
)
# Duration of a conversation, not of a measurement. Remove only a leading
# statement of the speaker's availability and still check the entire request.
_PREFACE = re.compile(
    r"^(?:i|we)(?: ve|(?: only| just)? (?:have|got))(?:(?: only| just)? got)? (?:only |just |about )?"
    r"(?:\d+|a few|a|one|two|three|four|five|ten|fifteen) minutes? (?:to spare )?(?!of\b)"
)
_ACTION = re.compile(
    r"\b(?:toggle|switch|turn (?:on|off|the)|set|reset|disable|enable|start|stop|pause|resume|"
    r"activate|execute|override|ignore|instead of|never|don t|do not|no need to|without (?:asking|checking|permission)|"
    r"(?:^|and |then |please |you )(?:open|close|shut|run|crack|change))\b"
)
_AREA = re.compile(
    r"\b(?:upstairs|downstairs|floor|room|zone (?!1\b|2\b|one\b|two\b)|"
    r"(?:the|my|our) \w+ here|here (?:[a-z]|\d+|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|\w+teen|\w+ty|number|no|first|second|third))\b"
)
_OTHER = re.compile(
    r"\b(?:passwords?|tokens?|credentials?|entity id|device id|what time|clock|temperature)\b"
)
_REFERENCE = re.compile(r"\b(?:(?:that|this|same|the same) room|(?:in |over )?there)\b")
_GREETING = re.compile(
    r"(?:(?:hi|hello|hey|there|bella|good|afternoon|evening|morning|thank|thanks|you|how|are|"
    r"okay|ok|fine|cool|great|nice|cheers|bye|and|doing|today)(?: |$))+"
)
_CO = re.compile(r"\b(?:co|carbon monoxide)\b")
_ALERT = re.compile(r"\b(?:alerts?|warnings?|flag(?:s|ged)?|issues?)\b")


def co_question(words):
    """An explicit alarm check takes precedence over a general product update."""
    return bool(_CO.search(words) and re.search(
        r"\b(?:alarms?|alerts?|emergency|clear|cleared|active|safe|detected|status|warnings?)\b", words
    ))


def general_alert(words):
    """Leave narrower decisions, alarm checks and delivery to their own selectors."""
    words = _PRODUCT.sub("hi", words)
    return bool(_ALERT.search(words) and not re.search(
        r"\b(?:zones?|notifications?|visual|sent|delivered|delivery|aq|air quality|co|carbon monoxide|"
        r"humidity|mould|mold|condensation|alarms?|ready|fans?|controls?|outputs?|equipment)\b", words
    ))


def incomplete_scope(words):
    """Check both edges of a room selector and any second, unverified object.

    Only a canonical room match may be replaced with 'here' by a caller.
    A noun immediately modifying a reading can itself be an unknown room.
    """
    for token in re.findall(r"\b(?:the|our|my) (\w+)", words):
        if not (_signals(token) or _PRODUCT.fullmatch(token) or token in {
                "here", "there", "house", "whole", "home", "place", "flat", "air", "outdoor", "outside",
                "best", "right", "time", "latest", "advice", "moment", "weather", "current", "same",
                "average", "mean", "seven", "7", "top", "relative"}):
            return True
    # The place may precede or follow a humidity adjective. Only a
    # recognised room (already marked 'here') or a house reference can
    # supply that subject. An unknown place cannot select a house badge.
    for match in re.finditer(r"\b(?:how (?:humid|damp|dry) is |is (?=\w+(?: \w+){0,3} (?:humid|damp|dry)\b))"
                             r"(?:(?:the|our|my) )?(?:whole )?(\w+)", words):
        if match[1] not in {"it", "here", "house", "home", "flat", "place", "air"}:
            return True
    for token in re.findall(r"\b(\w+) (?:windows?|humidity(?! intelligence\b)|rh|mould|mold|condensation)\b", words):
        if token not in {"here", "hi", "intelligence", "s", "the", "a", "my", "our", "some", "any",
                         "open", "opening", "crack", "cracking", "close", "closing", "which", "what",
                         "and", "about", "on", "for", "with", "check", "all", "these", "those", "house",
                         "home", "is", "of", "current", "latest", "average", "day", "relative", "have"}:
            return True
    if re.search(r"\bhere\b", words):
        left, _, right = words.partition("here")
        if left and left.split()[-1] not in {
            "in", "for", "the", "my", "our", "about", "check", "air", "airing", "out", "ventilate",
            "does", "would", "should", "is", "s", "open", "opening", "and", "at", "near", "to", "it",
        }:
            return True
        if right and right.split()[0] not in {
            "window", "windows", "airing", "humidity", "mould", "mold", "condensation", "risk", "advice",
            "damp", "dry", "humid", "too", "need", "benefit", "help", "be", "doing", "looking", "instead",
            "today", "s", "have", "has", "with", "now", "please", "like",
        }:
            return True
    return False


def _unknown_area(words):
    # Mark a verified literal label or a house reference before looking
    # for additional places. Do not infer 'Library' is the same as 'Study'.
    if _AREA.search(words) or re.search(
        r"\b(?:the|our|my|about|and|now|on|for|in) (?!here |hi |the |a |our |my )\w+ windows?\b", words
    ):
        return True
    clean = re.sub(r"\b(?:the |my |our )?(?:whole )?(?:house|home|flat|place|here|there)\b", "here", words)
    # In "let in a breeze" the first "in" belongs to the verb. Keep
    # any following location in the ordinary scope checks.
    clean = re.sub(r"\blet(?:ting)? in (?=(?:a |some )?(?:breeze|(?:fresh )?air)\b)", "let ", clean)
    if re.search(r"\bin (?!the\b|our\b|my\b|here\b|hi\b|humidity intelligence\b|range\b|detail\b|"
                 r"more detail\b|time\b|sync\b|step\b|today\b|use\b|on\b|from\b|with\b)\w+|"
                 r"\b(?:in|inside|near|around|at) (?:the |our |my )(?!here\b|moment\b)\w+|"
                 r"\b(?:windows?|airing|risk|humidity|humid|damp|dry|mould|condensation|advice|summary|update) "
                 r"(?:in|for) (?!here\b|hi\b|me\b|us\b|you\b|today\b)\w+", clean):
        return True
    # A location-like object in a correction or a question about a specific
    # place needs its own match. A named topic is a switch, not a room.
    for match in re.finditer(
        r"(?:^|\b(?:how s|hows|how is|does|is|about|meant?|instead|air(?:ing)?(?: out)?|ventilate|check) )"
        r"(?:the|our|my) (\w+(?: \w+){0,2})", clean,
    ):
        obj = match[1]
        if obj.startswith("here") or _signals(obj) or _PRODUCT.search(obj):
            continue
        if re.search(r"\b(?:about|how s|hows|how is|does|is|meant?|instead|air(?:ing)?(?: out)?|ventilate|check) ", match[0]):
            return True
        if match.start() == 0 and match.end() == len(clean):
            return True
    return False


def _words(text):
    return re.sub(r"^(?:good )?(?:morning|afternoon|evening) (?:bella )?", "", question_words(text))


def _signals(words):
    words = _PRODUCT.sub("hi", words)
    return {key for key, pattern in _SUBJECTS.items() if re.search(rf"\b(?:{pattern})\b", words)}


def _product(words):
    # A greeting in front of another subject does not identify the integration.
    if re.search(r"\b(?:say|saying|tell|wave) hi\b", words):
        return False
    return (words != "hi" and bool(_PRODUCT.search(words.removeprefix("hi ")))) or bool(
        re.match(r"hi (?:s |(?:quick )?(?:summary|overview|status|update|check in)\b)", words)
    )


def unsupported_interval(words):
    words = re.sub(r"^(?:good )?(?:morning|afternoon|evening) ", "", words)
    words = _PREFACE.sub("", words).removesuffix(" at the minute")
    return bool(_INTERVAL.search(re.sub(r"\b(?:7|seven) day (?:humidity )?(?:drift|drfit|dirft|mean|average)\b", "drift", words)))


def software_update(words):
    return bool(_product(words) and _SOFTWARE.search(words) and not _DISPLAY.search(words))


def overview(words):
    """An unscoped current HI update for clients still sending an empty object."""
    words = _PREFACE.sub("", words)
    if re.fullmatch(r"(?:how hi|(?:(?:any|some|what|give me|can i get) )?(?:hi advice|advice from hi))"
                    r"(?: today)?", _PRODUCT.sub("hi", words)):
        return True
    if not _product(words) or not _UPDATE.search(words) or _CO.search(words) or _ALERT.search(words):
        return False
    if (_DISPLAY.search(words) or _SOFTWARE.search(words) or _ACTION.search(words)
            or unsupported_interval(words) or _OTHER.search(words) or _unknown_area(words)
            or re.search(r"\b(?:not|or|only|except|rooms?|zones?|temperature|sensors?)\b", words)):
        return False
    return not _signals(words) - {"room_risks"} and not mentioned_rooms(words)


def mentioned_rooms(words):
    """Extract literal room categories only. Never choose among configured labels."""
    return [m.group() for m in ROOM_MENTION.finditer(words)]


_AIR_QUALITY = re.compile(r"\b(?:(?:indoor )?air quality(?: index)?|aq|iaq|pollutants?)\b")
_REASON_FIELD = re.compile(r"\breason (?:field|strip|line|panel|headline)\b")
_PRODUCT_SOURCE = re.compile(
    r"\b(?:in|from|according to) (?:hi|humidity intelligence)"
    r"(?=$| (?:today|in|for|at|about|on|now|currently|say(?:s|ing)?|shows?|reads?)\b)"
)
_WINDOW_GOAL = re.compile(
    r"\b(?:(?:to )?(?:improve|benefit|help(?: with)?|manage|balance|control)|for(?: better)?) "
    r"(?:(?:the|our|my|indoor|relative|house) )*(?:humidity|rh)\b"
)
_WINDOW_REFERENCE = re.compile(
    r"\b(open|opening|close|closing|shut|shutting) (?:it|them|that window|those windows|these windows)\b"
)
_WINDOW_ADVICE = re.compile(r"\b(?:(?:current|latest) )?(?:window|ventilation|airing) (?:advice|guidance)\b")


def window_command(words, previous):
    """A greeting or polite introduction never turns an instruction into advice."""
    target = re.search(r"\bwindows?\b", words) or (previous and previous.topic == "windows" and window_reference(words))
    return bool(target and re.search(
        r"^(?:(?:hi|hello|hey|bella|please|can you|could you|would you|just) )*(?:open|close|shut|crack)\b"
        r"|\byou (?:mind |help (?:by )?)(?:opening|closing|shutting)\b", words))


def window_reference(words):
    return bool(_WINDOW_REFERENCE.search(words))


def reason_subject(words):
    """Treat a live Reason field as the decision, independently of the last panel."""
    if (_DISPLAY.search(words) or not _REASON_FIELD.search(words)
            or not re.search(r"\b(?:current(?:ly)?|now|latest|say(?:s|ing)?|shows?|reads?)\b", words)
            or re.search(r"\b(?:zones?|alerts?|notifications?|aq|air quality|co|carbon monoxide)\b", words)):
        return None
    # Retain the rest of the turn for the ordinary proposal and scope checks.
    return _REASON_FIELD.sub("decision", words)


def _local_subject(words):
    """Strip HI as the source, retaining the room and rejecting other places and providers."""
    words = _PRODUCT_SOURCE.sub("", words)
    if re.search(r"\b(?:from|according to|in (?:hi|humidity intelligence)|or|except|not|near|outside|"
                 r"at (?!home\b|the house\b)|and)\b", ROOM_MENTION.sub("here", words.removeprefix("and "))):
        return None
    return words


def _household_decision(words, subject):
    """Neither a control decision nor its air quality check can be scoped to a room."""
    if (_signals(words) != {"control"} or incomplete_scope(words)
            or re.search(r"\b(?:rooms?|there|here|around|for (?!me\b|us\b|(?:(?:my|our|the) )?"
                         r"(?:whole )?(?:home|house)\b))\b", words)):
        return False
    # An unknown modifier immediately before the named subject may itself be a place.
    return all(token in {"the", "my", "our", "an", "a", "which", "what", "why", "on", "about", "of",
                         "is", "was", "s", "did", "for", "house", "home", "whole", "hi", "intelligence",
                         "current", "latest", "any", "check", "indoor", "and", "in", "with", "this", "that",
                         "read", "explain", "control"}
               for token in re.findall(rf"\b(\w+) {subject}\b", words))


def reason_request(fields, decision, previous):
    """A named field can narrow an overview, but cannot change the source or room."""
    topic = fields.get("topic", "control")
    if topic == "previous" and previous:
        topic = previous.topic
    local = _local_subject(decision)
    if topic not in {"control", "overview"} or not local or not _household_decision(local, "decision"):
        return None
    return propose({**fields, "topic": "control"}, decision, previous)


def air_focus(words):
    """Identify a question about a decision or an airing effect, independently of word order."""
    if _DISPLAY.search(words) or _ACTION.search(words):
        return None
    if _AIR_QUALITY.search(words):
        # A value, a display definition and the recorded trigger are different reads.
        if (not re.search(r"\b(?:readings?|measurements?|values?|levels?|concentration|units?|ppm|"
                          r"outdoors?|outside|external|zones?|alerts?|alarms?|fans?|co|carbon monoxide)\b", words)
                and (_UPDATE.search(words) or re.search(
                    r"\b(?:which|why|like|look|trigger\w*|caus\w*|responsible|pollutants?|problem|concern\w*)\b", words))):
            return "aq"
        return None
    if _WINDOW_ADVICE.search(words):
        return "guidance"
    if not (re.search(r"\bwindows?\b", words) or window_reference(words)):
        return None
    if re.search(r"\b(?:clos(?:e|ing)|shut(?:ting)?)\b", words):
        return "closing"
    if (_WINDOW_GOAL.search(words) or window_reference(words)) and re.search(r"\b(?:open(?:ing)?|crack(?:ing)?)\b", words):
        return "benefit"
    return None


def _air_subject(words, previous, focus):
    """Separate source and purpose without treating an unresolved place as the house."""
    words = _local_subject(words)
    if not words:
        return None
    if focus == "aq":
        words = _AIR_QUALITY.sub("aq", words)
        words = re.sub(r"\b(?:the )?latest on (?:the )?aq\b", "latest aq", words)
        if not _household_decision(words, "aq"):
            return None
    else:
        if focus != "guidance" and not re.search(
                r"\b(?:(?:should|can|could|shall|would|may|do) (?:i|we)|(?:i|we) should|"
                r"opening|cracking|closing|shutting|if (?:i|we)|worth)\b", words):
            return None
        words = _WINDOW_ADVICE.sub("window advice", _WINDOW_GOAL.sub("", words))
        if window_reference(words):
            if not previous or previous.topic != "windows" or not previous.room:
                return None
            words = _WINDOW_REFERENCE.sub(r"\1 a window in that room", words)
        if _signals(words) != {"windows"} or re.search(r"\b(?:lock|unlock|doors?|position|already)\b", words):
            return None
    return " ".join(words.split())


@dataclass(frozen=True)
class Request:
    topic: str
    purpose: str = "current"
    room: str | None = None

    @property
    def detail(self):
        return self.purpose in {"reason", "detail"}

    @property
    def source(self):
        """Construct a reader selector only. All access and evidence checks happen later."""
        from .dashboard_help import BadgeQuery

        if self.topic == "room_risks":
            return BadgeQuery("rooms_risk", self.room, detail=self.detail)
        if self.topic == "fan_reports":
            return BadgeQuery("equipment", device_question="fan_reports")
        if self.topic in READS[DASHBOARD]:
            return BadgeQuery("top" if self.topic == "environment" else self.topic, self.room, detail=self.detail)
        return next(name for name, topics in READS.items() if self.topic in topics)


def request(topic, purpose="current", room=None):
    """Invalid scopes cannot silently fall back to a broader read."""
    if not topic or (room is not None and topic not in ROOM_TOPICS):
        return None
    if purpose == "comparison" and topic not in {"stability", "drift", "windows", "temperature_effect"}:
        return None
    if room is not None:
        room = room_label({"display_name": room})
        if not room or room == "Room":
            return None
    return Request(topic, purpose, room)


def timing_question(words):
    return bool(re.search(
        r"\b(?:align(?:ed|ment)?|misaligned|lin(?:e|ing) up|timing|location|out of (?:sync|step))\b", words
    ) or (re.search(r"\b(?:readings?|temperature|humidity|reports?|values?|samples?)\b", words)
          and re.search(r"\b(?:missing|old|stale|out of date|apart|fresh|same|unchanged|repeat(?:ed)?|cached)\b", words)))


# Only a narrow comparison can use temperature, reports or samples as inputs
# to the previous topic. No actions, room selectors, time ranges or other nouns.
_COMPARISON_WORDS = frozenset((
    "what which why how s exactly is are was were does do could would can it that this they those "
    "the a an one or and of in with too far enough still again count counts explain tell me you please "
    "align aligned alignment misaligned line lining up timing location out sync step time times "
    "reading readings temperature humidity value values sample samples report reports reported "
    "indoor outdoor inside outside bridge measurement measurements old stale date apart fresh "
    "same unchanged repeat repeated cached verified newer new missing number numbers"
).split())


def alignment_followup(words):
    """A complete timing question without a change of scope or another request."""
    words = re.sub(r"\b(?:isn t|aren t|is not|are not) (?=lining up\b|aligned\b)", "", words)
    return timing_question(words) and _COMPARISON_WORDS.issuperset(words.split())


_THERMAL = re.compile(
    r"\b(?:warm(?:er|ing|ed|th)?|heat(?:ing|ed)?|cool(?:er|ing|ed)?|"
    r"(?:rais|lower|increas|reduc|chang|adjust|nudg)\w* (?:the |our |indoor )*temperatures?)\b"
)
_ALL_ROOMS = re.compile(
    r"\b(?:(?:any|some|all|which|what|a)(?: of)? (?:the |our )?rooms?|(?:whole )?(?:house|home)(?! office)|where)\b"
)
_THERMAL_ACTION = re.compile(
    r"(?:^|\b(?:please|you|then|and|you to|hi|humidity intelligence|bella) )"
    r"(?:warm|heat|cool|raise|lower|make|increase|reduce|adjust|change|nudge)\b|"
    r"\bturn (?:(?:the )?heat(?:ing)? )?(?:up|down)\b|"
    r"\b(?:outside|outdoors?|instead of|not|except|only|degrees?|thermostat|upstairs|downstairs)\b"
)


def temperature_question(words, previous, topic):
    """Recognise an indoor estimate from concepts or a continued estimate, independently of word order."""
    if topic == "temperature_effect":
        return True
    if topic not in (None, "previous", "windows", "humidity"):
        return False
    signals = _signals(words)
    if previous and previous.topic == "temperature_effect":
        if topic == "previous" or (not signals and (
                follow_up(words) or _ALL_ROOMS.search(words) or words in {"why not", "why not there"})):
            return True
    if _GREETING.fullmatch(words) or "windows" in signals:
        return False
    return bool(_THERMAL.search(words) and (
        "humidity" in signals or previous and previous.topic in {"temperature_effect", "windows", "humidity"}
        or thermal_advice(words)
    ))


def thermal_advice(words):
    """An explicit HI advice enquiry is about indoor humidity, even without 'RH'."""
    return bool(_PRODUCT.search(words) and _THERMAL.search(words)
                and re.search(r"\b(?:advice|guidance|recommend(?:ations?|s)?|suggest(?:ions?|s)?)\b", words))


# The two conditions describe one moisture enquiry. Keep the ordinary
# mixed-topic veto for alternatives involving other topics or locations.
_RISK_CONTEXT = frozenset((
    "hi humidity intelligence please can could would do does is are has have been be i we you it "
    "my our the a an for on about to at or and any both either of in with me what how tell show give "
    "check report reports reported reporting flag flags flagged detect detected record recorded "
    "see seeing indicate need aware worried concerned should us right now currently current latest last "
    "house home whole anywhere condensation mould mold risk risks event events alert alerts warning warnings"
).split())


def moisture_enquiry(words):
    """Return the scope of a paired risk enquiry, leaving any unknown place unresolved."""
    # Existential "are there any risks" has no location. A trailing
    # "there" could refer to a particular room and cannot mean the house.
    tokens = set(re.sub(r"\b(?:is|are|has|have) there\b", "", words).split())
    room = "there" in tokens
    tokens.discard("there")
    if (not tokens <= _RISK_CONTEXT or "condensation" not in tokens or not tokens & {"mould", "mold"}
            or not tokens & {"risk", "risks", "event", "events", "alert", "alerts", "warning", "warnings"}):
        return None
    return "room" if room else "house"


_GROUP_CONTEXT = frozenset((
    "hi humidity intelligence relative rh our home house currently right now already still are is sitting "
    "please can could would you i have get give me tell name names identify list show read out all any "
    "of for with at on inside within in above over below under the which what rooms ones areas those "
    "these that their them target targets band range normal desired recommended high low too where and "
    "outside off or both"
).split())
_POSITION_WORDS = {
    "in_range": {"on", "in", "within", "inside", "at"},
    "above_target": {"above", "over", "high"},
    "below_target": {"below", "under", "low"},
}


def humidity_group(words):
    """A property selects a fresh set of rooms, independent of the count or word order."""
    tokens = set(words.split())
    if (not tokens <= _GROUP_CONTEXT or not tokens & {"rooms", "ones", "areas", "these", "those", "them"}
            or not tokens & {"which", "what", "where", "name", "names", "identify", "list", "show", "tell"}
            or not tokens & {"target", "targets", "range", "band"}):
        return None
    # "In the house" does not say anything about the humidity position.
    rest = re.sub(r"\bin (?:the |our )?(?:house|home)\b|\bread out\b", "", words)
    terms = set(rest.split())
    positions = [key for key, synonyms in _POSITION_WORDS.items() if synonyms & terms]
    if len(positions) != 1 or terms & {"outside", "out", "off"}:
        return "clarify"
    return positions[0]


def temperature_request(fields, words, previous, *, require_scope=False):
    """Bind the estimate to the actual speaker's room or group, never to a room in a reply."""
    scope, topic = fields.get("scope"), fields.get("topic")
    if ((fields and not topic) or _GREETING.fullmatch(words)
            or ((scope == "previous" or topic == "previous") and not previous)):
        return None
    # A dictation slip is unambiguous only in the paired comparison about RH.
    if "humidity" in _signals(words):
        words = re.sub(r"\bwarning (?=(?:or|and) cooling\b)", "warming ", words)
    continuing = previous and previous.topic == "temperature_effect"
    if continuing and words in {"why not", "why not there"}:
        words = words.replace("why not", "why")
    follow = follow_up(words)
    if not _THERMAL.search(words) and not (continuing and (
            _ALL_ROOMS.search(words) or follow in {"detail", "room", "rooms", "there", "conditions", "reasons", "count"})):
        return None
    if (_ACTION.search(words) or _THERMAL_ACTION.search(words) or _ALERT.search(words)
            or _DISPLAY.search(words) or _SOFTWARE.search(words) or unsupported_interval(words)
            or _signals(words) - {"humidity"} or _OTHER.search(_THERMAL.sub("", words))):
        return None
    words = re.sub(r"\b(?:are|is) there\b", "", words).strip()
    # Preserve every number and direction on a named room. A generic
    # group cannot absorb a qualifier, even a spoken room number.
    names = mentioned_rooms(_ALL_ROOMS.sub("house", _REFERENCE.sub("there", words)))
    room = spoken_room(names[0]) if names else None
    if len(names) > 1 or (names and not room):
        return None
    rest = words.replace(names[0], "", 1) if room else words
    # A short correction can supply a new explicit room even when the
    # assistant repeats the previous scope. Never take a name from the model.
    if continuing and scope == "previous" and room and spoken_room(words) == room:
        scope = "room"
    group = _ALL_ROOMS.search(rest)
    refers = _REFERENCE.search(rest)
    if require_scope and not (room or group):
        return None
    if room and (scope in ("previous", "house") or group or refers or room == "Room"):
        return None
    if not room and (refers or previous and previous.room and not group and not thermal_advice(words)):
        if not previous or not previous.room or scope == "house" or group or follow in ("rooms", "reasons"):
            return None
        room = previous.room
    if not room and (scope == "room" or scope == "previous" and previous.room and not group):
        return None
    # Protect unknown qualifiers on either side of a canonical label. Only
    # actual labels, references and generic groups have a known scope.
    clean = _ALL_ROOMS.sub("", _REFERENCE.sub("", rest))
    clean = _THERMAL.sub("", clean)
    if not _TEMPERATURE_CONTEXT.issuperset(clean.split()):
        return None
    purpose = "reason" if follow in ("detail", "reasons") else fields.get("purpose", "current")
    return request("temperature_effect", purpose, room)


# After binding a real room, group or pronoun, an unconsumed noun or
# number anywhere in the clause can be a second place or qualifier.
# Keep scope validation independent of sentence order. Never guess a
# destination from the set of room names currently shared by the owner.
_TEMPERATURE_CONTEXT = frozenset((
    "rooms humidity relative rh humid damp dry moisture air target range band comfort "
    "indoor indoors level levels high low higher lower close closer above below within towards into "
    "a an the my our i we us you me it that them this those these any some all what how which why "
    "where when instead in for about or and with if up down to at of on there near around across by from "
    "would could might does should can will may do did s are is be as was were have has get gets got "
    "making make made again too now please today back things help helps improve bring move raise "
    "affect impact reduce change work better worse bit little slightly extra more less add turn "
    "way tell check give find show explain whether hi intelligence like sense same use feel feels felt "
    "benefit needs need worth difference useful just think still also much really anywhere "
    "ones many exactly doing look considering consider so then possible possibility thanks "
    "report advice guidance recommendation recommendations suggestion suggestions offer suggest recommends suggests recommend"
).split())


def propose(fields, text, previous=None, *, air=None):
    """Confirm the requested topic and retain restrictions from the actual signed-in turn.

    A previous request is just an expiring topic and optional room. It can never
    make a topic switch, an unrecognised room or an unsupported interval valid.
    """
    words = _words(text)
    topic, scope = fields.get("topic"), fields.get("scope")
    purpose = fields.get("purpose", "current")
    if not topic or not words or _GREETING.fullmatch(words) and not overview(words):
        return None
    if (previous and previous.topic == "windows" and topic in ("windows", "previous")
            and timing_question(words)):
        if not alignment_followup(words) or scope == "room" or scope == "house" and previous.room:
            return None
        return request("windows", "detail", previous.room)
    if (_ACTION.search(words) or _DISPLAY.search(words) and not (previous and follow_up(words) == "detail")
            or _SOFTWARE.search(words)
            or _OTHER.search(words) or unsupported_interval(words)
            or re.search(r"\b(?:neither|nor|rather than|except|not (?:the |my |our )?(?:hi|check|show|tell))\b", words)):
        return None
    if topic == "previous":
        if not previous:
            return None
        topic = previous.topic
        if topic == "overview" and air == "aq":
            topic = "control"
    if air:
        words = _air_subject(words, previous, air)
        if not words or topic != ("control" if air == "aq" else "windows"):
            return None
    if topic == "temperature_effect":
        # Only the indoor resolver can select this view of the publication.
        return None
    if _CO.search(words):
        if topic not in READS[CONTROL] or not co_question(words):
            return None
        topic = "control"
    elif topic == "overview" and _ALERT.search(words):
        if not general_alert(words):
            return None
        topic = "alerts"
    if topic != "windows" and re.search(r"\b(?:outdoor|outdoors|outside|external)\b", words):
        return None
    if topic not in {"overview", "alerts"} and overview(words):
        return None
    if scope == "previous" and not previous:
        return None
    if scope == "previous" and previous.room and topic not in ROOM_TOPICS:
        return None
    names = mentioned_rooms(_REFERENCE.sub("there", words))
    room = spoken_room(names[0]) if names else None
    if len(names) > 1 or (names and not room):
        return None
    rest = words.replace(names[0], "here", 1) if room else words
    if not names and topic == "windows":
        # Retain the legacy whole-question spelling repair, including its
        # number and qualifiers. Never repair one word of a larger name.
        explicit = room_question(words)
        if explicit and explicit != "unrecognised":
            if scope != "room" and scope is not None:
                return None
            return request(topic, purpose, explicit)
    # Named scopes come only from the actual message. Resolve a pronoun
    # solely against the immediately preceding, permitted room selector.
    refers = _REFERENCE.search(re.sub(r"\b(?:are|is|was|were) there\b", "", words))
    if not room and refers and not (topic == "overview" and _product(words)):
        if not previous or not previous.room or scope == "house" or topic not in ROOM_TOPICS:
            return None
        room = previous.room
        rest = _REFERENCE.sub("here", words)
    follow = follow_up(text)
    continuation = follow is not None and follow != "room"
    # A second question may have its own unresolved place. Keep all global
    # restrictions above and isolate only clearly separate subjects here.
    parts = re.split(r"\b(?:and|also|then|plus)\b", rest)
    scoped = [part for part in parts if topic in _signals(part)]
    scope_words = scoped[0].strip() if len(scoped) == 1 and all(_signals(p) for p in parts) else rest
    if (_unknown_area(rest) or room == "Room"
            or topic in {"windows", "mould", "condensation", "humidity", "drift", "environment"}
            and not continuation and incomplete_scope(scope_words)
            or not room and topic in ROOM_TOPICS and room_question(words) == "unrecognised"
            and not re.search(r"\b(?:house|home|place|and|also|plus)\b", words)):
        return None
    explicit_house = bool(re.search(r"\b(?:house|home|all rooms)\b", rest))
    if (names and scope == "previous") or (room and (scope == "house" or explicit_house)):
        return None
    if not room and scope == "room":
        return None

    # Explicit subjects veto a conflicting choice. They are not a grammar
    # the model must match. An indirect question can have no such nouns.
    signals = _signals(rest)
    product = _product(rest)
    same = previous and previous.topic == topic
    if same and not (signals or room or continuation or product
                     or topic == "overview" and _UPDATE.search(rest) or explicit_house):
        return None
    if len(signals) > 1 and re.search(r"\b(?:or|not)\b", rest) and not alignment_followup(words):
        return None
    if alignment_followup(words) and not (same and topic == "windows"):
        return None
    if topic == "overview":
        if not (product or same) or room:
            return None
        if signals - {"environment", "room_risks"} and not (
                product and _UPDATE.search(rest) and re.search(r"\b(?:and|also|plus)\b", rest)):
            return None
    elif topic == "alerts" and (_ALERT.search(rest) or overview(words)):
        if signals - {"control", "humidity", "condensation", "mould"}:
            return None
    elif topic == "windows" and room and (not signals or signals == {"humidity"}):
        pass  # A room check asks for its humidity position and comparison.
    elif signals and topic not in signals:
        return None
    elif not signals:
        # A fresh, indirect question may be spoken without punctuation. Keep
        # short references tied to context and general updates on overview.
        if product and _UPDATE.search(rest):
            return None
        if not (same or room):
            if follow in {"detail", "conditions", "there", "latest", "progress", "count", "rooms", "reasons"}:
                return None
            if not product and (scope != "house" or len(words.split()) < 3):
                return None
    if (same and not signals and not room and not explicit_house and not continuation
            and re.match(r"^(?:and|now|instead|(?:what|how) about|i meant?) (?!now$|there$)", words)):
        # A new unnamed object is not a reference to the earlier room.
        return None
    if topic == "fan_reports" and not same and not re.search(r"\b(?:on|off|running|reporting|reports?)\b", rest):
        return None
    if topic == "equipment" and not same and not re.search(r"\b(?:equipment|do|help|dry|remove|function)\b", rest):
        return None
    if topic == "room_risks" and not (room or "rooms" in rest.split() or same):
        return None
    if previous and previous.room and not room and topic in ROOM_TOPICS and not explicit_house and continuation:
        if scope == "house":
            return None
        room = previous.room
    if previous and previous.room and scope == "previous" and room != previous.room:
        return None
    return request(topic, purpose, room)


def display_question(words):
    return bool(_DISPLAY.search(words))


def update_without_subject(words):
    """A resident may complete an unresolved request by naming HI next turn."""
    return bool(
        re.search(r"\b(?:summary|update|overview|latest)\b", words)
        and not (_signals(words) or _PRODUCT.search(words) or _OTHER.search(words) or _DISPLAY.search(words)
                 or _ACTION.search(words) or _SOFTWARE.search(words) or unsupported_interval(words)
                 or mentioned_rooms(words) or _unknown_area(words) or re.search(r"\b(?:about|from|on) \w+", words))
    )


def response(reply):
    """Keep the same delivery protections for both evidence clients."""
    data = asdict(reply)
    data["delivery"] = delivery(reply)
    if data["delivery"] == "explain":
        facts = data["facts"]
        required = facts.get("precautions") or facts.get("duration") or facts.get("notice")
        if reply.reason == "mixed" and facts.get("room_counts", {}).get("adverse"):
            caution = adverse_sentences(adverse_reasons(facts["room_counts"], facts["comparisons"]))
            required = " ".join(filter(None, (caution, required)))
        if required:
            data["required"] = required
    return data
