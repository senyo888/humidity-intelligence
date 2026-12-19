"""Optional, authenticated HI answers for Home Assistant's native MCP Server."""
from __future__ import annotations

import logging

import probatio as vol
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_LLM_HASS_API
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import llm

from .const import CONF_MCP_READ_ONLY, CONF_MCP_SHARED, DOMAIN, MCP_ROOMS
from .helpers.answers import QUESTIONS
from .helpers.conversation import window_focus
from .helpers.dashboard_help import BadgeQuery, explain_dashboard
from .helpers.dashboard_live import describe_publication
from .helpers.dashboard_topics import CONTROL, GUIDANCE, GUIDE_REVISION, LAYOUTS, TOPICS
from .helpers.household_guidance import focus_window
from .helpers.output_binding import output_binding
from .household_publications import Publications, _Expired, _published
from .ui.revision import UI_LAYOUT_REVISIONS, revision_metadata

_LOGGER = logging.getLogger(__name__)
_PROMPT = (
    "Use fresh HI tools for each question and follow-up. Explain the recorded facts naturally. "
    "For 'please explain' or 'explain your reason', repeat the previous HI read with the same "
    "subject and room in this conversation. If unclear, ask which answer they mean. "
    "For equipment capability, rooms needing attention, house humidity, room risks, seven-day drift "
    "or a summary of the four badges, pass the complete question to hi_explain_dashboard without a selection. "
    "For alerts, zones, readiness or AQ use hi_explain_control. "
    "For output advice, health or maintenance use hi_get_output_monitoring. "
    "For card revision questions use dashboard help. "
    "Correct mistaken premises. Use only named rooms in the returned comparisons. For a room "
    "airing question call hi_explain_dashboard with selected logo and a complete room question, "
    "for example Would airing the kitchen help? Use the requested room on follow-ups. "
    "For a count use selected outputs or stability. If a name is absent "
    "do not reconstruct it. Include precautions, warnings, timing, gaps, uncertainty and holds. "
    "Keep room risk lists, combined responses and equipment explanations intact. Never infer additional rooms. "
    "Do not infer device operation, alarm clearance, or permission to act."
)


def register(hass, entry):
    """Register once. Invalidate old tool handles before relinquishing the API name."""
    api = _Answers(hass, entry)
    unregister = llm.async_register_api(hass, api)

    def close():
        api.active = False
        if any(item is api for item in llm.async_get_apis(hass)):
            unregister()

    return close


def _selected(data, shared, user):
    """Follow the configured HA selection without ever editing the server."""
    if not isinstance(data.get("require_admin"), bool) or (data["require_admin"] and not user.is_admin):
        return False
    if not isinstance(data.get("read_only"), bool):
        return False
    # An existing dedicated opt-in must never silently expand on upgrade.
    if data.get("all_llm_apis") is True:
        return shared
    if data.get("all_llm_apis") is not False:
        return False
    selected = data.get(CONF_LLM_HASS_API)
    if isinstance(selected, str):
        selected = [selected]
    if (not isinstance(selected, list) or DOMAIN not in selected
            or not all(isinstance(key, str) and key.strip() for key in selected)
            or len(set(selected)) != len(selected)):
        return False
    return shared or (selected == [DOMAIN] and data["read_only"])


class _Answers(llm.API):
    def __init__(self, hass, entry):
        super().__init__(hass=hass, id=DOMAIN, name="Humidity Intelligence")
        self.entry = entry
        self.active = True
        self.binding = revision_metadata(entry.entry_id)["entry"]

    def registered(self):
        return (
            self.active and self.entry.state is ConfigEntryState.LOADED
            and self.hass.config_entries.async_get_entry(self.entry.entry_id) is self.entry
            and self.entry.options.get(CONF_MCP_READ_ONLY) is True
            and any(api is self for api in llm.async_get_apis(self.hass))
        )

    def _enabled(self, user):
        entries = self.hass.config_entries
        servers = entries.async_loaded_entries("mcp_server")
        if len(servers) != 1:
            return False
        data = servers[0].data
        return (
            self.registered()
            and _selected(data, self.entry.options.get(CONF_MCP_SHARED) is True, user)
        )

    async def user(self, context):
        if (context.platform != "mcp_server" or context.context is None
                or not (uid := context.context.user_id)):
            return None
        user = await self.hass.auth.async_get_user(uid)
        if user and user.id == uid and user.is_active and self._enabled(user):
            return user
        return None

    def sources(self, user, name, *, distinguish=False):
        def readable(eid):
            permitted = user.permissions.check_entity(eid, POLICY_READ)
            if distinguish and not permitted:
                raise PermissionError
            return permitted

        registry = er.async_get(self.hass)
        results = []
        for suffix in QUESTIONS[name].sources:
            unique = f"hi_{self.entry.entry_id}_{suffix}"
            eid = registry.async_get_entity_id("sensor", DOMAIN, unique)
            record = registry.async_get(eid) if eid else None
            if (not record or record.config_entry_id != self.entry.entry_id
                    or record.disabled_by is not None or record.unique_id != unique
                    or record.platform != DOMAIN or not readable(eid)):
                # Without a registry binding, the guide cannot establish a
                # reader's rights. Do not confirm whether a source exists.
                if distinguish:
                    raise PermissionError
                return ()
            results.append(eid)
        if name == "hi_get_humidification":
            runtime = self.hass.data[DOMAIN].get(self.entry.entry_id, {})
            cycle = runtime.get("completed_control", {})
            outputs = cycle.get("output_ids", ())
            if not cycle.get("lanes") or not isinstance(outputs, tuple):
                return ()
            for eid, binding in outputs:
                if (not readable(eid) or binding is None
                        or output_binding(self.hass, eid) != binding):
                    return ()
                results.append((eid, binding))
        return tuple(results)

    async def async_get_api_instance(self, llm_context):
        tools = []
        try:
            if _conversation(llm_context) and self.registered():
                # If both APIs are selected, only the signed-in provider should
                # answer this turn. Other callers keep the public guide.
                runtime = self.hass.data[DOMAIN][self.entry.entry_id]
                if (assist := runtime.get("assist_api")) and assist.caller(llm_context):
                    return llm.APIInstance(self, "", llm_context, [])
                # Only public card definitions. Never turn an agent selection into
                # an MCP caller, or use a device hint to grant access to live data.
                return llm.APIInstance(self, _HELP_PROMPT, llm_context, [_Dashboard(self)])
            if user := await self.user(llm_context):
                tools.append(_Dashboard(self, user.id))
                for name in QUESTIONS:
                    if sources := self.sources(user, name):
                        tools.append(_Question(self, name, user.id, sources))
        except Exception:  # noqa: BLE001 - isolate an optional provider failure
            # HA merges APIs in one discovery pass. Withdraw HI on a local fault.
            tools.clear()
            _LOGGER.warning("HI read-only discovery unavailable")
        return llm.APIInstance(self, _PROMPT + " " + _HELP_PROMPT if tools else "", llm_context, tools)


