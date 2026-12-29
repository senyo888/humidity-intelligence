"""Signed-in Assist turns. Permission-checked evidence for conversational explanations."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections import deque
from copy import deepcopy
from dataclasses import dataclass, replace
from time import monotonic, time
from weakref import ref

from homeassistant.auth.models import TOKEN_TYPE_NORMAL
from homeassistant.components import websocket_api
from homeassistant.components.conversation.chat_log import current_chat_log
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_LLM_HASS_API
from homeassistant.helpers import chat_session, llm
from homeassistant.helpers import entity_registry as er

from .const import ASSIST_ROOMS, CONF_ASSIST_AGENTS, DOMAIN
from .helpers.assist_agents import binding
from .helpers.conversation import (
    PANEL_FOCUS,
    ROOM_MENTION,
    normalise,
    WindowFocus,
    airing_list,
    choice_reply,
    collecting_progress,
    count_focus,
    delivery,
    follow_up,
    group_sizes,
    plain_hold,
    question_words,
    room_label,
    spoken_room,
    window_focus,
)
from .helpers import evidence_request as evidence
from .helpers.equipment import fan_report
from .helpers.dashboard_help import BadgeQuery, conversation_choice, logo_follow_up, output_follow_up, unresolved_risk
from .helpers.dashboard_topics import (
    CONTROL,
    GUIDANCE,
    HUMIDIFICATION,
    MONITORING,
    MOVEMENT,
    TOPICS,
)
from .helpers.household_answers import (
    DASHBOARD,
    air_quality_answer,
    brief_decision,
    brief_panel_followup,
    explain_detail,
    missing_reports,
    panel_answer,
    reporting_count,
    sample_progress,
)
from .helpers.household_guidance import (
    DENIED, Reply, Summary, TemperatureFocus, closing_answer, compare_pair, group_references, humidity_rooms,
    other_choice, shortlist_conditions,
)
from .household import _resolve_request, _with_hint
from .household_publications import Publications

_LOGGER = logging.getLogger(__name__)
API_ID = f"{DOMAIN}_assist"
_PROMPT = (
    "For individual fan power, speed or comparison with HI targets use dashboard topic fan_reports. "
    "For current HI facts choose topic from the question and conversation, including topic changes. "
    "A general update or advice from HI means topic overview on the control tool. Use alerts for HI alerts. "
    "It covers the last decision and any included house conditions only. Skip greetings. "
    "For indoor air quality updates and triggers use control. Only report the recorded cause. "
    "For ventilation advice or the effect of opening or closing windows use windows. "
    "Opening any windows is a house windows question. For the effect of warming or cooling on relative "
    "humidity use temperature_effect, including HI heating or cooling advice. Default to house for a "
    "general enquiry and use room for a named reply. For a house enquiry about both condensation and "
    "mould risk events use alerts once, which includes current risks and the last alert check. "
    "Use windows for room names by humidity target. Any rooms means house scope. "
    "Use the full room label HI returns. A combined area is one room. Keep any partial coverage limits. "
    "Use purpose reason or detail to explain, comparison for score movement, drift or airing. "
    "Use scope room for an explicit room, previous for the same scope, house for a new household topic "
    "including an indirect question with no explicit subject. On an unambiguous follow-up use "
    "topic previous on the same tool. Ask which subject if unclear. For counts, zone or specific alert details, "
    "room groups and dashboard help send {} to keep the original focus. Never choose a group for the user. "
    "For reporting counts lead with linked readings, without claiming equipment is healthy. "
    "Keep the response concise. Answer the question first, skip repeated introductions and menus. "
    "Explain the current Reason field with control. Never quote a reason code as card text. "
    "On preserve or missing delivery or facts use only the returned answer for that part. "
) + evidence.PRESENT
_TOPICS = {
    GUIDANCE: "Use windows for airing advice or room humidity versus target. Use temperature_effect for "
              "indoor warming or cooling estimates. Never change a thermostat.",
    CONTROL: "Use overview for an HI update or general advice, alerts for recorded HI alerts, "
             "control for decisions, holds, zones or AQ. An alert check cannot establish clearance.",
    MOVEMENT: "Stability Score, collection progress and movement. Use comparison for movement only.",
    HUMIDIFICATION: "Humidification demand, command attempts and reported operation.",
    MONITORING: "Output monitoring, maintenance, reporting counts, gaps and warnings.",
    DASHBOARD: "Use {} for HI card meanings and gestures. Use topic for live humidity, risks, drift, "
               "equipment capability or fan reports. For room humidity use window advice.",
}
# A gap can keep the topic, but never a failed room label or its evidence.
# Only a verified comparison creates a choice between two rooms.
_RECHECK = frozenset({
    "collecting", "missing_readings", "gaps", "incomplete", "insufficient",
    "metadata", "stale_input", "expired", "coverage", "outdoor_unconfirmed",
    "unavailable", "invalid", "alignment", "identity", "mapping",
})
_CLARIFY = Reply(
    "unavailable",
    "clarify",
    "What would you like to check? Try “Stability Score”, “windows” or “fan”.",
)


def register(hass, entry):
    api = _Assist(hass, entry)
    api.unregister = llm.async_register_api(hass, api)
    return api


def _selected(agent, row):
    """Check the agent's saved API selection again, including on a cached turn."""
    if row.config_subentry_id:
        sub = agent.subentries.get(row.config_subentry_id)
        if sub is None or sub.subentry_type != "conversation":
            return False
        configured = sub.data.get(CONF_LLM_HASS_API)
    else:
        configured = agent.options.get(CONF_LLM_HASS_API, agent.data.get(CONF_LLM_HASS_API))
    return configured == API_ID or isinstance(configured, list) and API_ID in configured


def _live_reason(text):
    """Use the same scope and source checks as a current decision read."""
    decision = evidence.reason_subject(question_words(text))
    return decision and evidence.reason_request({}, decision, None)


async def _wait_for_fans():
    await asyncio.sleep(1)


_FAN_WORDS = frozenset("""
    a air all and any are as asked at auto can check compare compared comparing confirm current currently
    did differ different discrepancies do does each every fan fans for from give has have hi i in individual
    individually is it its just latest level levels list mapped match matches matching me mismatch mismatches
    mode modes my of off on or our percentage percentages per please power preset presets purifier
    purifiers readings reading recheck report reported reporting reports request requested requests right running
    s selected show speed speeds status target targets tell that the their them these they this those to
    ones one not no t don doesn aren vs was were what which with you again still now about how against by
    setpoint setpoints versus fast operating showing actual want wants desired switched powered
""".split())
_FAN_LOCATION = re.compile(r"\b(?:upstairs|downstairs|(?:ground|first|second) floor)\b")
_FAN_CLAUSES = re.compile(r"[?!.;,]|\b(?:and|also|then|plus)\b", re.I)


@dataclass(frozen=True)
class _FanCheck:
    name: str | None
    singular: bool = False
    first: dict[tuple[str, float, str], tuple[float, float | None]] | None = None
    detail: bool = False
    route: BadgeQuery | None = None


def _fan_request(text, previous=False, selected=None):
    """Parse the user's focus, never a model-supplied entity name or target."""
    if not isinstance(text, str) or len(text) > 240:
        return None
    words = normalise(text).replace("humidity intelligence", "hi")
    if not previous and not {"fan", "fans", "purifier", "purifiers"}.intersection(words.split()):
        return None
    words = re.sub(r"\b(?:don t|do not) change anything\b", "", words)
    words = re.sub(r"\b(?:hey )?bella\b", "", words).strip()
    # A read cannot certify a power command in another clause.
    if re.search(r"\bpower\b.*\b(?:on|off)\b", words):
        return None
    # Only a question ending in "set to" can describe a setting here.
    # Never erase an imperative in a second clause.
    if re.search(r"\b(?:is|are) (?:each|they|it|the fans?) set to[? ]*$", text, re.I):
        words = words.removesuffix(" set to") + " setpoint"
    words = re.sub(r"\bfan outputs?\b", "fans", words)
    if previous and words in {"explain", "please explain", "explain that", "why", "why is that"}:
        return _FanCheck(selected, detail=True)
    # A complete general update in another clause needs its own verified answer.
    # A device name is only a selector. The publication reader grants disclosure.
    for part in _FAN_CLAUSES.split(text):
        if part.strip() and (conversation_choice(part) == "check_in" or _live_reason(part)):
            return None
    nouns = set(words.split())
    fan = bool(nouns & {"fan", "fans", "purifier", "purifiers"})
    # In “list fan targets”, fan qualifies the whole list. Retain a
    # named or explicitly singular subject even when its data is plural.
    group = nouns & {"all", "every", "fans", "purifiers", "which", "each", "ones"}
    if not nouns & {"one", "it", "its", "this", "that"}:
        group |= nouns & {"speeds", "percentages", "targets", "mismatches", "presets", "modes", "levels"}
    if not fan and (not previous or "hi" in nouns and not nouns & {"target", "requested", "request", "match"}):
        return None
    names = list(ROOM_MENTION.finditer(words))
    names += [place for place in _FAN_LOCATION.finditer(words)
              if not any(m.start() <= place.start() < m.end() for m in names)]
    if len(names) > 1:
        return None
    if names:
        match = names[0]
        name = (_FAN_LOCATION.fullmatch(match[0]) and match[0].title()) or spoken_room(match[0])
        if not name:
            return None
        words = words[:match.start()] + " " + words[match.end():]
    else:
        name = None if group else selected
    if not set(words.split()) <= _FAN_WORDS:
        return None
    direct = nouns & {"fast", "speed", "speeds", "percentage", "percentages", "preset", "presets", "auto",
                      "match", "matches", "matching", "requested", "target", "targets", "compare",
                      "mismatch", "mismatches", "differ", "level", "levels", "each", "which", "list"}
    singular = not name and not group and bool(nouns & {"fan", "purifier", "it", "one"})
    power = bool(nouns & {"on", "off", "powered"}) and bool(nouns & {"are", "is", "they", "it", "check"})
    if fan and (direct or power or name and nouns & {"running", "status", "about", "check"}):
        return _FanCheck(name, singular)
    if previous and (direct or power or names or nouns & {"recheck", "again", "still", "now", "running"}):
        return _FanCheck(name, singular)
    return None


