"""Deterministic, public dashboard help. This module has no access to HA state."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .conversation import (
    airing_list, asks_for_explanation, count_focus, follow_up, normalise, one_edit, question_words,
    room_connectors, room_question, spoken_room, window_change,
)
from .evidence_request import co_question, display_question, incomplete_scope, overview, software_update
from .dashboard_topics import (
    COMPATIBLE_GUIDES,
    GUIDE_REVISION,
    LAYOUTS,
    TOPICS,
    drift_colour,
    logo_gesture,
    logo_tap,
)

_OUTPUTS = r"(?:(?:all|any|some) )?(?:(?:of )?(?:the|my|our) )?(?:(?:hi|humidity intelligence) )?outputs?(?: devices?)?"
_OUTPUT_STATUS = r"working(?: (?:correctly|properly|ok))?|healthy|reporting"
_OUTPUT_NEEDS = r"needs? (?:any )?(?:maintenance|(?:(?:my|our|your) )?attention|servicing|a refill|a new filter)"
_NOTICES = r"(?:(?:are|is) there |(?:do we|does hi) have |have we got )?(?:any |some )?"
_NOTICE_TYPES = r"(?:notices?|advice|warnings?|issues?|problems?|maintenance)(?: (?:on|from) hi)?"


def output_follow_up(question):
    """Only with a recent Outputs subject or an explicit selection."""
    return re.fullmatch(
        rf"{_NOTICES}{_NOTICE_TYPES}|(?:do|does) (?:any of them|they|any) {_OUTPUT_NEEDS}"
        rf"|are (?:they|they all|all of them) {_OUTPUT_STATUS}"
        r"|what (?:maintenance is needed|needs maintenance|are the notices|are they|should i check)",
        question_words(question),
    )


# These are whole questions, never keyword searches. Map to the card subject so
# MCP and shared clients use the same live evidence and the same layout checks.
_LIVE_QUESTIONS = {
    "logo": re.compile(
        r"(?:is it worth|should (?:i|we)|could (?:i|we)) (?:letting|let) (?:some |a little )?fresh air in"
        r"|(?:do we need|could we use) (?:some )?fresh air|(?:any|what s the) advice on (?:airing|the windows)"
        r"|"
        r"(?:would it help to|(?:should|could|can|shall) (?:i|we)|is it worth) (?:crack|cracking|open|opening) "
        r"(?:(?:a|the|any|some|our|my|all) )?windows?(?: a little| for a bit)?"
        r"|(?:would|could) (?:some )?(?:fresh air|airing(?: out)?(?: the house)?) help"
        r"|(?:is it worth|would it be worth) (?:airing out|airing|ventilating) (?:the house|the flat|the home)"
        r"|(?:(?:why )?should (?:i|we)|do (?:i|we) need to) "
        r"(?:open (?:the windows?|a window|windows)|air (?:the house|the home|out the house))"
        r"|would opening (?:the windows?|a window|windows) help"
        r"|is (?:now |it )?a good time to open (?:the windows?|a window|windows)"
        r"|why does (?:hi|humidity intelligence) recommend (?:ventilation|opening the windows)"
        r"|why is (?:hi|humidity intelligence) (?:recommending (?:ventilation|opening the windows)"
        r"|advising against opening the windows)"
    ),
    "control": re.compile(
        r"(?:what s going on with|what s up with|how come) (?:the |my )?(?:extractor )?fan(?: is (?:on|running|off))?"
        r"|"
        r"(?:what s|what is) keeping (?:the |my )?(?:extractor |ventilation )?fan (?:on|running)"
        r"|why is (?:the |my )?(?:fan|extractor|extraction) (?:running|on|off)"
        r"|why is hi running the fan|what did hi decide"
        r"|what is (?:the |my )?(?:fan|extractor) doing"
        r"|why is (?:the |my )?extractor fan (?:on|off|running)"
    ),
    "stability": re.compile(
        r"(?:how s|how is) (?:our |my |the )?(?:stability )?score (?:doing|looking)"
        r"|(?:(?:how )?has (?:the |my )?(?:stability )?score (?:changed|moved)"
        r"|did (?:the |my )?(?:stability )?score (?:drop|rise|go up|go down)"
        r"|why is (?:the |my )?stability score unavailable"
        r"|what happened to (?:the |my )?stability score)"
    ),
    "humidifier": re.compile(
        r"(?:should|do) (?:i|we) (?:need to )?(?:run|use) (?:our |the )?humidifier"
        r"|is (?:humidification|more humidity) needed|does the house need humidification"
        r"|does (?:hi|humidity intelligence) (?:think|say) (?:we|i) need (?:humidification|more humidity)"
        r"|do (?:we|i) need (?:humidification|to humidify)"
        r"|do (?:we|i) need (?:more humidity|the humidifier)"
        r"|should (?:we|i) add (?:moisture|humidity)|does hi want the humidifier on"
        r"|does the humidifier need to run|is the humidifier (?:running|on)|are the humidifiers on"
    ),
    "outputs": re.compile(
        r"(?:is anything|are any (?:outputs|devices)) (?:not reporting|offline|missing)"
        r"|are (?:the |my |our )?(?:(?:hi|humidity intelligence)(?: s)? )?(?:outputs|devices) (?:reporting|healthy)"
        r"|is everything reporting|are there any output warnings|is anything missing"
        r"|is (?:all )?(?:my |the )?equipment (?:reporting|working properly)"
        rf"|(?:is|are) {_OUTPUTS} {_OUTPUT_STATUS}"
        rf"|(?:do|does) {_OUTPUTS} {_OUTPUT_NEEDS}"
        rf"|{_NOTICES}(?:hi )?outputs?(?: device)? {_NOTICE_TYPES}"
        rf"|{_NOTICES}(?:hi )?(?:filter(?: replacement)?|refill|cleaning|low battery) (?:notices?|warnings?)"
        rf"|(?:what|which) {_OUTPUTS} {_OUTPUT_NEEDS}"
        r"|what output (?:advice|notices) (?:does hi have|are there)"
    ),
}


def _query(words):
    words = words.strip().removeprefix("bella ").removeprefix("please ").removesuffix(" please")
    return words.removesuffix(" right now").removesuffix(" now").removesuffix(" please")


# A complete topic choice can start a new question without a previous turn.
# Correct only a whole topic. Never drop a time range, room or second request.
_CHOICES = {
    "stability": ("stability", "stability score", "score", "stability rating"),
    "control": ("fan", "extractor", "extractor fan", "air control", "current air control", "control",
                "mechanical ventilation"),
    "logo": ("windows", "window advice", "ventilation guidance", "airing", "airing advice", "fresh air"),
    "humidifier": ("humidification", "humidifier", "humidifiers"),
    "outputs": ("outputs", "output monitoring", "equipment reporting", "output warnings"),
    "overview": ("dashboard", "dashboard help", "card help"),
}
_CHECK_IN = re.compile(
    r"(?:(?:how s|hows|how is|how are we doing with|what s happening with|what s going on with) "
    r"(?:hi|humidity intelligence)(?: doing| looking| getting on)?"
    r"|(?:give me |can i (?:get|have) )?(?:a |an )?(?:quick )?(?:hi|humidity intelligence) "
    r"(?:update|summary|overview|check in|status)|(?:what is|what s|whats) "
    r"(?:hi|humidity intelligence) doing)(?: today)?"
)
_INTRO = re.compile(
    r"^(?:(?:can|could|would) you (?:please )?)?"
    r"(?:tell me |give me |can i (?:get|have) )?"
    r"(?:(?:what s (?:going on|happening) with|what s|whats|what is|how s|hows|how is|"
    r"how are we doing (?:on|with)|how are|what about|how about|where (?:we re|are we) at with|"
    r"(?:an update|the latest|the lowdown|the story) on|about|show me|check|"
    r"let s (?:do|go with)|i ll (?:take|go with)|"
    r"i mean|and) )?(?:(?:the|my|our) )?(?:(?:latest|current) )?(?:(?:hi|humidity intelligence)(?: s)? )?"
)
_ENDING = re.compile(r"(?: doing| looking| getting on| status| update)?(?: today)?$")


def _one_typo(text, label):
    """One edit in a distinctive label, including adjacent transposition."""
    return len(label) >= 7 and label != "control" and one_edit(text, label)


def conversation_choice(text):
    """Recognise a check-in or a single named topic, independent of the client."""
    query = question_words(text)
    if _CHECK_IN.fullmatch(query) or overview(query):
        return "check_in"
    if re.fullmatch(r"(?:do we have|have we got|is there) (?:a |the |our )?(?:stability )?score(?: yet)?"
                    r"|is (?:the |my |our )?(?:stability )?score (?:ready|available)(?: yet)?", query):
        return "stability"
    # A source after a topic identifies HI just as it does before the topic.
    # Retain place, time and other qualifiers for the ordinary scope checks.
    query = re.sub(r" (?:from|on|with) (?:hi|humidity intelligence)$", "", query)
    noun = _ENDING.sub("", _INTRO.sub("", query)).removeprefix("any ")
    if noun in {"stability scoot", "stability ah scoot"}:
        return "stability"
    for subject, labels in _CHOICES.items():
        if noun in labels:
            return subject
    if not re.fullmatch(r"[a-z]+(?: [a-z]+)*", noun):
        return None
    matches = {key for key, labels in _CHOICES.items() if any(_one_typo(noun, label) for label in labels)}
    return matches.pop() if len(matches) == 1 else None


def _live_subject(words):
    count = count_focus(words)
    if count == "reports":
        return "outputs"
    if count == "score_count":
        return "stability"
    if airing_list(words) or room_question(words) or window_change(words):
        return "logo"
    return next((key for key, pattern in _LIVE_QUESTIONS.items() if pattern.fullmatch(question_words(words))), None)


# Prefer an explicitly selected topic. Otherwise resolve a visible label or
# household phrase. Don't assign a subject from colour alone.
_WARNING_LOCATION = (
    r"(?:beside|next to|alongside) (?:the )?(?:aq|air quality|ready|zone (?:1|2|one|two))"
)
# A chip may end in a room and zone. Never turn that free text into
# evidence, a room lookup or a second request.
_WARNING_CONDITION = (
    r"(?:humidity|mould|mold|condensation) (?:danger|risk)"
    r"(?: (?!now\b|currently\b|today\b|right now\b|active\b|showing\b|why\b|and\b|or\b|then\b|also\b)\w+){0,8}"
)
_WARNING_CURRENT = re.compile(
    r"(?:why (?:is|s|are|do i see|am i seeing)|what (?:is|s) causing|what triggered|is) "
    r"(?:(?:there|the|a|this|an|that|amber) )*warning(?: chip)?"
    rf"(?: {_WARNING_CONDITION})?(?: (?:there|showing|active|on|now|right now|currently|today))*"
)


def _current_warning(words):
    """A current condition near a response chip needs an authorised control read."""
    if "warning" not in words.split() or _HISTORY.search(words):
        return False
    if re.search(r"\b(?:outputs?|equipment|stability|score|history|and|also|then|or)\b", words):
        return False
    # Allow natural word order around the two anchors. A location alone,
    # e.g. “what does the warning next to AQ mean?”, stays a definition.
    if re.search(rf"\b{_WARNING_LOCATION}\b", words):
        return bool(re.fullmatch(
            r"(?:why (?:is|s|are|do i see|am i seeing)|is|how come(?: i see)?|"
            r"what (?:triggered|caused|is causing|s causing)) "
            r"(?:it showing |there )?(?:the |a |an |this |that )?"
            r"(?:amber |humidity |condensation |mould |mold )?warning(?: chip)?"
            rf"(?: showing| active)? {_WARNING_LOCATION}"
            r"(?: there| showing| active| on)?(?: now| right now| currently| today)?", words
        ))
    return bool(_WARNING_CURRENT.fullmatch(words))


_WARNING_LABEL = re.compile(
    r"(?:(?:what does|what is|what s|explain|tell me about) )?(?:the |this )?(?:amber )?warning "
    rf"(?:chip|(?:chip )?{_WARNING_LOCATION}|{_WARNING_CONDITION})(?: mean)?"
)
_PHRASES = (
    ("top", r"(?:four|4|top) (?:circles|tiles|top badges)|(?:badges at the top|top row|top badges)"),
    ("lower", r"(?:lower|bottom|below the panel|below current air control) (?:four |4 )?badges|status badges|four badges below"),
    ("close", r"close button|dismiss|close (?:the )?(?:panel|dialog|graph)|button (?:says |marked )?close"),
    ("closing", r"consider closing|recheck humidity before closing|closing advice"),
    ("contact", r"contact|(?:door|window) (?:is |says |reports? )?closed|closed (?:door|window)"),
    ("effort", r"effort|requested minutes|fan on minutes|extraction minutes|who started|did hi start"),
    ("graph", r"target graph|marker|last reported|sample evidence|lit centre|lit center|indoor graph"),
    ("rooms", r"most rooms|this room|whole house advice|room advice|different rooms|room exception"),
    ("logo", r"logo|ventilation guidance|recommend(?:s|ing)? (?:ventilation|airing)|window advice|airing advice|mini card|open (?:the )?windows?"),
    ("drift", r"drift|7 day|seven day|percentage points?|pp|baseline 25|humidity only 25"),
    ("condensation", r"condensation|dew point"),
    ("mould", r"mould|mold"),
    ("stability", r"stability|score|halo"),
    ("zone1", r"zone (?:1|one)|cooking"),
    ("zone2", r"zone (?:2|two)|bathroom mode"),
    ("humidifier", r"humidifi(?:er|ers|cation)|mist|isolation|isolated|retrying"),
    ("adaptive", r"adaptive|outputs (?:and )?controls|output notices?|refill|filter notice|lost coverage"),
    ("outputs", r"outputs?|everything healthy|fan shows|fan on|devices reporting|native list"),
    ("manual", r"manual|override|auto mode"),
    ("system", r"system|armed|disabled control"),
    ("footer", r"revision|footer|hacs|marketplace|software update|view update|update indicator"
               r"|ui (?:current|update|unverified|differs)|(?:ui|card|dashboard) (?:currently )?(?:up to date|current|out of date)"),
    ("humidity_strip", r"humidity (?:strip|chips?|delta|row)|(?:room|level) humidity|humidity by level"),
    ("pollution", r"pollution|pollutant|voc|pm2 5|iaq|concentration|(?:air quality|aq) (?:index|chips?|readings?|row|strip)"),
    ("temperature", r"temperature|slope|comfort band"),
    ("readings", r"measurement|measurements|readings|reading strips?|sensor rows?|chip rows?"),
    ("ready", r"ready"),
    ("aq", r"aq|air quality"),
    ("reason", r"reason|which (?:action|response) won|why (?:is|did) (?:hi|the fan)|who decided"),
    ("control", r"current air control|controller|control panel|status chip|equipment status|gate|co emergency|telemetry unavailable"),
    ("humidity", r"humidity|house average|relative humidity|rh"),
    ("overview", r"dashboard|whole card|how do i read|where do i start|show me around"),
)
_HISTORY = re.compile(
    r"\b(last (?:night|week|month|year|hour|evening|monday|time)|yesterday|earlier|what happened|"
    r"who started|did hi start|why did|when did|why was|why were|ago|was it|used to|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|(?:this|that) (?:morning|afternoon|evening)|"
    r"before breakfast|during the night|in the past|at \d+|\d+ *(?:am|pm)|overnight|previously|since|last \d+|past \d+|"
    r"(?:\d+|one|two|three|six|twelve) (?:days?|weeks?|hours?|minutes?|months?|years?)|"
    r"(?:last|past|previous) (?:day|weekend|quarter|season|night|morning|afternoon))\b"
)
_GENERAL = re.compile(
    r"\b(mean|meaning|represent|tapping|holding|sometimes|usually|generally|in general|"
    r"what happens if|can it|explain the difference|what does|definition|how does|"
    r"where|positioned|located|next to|at the top|at the bottom|"
    r"(?:above|below|under|beside) (?:the |a )?(?:panel|logo|status|chip|badges?|readings?))\b"
)
_CURRENT = re.compile(
    r"\b(now|currently|why is|why are|is it running|is everything healthy|is it producing|"
    r"is my|do i need|should i|has the score|are (?:my |the )?outputs reporting)\b"
)
_COMMAND = re.compile(r"^(?:bella )?(?:(?:please|can you|could you) )*(?:turn|toggle|switch|open|close|set|enable|disable|pause|resume|operate|start|stop)\b")
_COLOURS = r"(?:red|green|purple|pink|gold|blue|grey|gray|teal|rust|yellow|amber|white|glowing|lit)"


@dataclass(frozen=True)
class BadgeQuery:
    """Internal routing metadata. A room is a request, never a disclosure grant."""
    kind: str
    room: str | None = None
    detail: bool = False
    with_control: bool = False
    device_question: str | None = None

    @classmethod
    def from_guide(cls, guide):
        return cls(guide["live_badge"], guide.get("requested_room"),
                   bool(guide.get("badge_detail")), bool(guide.get("with_control")), guide.get("device_question"))


_ENVIRONMENT = {
    "humidity": r"(?:(?:house|home|indoor|relative|average|house average) )?humidity(?: level| percentage)?|rh",
    "mould": r"(?:mould|mold)(?: risk| level)?|risk of (?:mould|mold)",
    "condensation": r"condensation(?: risk| level)?|risk of condensation",
    "drift": r"(?:(?:7|seven) day )?(?:humidity )?drift",
}
_STATUS = {
    "zone1": r"zone (?:one|1)",
    "zone2": r"zone (?:two|2)",
    "ready": r"(?:hi )?(?:ready(?: and monitoring)?|monitoring(?: conditions)?)",
    "aq": r"(?:(?:the )?air quality|aq)(?: control| response)?",
    "humidifier": r"humidification|(?:the )?humidifiers?",
    "control": r"(?:the )?(?:(?:current )?air control(?: panel)?|control panel|automatic control)",
}


def logo_follow_up(text):
    """Identify a gesture only when the conversation or selection supplies the logo."""
    match = re.fullmatch(
        r"(?:and )?(?:(?:what (?:happens )?)?(?:if|when) i |(?:what|how) about )"
        r"(?:just )?(tap|tapping|hold|holding|press and hold) it", question_words(text),
    )
    if not match:
        return None
    return "tap" if match[1].startswith("tap") else "hold"


def _attention(question):
    """Match the complete request. A stray qualifier must never expand the room scope."""
    q = question_words(question).removesuffix(" today")
    # Keep the two requests distinct. Never discard a room or time qualifier.
    fans = r"(?:the |our |my |any )?(?:(?:hi|humidity intelligence)(?: s)? |extractor |ventilation )?fans?"
    ask = r"(?:(?:so )?you (?:can t|cannot|can) (?:currently )?|(?:can|could) you )tell me (?:if|whether) "
    if re.fullmatch(rf"(?:(?:are|is) {fans}|{ask}{fans} (?:are|is)) (?:currently )?(?:on|running|runing|off)", q):
        return BadgeQuery("equipment", device_question="fan_reports")
    if re.fullmatch(
        r"(?:(?:can|could) you tell me )?how many (?:of (?:the|our) )?"
        r"(?:(?:hi|humidity intelligence)(?: s)? )?(?:mapped )?(?:fans|fan outputs) "
        r"are (?:currently )?(?:reported |reporting )?(?:on|running|runing)", q,
    ):
        return BadgeQuery("equipment", device_question="fan_reports")
    owner = r"(?:hi|humidity intelligence) (?:currently )?"
    if re.fullmatch(
        rf"(?:{ask}|does ){owner}(?:(?:owns?|has|have) (?:the )?fan control"
        rf"|(?:controls?|(?:has|have) control of) {fans})"
        rf"|is {owner}(?:in control of|in charge of|controlling) {fans}"
        rf"|who (?:owns fan control|(?:controls|is controlling) {fans})", q
    ):
        return BadgeQuery("equipment", device_question="fan_control")
    detail = q.endswith(" in detail") or q.startswith("in detail ")
    q = q.removeprefix("in detail ").removesuffix(" in detail")
    q = re.sub(r"^(?:(?:can|could|would) you )?(?:please )?(?:tell me |show me |list )?", "", q)
    q = re.sub(r"\b(?:mold|muold|moudl)\b", "mould", q)
    q = re.sub(r"\b(?:romos|roooms|roosm)\b", "rooms", q)
    q = q.replace("humidity intelligence", "hi")
    rooms = r"(?:(?:which|what|do any|are there any) rooms?|where)"
    named = (re.fullmatch(r"(?:what are the (?:mould and condensation )?risks in|"
                          r"why (?:didn t|did not) hi boost) (.+)", q)
             or re.fullmatch(r"why (?:didn t|did not) (.+) get a boost", q))
    if named:
        if room := spoken_room(named[1]):
            return BadgeQuery("rooms_risk", room, detail=detail, with_control=q.startswith("why"))
        return None
    risk = r"(?:mould|condensation)(?: (?:or|and) (?:mould|condensation))?"
    if re.fullmatch(
        rf"(?:{rooms} (?:need(?:s)? (?:attention|help)|(?:are |is )?at risk|should i (?:check|look at))"
        rf"|{rooms} (?:are |is |have |has |show |with |is there |do we have )?(?:at |a |any )?"
        rf"(?:risk (?:of|for) {risk}|{risk} risks?)|(?:check |show |all )?{risk} risk (?:by room|in (?:all|each) rooms?))"
        r"(?: and (?:why|what (?:is|s) hi doing(?: about (?:it|them))?|why is the fan on))?", q,
    ):
        kinds = [k for k in ("mould", "condensation") if k in q.split()]
        return BadgeQuery("rooms_" + (kinds[0] if len(kinds) == 1 else "risk"),
                          detail=detail or q.endswith(" and why"),
                          with_control="hi doing" in q or "why is the fan on" in q)
    if re.fullmatch(
        r"(?:how does (?:a |the )?fan affect (?:the )?humidity"
        r"|what (?:can|does|is) (?:the |our )?(?:selected )?(?:equipment|fan|purifier|air purifier|extractor) "
        r"(?:(?:actually |designed to )?do|for|capable of)"
        r"|(?:can|does|will|would|is) (?:a |an |the |our )?(?:selected )?"
        r"(?:equipment|fan|air purifier|purifier|extractor|humidifier|dehumidifier|ioniser|ionizer) "
        r"(?:actually )?(?:help(?: with (?:this|humidity|mould|condensation))?|dry(?:ing)? (?:the |this )?(?:air|room|house)"
        r"|(?:remove|removing|reduce|lower|extract) (?:the )?(?:humidity|moisture)))", q,
    ):
        device = next((w for w in q.split() if w in {
            "fan", "purifier", "extractor", "humidifier", "dehumidifier", "ioniser", "ionizer"
        }), None)
        return BadgeQuery("equipment", detail=detail, device_question=device)
    return None


def _live_badge(question, selected):
    """Resolve complete present-tense requests without erasing room or time qualifiers."""
    q = question_words(question).removesuffix(" today")
    q = re.sub(r"^(?:can|could|would) you (?:please )?(?:tell me |check )?", "", q)
    q = q.replace("currently ", "").removesuffix(" currently")
    if (_GENERAL.search(q) or _HISTORY.search(re.sub(r"\b(?:seven|7) day drift\b", "drift", q))
            or re.search(r"\b(?:explain|badge meaning|calculate|calculated|definition|history|on my screen)\b", q)):
        return None, None
    if co_question(q):
        return "co_status", None
    q = re.sub(r"\b(?:humdity|humidty|humdidity)\b", "humidity", q)
    q = re.sub(r"\b(?:muold|mou[l]?d|molud|moudl)\b", "mould", q)
    q = re.sub(r"\b(?:condensaton|condensaiton|condesnation)\b", "condensation", q)
    q = re.sub(r"\b(?:dirft|drfit)\b", "drift", q)
    if re.fullmatch(r"(?:and )?(?:what about|how about) (?:the )?(?:hi )?notifications?", q):
        return "notification", None
    if re.fullmatch(r"(?:did hi request (?:a )?visual alert|are there (?:any )?(?:active )?notifications?"
                    r"|is (?:the |an? |my |any )?(?:hi )?notifications?(?: active| on| pending| sent| delivered)?"
                    r"|(?:did|has) hi (?:send|sent) (?:an? |the )?notification|(?:was|is) (?:my |the )?notification delivered)", q):
        return "notification", None
    if re.fullmatch(r"(?:any|what|which) (?:hi warnings?|warnings? (?:from|on) (?:hi|humidity intelligence))", q):
        return "control", None
    panel = re.sub(r"\bhumidity intelligence\b", "hi", q)
    panel = re.sub(r" (?:on|from|in|for|with) hi$", "", panel)
    if re.fullmatch(r"(?:is there|are there|do we have|have we got|has hi (?:got|recorded)|does hi have|is hi showing) "
                    r"(?:(?:an?|any|active|hi|mould|mold|moisture|humidity|condensation|co|current) )*alerts?(?: active)?"
                    r"|is hi in alert mode|(?:any|what|which|and|what about|how about) (?:hi )?(?:active )?"
                    r"(?:(?:mould|mold|humidity|condensation|moisture) )?alerts?(?: are active| i should know about)?"
                    r"|(?:hi )?(?:active )?alerts"
                    r"|(?:is|are) (?:the |an? |any )?(?:hi )?alerts? (?:active|on)"
                    r"|(?:what|which) zone(?:s)? (?:is|are) (?:active|running|selected|on)"
                    r"|(?:what|which) (?:(?:is|s) )?(?:the )?(?:current )?(?:hi |air control )?(?:mode|alert|control status)"
                    r"|what (?:is|s) (?:the )?(?:current )?air control doing|is hi (?:on hold|in a hold|paused)", panel):
        return "control", None
    if re.fullmatch(r"is (?:hi|humidity intelligence|(?:the )?(?:current )?air control) "
                    r"(?:showing )?ready(?: and monitoring)? or (?:is there |showing |in )?(?:an? )?alert(?: mode)?", q):
        return "control", None
    # A named zone is unambiguous on its own in a status follow-up.
    # A bare label or a question about its meaning still opens the guide.
    if match := re.fullmatch(
        r"(?:(?:and )?(?:what about|how about)|and|what (?:is|s) the status of) "
        r"(?:the )?zone (one|two|1|2)(?: then)?", q
    ):
        return ("zone1" if match[1] in {"one", "1"} else "zone2"), None
    if re.fullmatch(r"(?:and )?is (?:the )?zone (?:one|two|1|2) (?:active|on|selected)(?: as well| too)?", q):
        q = q.removeprefix("and ").removesuffix(" as well").removesuffix(" too")
    for subject, phrase in _STATUS.items():
        if re.fullmatch(rf"(?:is|are|what is|what s|how is) (?:the |my |our )?(?:{phrase})"
                        r"(?: active| selected| running| on| off| idle| status| doing| in use)?", q):
            return subject, None
    if selected in (*_ENVIRONMENT, *_STATUS) and re.fullmatch(
        r"(?:what (?:is|s) (?:it|the (?:value|reading|status|risk))|is (?:it|this) (?:active|on|high|low)|how is it|why|why now)", q
    ):
        return selected, None
    if q in ("what is condensation risk", "what is mould risk", "what is mold risk",
             "what is drift", "what is humidity") and not re.search(r"\b(?:now|currently|today)\b", normalise(question)):
        return None, None
    intro = (r"(?:(?:what is|what s|whats|how is|how s|hows|how are|what about|how about|and|show me|check|"
             r"is|is there|do we have|are we at|should i worry about|should i be worried about|"
             r"why is|tell me|how high is|how low is|what are) )?(?:(?:the|my|our|any|a|an|current|hi) )*")
    ending = r"(?: high| low| elevated| ok| safe| a concern| in range| within target| getting worse| doing| reading| status)?"
    if re.fullmatch(intro + r"(?:four top badges|top (?:badges|row)|house conditions|environmental summary|humidity and risk summary)", q):
        return "top", None
    for key, pattern in _ENVIRONMENT.items():
        if re.fullmatch(intro + rf"(?:{pattern})" + ending + r"(?: (?:in|for) (?:the |our |my )?(?:house|home))?", q):
            if q in (key, "7 day drift", "seven day drift", "mould risk", "condensation risk") and q == normalise(question):
                continue
            return key, None
        if key not in ("mould", "condensation"):
            continue
        match = (re.fullmatch(rf"what (?:would|could) help with (?:the )?(?:{pattern}) (?:in|for) (.+)", q)
                 or re.fullmatch(intro + rf"(.+?) at risk of {key}", q)
                 or re.fullmatch(rf"does (?:the |our |my )?(.+?) have (?:a |any )?(?:{pattern})", q)
                 or re.fullmatch(intro + rf"(?:{pattern})" + ending + r" (?:in|for) (.+?)" + ending, q)
                 or re.fullmatch(intro + rf"(.+?) (?:{pattern})" + ending, q))
        if match:
            if match[1] in ("house", "home", "whole house", "whole home"):
                return key, None
            room = spoken_room(match[1])
            return (key, room) if room else ("unknown_room", key)
    return None, None


def unresolved_risk(question):
    """Return only the risk type for a room clarification in Assist."""
    topic, kind = _live_badge(question, None)
    return kind if topic == "unknown_room" else None


def _clarify(text):
    return {"status": "clarify", "answer": text}


def _resolve(words, selected, layout):
    if selected:
        return selected
    if words in {"is it running", "is it running now", "is it on", "is it on now"}:
        return _clarify("Do you mean a request for ventilation, a fan’s reported state or a humidifier?")
    if "drop" in words and "top" in words:
        return _clarify("Do you mean the Humidity badge or the ventilation logo?")
    if ("drift" in words and ("score" in words or "stability" in words)
            or "dash or a percentage" in words or words in {"baseline", "25"}):
        return _clarify("Do you mean 7 Day Drift history coverage or Stability Score collection?")
    if "logo" in words and "aq" in words.split():
        return "logo_and_aq"
    if "×" in words.split():
        return "close"
    if re.search(r"\b(?:close|closed|closing)\b", words) and not re.search(
        r"contact|button|dismiss|window|door|consider|panel|graph|dialog|advice|×", words
    ):
        return _clarify("Do you mean a Closed contact, Consider closing advice or the Close button?")
    if re.search(r"\b" + _COLOURS + r"\b", words) and not any(
        re.search(r"\b(?:" + pattern + r")\b", words) for _, pattern in _PHRASES[:-1]
    ):
        return _clarify("Which item is coloured, the logo, a badge or a status chip?")
    if "standalone" in words and ("tap" in words or "hold" in words):
        return "logo"
    if layout == "standalone" and "tap" in words and ("headline" in words or "readings" in words):
        return "logo"
    for key, pattern in _PHRASES:
        if re.search(r"\b(?:" + pattern + r")\b", words):
            return key
    return _clarify("Which item do you mean? Tell me its label or where it appears on the card.")


def explain_dashboard(question="", *, selected=None, layout=None, revision=None):
    """Describe a documented topic. A live request is never fulfilled by static help.

    The only data supplied by the host are wording and display hints. They
    cannot stand in for an entity, a measured value, or an access decision.
    """
    if (not isinstance(question, str) or len(question) > 240
            or selected is not None and (not isinstance(selected, str) or selected not in TOPICS)
            or layout is not None and layout not in LAYOUTS
            or revision is not None and type(revision) is not int):
        raise ValueError("Invalid dashboard question or selection")
    words = normalise(question)
    words = re.sub(r"^(?:hey |hi )?bella +", "", words)
    if not selected and not words:
        return _clarify("Which dashboard item would you like explained?")
    if _COMMAND.search(words) and words not in {"close button", "close", "pause", "open"}:
        return {"status": "refused", "answer": "I can explain dashboard controls. I cannot operate them."}
    if revision is not None and (layout == "standalone" or revision not in COMPATIBLE_GUIDES):
        return {"status": "unsupported_revision",
                "answer": f"I can describe revisions 68 through {GUIDE_REVISION} of the full cards. I can’t verify that card revision."}
    # A request for “your reason” is not a selection of the Reason strip.
    # Assist can resolve it against its own conversation. Stateless callers
    # must supply the intended subject explicitly.
    if not selected and asks_for_explanation(question):
        return _clarify("Which HI answer would you like me to explain?")
    if not selected and layout != "standalone" and re.fullmatch(
        r"(?:(?:(?:can|could) you )?tell me (?:more )?about|what is) (?:hi|humidity intelligence)"
        r"|what does (?:hi|humidity intelligence) do", question_words(question)
    ):
        return explain_dashboard(selected="overview", layout=layout, revision=revision)
    if not selected and software_update(question_words(question)):
        return {"status": "unavailable", "basis": "software_update",
                "answer": "I can’t check for HI releases here. Check the integration update in Home Assistant."}
    if request := _attention(question):
        badge = request.kind
        if layout == "standalone" or (selected and not (
                badge == "rooms_" + selected or badge == "equipment" and selected in {"control", "outputs"})):
            return _clarify("Do you mean the selected item or a separate question about HI?")
        return {"status": "denied", "basis": "live_access_required", "live_badge": badge,
                "badge_detail": request.detail, "with_control": request.with_control,
                **({"requested_room": request.room} if request.room else {}),
                **({"device_question": request.device_question} if request.device_question else {}),
                "answer": "I don’t have permission here to read the current result."}
    query = room_connectors(_query(words))
    # A colour describes the resident's display. Keep it in the original words
    # for the disclaimer, but allow a complete sample question about that score.
    quantity = re.sub(rf"\b{_COLOURS} (?=stability score\b)", "", query, count=1)
    if quantity != query and count_focus(quantity) == "score_count":
        query = quantity
    if not selected and query in {"why ventilate", "why ventilation", "do we need ventilation", "why is it on"}:
        return _clarify("Do you mean window advice or mechanical ventilation?")
    # A conjunction inside one card label is not a switch to another topic.
    labels = query.replace("outputs and controls", "outputs controls").replace(
        "humidifier and isolation", "humidifier isolation"
    )
    # A room on a quoted chip is user text, never authority to read that room.
    # Resolve current questions before spatial phrases such as “next to AQ”.
    warning_now = _current_warning(words)
    warning_label = _WARNING_LABEL.fullmatch(words)
    if warning_now:
        requested, room = "control", None
    elif warning_label:
        requested, room = None, None
    else:
        requested, room = _live_badge(question, selected)
    focus = None
    # “What does HI say ...” asks for HI's recorded assessment, whereas
    # “What does the AQ badge mean?” is a question about the interface.
    aq_decision = re.fullmatch(
        r"what (?:does|did) (?:hi|humidity intelligence) say about (?:the |our )?(?:air quality|aq)",
        question_words(question),
    )
    if aq_decision:
        requested = "aq"
    elif requested == "aq" and not re.search(r"\b(active|selected|running|control|response|off|on)\b", query):
        return _clarify("Do you mean the air quality readings or whether HI selected air quality control?")
    if requested == "co_status":
        requested, focus = "control", "co_status"
    elif requested == "notification":
        requested, focus = "control", "notification"
    elif warning_now:
        focus = "alerts"
    elif requested == "control" and "ready" in words.split():
        focus = "ready_alerts" if re.search(r"\balerts?\b", words) else "ready"
    elif requested == "control" and re.search(r"\bzones?\b", words):
        focus = "zones"
    elif requested == "control" and re.search(r"\b(?:alerts?|warnings?)\b", words):
        kind = re.search(r"\b(mould|mold|humidity|condensation)\b", words.replace("humidity intelligence", "hi"))
        focus = kind[1].replace("mold", "mould") + "_alert" if kind else "alerts"
    elif requested == "control":
        focus = "panel"
    if requested == "unknown_room":
        return _clarify("Which room do you mean? Please give one room name.")
    parts = re.split(r"\b(?:and|then|also|or)\b", labels)
    choice = conversation_choice(question) if not selected and not layout and revision is None else None
    if (not choice and not requested and selected in (None, "logo", "rooms")
            and re.search(r"\b(?:windows?|airing)\b", query) and not display_question(query)
            and not (room_question(query) or window_change(query) or airing_list(query))
            and incomplete_scope(query)):
        return _clarify("Which room do you mean, or would you like whole-house window advice?")
    if len(parts) > 1 and not choice and not requested and count_focus(query) != "score_count" and any(
        _live_subject(_query(part)) or conversation_choice(part) for part in parts
    ):
        return _clarify("Which one HI result would you like me to explain?")
    if re.search(r"\b(?:tomorrow|tonight|later|next week|next month|this evening|in an hour)\b", query):
        return {"status": "unavailable", "answer": "HI can compare current conditions, but can’t forecast them."}
    live = requested or _live_subject(query)
    if requested and selected and requested != selected:
        if selected in ("control", "reason") and requested in ("zone1", "zone2", "ready", "aq"):
            focus = requested
        elif selected in ("zone1", "zone2", "ready", "aq") and requested in ("zone1", "zone2", "ready", "aq"):
            return _clarify("Do you mean the selected badge or the one in your question?")
        elif not TOPICS[requested].live or TOPICS[requested].live != TOPICS[selected].live:
            return _clarify("Do you mean the selected item or the other HI result?")
    if choice == "check_in":
        live = "control"
    elif choice == "overview":
        return explain_dashboard(selected="overview")
    elif choice:
        live = choice
    if selected in ("outputs", "adaptive") and (
        count_focus(query) in {"report_followup", "count"} or output_follow_up(query)
    ):
        live = "outputs"
    if selected == "stability" and follow_up(query) in {"latest", "progress", "count"}:
        live = "stability"
    gesture = logo_follow_up(question) if selected == "logo" else None
    if not gesture and selected in ("logo", "rooms") and follow_up(query) in {
        "detail", "rooms", "room", "there", "reasons", "conditions",
    }:
        live = "logo"
    # A fan question on Outputs asks about observed equipment. An unrelated
    # selection must never turn a score question into advice to air.
    fan_output = selected == "outputs" and live == "control" and "fan" in query.split()
    if selected and live and TOPICS[selected].live != TOPICS[live].live and not fan_output:
        return _clarify("Do you mean the selected item or the other HI result?")
    subject = selected or live or ("control" if warning_label else _resolve(words, selected, layout))
    if (
        subject in ("logo", "rooms") and not live and _CURRENT.search(words)
        and not _GENERAL.search(words)
        and re.search(r"\b(?:window|windows|airing|ventilation|air|upstairs|downstairs|there)\b", query)
        and not re.search(r"\b(?:logo|badge|card|colour|glow)\b", query)
    ):
        return _clarify("Which room do you mean, or would you like whole-house window advice?")
    if isinstance(subject, dict):
        return subject
    topic = TOPICS[subject]
    if layout == "standalone" and not topic.standalone:
        return {"status": "not_on_layout", "subject": subject,
                "answer": "That item belongs to the full Mobile or Tablet card, not the standalone ventilation card."}

    meaning, navigation = topic.meaning, topic.navigation
    if subject == "control":
        if revision in (68, 69):
            meaning = ("On this layout a warning can turn the status red even when another response"
                       " is selected. Check the reason to see what HI chose. " + meaning)
        else:
            meaning = ("The first chip shows HI’s response. An amber Warning beside it describes a"
                       " separate condition. For example, AQ can be in charge while a humidity"
                       " warning is present. A warning without a room means HI cannot confirm the"
                       " source here. Read the reason to see why a boost was skipped. " + meaning)
    elif subject == "logo":
        if layout != "standalone":
            meaning = ("On full cards with guidance enabled, the logo is centred below the top badges"
                       " and above the status chip in Current Air Control. Swipe long advice sideways. " + meaning)
        navigation = logo_gesture(layout)
    elif subject == "drift":
        meaning += " " + drift_colour(layout)
        if "25" in words:
            meaning = ("If the label is Baseline, 25% describes history coverage."
                       " Check the left Humidity badge for the house average. " + meaning)
        if "red" in words:
            meaning += " What signed pp value do you see" + ("?" if layout else " and on which layout?")

    response = {
        "status": "explained",
        "subject": subject,
        "label": topic.label,
        "basis": "card_definition",
        "layout": layout or "unspecified",
        "guide": "standalone" if layout == "standalone" else f"full_cards_{revision or GUIDE_REVISION}",
        "answer": " ".join(filter(None, (meaning, navigation))),
    }
    if focus:
        response["control_focus"] = focus
    if choice == "check_in":
        response["check_in"] = True
    if navigation:
        response["navigation"] = navigation
        if (gesture == "hold" or re.search(r"\b(?:hold|long press|press and hold)\b", words)
                or subject == "logo" and re.fullmatch(r"what (?:happens )?if i tap (?:the logo|it)", query)):
            response["answer"] = navigation
    if gesture == "tap" or subject == "logo" and re.fullmatch(
        r"(?:and )?(?:(?:what (?:happens )?)?(?:if|when) i (?:just )?tap|what about tapping) "
        r"(?:it|(?:the )?(?:hi )?(?:ventilation )?logo)", query
    ):
        response["answer"] = logo_tap(layout)
    # The badge name contains an interval. Keep any separately requested range.
    if not live and _HISTORY.search(re.sub(r"\b7 day drift\b", "drift", words)):
        response.update(status="unavailable", basis="history_not_read")
        response["answer"] += " I have no recorded interval or source selection here. Gaps are not zero."
    elif re.search(r"\b(?:snapshot|screenshot|on my screen|when i opened|when it opened)\b", words):
        response.update(status="unavailable", basis="snapshot_not_supplied")
        response["answer"] += " The open panel may show an earlier snapshot. I cannot verify its contents."
    elif (not warning_now and not warning_label and "warning" in words.split()
          and re.search(rf"\b{_WARNING_LOCATION}\b", words)):
        # A time or qualifier outside the current-warning grammar must not
        # fall through to the generic current-state read.
        return _clarify("Do you mean the warning showing now or an earlier warning?")
    elif live or (not gesture and _CURRENT.search(words) and not _GENERAL.search(words)
                  and subject != "footer"):
        if (not selected and not choice and not requested and count_focus(query) != "score_count"
                and re.search(r"\b(?:and|then|also)\b", query)):
            return _clarify("Which one HI result would you like me to explain?")
        # Without a separate authorised read, the explanation remains purely descriptive.
        if requested in (*_ENVIRONMENT, "top"):
            response.update(status="denied", basis="live_access_required", live_badge=requested)
            if room:
                response["requested_room"] = room
            if "why" in words.split() or room and "help with" in words:
                response["badge_detail"] = True
            response["answer"] += " I don’t have permission here to read the current result."
        elif topic.live:
            response.update(status="denied", basis="live_access_required", live_question=topic.live)
            if subject == "stability" and count_focus(query) == "score_count":
                response["sample_count"] = (
                    "collected" if re.search(
                        r"\b(?:collected|got|have so far|(?:do|does) "
                        r"(?:we|i|you|hi|humidity intelligence|(?:\w+ ){0,2}score) (?:still )?have)\b",
                        question_words(query),
                    )
                    else "remaining"
                )
            colour = re.search(r"\b" + _COLOURS + r"\b", words)
            if colour and not room_question(question, contextual=selected in ("rooms", "logo")):
                response["reported_colour"] = colour.group()
            response["answer"] += " I don’t have permission here to read the current result."
        else:
            response.update(status="unavailable", basis="no_live_source")
            response["answer"] += " I can explain the display, but I can’t verify that reading here."
    return response