_HELP_PROMPT = (
    "For questions about Humidity Intelligence cards, colours, taps and history destinations "
    "use hi_explain_dashboard. Ask for the item if unclear. A help question never authorises "
    "an action. Distinguish card definitions from live evidence. Preserve all warnings."
)


def _conversation(context):
    return (context.platform != "mcp_server" and context.assistant == "conversation"
            and bool(context.agent_id))


class _Dashboard(llm.Tool):
    integration = DOMAIN
    name = "hi_explain_dashboard"
    title = "Explain the HI dashboard"
    description = (
        "Explain an HI badge, logo, control, colour, reading or history destination without acting. "
        "Ask which rooms need attention or what the selected equipment can do. "
        "For named-room air or humidity advice include the room and select logo. "
        "Pass the resident question (up to 240 characters) and optionally a selected subject, layout "
        "and full-card revision. Include 'now' for a permitted current explanation. Never send IDs or secrets."
    )
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)
    parameters = vol.Schema({
        vol.Optional("question"): vol.All(str, vol.Length(max=240)),
        vol.Optional("selected"): vol.In(list(TOPICS)),
        vol.Optional("layout"): vol.In(list(LAYOUTS)),
        vol.Optional("revision"): int,
    })

    def __init__(self, api, uid=None):
        self.api, self.uid = api, uid

    async def async_call(self, hass, tool_input, llm_context):
        denied = llm.ToolResult(data={"status": "denied"}, error=True)
        try:
            args = tool_input.tool_args
            if (hass is not self.api.hass or tool_input.tool_name != self.name
                    or not isinstance(args, dict) or not self.api.registered()):
                return denied
            if self.uid is None:
                if not _conversation(llm_context):
                    return denied
            else:
                user = await self.api.user(llm_context)
                if user is None or user.id != self.uid:
                    return denied
            parsed = self.parameters(args)
            layout = parsed.get("layout")
            if layout != "standalone" and any(
                UI_LAYOUT_REVISIONS.get(key) != GUIDE_REVISION
                for key in ([layout] if layout else LAYOUTS[:2])
            ):
                return llm.ToolResult(data={"status": "unsupported_revision",
                                            "answer": "This card needs an updated guide."})
            response = explain_dashboard(**parsed)
        except (vol.Invalid, ValueError, TypeError):
            return llm.ToolResult(data={"status": "invalid_request"}, error=True)
        except Exception:  # noqa: BLE001 - isolate an optional provider failure
            return denied
        if badge := response.get("live_badge"):
            query = BadgeQuery.from_guide(response)
            response.pop("requested_room", None)
            if self.uid is None:
                return llm.ToolResult(data=response)
            try:
                reader = Publications(hass, self.api.entry, channel=MCP_ROOMS)
                result, _ = reader.read(user, query)
                basis = "published_badge"
                if query.with_control or badge == "equipment":
                    basis = "rooms_and_control" if result.reason == "room_response" else "completed_control"
                if "fan_reports" in getattr(result, "facts", {}):
                    basis = "control_and_fan_reports"
                return llm.ToolResult(data={
                    "subject": badge, "basis": basis if result.status == "answered" else "no_reading",
                    "status": "stale" if result.reason in {"expired", "stale_input"} else result.status,
                    "reason": result.reason, "answer": result.answer,
                    **({"evidence": result.facts} if hasattr(result, "facts") else {}),
                })
            except Exception:
                return llm.ToolResult(data={"status": "unavailable"})
        name = response.get("live_question")
        if not name or self.uid is None:
            return llm.ToolResult(data=response)
        # Resolve sources anew even on a cached help tool. No await between
        # final caller checks and projection. Never accept client-supplied evidence.
        try:
            sources = self.api.sources(user, name, distinguish=True)
            if not sources:
                raise ValueError
            evidence, first = _published(self.api, name, sources)
            if name == CONTROL:
                # A newer priority signal can invalidate an otherwise fresh publication.
                check_in = bool(response.get("check_in"))
                result, _ = Publications(hass, self.api.entry, channel=MCP_ROOMS).read(user, name, check_in=check_in)
                if result.status != "answered":
                    return llm.ToolResult(data={
                        "subject": "control", "basis": "no_reading", "answer": result.answer,
                        "status": "stale" if result.reason == "expired" else result.status, "reason": result.reason,
                    })
                if check_in and getattr(result, "facts", {}).get("focus") == "last_decision":
                    return llm.ToolResult(data={
                        "subject": "control", "basis": "completed_evaluation",
                        "status": result.status, "answer": result.answer, "evidence": result.facts,
                    })
            overshoot = None
            conditions = False
            if name == GUIDANCE:
                result = _window_detail(self.api, user, evidence, first)
                focus = window_focus(parsed.get("question", ""), contextual=parsed.get("selected") in ("logo", "rooms"))
                conditions = focus.detail == "conditions" and not response.get("reported_colour")
                if (focus.room or focus.detail) and result is not None and not response.get("reported_colour"):
                    focused = focus_window(result, focus)
                    return llm.ToolResult(data={
                        "subject": response["subject"], "status": focused.status, "reason": focused.reason,
                        "answer": focused.answer, "basis": evidence["basis"],
                        **({"evidence": focused.facts} if hasattr(focused, "facts") else {}),
                    })
                runtime = hass.data[DOMAIN][self.api.entry.entry_id]
                hints = runtime.get("guidance_overshoot")
                if hints and hints[0] is runtime.get("guidance_publication"):
                    overshoot = hints[1]
            return llm.ToolResult(data=describe_publication(
                response, evidence, first, overshoot=overshoot, conditions=conditions,
            ))
        except PermissionError:
            return llm.ToolResult(data=response)
        except _Expired:
            return llm.ToolResult(data={"status": "stale", "subject": response["subject"],
                                        "definition": TOPICS[response["subject"]].meaning,
                                        "answer": "HI’s last result is out of date. I cannot verify the display."})
        except Exception:  # noqa: BLE001 - isolate an optional provider failure
            return llm.ToolResult(data={"status": "unavailable", "subject": response["subject"],
                                        "definition": TOPICS[response["subject"]].meaning,
                                        "answer": "HI has no usable result for this question. I cannot verify the display."})