def requires_fan_report(text: str, *, previous: bool = False) -> bool:
    """Also guard a skipped read in a compound request, without certifying the whole turn."""
    if not isinstance(text, str) or len(text) > 240:
        return False
    return bool(_fan_request(text, previous) or any(
        _fan_request(part, previous) for part in _FAN_CLAUSES.split(text)
    ))


def requires_overview(text: str, *, previous: bool = False) -> bool:
    """Flag missing overview or current Reason reads. Never authorise an answer."""
    if not isinstance(text, str) or not text.strip():
        return False
    if _fan_request(text):
        return False
    # A conjunction can join sources of one update or separate two requests.
    # Preserve the former before considering the individual clauses.
    if conversation_choice(text) == "check_in" or _live_reason(text):
        return True
    for part in re.split(r"[?!.;]|\b(?:and|also|then|plus)\b", text, flags=re.I):
        if not (part := part.strip()):
            continue
        if part != text and (conversation_choice(part) == "check_in" or _live_reason(part)):
            return True
        if previous:
            words = re.sub(r"\bupdates\b", "update", question_words(part))
            if follow_up(part) in {"detail", "conditions"} or evidence.update_without_subject(words):
                return True
        proposed = evidence.propose({"topic": "overview", "scope": "house"}, part)
        if proposed and proposed.topic == "overview":
            return True
    return False


class _Assist(llm.API):
    requires_overview = staticmethod(requires_overview)
    requires_fan_report = staticmethod(requires_fan_report)

    def __init__(self, hass, entry):
        super().__init__(hass=hass, id=API_ID, name="HI signed-in answers")
        self.entry = entry
        self.active = True
        self.grants = None
        self.refresh()

    def refresh(self):
        # HA rejects an entire merged selection if any API vanishes. Leave an
        # empty provider on withdrawal. Retire handles from the old grant.
        grants = tuple(self.entry.options.get(CONF_ASSIST_AGENTS, ()))
        if grants != self.grants:
            self.publications = (
                Publications(self.hass, self.entry, channel=ASSIST_ROOMS) if grants else None
            )
            self.grants = grants

    def close(self):
        self.active = False
        if any(api is self for api in llm.async_get_apis(self.hass)):
            self.unregister()

    def caller(self, context):
        """Require agreement between HA's chat, connection, login and both opt-ins."""
        if (
            not self.active
            or not self.publications
            or context.assistant != "conversation"
            or context.platform == "mcp_server"
            or not context.context
            or not context.agent_id
            or not context.agent_id.startswith("conversation.")
        ):
            return None
        hass, entry = self.hass, self.entry
        if (
            entry.state is not ConfigEntryState.LOADED
            or hass.config_entries.async_get_entry(entry.entry_id) is not entry
            or hass.data.get(DOMAIN, {}).get(entry.entry_id) is not self.publications.runtime
            or "unload_task" in self.publications.runtime
            or not any(api is self for api in llm.async_get_apis(hass))
        ):
            return None
        row = er.async_get(hass).async_get(context.agent_id)
        grants = entry.options.get(CONF_ASSIST_AGENTS)
        if (
            not row
            or row.disabled_by
            or row.platform != context.platform
            or not row.config_entry_id
            or not isinstance(grants, list)
            or tuple(grants) != self.grants
            or binding(row) not in grants
        ):
            return None
        agent = hass.config_entries.async_get_entry(row.config_entry_id)
        if (
            agent is None
            or agent.state is not ConfigEntryState.LOADED
            or agent.domain != row.platform
            or not _selected(agent, row)
        ):
            return None

        connection = websocket_api.current_connection.get()
        session = chat_session.current_session.get()
        chat = current_chat_log.get()
        # Inherited context variables can outlive the WebSocket. Core removes
        # the login subscription synchronously on close, even in a child task.
        if (
            not connection
            or connection.hass is not hass
            or not connection.refresh_token_id
            or not callable(connection.subscriptions.get("auth"))
            or not session
            or not chat
            or chat.hass is not hass
            or not chat.turn_active
            or chat.conversation_id != session.conversation_id
            or session.user_id != context.context.user_id
        ):
            return None
        user = connection.user
        login = hass.auth.async_get_refresh_token(connection.refresh_token_id)
        if (
            user.id != session.user_id
            or not user.is_active
            or user.system_generated
            or login is None
            or login.user is not user
            or login.token_type != TOKEN_TYPE_NORMAL
            or (login.expire_at is not None and login.expire_at <= time())
        ):
            return None
        hass.auth.async_validate_refresh_token(login, connection.remote)
        return user, row, login.id

    async def async_get_api_instance(self, llm_context):
        try:
            if caller := self.caller(llm_context):
                context = _Subject(llm_context.agent_id)
                tools = [_Answer(self, name, caller, context) for name in _TOPICS]
                return llm.APIInstance(self, _PROMPT, llm_context, tools)
        except Exception:  # noqa: BLE001 - isolate discovery from other providers
            _LOGGER.debug("HI Assist could not validate this conversation")
        return llm.APIInstance(self, "", llm_context, [])


@dataclass(frozen=True)
class _FollowUp:
    """Routing for a repeated structured call, without answer data or access rights."""

    tool: str
    fields: dict[str, str]
    previous: evidence.Request
    until: float


@dataclass
class _Subject:
    """One Assist API instance per chat. Remember routing only, never a tool result."""

    agent_id: str
    conversation: str | None = None
    start: int = -1
    topic: str | BadgeQuery | None = None
    selector: str | None = None
    until: float = 0
    groups: dict[int, bytes] | None = None
    count: int | None = None
    pair: bytes | None = None
    selection: str | None = None
    preceding_selection: str | None = None
    named_room_only: bool = False
    window_filter: str | None = None
    window_gap: bool = False
    target_list: bool = False
    pending_risk: str | None = None
    alert_signature: bytes | None = None
    room_signature: bytes | None = None
    overview: bool = False
    multiple: bool = False
    attempted: str | None = None
    attempt_turn: tuple[str, int] | None = None
    pending_update: bool = False
    fan_turn: tuple[str, int] | None = None
    repeat: _FollowUp | None = None

    def previous(self, chat):
        """Only the last unambiguous user turn can provide a routing reference."""
        if not self.topic or self.multiple or not self.preceding(chat) or self.start >= chat.turn_start:
            return None
        if isinstance(self.topic, BadgeQuery):
            name = "room_risks" if self.topic.kind.startswith("rooms_") else self.topic.kind
            if name == "top":
                name = "environment"
            if self.topic.device_question == "fan_reports":
                name = "fan_reports"
            return evidence.Request(name, room=self.topic.room) if name in evidence.READS[DASHBOARD] else None
        if self.topic == DASHBOARD:
            return None
        if self.topic in (GUIDANCE, "temperature_effect"):
            return evidence.Request("windows" if self.topic == GUIDANCE else self.topic, room=self.selector)
        name = "overview" if self.overview else evidence.READS[self.topic][-1]
        return evidence.Request(name)

    def preceding(self, chat):
        if self.conversation != chat.conversation_id or monotonic() >= self.until:
            return False
        return 0 <= self.start <= chat.turn_start and not any(
            item.role == "user" for item in chat.content[self.start + 1 : chat.turn_start]
        )

    def attempting(self, chat, topic, overview):
        """Count distinct requested subjects, even if one later proves unavailable."""
        key = topic.kind if isinstance(topic, BadgeQuery) else ("overview" if overview else topic)
        if isinstance(topic, BadgeQuery) and topic.kind.startswith("rooms_"):
            key = "rooms_risk"
        turn = (chat.conversation_id, chat.turn_start)
        if self.attempt_turn != turn:
            self.multiple = False
            self.attempt_turn = turn
        elif self.attempted and key != self.attempted:
            self.multiple = True
        self.attempted = key

    def record(self, chat, topic, selector=None, groups=None, count=None, *, pair=None, selection=None):
        self.repeat = None
        self.overview = self.pending_update = False
        self.alert_signature = self.room_signature = None
        self.named_room_only = False
        self.window_filter = None
        self.window_gap = False
        self.target_list = False
        self.pending_risk = None
        if self.start != chat.turn_start or self.conversation != chat.conversation_id:
            self.preceding_selection = self.selection if pair and self.pair == pair and self.preceding(chat) else None
        elif not pair or pair != self.pair:
            self.preceding_selection = None
        self.pair, self.selection = pair, selection
        self.count = count
        self.groups = groups
        self.conversation, self.start = chat.conversation_id, chat.turn_start
        self.topic, self.selector = topic, selector
        self.until = monotonic() + 120

    def discard_fan(self, check):
        """A failed check may only retire its own route, never a newer answer."""
        if isinstance(check, _FanCheck) and check.route is not None and self.topic is check.route:
            self.topic = self.selector = None

    def ask_room(self, chat, risk):
        self.record(chat, None)
        self.pending_risk = risk
        return Reply("unavailable", "clarify", f"Which room should I check for {risk} risk?")

    def await_name(self, chat, topic, reply):
        """No aggregate, individual member or short alias is implied by this prompt."""
        self.record(chat, topic)
        self.named_room_only = True
        return reply


