"""Signed-in Assist turns. Permission-checked evidence for conversational explanations."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from time import monotonic, time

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
    adverse_reasons,
    adverse_sentences,
    choice_reply,
    collecting_progress,
    count_focus,
    delivery,
    follow_up,
    group_sizes,
    question_words,
    spoken_room,
    window_focus,
)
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
    brief_panel_followup,
    explain_detail,
    missing_reports,
    reporting_count,
    sample_progress,
)
from .helpers.household_guidance import DENIED, Reply, compare_pair, group_references, other_choice
from .household import _resolve_request, _with_hint
from .household_publications import Publications

_LOGGER = logging.getLogger(__name__)
API_ID = f"{DOMAIN}_assist"
_PROMPT = (
    "For window advice, ventilation, HI control, Stability Score, humidification, output monitoring "
    "and HI card help call the matching HI tool without arguments, including on follow-ups. "
    "For running fans or fan control use HI control. Reported on does not establish airflow or ownership. "
    "For current humidity, mould or condensation, rooms needing attention, related follow-ups, "
    "equipment capability, seven-day drift or all four badges, "
    "use the dashboard tool. For alerts, zone selection, HI's air quality assessment and monitoring "
    "use the control tool. Keep the AQ decision separate from pollutant readings. "
    "For the air quality chip row use dashboard help. "
    "For a room check, its humidity relative to target, whether fresh air could help, or a "
    "room name on its own after window advice, use window guidance. For how many are reporting "
    "use output monitoring. Also use it for output health, advice, maintenance, filter or refill notices. "
    "For whether the HI card is up to date use dashboard help. For how many more samples use Stability. "
    "Treat spelling slips naturally. "
    "For a general HI check-in call only the HI control tool. For a short topic reply or a "
    "recognisable misspelling, switch to the named tool. Use the dashboard tool for meanings. "
    "Lead with what matters in this room or decision. For an ordinary check-in give the "
    "result first and one useful next step. Skip stock introductions and repetitive menus. "
    "For room airing give its humidity position, what airing could do, and the applicable cautions. "
    "Lead with the requested number. For progress give the remaining samples first, "
    "for samples already collected give valid_samples first. "
    "For report_count give the count immediately in your own words. Vary the phrasing on repeats. "
    "Count linked reports only, without claiming devices are online or healthy. "
    "Keep any required notice once. Skip the earlier overview. "
    "Do not repeat a menu after the resident picks a topic. "
    "After a missing result or a collecting score, use the same HI tool to check again. "
    "After HI offers two room choices, use the window tool again for replies like the cold one, "
    "the one where airing could help, both, or what needs to change. Never choose for the resident. "
    "Read fresh facts each turn. For short follow-ups stay on topic. For 'the other zone' "
    "use control. When delivery is explain, "
    "answer the actual question naturally in one or two sentences. Correct mistaken premises. "
    "Use your own words whenever clearer or warmer. The answer is a suggestion on explain turns. "
    "For collecting, give the valid and required sample counts and make clear there is no score yet. "
    "Never predict a time or assume a score never existed. A baseline alone has no change to report. "
    "Give display_score if supplied. "
    "For unassessed demand on hold, rephrase just the requested check, then say required exactly once. "
    "Never guess the cause, duration or release of a hold. "
    "For panel questions answer the focus first. A not_assessed zone or air quality demand is unknown, "
    "never off. A selection is a decision, never proof of operation. A visual request cannot prove "
    "a notification was sent, received or active. If required includes an alert, say it once in this "
    "answer. On follow_up skip secondary details already given unless asked. Never infer an alert "
    "category from a different alert. Skip the equipment disclaimer unless asked about equipment. Use a helpful next "
    "step only when supported. When changing topics don't repeat the previous overview. "
    "For room risks never infer other rooms or alarm clearance. For airing lists give the shared names "
    "and cautions. Summarise by default. If listing rooms, account for each group's full count, "
    "including any unnamed remainder. Never guess a name. Keep partial readings with the affected advice. "
    "When focus is conditions, use the supplied condition "
    "or the fallback for each group. Explain what would help, without predicting when. "
    "Do not claim that windows are open or closed or that they must stay closed. "
    "Start window advice with what HI recommends. Avoid giving orders to open or close windows. "
    "Adverse means HI advises against airing for humidity or temperature, never a claim about "
    "air quality. Use could for possible effects. Do not introduce causes. "
    "On follow-ups explain the requested detail instead of repeating yourself. "
    "Use only this result. Distinguish in-range, adverse, uncertain and conditional advice. "
    "Name only returned rooms. Do not assume a count identifies a group or that earlier conditions "
    "still hold. If several groups fit, ask which. Explain what limits airing without predicting when. "
    "State window advice as a recommendation, never a command. No need to air does not mean "
    "windows must be closed. A score change describes direction and timing only. Never give a cause "
    "or say just now. The latest change is included in the net change. Give both exactly and the "
    "full duration, never present them as consecutive changes. A control decision cannot tell whether a fan ran. "
    "Keep precautions, warnings, holds, uncertainty, timing and equipment limitations. "
    "For preserve or missing delivery or facts, return only answer, verbatim. Keep approved room "
    "names already in answer. Do not add names, greetings, formatting or text from a briefing. "
    "On explain turns include "
    "any required text exactly once. Never fill gaps from "
    "other tools, raw sensors, history or another identity. A refusal ends the request. "
    "Never infer physical operation, alarm clearance or authorisation to act."
)
_TOPICS = {
    GUIDANCE: "Window advice, named rooms, room humidity versus target, airing effects and follow-ups.",
    CONTROL: "HI status, alerts, active zone, Ready, air quality, holds, reported fan states and who controls the fans.",
    MOVEMENT: "Stability Score, including short replies. Check the score, progress or movement.",
    HUMIDIFICATION: "Is more humidity needed? Explain demand and reported operation.",
    MONITORING: "Output health, maintenance advice, notices, reporting counts, gaps and warnings.",
    DASHBOARD: "About HI, house humidity %, room risks, equipment, drift, badges, chip rows and gesture follow-ups.",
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


class _Assist(llm.API):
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
    pending_risk: str | None = None
    alert_signature: bytes | None = None
    room_signature: bytes | None = None

    def preceding(self, chat):
        if self.conversation != chat.conversation_id or monotonic() >= self.until:
            return False
        return 0 <= self.start <= chat.turn_start and not any(
            item.role == "user" for item in chat.content[self.start + 1 : chat.turn_start]
        )

    def record(self, chat, topic, selector=None, groups=None, count=None, *, pair=None, selection=None):
        self.alert_signature = self.room_signature = None
        self.named_room_only = False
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

    def ask_room(self, chat, risk):
        self.record(chat, None)
        self.pending_risk = risk
        return Reply("unavailable", "clarify", f"Which room should I check for {risk} risk?")


class _Answer(llm.Tool):
    integration = DOMAIN
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, open_world=False)

    def __init__(self, api, name, caller, subject):
        self.subject = subject
        self.api, self.name = api, name
        self.publications = api.publications
        self.description = _TOPICS[name]
        self.uid, self.agent, self.login = caller[0].id, caller[1], caller[2]

    def _reply(self, context):
        caller = self.api.caller(context)
        if (
            not caller
            or self.subject.agent_id != context.agent_id
            or self.publications is not self.api.publications
            or caller[0].id != self.uid
            or caller[1] is not self.agent
            or caller[2] != self.login
        ):
            return DENIED
        chat = current_chat_log.get()
        if not chat.llm_api or chat.llm_api.llm_context is not context:
            return DENIED
        # Only HA supplies the actual question. A prior topic cannot supply evidence.
        message = chat.content[chat.turn_start]
        if message.role != "user" or not isinstance(message.content, str) or len(message.content) > 240:
            return _CLARIFY
        topic, reply, hint = _resolve_request(None, {"question": message.content})
        choice_of_topic = conversation_choice(message.content)
        quantity = count_focus(message.content)
        subject = self.subject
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
            if topic == CONTROL and focus == "detail" and subject.selector in PANEL_FOCUS:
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
            return reply
        if isinstance(topic, BadgeQuery):
            if self.name not in (DASHBOARD, CONTROL, GUIDANCE) and not (
                    topic.kind == "equipment" and self.name == MONITORING):
                return _CLARIFY
            result, _ = self.api.publications.read(caller[0], topic, detail=focus in {"detail", "conditions"})
            subject.record(chat, topic if result.status == "answered" else None)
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
            return result
        if self.name not in (DASHBOARD, topic):
            return _CLARIFY
        # No await between the live login check, publication validation and handoff.
        reply, witness = self.api.publications.read(
            caller[0], topic, detail=focus in {"detail", "conditions"},
            include_score=choice_of_topic == "stability" or focus == "progress",
            check_in=choice_of_topic == "check_in",
        )
        if reply == DENIED:
            subject.record(chat, None)
            return DENIED
        if topic == GUIDANCE and focus in {"rooms", "reasons", "choice"} and subject.selector:
            # A single-room answer never offered a group. Check the current
            # publication first and keep only the selector through a hold.
            subject.record(chat, GUIDANCE, subject.selector)
            if reply.status != "answered" or "comparisons" not in getattr(reply, "facts", {}):
                return reply
            return Reply(
                "unavailable", "clarify",
                "Which room should I check? You can also say “the whole house”.",
            )
        result = reply if choice else _with_hint(reply, hint)
        if hint and hint[1] and result.reason == "collecting":
            result = replace(result, facts={**result.facts, "unverified_colour": True})
        groups = pair = None
        window = hint[2] if hint and topic == GUIDANCE else None
        scoped = bool(focus and subject.selection)
        if window and window.room and result.reason == "clarify":
            # Keep the route, never the names or their facts. A new label
            # must still match a fresh, authorised comparison.
            subject.record(chat, GUIDANCE, window.room)
            return result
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
            else:
                step = "Check the affected room’s guidance before airing."
            return replace(reply, answer=f"{reply.answer} {step}")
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
            if (window and window.detail == "benefit"
                    and any(group["advice"] == "conditional" for group in reply.facts["comparisons"])):
                # Only a filtered answer needs narrower routing. With no
                # matches HI returned the ordinary comparison unchanged.
                subject.record(chat, GUIDANCE)
                subject.named_room_only = True
                return result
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
            subject.record(
                chat,
                topic,
                result.facts["room"] if result.reason == "room_guidance" else (window.room if window else None),
                groups,
                window.count if window and groups else None,
                pair=pair,
            )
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
            subject.record(chat, GUIDANCE, window.room)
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
        if choice_of_topic == "check_in" and result.reason == "monitoring" and topic == CONTROL:
            facts = result.facts
            if "badges" in facts:
                return result
            if facts["attention"] == "neutral" and not any(
                facts[k] for k in ("limits", "manual_alert", "unmatched_alert",
                                   "co_exception", "emergency_response_selected")
            ):
                scope = "watching for alerts only" if facts["alerts_only"] else "monitoring conditions"
                return replace(
                    result,
                    answer=f"At its last check, HI was {scope}. Want to check the Stability Score or window advice?",
                    facts={**facts, "focus": "last_decision"},
                )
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
        if topic == CONTROL and hint and hint[0] in PANEL_FOCUS and focus == "detail":
            # The focused panel already explains this check. A general fan
            # summary would replace the zone, notification or alert answer.
            return result
        if focus in {"detail", "conditions", "latest"}:
            return explain_detail(topic, result, conditions=focus == "conditions")
        return result

    async def async_call(self, hass, tool_input, llm_context):
        reply = DENIED
        try:
            if (
                hass is self.api.hass
                and tool_input.tool_name == self.name
                and tool_input.tool_args == {}
                and not tool_input.external
            ):
                reply = self._reply(llm_context)
        except Exception:  # noqa: BLE001 - never relay exception details to the model
            _LOGGER.debug("HI Assist withheld a response after a validation failure")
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
        return llm.ToolResult(data=data)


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