class _Question(llm.Tool):
    integration = DOMAIN
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    def __init__(self, api, name, uid, sources):
        self.api, self.name, self.uid, self.sources = api, name, uid, sources
        self.description = QUESTIONS[name].description

    async def async_call(self, hass, tool_input, llm_context):
        denied = llm.ToolResult(data={"status": "unavailable"}, error=True)
        if (hass is not self.api.hass or tool_input.tool_name != self.name
                or not isinstance(tool_input.tool_args, dict) or tool_input.tool_args):
            return denied
        try:
            user = await self.api.user(llm_context)
            if (user is None or self.uid != user.id
                    or self.sources != self.api.sources(user, self.name)):
                return denied
            # No await between permission checks, reading each state once, and return.
            data, first = _published(self.api, self.name, self.sources)
            if self.name == GUIDANCE:
                _window_detail(self.api, user, data, first)
            return llm.ToolResult(data=data)
        except (KeyError, ValueError, TypeError, IndexError, AttributeError, OverflowError):
            return denied
        except Exception:  # noqa: BLE001 - isolate an optional provider failure
            _LOGGER.warning("HI read-only explanation unavailable")
            return denied


def _window_detail(api, user, data, first):
    """Keep legacy MCP fields. Add detail only under the same priority and login checks as Assist."""
    if data["whole_house"] == "incomplete":
        # Partial coverage can still carry room counts and a venting caution.
        # Keep the gap response but never return comparisons across a gate change.
        if data.get("room_evidence"):
            _, witness = Publications(api.hass, api.entry, channel=MCP_ROOMS).window(user, data, first)
            if not witness:
                raise ValueError("Current window evidence is unavailable")
        return None
    if data["whole_house"] not in {"steady", "conditional", "adverse", "mixed", "uncertain"}:
        return None
    reader = Publications(api.hass, api.entry, channel=MCP_ROOMS)
    result, witness = reader.window(user, data, first)
    if not witness or (result.status != "answered" and data["whole_house"] != "uncertain"):
        raise ValueError("Current window evidence is unavailable")
    if result.status == "answered" and hasattr(result, "facts"):
        data["window_details"] = result.facts
    return result