def _guidance_room(requested, witness):
    """Keep a resolved combined label for the next turn, never a row or a grant."""
    return room_label(witness[-1]) if witness and witness[-1] is not None else requested


class _IssuedData(dict):
    """Ordinary JSON fields with weak-reference support for local delivery."""

    __slots__ = ("__weakref__",)


def _overview_reply(result):
    """Use the same authorised summary for the original read and final handoff."""
    if result.reason == "monitoring" and result.status == "answered":
        facts = result.facts
        if "badges" not in facts and facts["attention"] == "neutral" and not any(
            facts[k] for k in ("limits", "manual_alert", "unmatched_alert", "co_exception", "emergency_response_selected")
        ):
            scope = "watching for alerts only" if facts["alerts_only"] else "monitoring conditions"
            return replace(
                result,
                answer=f"At its last check, HI was {scope}. Want to check the Stability Score or window advice?",
                facts={**facts, "focus": "last_decision"},
            )
    return result


def _overview_context(result, *, conditions):
    """Explain a quiet check or an automatic hold without inferring its private cause."""
    facts = result.facts
    humidity = facts.get("badges", {}).get("humidity")
    lead = result.answer
    if plain_hold(result):
        detail = (
            "The hold needs to lift before HI can check for routine ventilation demand again."
            if conditions else
            "HI skipped the routine ventilation checks. That leaves demand unknown, even if readings are available."
        )
    elif conditions:
        detail = ("HI would need to detect an alert at a new check." if facts["alerts_only"] else
                  "A new alert or demand for ventilation could change that decision at the next check.")
    elif humidity:
        # Only shorten a complete, unrestricted summary. Keep every warning
        # and limitation intact when the current publication needs it.
        if humidity["band"] == "in_target" and delivery(result) == "explain":
            lead = f'HI was monitoring. The house average of {humidity["humidity_percent"]:g}% RH is within target.'
            detail = "An individual room can still be too damp or too dry."
        else:
            detail = "The humidity figure is a house average. An individual room can be wetter or drier."
    else:
        detail = "A fresh fan reading could tell you whether it’s running now."
    return replace(result, answer=f"{lead} {detail}",
                   facts={**facts, "focus": "conditions" if conditions else "decision_and_operation"})


def _moisture_context(result):
    """Explain how HI assessed this priority without requesting extra readings."""
    facts = result.facts
    panel = facts.get("panel", {})
    alerts = set(panel.get("moisture_alerts") or ())
    single = alerts == {result.reason}
    if result.reason == "humidity_danger":
        priority = "humidity danger"
        detail = ("One room reaching the active profile’s alert threshold is enough, "
                  "even if the house average is lower.")
        if "mould_risk" in alerts or "mould_danger" in alerts:
            detail += " Conditions favour mould growth, but HI can’t confirm mould is present."
    elif result.reason in {"mould_risk", "mould_danger"}:
        priority = "mould risk" if result.reason == "mould_risk" else "mould danger"
        detail = ("HI compares room humidity with the active target range and checks how close the air is "
                  "to the dew point. Those conditions can favour mould growth, but HI can’t confirm mould is present.")
    elif result.reason in {"condensation_risk", "condensation_danger"}:
        priority = "condensation risk" if result.reason == "condensation_risk" else "condensation danger"
        detail = ("HI checks how close the room temperature is to the dew point. A surface that cools "
                  "to the dew point can collect moisture. HI can’t confirm a surface is wet.")
    else:
        return explain_detail(CONTROL, result)

    # Keep the full warning for other alerts, delivery requests or response limits.
    paired = result.reason == "humidity_danger" and alerts == {"humidity_danger", "mould_risk"}
    if (facts["attention"] == "critical" and (single or paired)
            and not panel.get("triggers") and panel.get("visual_request") == "not_requested"
            and not any(facts[k] for k in ("limits", "manual_alert", "unmatched_alert",
                                           "alerts_only", "co_exception", "emergency_response_selected"))):
        if paired:
            priority += " over the mould risk it also recorded"
        text = (f"HI prioritised {priority}. {detail} Check the recorded alert. "
                "This decision cannot confirm whether a fan ran or who started it.")
    else:
        text = f"{result.answer} {detail}"
    return replace(result, answer=text, facts={**facts, "focus": "alert_reason"})


@dataclass(frozen=True)
class _ControlCheck:
    """Keep only the requested view, never the previous decision or its text."""

    overview: bool
    focus: str | None

    @property
    def detail(self):
        return self.focus in {"detail", "conditions"}

    def render(self, result):
        if self.overview and not self.detail:
            return _overview_reply(result)
        if result.status != "answered":
            return result
        facts = result.facts
        if facts["family"] == "co_emergency" or "co_warning" in facts.get("panel", {}).get("triggers", ()):
            return result
        if self.focus == "detail" and facts["family"] == "moisture_alert":
            return _moisture_context(result)
        if (not self.overview and self.focus == "detail" and facts["family"] == "monitoring"
                and brief_decision(result)):
            # A quiet Reason check describes HI's choice, without reading any fan or house data.
            return replace(
                result,
                answer=(
                    "HI didn’t call for ventilation at its last check. A fan can still run independently. "
                    "A fresh fan reading could show whether it’s running, but it can’t tell you who started it."
                ),
                facts={**facts, "focus": "decision_and_operation"},
            )
        if self.detail and (facts["family"] == "monitoring" or plain_hold(result)):
            return _overview_context(result, conditions=self.focus == "conditions")
        if self.overview and facts["family"] in {"zone", "air_quality"} and delivery(result) == "explain":
            # Give the reason briefly before explaining priority or a change.
            brief = brief_decision(result)
            if brief and not brief[1]:
                result = replace(result, answer=(
                    f"{brief[0]} The decision can’t confirm whether a fan ran or who started it."
                ))
        if self.focus == "reason_field":
            # Only the checked meaning is available here. Never supply a machine
            # code or private display text as a quotation from the user's card.
            if result.facts["family"] == "moisture_alert":
                result = explain_detail(CONTROL, result)
            return Reply("answered", "explained", result.answer + " I can’t verify the exact wording on your screen.")
        return explain_detail(CONTROL, result, conditions=self.focus == "conditions")


class _Answer(llm.Tool):
    integration = DOMAIN
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, open_world=False)

    def __init__(self, api, name, caller, subject):
        self.subject = subject
        self.api, self.name = api, name
        self.publications = api.publications
        self.description = _TOPICS[name]
        self.parameters = evidence.parameters(name, signed_in=True)
        self.uid, self.agent, self.login = caller[0].id, caller[1], caller[2]
        self._issued = deque(maxlen=16)
        self._control_check = None

    def _proposed(self, user, chat, text, fields, *, air=None):
        """Route a model-selected read without requiring the dashboard to recognise a sentence."""
        subject = self.subject
        previous = subject.previous(chat)
        until = subject.until
        # A successful read records this turn. Only an identical follow-up
        # can still use the prior turn's selector and original deadline.
        repeat = subject.repeat
        if (repeat and subject.start == chat.turn_start and subject.preceding(chat)
                and not subject.multiple and repeat.tool == self.name
                and repeat.fields == fields and monotonic() < repeat.until):
            previous, until = repeat.previous, repeat.until
        selected = evidence.propose(fields, text, previous, air=air)
        words = question_words(text)
        if fields.get("topic") not in (None, "previous") and (
            re.search(r" (?:and|also|then|plus) ", words) or re.search(r"[?!.;]\s+\w", text)
        ):
            # An unresolved place can stop a compound question before a read.
            # It must still prevent the other answer becoming the implicit topic.
            proposal = evidence.request(fields["topic"])
            subject.attempting(chat, proposal.source, proposal.topic == "overview")
        if not selected:
            if air == "aq":
                return Reply("unavailable", "clarify",
                             "I can explain HI’s last air quality decision for the house. Is that what you mean?")
            if air:
                return Reply("unavailable", "clarify", "Which room should I check for airing, or the whole house?")
            return Reply("unavailable", "clarify", "Which HI topic should I check, and for which room or the house?")
        source = selected.source
        # The paired alert check can originate on the control tool. A
        # structured explanation may come back on that same tool, even
        # though the room observations themselves use the badge reader.
        risk_detail = (self.name in {CONTROL, DASHBOARD} and subject.selector == "moisture_rooms"
                       and previous and previous.topic == selected.topic == "room_risks"
                       and fields["topic"] == "previous" and follow_up(text) == "detail")
        if not risk_detail and self.name != (DASHBOARD if isinstance(source, BadgeQuery) else source):
            return _CLARIFY
        if subject.preceding(chat) and (subject.selection or subject.count or subject.named_room_only):
            if (selected.topic == "windows" and not selected.room and not airing_list(text)
                    and not (air and not evidence.window_reference(words))
                    and not re.search(r"\b(?:house|home)\b", words)):
                return _CLARIFY
        detail = "detail" if selected.detail or risk_detail else None
        hint = previous_rooms = None
        continued = previous and previous.topic == selected.topic and (
            fields["topic"] == "previous" or fields.get("scope") == "previous" or selected.detail
            or follow_up(text) == "detail"
        )
        if selected.topic in {"mould", "condensation"}:
            # The legacy risk resolver treats the words before a risk as a
            # possible room. Never pass it the preceding independent question.
            parts = re.split(r"\b(?:and|also|then|plus)\b", words)
            if any(unresolved_risk(part) for part in parts):
                return subject.ask_room(chat, selected.topic)
        if selected.topic == "room_risks" and re.search(r"\b(?:mould|mold|condensation)\b", words):
            # A newly named condition must never inherit a sibling risk.
            continued = False
        if isinstance(source, BadgeQuery) and continued:
            # Retain the exact condition, control dependency and equipment
            # selector. A broad topic alone would drop the control priority veto.
            if not isinstance(subject.topic, BadgeQuery):
                return _CLARIFY
            source = replace(subject.topic, room=selected.room, detail=selected.detail or subject.topic.detail)
            if selected.room == subject.topic.room:
                previous_rooms = subject.room_signature
        elif selected.topic == "room_risks":
            # Preserve combined decision checks and single-risk scope when
            # the resident specifies them. Do not substitute both risks.
            query, _, _ = _resolve_request(None, {"question": text})
            if not isinstance(query, BadgeQuery) and unresolved_risk(text):
                return _CLARIFY
            if isinstance(query, BadgeQuery) and query.kind.startswith("rooms_"):
                source = replace(query, room=selected.room, detail=selected.detail or query.detail)
            else:
                mould = bool(re.search(r"\b(?:mould|mold)\b", words))
                condensation = "condensation" in words.split()
                if mould != condensation:
                    source = replace(source, kind="rooms_mould" if mould else "rooms_condensation")
        elif source == GUIDANCE:
            if air == "closing" or (air == "benefit" and not selected.room):
                detail = air
            elif (focus := follow_up(text)) in {"conditions", "detail"}:
                detail = focus
            elif not selected.room and airing_list(text):
                detail = "benefit"
            hint = ("logo", None, WindowFocus(selected.room, detail, None))
            # A named room keeps its own comparison. Only the conversational
            # focus needs the opening intent if an alert blocks that comparison.
            if air == "benefit" and selected.room:
                detail = air
        elif selected.topic in {"control", "alerts"}:
            if air == "aq":
                hint = ("aq", None, None)
            elif evidence.general_alert(words):
                hint = ("alerts", None, None)
            elif re.search(r"\b(?:zones?|alerts?|notifications?|aq|air quality|co|carbon monoxide)\b", words):
                # A specific panel selection is narrower than a general decision.
                panel, _, hint = _resolve_request(None, {"question": text})
                if panel != CONTROL or selected.topic == "alerts" and hint[0] not in {
                    "alerts", "co_status", "mould_alert", "humidity_alert", "condensation_alert"
                }:
                    return _CLARIFY
            elif selected.topic == "alerts":
                hint = ("alerts", None, None)
            elif previous and previous.topic == "control":
                # A broad tool purpose can mean either a cause or the conditions
                # for a change. The resident's follow-up distinguishes them.
                focus = follow_up(text)
                if subject.selector in PANEL_FOCUS and (continued or focus == "conditions"):
                    hint = (subject.selector, None, None)
                elif focus in {"detail", "conditions"}:
                    detail = focus
        choice = {"overview": "check_in", "stability": "stability"}.get(selected.topic)
        if selected.purpose == "comparison":
            choice = None
        result = self._read(user, chat, source, hint, focus=detail, choice_of_topic=choice,
                            quantity=count_focus(text), previous_rooms=previous_rooms)
        if (continued and result.status == "answered" and subject.topic and not subject.multiple
                and (fields["topic"] == "previous" or fields.get("scope") == "previous")):
            subject.repeat = _FollowUp(self.name, fields, previous, until)
        return air_quality_answer(result, detail=selected.detail) if air == "aq" else result

    def _alert_panel(self, user):
        """Return the checked assessment and whether it permits a risk explanation."""
        control, _ = self.publications.read(user, CONTROL)
        # A newer native emergency can invalidate the previous assessment
        # before the next cycle. Never append reassurance to that result.
        if control.status != "answered" or not isinstance(control, Summary):
            return control, False
        allowed = (control.facts["family"] != "co_emergency"
                   and "co_warning" not in control.facts.get("panel", {}).get("triggers", ()))
        return panel_answer(control, "alerts", brief=True), allowed

    def _moisture_enquiry(self, user, chat, detail):
        """One protected reply for the latest assessment and the two independent risk badges."""
        subject = self.subject
        subject.attempting(chat, "moisture_check", False)
        panel, allowed = self._alert_panel(user)
        if not allowed:
            subject.record(chat, None)
            return panel
        parts = [panel.answer]
        readings = {}
        for kind in ("condensation", "mould"):
            badge, _ = self.publications.read(user, BadgeQuery(kind), detail=detail)
            if badge == DENIED:
                subject.record(chat, None)
                return DENIED
            if isinstance(badge, Summary) and badge.status == "answered":
                readings[kind] = badge
            else:
                parts.append(f"HI couldn’t verify current {kind} risk.")
        if len(readings) == 2 and not detail and all(
            item.facts["risk"] == "low" and not item.facts["incomplete"] for item in readings.values()
        ):
            parts.append("Reported condensation and mould risks are both low. "
                         "These readings can’t confirm surface moisture or mould growth.")
        else:
            parts.extend(item.answer for item in readings.values())
        parts.append("This check doesn’t include event history.")
        subject.record(chat, None, "moisture_check")
        # Use exact delivery, including the original warning and any missing evidence.
        return Reply("answered", "moisture_check", " ".join(parts))

    def _caller(self, context):
        caller = self.api.caller(context)
        if (
            not caller
            or self.subject.agent_id != context.agent_id
            or self.publications is not self.api.publications
            or caller[0].id != self.uid
            or caller[1] is not self.agent
            or caller[2] != self.login
        ):
            return None
        chat = current_chat_log.get()
        if not chat.llm_api or chat.llm_api.llm_context is not context:
            return None
        return caller, chat

    def _reply(self, caller, chat, args):
        # Only HA supplies the actual question. A prior topic cannot supply evidence.
        message = chat.content[chat.turn_start]
        if message.role != "user" or not isinstance(message.content, str) or len(message.content) > 240:
            return _CLARIFY
        subject = self.subject
        words = question_words(message.content)
        previous = subject.previous(chat)
        if evidence.window_command(words, previous):
            subject.record(chat, None)
            return Reply("unavailable", "refused", "I can explain HI’s advice. I can’t operate windows.")
        if words in {"hi", "humidity intelligence"} or (
                subject.pending_update and words in {"yes", "yep", "yeah", "sure"}):
            if not (subject.pending_update and subject.preceding(chat) and subject.start < chat.turn_start
                    and self.name in {CONTROL, DASHBOARD}
                    and args.get("topic", "overview") in {"overview", "previous"}
                    and args.get("scope", "house") in {"house", "previous"}
                    and args.get("purpose", "current") == "current"):
                subject.record(chat, None)
                return Reply("unavailable", "clarify", "Hello. What would you like to ask?")
            return self._read(caller[0], chat, CONTROL, None, choice_of_topic="check_in")
        if evidence.software_update(words):
            return Reply("unavailable", "software_update",
                         "I can’t check for HI releases here. Check the integration update in Home Assistant.")
        if evidence.unsupported_interval(words) and not evidence.display_question(words):
            return Reply("unavailable", "interval",
                         "HI can check its latest results here. It can’t compare that time period or forecast changes.")
        if (subject.multiple and subject.preceding(chat) and subject.start < chat.turn_start
                and (args.get("topic") == "previous" or follow_up(message.content) in {"detail", "conditions", "there"})):
            subject.record(chat, None)
            return Reply("unavailable", "clarify", "Which part of the last answer should I check again?")
        prior_fan = (not subject.multiple and subject.preceding(chat)
                     and isinstance(subject.topic, BadgeQuery)
                     and subject.topic.device_question == "fan_reports")
        check = _fan_request(message.content, prior_fan, subject.selector if prior_fan else None)
        if check and self.name in {CONTROL, DASHBOARD, MONITORING}:
            if (args.get("topic") not in {None, "control", "outputs", "fan_reports", "equipment", "previous"}
                    or args.get("scope") == "room" and not check.name):
                return _CLARIFY
            query = BadgeQuery("equipment", device_question="fan_reports")
            subject.attempting(chat, query, False)
            answer, differences = fan_report(self.publications, caller[0], check)
            matched = answer.reason == "fan_comparison"
            subject.record(chat, query if matched else None, check.name if matched else None)
            self._control_check = replace(check, first=differences, route=query)
            return answer
        if self.name in {CONTROL, DASHBOARD} and (decision := evidence.reason_subject(words)):
            if not evidence.reason_request(args, decision, previous):
                return _CLARIFY
            return self._read(caller[0], chat, CONTROL, None, focus="reason_field")
        # The same checked follow-up can be read more than once in one
        # turn, including through a different tool. Keep only the view.
        if (self.name in {CONTROL, DASHBOARD} and subject.topic == CONTROL
                and (subject.overview or subject.selector == "reason_field")
                and not subject.multiple and subject.preceding(chat)
                and (focus := follow_up(message.content)) in {"detail", "conditions"}):
            expected = "overview" if subject.overview else "control"
            if (args.get("topic") not in {None, "previous", expected}
                    or args.get("scope") == "room" or args.get("purpose") == "comparison"
                    or "there" in words.split() or evidence.window_reference(words)):
                return _CLARIFY
            return self._read(caller[0], chat, CONTROL, None, focus=focus,
                              choice_of_topic="check_in" if subject.overview else "reason_field")
        if not follow_up(message.content) and evidence.update_without_subject(words):
            subject.record(chat, None)
            subject.pending_update = True
            return Reply("unavailable", "clarify", "Do you mean an update on conditions from HI?")
        if (self.name in {CONTROL, DASHBOARD}
                and args.get("topic") in {None, "previous", "alerts", "control", "mould", "condensation",
                                          "room_risks", "environment"}
                and args.get("purpose") != "comparison"):
            scope = evidence.moisture_enquiry(words)
            if scope == "room":
                subject.record(chat, None, "moisture_room")
                return Reply("unavailable", "clarify", "Which room should I check for condensation and mould risk?")
            continuing = (subject.selector in {"moisture_check", "moisture_room"}
                          and subject.preceding(chat) and not subject.multiple)
            if continuing and args.get("topic") in (None, "previous", "room_risks", "alerts"):
                room = spoken_room(re.sub(r"^(?:(?:what|how) about|and|in) ", "", words))
                roster = subject.selector == "moisture_check" and words in {
                    "which rooms", "which ones", "where", "which rooms exactly"
                }
                if ((roster and args.get("scope") != "room") or (room and args.get("scope") != "house")):
                    return self._read(caller[0], chat, BadgeQuery("rooms_risk", room), None, check_alerts=True)
            explain = continuing and subject.selector == "moisture_check" and follow_up(message.content) == "detail"
            if args.get("scope") != "room" and (explain or scope == "house"):
                detail = explain or args.get("purpose") in {"detail", "reason"}
                return self._moisture_enquiry(caller[0], chat, detail)
        if (self.name in {GUIDANCE, DASHBOARD} and (position := evidence.humidity_group(words))):
            # A property is a new filter, never a guess about a numbered
            # group or a request to expand a named-room permission.
            tokens = set(words.split())
            subset = tokens & {"these", "those", "them", "their"}
            if previous and subject.target_list and subset:
                return Reply("unavailable", "clarify", "Do you mean the whole house or a particular room?")
            plural = bool(tokens & {"rooms", "areas"} and not subset and "ones" not in tokens)
            explicit = plural and bool(tokens & {"humidity", "rh", "hi"})
            # A house search may have found just one room. Keep that room for
            # "why", but accept a new house filter when the user asks for one.
            new_group = subject.window_filter and plural
            contextual = (previous and previous.topic in {"windows", "temperature_effect"}
                          and not (subject.count or subject.selection)
                          and (not subject.selector or new_group))
            if contextual and subject.named_room_only and not (subject.target_list or explicit or new_group):
                return subject.await_name(chat, subject.topic, Reply(
                    "unavailable", "clarify", "Which room do you mean? Please give me the full name."
                ))
            if (args.get("scope") == "room" or args.get("topic") not in {
                    None, "previous", "windows", "humidity", "temperature_effect"}
                    or not (contextual or explicit)):
                return Reply("unavailable", "clarify", "Do you mean the humidity target for the whole house?")
            if position == "clarify":
                return Reply("unavailable", "clarify", "Do you want rooms within, above or below the humidity target?")
            indoor = contextual and previous.topic == "temperature_effect" and position == "in_range"
            topic = "temperature_effect" if indoor else GUIDANCE
            subject.attempting(chat, topic, False)
            detail = TemperatureFocus(only_on_gap=not indoor) if position == "in_range" else False
            reply, _ = self.publications.read(caller[0], GUIDANCE, detail=detail)
            result = humidity_rooms(reply, position)
            subject.record(chat, None if result == DENIED else topic)
            subject.named_room_only = subject.target_list = result.reason == "room_comparison"
            return result
        if (self.name in (GUIDANCE, DASHBOARD)
                and evidence.temperature_question(words, previous, args.get("topic"))):
            needs_name = bool(previous and subject.named_room_only)
            selected = evidence.temperature_request(args, words, previous, require_scope=needs_name)
            if not selected:
                prompt = Reply("unavailable", "clarify", "Which room should I check for the effect on humidity?")
                if needs_name or (evidence.thermal_advice(words) and args.get("scope") == "room"
                                  and evidence.temperature_request({}, words, None)):
                    return subject.await_name(chat, "temperature_effect", prompt)
                return prompt
            subject.attempting(chat, selected.topic, False)
            result, witness = self.api.publications.read(
                caller[0], GUIDANCE, room=selected.room, detail=TemperatureFocus(selected.detail)
            )
            if result == DENIED:
                subject.record(chat, None)
            elif selected.room and result.reason in {"room_unavailable", "clarify"}:
                return subject.await_name(chat, selected.topic, result)
            else:
                subject.record(chat, selected.topic, _guidance_room(selected.room, witness))
            return result
        if (previous and subject.window_filter and previous.topic == "windows" and not previous.room
                and self.name in {GUIDANCE, DASHBOARD} and args.get("topic") in (None, "windows", "previous")
                and args.get("scope") != "room" and "there" not in words.split()
                and not evidence.window_reference(words)):
            # Conditions concern the current shortlist. A bare explanation
            # can refer to a house timing gap, but cannot identify a room.
            focus = follow_up(words)
            if focus == "conditions" or (subject.window_gap and (
                    focus == "detail" or evidence.alignment_followup(words))):
                hint = ("logo", None, WindowFocus(None, subject.window_filter, None))
                return self._read(caller[0], chat, GUIDANCE, hint,
                                  focus="conditions" if focus == "conditions" else "detail")
        if (previous and subject.named_room_only and previous.topic == "windows"
                and self.name in {GUIDANCE, DASHBOARD} and args.get("topic") in (None, "windows", "previous")
                and follow_up(message.content) in {"there", "detail", "conditions", "reasons"}):
            return subject.await_name(chat, GUIDANCE, Reply(
                "unavailable", "clarify", "Which room do you mean? Please give me the full name."
            ))
        air = evidence.air_focus(words)
        if (air in {"benefit", "closing"} and evidence.window_reference(words)
                and self.name == GUIDANCE and (not previous or previous.topic != "windows" or not previous.room)):
            return subject.await_name(chat, GUIDANCE, Reply(
                "unavailable", "clarify", "Which room do you mean? I can check the window advice there."
            ))
        if args or (air and self.name == (CONTROL if air == "aq" else GUIDANCE)):
            fields = args or {"topic": "control" if air == "aq" else "windows"}
            return self._proposed(caller[0], chat, message.content, fields, air=air)
        topic, reply, hint = _resolve_request(None, {"question": message.content})
        choice_of_topic = conversation_choice(message.content)
        quantity = count_focus(message.content)
        if topic is None and reply.reason == "refused":
            subject.record(chat, None)
            return reply
        if (previous and previous.topic == "windows" and evidence.timing_question(words)
                and self.name in {GUIDANCE, DASHBOARD} and not subject.named_room_only):
            if evidence.alignment_followup(words):
                hint = ("logo", None, WindowFocus(previous.room, "detail", subject.count))
                return self._read(caller[0], chat, GUIDANCE, hint, focus="detail")
            if topic in (None, GUIDANCE):
                return _CLARIFY
        if previous and previous.topic == "overview" and topic is None:
            if room := window_focus(message.content, contextual=True).room:
                if room != "unrecognised" and self.name in {GUIDANCE, DASHBOARD}:
                    return self._read(caller[0], chat, GUIDANCE, ("logo", None, WindowFocus(room, "detail", None)))
        if (topic is None and subject.preceding(chat)
                and (subject.topic == MONITORING or subject.topic == DASHBOARD
                     and subject.selector in ("outputs", "adaptive"))
                and output_follow_up(message.content)):
            topic = MONITORING
        if (self.name in (DASHBOARD, GUIDANCE) and subject.topic == DASHBOARD and subject.selector == "logo"
                and subject.preceding(chat) and topic is None and reply.reason == "clarify"
                and logo_follow_up(message.content)):
            # Resolve the gesture through the current guide, never replay an action.
            _, definition, _ = _resolve_request(None, {"question": message.content, "selected": "logo"})
            if definition and definition.reason == "explained":
                subject.record(chat, DASHBOARD, "logo")
                return definition
            return _CLARIFY
        if (self.name in (DASHBOARD, CONTROL) and subject.topic == CONTROL
                and subject.selector in {"zone1", "zone2"} and subject.preceding(chat)
                and re.fullmatch(r"(?:(?:and )?(?:what about |how about )?)the other zone", question_words(message.content))):
            # A second tool call for this same user turn rechecks the same
            # zone. Only a new question can switch the selector again.
            target = subject.selector
            if subject.start < chat.turn_start:
                target = "zone2" if target == "zone1" else "zone1"
            topic, hint = CONTROL, (target, None, None)
        risk_tool = self.name in (DASHBOARD, CONTROL, GUIDANCE)
        previous_rooms = None
        if (subject.preceding(chat) and subject.topic == CONTROL and self.name in (CONTROL, DASHBOARD, MONITORING)
                and question_words(message.content) in {"can it help", "can it actually help", "will that help",
                                                        "can it dry the room", "what can it do"}):
            topic = BadgeQuery("equipment")
        if subject.preceding(chat) and isinstance(subject.topic, BadgeQuery) and risk_tool:
            prior = subject.topic.kind
            words = question_words(message.content)
            short = re.fullmatch(r"(?:(?:and|what about|how about) )?(mould|mold|muold|moudl|condensation)(?: risk)?", words)
            if short and prior in {"mould", "condensation", "rooms_risk", "rooms_mould", "rooms_condensation"}:
                kind = "condensation" if short[1] == "condensation" else "mould"
                if prior.startswith("rooms_") and not subject.topic.room:
                    topic = BadgeQuery("rooms_" + kind)
                else:
                    topic = BadgeQuery(kind, subject.topic.room)
            elif prior in {"mould", "condensation", "top"} and words in {"which rooms", "which ones", "where"}:
                topic = BadgeQuery("rooms_" + ("risk" if prior == "top" else prior))
            elif prior in {"rooms_mould", "rooms_condensation", "rooms_risk"}:
                if words in {"why those rooms", "which ones", "what should i check"} or follow_up(words) == "detail":
                    previous_rooms = subject.room_signature
                if words in {"why those rooms", "which ones", "what should i check", "show all rooms"}:
                    topic = replace(subject.topic, detail=True)
                elif words in {"what is hi doing about it", "what s hi doing about it",
                               "what is hi doing about them", "what did hi do"}:
                    topic = replace(subject.topic, with_control=True, detail=False)
                    previous_rooms = subject.room_signature
                elif words in {"can it help", "can it actually help", "will that help", "can it dry the room"}:
                    topic = BadgeQuery("equipment")
                elif match := re.fullmatch(r"(?:and|what about|how about) (.+)", words):
                    if room := spoken_room(match[1]):
                        topic = BadgeQuery(prior if prior == "rooms_risk" else prior.removeprefix("rooms_"), room)
                    elif topic is None and reply.reason == "clarify":
                        subject.record(chat, None)
                        return _CLARIFY
        if risk_tool and topic is None and reply.reason == "clarify":
            if risk := unresolved_risk(message.content):
                return subject.ask_room(chat, risk)
        if (subject.preceding(chat) and risk_tool
                and (subject.pending_risk or isinstance(subject.topic, BadgeQuery)
                     and subject.topic.kind in {"mould", "condensation"})):
            # After an unverified room only the requested risk survives. A new
            # room must pass the same checks as a complete, standalone question.
            risk = subject.pending_risk or subject.topic.kind
            query = question_words(message.content)
            follow = re.fullmatch(r"(?:and|what about|how about|i mean|i meant|instead) (.+)", query)
            if (follow and isinstance(topic, BadgeQuery) and topic.kind in {"mould", "condensation"}
                    and not topic.room and not re.search(r"\b(?:house|home)\b", query)):
                if subject.pending_risk:
                    return subject.ask_room(chat, topic.kind)
                topic = BadgeQuery(topic.kind, subject.topic.room)
            if topic in (None, GUIDANCE):
                room = spoken_room(follow[1] if follow else query)
                if room:
                    topic, hint = BadgeQuery(risk, room), None
                elif (topic is None and subject.pending_risk and reply.reason == "clarify"
                      and follow_up(query) in {"conditions", "detail", "there", "room"}):
                    return subject.ask_room(chat, risk)
        if (topic is None and subject.topic == GUIDANCE and subject.preceding(chat)
                and question_words(message.content) in {
                    "the whole house", "whole house", "the whole house please",
                    "for the whole house", "all rooms", "all the rooms",
                }):
            # A resident can explicitly widen the question after a clarification.
            topic, hint = GUIDANCE, None
        # A named measurement row takes precedence over an ambiguous
        # “what about ...” room follow-up, even straight after window advice.
        if (topic is None and reply.reason == "explained"
                and reply.facts["subject"] in {"pollution", "readings"}
                and self.name in (DASHBOARD, CONTROL)):
            subject.record(chat, DASHBOARD, reply.facts["subject"])
            return reply
        focus = follow_up(message.content) if topic is None else None
        # A reply to window guidance is still about windows when an alert
        # prevented an offer. It cannot create a pair or select a room.
        choice = choice_reply(message.content) if topic is None and subject.topic == GUIDANCE else None
        if choice:
            focus = "choice"
        if focus:
            if not subject.preceding(chat) or not subject.topic:
                return _CLARIFY
            if subject.named_room_only:
                # A filtered list supplies no implicit group, pair or room.
                if focus != "room" or window_focus(message.content, contextual=True).room in (None, "unrecognised"):
                    subject.record(chat, GUIDANCE)
                    subject.named_room_only = True
                    return Reply("unavailable", "clarify", "Which room should I check? Try “Should I air the study?”")
            if focus in {"count", "report_followup"}:
                if subject.topic == MONITORING:
                    if focus == "count" and question_words(message.content) not in {"how many", "how many are missing"}:
                        return Reply("unavailable", "clarify", "Do you mean outputs reporting or samples for a score?")
                    focus = "detail"
                elif subject.topic == MOVEMENT and focus == "count":
                    focus = "progress"
                else:
                    return _CLARIFY
            if focus in {"latest", "progress"}:
                if subject.topic != MOVEMENT:
                    return _CLARIFY
            elif focus == "conditions":
                if subject.topic == DASHBOARD:
                    return _CLARIFY
            elif focus != "detail" and subject.topic != GUIDANCE:
                return _CLARIFY
            if subject.topic == DASHBOARD:
                if self.name != DASHBOARD and not (
                    self.name == CONTROL and subject.selector in {"pollution", "readings"}
                ):
                    return _CLARIFY
                _, definition, _ = _resolve_request(None, {"selected": subject.selector})
                subject.record(chat, DASHBOARD, subject.selector)
                return definition or _CLARIFY
            topic = subject.topic
            if topic == CONTROL and focus in {"detail", "conditions"}:
                if subject.overview:
                    choice_of_topic = "check_in"
                elif subject.selector in PANEL_FOCUS:
                    hint = (subject.selector, None, None)
            if topic == GUIDANCE:
                hint = (
                    "logo",
                    None,
                    window_focus(
                        message.content,
                        contextual=True,
                        previous_room=subject.selector,
                        previous_count=subject.count,
                    ),
                )
        if topic == MONITORING and (quantity == "reports" or question_words(message.content) in {
            "what should i check", "what maintenance is needed",
        }):
            focus = "detail"
        if topic == MOVEMENT and quantity == "score_count":
            focus = "progress"
        if topic is None:
            if reply.reason == "explained":
                item = reply.facts["subject"]
                if self.name not in (DASHBOARD, TOPICS[item].live) and not (item == "overview" and self.name == CONTROL):
                    return _CLARIFY
                subject.record(chat, DASHBOARD, item)
            if reply.reason == "clarify" and not evidence.display_question(words):
                return _CLARIFY
            return reply
        return self._read(caller[0], chat, topic, hint, focus=focus, choice=choice,
                          choice_of_topic=choice_of_topic, quantity=quantity, previous_rooms=previous_rooms)

    def _read(self, user, chat, topic, hint, *, focus=None, choice=None, choice_of_topic=None,
              quantity=None, previous_rooms=None, check_alerts=False):
        """Both legacy and structured reads share the same projection and delivery rules."""
        subject = self.subject
        message = chat.content[chat.turn_start]
        if isinstance(topic, BadgeQuery):
            if self.name not in (DASHBOARD, CONTROL, GUIDANCE) and not (
                    topic.kind == "equipment" and self.name == MONITORING):
                return _CLARIFY
            subject.attempting(chat, topic, False)
            # Keep the alert dependency across room, correction and detail
            # turns. Store only the dependency, never an old decision.
            panel = None
            if (check_alerts or (subject.selector == "moisture_rooms" and subject.preceding(chat)
                                 and topic.kind == "rooms_risk" and not topic.with_control)):
                panel, allowed = self._alert_panel(user)
                if not allowed:
                    subject.record(chat, None)
                    return panel
            result, _ = self.api.publications.read(user, topic, detail=focus in {"detail", "conditions"})
            if topic.room and isinstance(result, Summary):
                facts = result.facts.get("observations", result.facts)
                rooms = {name for group in facts.get("groups", ()) for name in group.get("rooms", ())}
                if name := facts.get("room") or (next(iter(rooms)) if len(rooms) == 1 else None):
                    topic = replace(topic, room=name)
            subject.record(chat, topic if result.status == "answered" else None,
                           "moisture_rooms" if panel and result.status == "answered" else None)
            if result.reason in {"room_risks", "room_response"}:
                observations = result.facts.get("observations", result.facts)
                subject.room_signature = hashlib.sha256(json.dumps(observations, sort_keys=True).encode()).digest()
                if previous_rooms and previous_rooms != subject.room_signature:
                    notice = "The room comparison has changed."
                    # A change to the room list must not displace a new control warning.
                    if result.reason == "room_response":
                        result = replace(result, answer=f"{result.answer} {notice}")
                    else:
                        result = replace(result, answer=f"{notice} {result.answer}")
            if (topic.room and topic.kind in {"mould", "condensation"}
                    and result.reason == "room_unavailable"):
                subject.pending_risk = topic.kind
            if panel and result != DENIED:
                return replace(result, answer=f"{panel.answer} {result.answer}")
            return result
        if self.name not in (DASHBOARD, topic):
            return _CLARIFY
        subject.attempting(chat, topic, choice_of_topic == "check_in")
        # No await between the live login check, publication validation and handoff.
        window = hint[2] if hint and topic == GUIDANCE else None
        scoped_group = topic == GUIDANCE and focus in {"rooms", "reasons", "choice"} and subject.selector
        detail = window.detail if window else focus
        # Recheck the whole publication, then project only the requested list.
        recheck_list = (window and not window.room and detail in {"benefit", "closing"}
                        and focus in {"detail", "conditions"})
        projection = focus if recheck_list else detail
        if window and window.room and focus == "benefit":
            # Pass the opening intent to the gap explanation without turning
            # the room hint into a request for a whole-house shortlist.
            projection = focus
        if recheck_list and detail == "closing" and focus == "conditions":
            # A partial publication needs the filter as well as the follow-up
            # purpose. Only the current publication can supply the holds.
            projection = "closing_conditions"
        elif not window or projection not in {"benefit", "conditions", "closing"}:
            projection = projection in {"detail", "conditions"}
        if topic == CONTROL:
            if choice_of_topic == "check_in":
                self._control_check = _ControlCheck(True, focus)
            elif focus == "reason_field" or choice_of_topic == "reason_field":
                self._control_check = _ControlCheck(False, focus)
        reply, witness = self.api.publications.read(
            user, topic, detail=projection,
            room=subject.selector if scoped_group else window.room if window and not hint[1] else None,
            include_score=choice_of_topic == "stability" or focus == "progress",
            check_in=choice_of_topic == "check_in",
        )
        if reply == DENIED:
            subject.record(chat, None)
            return DENIED
        if scoped_group:
            # A single-room answer never offered a group. Check the current
            # publication first and keep only the selector through a hold.
            subject.record(chat, GUIDANCE, subject.selector)
            if reply.status != "answered" or "comparisons" not in getattr(reply, "facts", {}):
                return reply
            return Reply(
                "unavailable", "clarify",
                "Which room should I check? You can also say “the whole house”.",
            )
        if recheck_list and focus == "conditions" and reply.status == "answered":
            subject.record(chat, GUIDANCE)
            if getattr(reply, "facts", {}).get("comparisons"):
                subject.named_room_only = True
                subject.window_filter = detail
            return shortlist_conditions(reply, detail)
        result = reply if choice else _with_hint(reply, hint)
        if hint and hint[1] and result.reason == "collecting":
            result = replace(result, facts={**result.facts, "unverified_colour": True})
        groups = pair = None
        scoped = bool(focus and subject.selection)
        if window and window.room and result.reason in {"clarify", "room_unavailable"}:
            # A request for the full name accepts a new named scope only.
            # Do not carry an ambiguous short name into the next read.
            return subject.await_name(chat, GUIDANCE, result)
        if (topic == GUIDANCE and window and window.detail == "conditions"
                and reply.reason in {"hold", "paused", "moisture_alert"} and not hint[1]):
            subject.record(chat, GUIDANCE, window.room)
            return result
        if focus and topic == GUIDANCE and reply.reason in {"hold", "paused"} and result == reply:
            # A gate tells us routine advice is blocked. Its private cause is
            # not part of the window publication.
            subject.record(chat, GUIDANCE, window.room if window else None)
            if focus == "detail" and question_words(message.content) == "what about now":
                return reply
            elif focus in {"detail", "there"} and reply.reason == "hold":
                text = (
                    "Air control takes priority, so routine window advice is on hold. "
                    "Current Air Control shows the recorded decision."
                )
            else:
                return reply
            return replace(reply, answer=text)
        if focus and topic == GUIDANCE and reply.reason == "moisture_alert":
            subject.record(chat, GUIDANCE, window.room if window else None)
            if choice:
                step = "There’s no current pair of rooms to choose from while the alert takes priority."
            elif focus == "detail":
                step = "HI checks the alert before weighing up whether fresh air could help."
            elif focus == "closing":
                step = "HI can’t tell whether closing a window would improve humidity."
            elif focus == "benefit":
                step = "HI needs a fresh comparison after the alert clears before it can suggest opening a window."
            else:
                step = "Check the affected room’s guidance before airing."
            return replace(reply, answer=f"{reply.answer} {step}")
        if window and not window.room and detail in {"benefit", "closing"}:
            # A shortlist never offers the unfiltered groups or an earlier
            # pair, including when a timing gap kept the house on hold.
            comparisons = getattr(reply, "facts", {}).get("comparisons", ())
            filtered = detail == "closing" or any(g["advice"] == "conditional" for g in comparisons)
            if recheck_list and comparisons and not filtered:
                subject.record(chat, GUIDANCE)
                subject.named_room_only = True
                subject.window_filter = detail
                return Reply("answered", "room_comparison",
                             "HI can compare the house again. It hasn’t identified a room where airing could help.")
            if (result.status == "unavailable" and result.reason in _RECHECK
                    or filtered and comparisons and result.reason != "room_guidance"):
                subject.record(chat, GUIDANCE)
                subject.named_room_only = True
                subject.window_filter = detail
                subject.window_gap = result.status == "unavailable"
                return closing_answer(result) if detail == "closing" else result
        if choice and not subject.pair and "comparisons" in getattr(reply, "facts", {}):
            # Do not turn a missing offer or a scoped question into a new
            # whole-house comparison. Start a new question explicitly.
            subject.record(chat, None)
            return Reply(
                "unavailable", "clarify",
                "There’s no pair to choose from. Ask for the current window advice.",
            )
        if (
            topic == GUIDANCE and reply.status == "answered" and witness
            and (result.status == "answered" or result.reason == "clarify")
            and result.reason != "room_guidance" and "comparisons" in getattr(reply, "facts", {})
        ):
            # Bind only an authorised comparison. Freshness, holds and source
            # access are checked by read() before considering a reference.
            _, _, state, hints, *_ = witness
            groups, pair = group_references(reply, state.attributes, hints[1] if hints else {})
            if focus and subject.pair:
                # A count can describe either of two single rooms. Offer
                # both reasons only if the same comparison is still authorised.
                offered = window.count == 1 or (
                    window.count == 2 and not group_sizes(reply.facts)[2]
                    and sum(n for k, n in reply.facts["room_counts"].items() if k != "steady") == 2
                )
                if choice or offered or (scoped and not window.room and window.count is None):
                    if pair != subject.pair:
                        subject.record(chat, None)
                        return Reply(
                            "unavailable", "clarify",
                            "The room comparison changed. Ask for the current window advice.",
                        )
                    selection = choice or subject.selection or "pending"
                    if selection == "other":
                        # Tool retries in this turn must use the same prior
                        # choice, after validating the live pair above.
                        prior = subject.preceding_selection if subject.start == chat.turn_start else subject.selection
                        selection = other_choice(reply, prior)
                    if (choice == "both" and not subject.selection) or (
                        offered and (window.count == 2 or selection == "both")
                    ):
                        selection = "pending"
                    if selection in {"pending", "identify"} and focus in {"detail", "conditions"}:
                        selection = "both"
                    detail = "rooms" if choice and subject.selection == "identify" else focus
                    answer, selection = compare_pair(reply, selection, detail)
                    subject.record(chat, GUIDANCE, pair=pair, selection=selection)
                    return answer
            if window and window.detail == "reasons" and not subject.groups:
                subject.record(chat, None)
                return _CLARIFY
            if window and window.count is not None:
                size = window.count
                if subject.selector or size not in groups or groups[size] != (subject.groups or {}).get(size):
                    subject.record(chat, None)
                    return Reply(
                        "unavailable",
                        "clarify",
                        "I can’t identify that group in the latest comparison. "
                        "Ask for the current window advice to start again.",
                    )
                groups = {size: groups[size]}
                pair = None
        if result.status == "answered":
            # Two tool calls in one turn are not two delivered answers.
            previous_alert = (subject.alert_signature if subject.start < chat.turn_start
                              and subject.preceding(chat) else None)
            single_benefit = (window and result.reason == "room_guidance" and (
                (not window.room and detail == "benefit") or
                (subject.window_filter == "benefit" and subject.selector == window.room
                 and follow_up(message.content) in {"conditions", "detail"} and subject.previous(chat))
            ))
            subject.record(
                chat,
                topic,
                result.facts["room"] if result.reason == "room_guidance" else (window.room if window else None),
                groups,
                window.count if window and groups else None,
                pair=pair,
            )
            if single_benefit:
                subject.window_filter = "benefit"
            if topic == CONTROL and hint and hint[0] in PANEL_FOCUS:
                subject.selector = hint[0]
            if (topic == CONTROL and getattr(result, "facts", {}).get("family") == "moisture_alert"
                    and delivery(result) == "explain"):
                notice = result.facts["notice"]
                visual = result.facts["panel"]["visual_request"]
                subject.alert_signature = hashlib.sha256(f"{visual}|{notice}".encode()).digest()
            elif (topic == CONTROL and getattr(result, "facts", {}).get("unmatched_alert")
                  and result.facts.get("focus") in PANEL_FOCUS and "follow_up" in result.facts):
                # The canonical reply predates question focus. Compare every published
                # fact, including timers and visual requests, without storing the text.
                key = json.dumps([reply.reason, reply.facts], sort_keys=True)
                subject.alert_signature = hashlib.sha256(key.encode()).digest()
            if previous_alert is not None and previous_alert == subject.alert_signature:
                result = brief_panel_followup(result)
        elif (
            topic == GUIDANCE and window and window.room and window.room != "unrecognised"
            and not (hint and hint[1]) and not (choice or scoped or window.count)
            and result.status == "unavailable"
            and result.reason in {"stale_input", "metadata", "alignment", "unavailable"}
        ):
            # Retain only a recognised word from the question. A later turn
            # must still find it in a current, authorised room comparison.
            subject.record(chat, GUIDANCE, _guidance_room(window.room, witness))
        elif (
            result.status == "unavailable"
            and result.reason in _RECHECK
            and not (choice or scoped)
            and not (hint and hint[1])
            and not (window and (window.room or window.count is not None))
        ):
            # Retain the requested check, never the expired answer or colour.
            panel = hint[0] if topic == CONTROL and hint and hint[0] in PANEL_FOCUS else None
            subject.record(chat, topic, panel)
        else:
            subject.record(chat, None)
        if self._control_check:
            if subject.topic == CONTROL:
                if self._control_check.overview:
                    subject.overview = True
                else:
                    subject.selector = "reason_field"
            return self._control_check.render(result)
        if window and detail == "closing":
            return closing_answer(result)
        if result.reason == "collecting" and collecting_progress(result.status, result.reason, result.facts):
            valid, needed = result.facts["valid_samples"], result.facts["required_samples"]
            if focus == "progress":
                return result if "remaining_samples" in result.facts else sample_progress(result)
            if choice_of_topic == "stability":
                return replace(
                    result, answer=f"No current Stability Score. HI has {valid} of the {needed} valid samples "
                                   "it needs for a score.",
                )
        if topic == MONITORING and quantity in {"reports", "report_followup", "count"}:
            if quantity == "count" and question_words(message.content) == "how many are missing":
                return missing_reports(result)
            return reporting_count(result)
        if focus == "latest" and result.reason == "movement":
            return replace(result, facts={**result.facts, "focus": "latest_change"})
        if topic == CONTROL and hint and hint[0] in PANEL_FOCUS:
            # The focused panel already explains this check. A general fan
            # summary would replace the zone, notification or alert answer.
            return result
        if focus in {"detail", "conditions", "latest"}:
            return explain_detail(topic, result, conditions=focus == "conditions")
        return result

    def recheck_overview(self, hass, llm_context, original_result):
        """Refresh a buffered overview, Reason or fan answer before first output. Never re-route."""
        try:
            checked = self._caller(llm_context) if hass is self.api.hass else None
            if checked:
                caller, chat = checked
                for data, session, log, api, message, start, signature, check in reversed(self._issued):
                    if data() is not original_result or original_result is None:
                        continue
                    if (session() is not chat_session.current_session.get() or log() is not chat
                            or api() is not chat.llm_api or start != chat.turn_start
                            or message() is not chat.content[start]
                            or signature != hashlib.sha256(json.dumps(original_result, sort_keys=True).encode()).digest()):
                        break
                    if check is None:
                        return None
                    if isinstance(check, _FanCheck):
                        reply, _ = fan_report(self.publications, caller[0], check)
                        if reply.reason != "fan_comparison":
                            self.subject.discard_fan(check)
                        verified = evidence.response(reply)
                        if reply.status == "answered" and not self.subject.multiple:
                            verified["fan_report_only"] = True
                        return verified
                    fresh, _ = self.publications.read(caller[0], CONTROL, detail=check.detail, check_in=check.overview)
                    return evidence.response(check.render(fresh))
        except Exception:  # noqa: BLE001 - do not release an old draft on a failed check
            _LOGGER.debug("HI Assist could not verify a buffered control answer")
        for issued in self._issued:
            if original_result is not None and issued[0]() is original_result:
                self.subject.discard_fan(issued[-1])
                break
        return evidence.response(DENIED)

    async def async_call(self, hass, tool_input, llm_context):
        reply = DENIED
        try:
            if (
                hass is self.api.hass
                and tool_input.tool_name == self.name
                and isinstance(tool_input.tool_args, dict)
                and not tool_input.external
            ):
                checked = self._caller(llm_context)
                if checked:
                    caller, chat = checked
                    # Never serialise a delivery capability or keep the answer text.
                    self._control_check = None
                    reply = self._reply(caller, chat, self.parameters(tool_input.tool_args))
                    check = self._control_check
                    start = chat.turn_start
                    message = chat.content[start]
                    turn = (chat.conversation_id, start)
                    if isinstance(check, _FanCheck) and check.first and self.subject.fan_turn != turn:
                        # Give a provider a short chance to report naturally. Never poll
                        # equipment, run a service, or repeat the wait on a second call.
                        self.subject.fan_turn = turn
                        reply = DENIED
                        try:
                            await _wait_for_fans()
                            current = self._caller(llm_context)
                            if (not current or current[1] is not chat or chat.turn_start != start
                                    or chat.content[start] is not message):
                                return llm.ToolResult(data=evidence.response(DENIED))
                            reply, _ = fan_report(self.publications, current[0][0], check)
                        finally:
                            if reply.reason != "fan_comparison":
                                self.subject.discard_fan(check)
                    data = _IssuedData(evidence.response(reply))
                    if reply.status != "denied":
                        self._issued.append((
                            ref(data), ref(chat_session.current_session.get()), ref(chat), ref(chat.llm_api),
                            ref(chat.content[chat.turn_start]), chat.turn_start,
                            hashlib.sha256(json.dumps(data, sort_keys=True).encode()).digest(), check,
                        ))
                    return llm.ToolResult(data=data)
        except Exception:  # noqa: BLE001 - never relay exception details to the model
            _LOGGER.debug("HI Assist withheld a response after a validation failure")
        return llm.ToolResult(data=evidence.response(DENIED))


def _grounded_panel_draft(draft, facts, required):
    """Check a complete optional lead before an exact alert. Fall back on ambiguity."""
    moisture = facts["family"] == "moisture_alert"
    if (moisture or facts["family"] == "hold") and (
        not required or facts.get("notice") != required or not draft.strip().endswith(required)
    ):
        return False
    lead = draft.strip().removesuffix(required).strip().casefold().replace("’", "'").removesuffix(".")
    if moisture and facts.get("follow_up"):
        lead = lead.removesuffix(" because")
    focus = facts.get("focus")
    panel = facts["panel"]
    if not moisture and focus in {"alerts", "ready", "panel"}:
        return bool(re.fullmatch(
            r"hi (?:was ready and monitoring|was monitoring conditions)(?: at its last check)?"
            r"(?: with no (?:recorded )?moisture alerts?)?", lead
        )) and (focus != "alerts" or "no " in lead)
    if focus in {"zone1", "zone2", "aq"}:
        if focus == "aq":
            if facts["family"] == "hold" and "demand for " not in lead and "air quality control" not in lead:
                return False
            lane, check = r"(?:aq|air quality(?: control)?)", panel["air_quality"]
        else:
            lane, check = "zone " + focus[-1], panel["zone_checks"][int(focus[-1]) - 1]
        verb = {"not_assessed": r"(?:assess|check|evaluate)", "not_selected": r"(?:select|choose)"}.get(check)
        if not verb:
            return False
        return bool(re.fullmatch(
            rf"hi (?:did not|didn't) {verb} (?:demand for )?{lane}(?: at (?:that|the last) check)?", lead
        ))
    if focus == "notification":
        return (panel["visual_request"] == "requested" and bool(re.fullmatch(
            r"(?:hi|i) (?:cannot|can't) (?:confirm|verify) (?:whether )?(?:notification )?delivery", lead
        )))
    if focus in {"alerts", "ready", "panel"}:
        return bool(re.fullmatch(
            r"hi (?:was (?:in alert mode|handling a moisture alert)|recorded a moisture alert)"
            r"(?: at (?:its|the) last check)?", lead
        ))
    return False


def _grounded_report_count(draft, facts, required):
    """Accept only an affirmative count followed by the exact, separate notices."""
    if required != facts.get("notice", "") or (required and not draft.endswith(" " + required)):
        return False
    counts = facts.get("report_counts")
    if not isinstance(counts, dict):
        return False
    total = counts.get("mapped")
    if type(total) is not int or total < 1 or counts.get("reporting") != total or counts.get("awaiting") != 0:
        return False
    # Diagnostic source counts belong to the notice, never to the output total.
    lead = draft.removesuffix(required).strip().removesuffix(".").casefold()
    if total == 1:
        subject = r"1 (?:mapped )?output"
        predicate = r"(?:is reporting|has reported)"
    else:
        subject = rf"(?:all {total}|{total} (?:out )?of {total})(?: (?:mapped )?outputs)?"
        predicate = r"(?:are reporting|have reported)"
    return bool(re.fullmatch(
        rf"{subject} {predicate}|hi has (?:linked )?readings (?:for|from) {subject}", lead
    ))


async def async_render_answer(result: llm.ToolResult, explain=None) -> str:
    """Return one final text for a client holding this turn's trusted HI result.

    Call before streaming or speaking. Only ordinary explanations can use the
    optional async writer. The client owns authentication, turn binding and
    delivery. This function does not intercept other conversation agents.
    """
    unavailable = "I can’t verify an HI answer right now."
    if not isinstance(result, llm.ToolResult) or result.error or not isinstance(result.data, dict):
        return unavailable
    data = result.data
    answer = data.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        return unavailable
    facts = data.get("facts")
    progress = collecting_progress(data.get("status"), data.get("reason"), facts)
    if (
        explain is None or (data.get("status") != "answered" and not progress)
        or data.get("delivery") != "explain" or not isinstance(facts, dict) or not facts
    ):
        return answer
    required = data.get("required", "")
    if not isinstance(required, str) or any(
        facts.get(key) and facts[key] not in required for key in ("precautions", "duration", "notice")
    ):
        return answer
    try:
        draft = await explain(deepcopy(data))
    except Exception:  # noqa: BLE001 - use HI's own wording if optional generation fails
        return answer
    if not isinstance(draft, str) or not draft.strip() or (required and draft.count(required) != 1):
        return answer
    if progress:
        # During collection a sample count must never become a score. Accept
        # only an explicit no-score statement followed by the two counts.
        if not re.fullmatch(
            r"(?:there['’]s |there is )?no (?:current |live )?(?:stability )?score"
            r"(?: right now| yet)?[,.]? (?:with |hi has )?\d+ (?:out of|of) \d+ valid samples(?: so far)?[.!]?",
            draft.strip(), re.I,
        ):
            return answer
    if (facts.get("family") in {"monitoring", "moisture_alert", "hold"} and facts.get("focus") in PANEL_FOCUS
            and not _grounded_panel_draft(draft, facts, required)):
        return answer
    if facts.get("focus") == "report_count" and not _grounded_report_count(draft.strip(), facts, required):
        return answer
    if (progress or "display_score" in facts or "badges" in facts
            or data.get("reason") in {"humidity", "drift", "environment", "zone_demand"}):
        # Compare digits in the complete fallback, including any timing and
        # signed changes. Worded or rounded numbers use the trusted original.
        def numbers(text):
            return re.findall(r"[-+]?\d+(?:\.\d+)?", text)

        if numbers(draft) != numbers(answer):
            return answer
        drift = facts.get("badges", {}).get("drift", facts)
        if "difference_pp" in drift:
            value = drift["difference_pp"]
            reference = r"(?:(?:its|the|our|your|their) )?seven[ -]day (?:mean|average)\b"
            if value == 0:
                clause = r"\b(?:matches|same as|equal to|in line with) " + reference
            else:
                direction = "above|higher than" if value > 0 else "below|lower than"
                amount = re.escape(f"{abs(value):g}")
                clause = rf"(?<![-+.\d]){amount} (?:percentage points?|pp) (?:{direction}) " + reference
            if not re.search(clause, draft, re.I) or re.search(r"\b(?:not|never|isn.t)\b", draft, re.I):
                return answer
    return draft
