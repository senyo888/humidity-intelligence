"""Exercise the HI API with isolated Home Assistant users, entries, registry and state."""
from datetime import UTC, datetime, timedelta
from importlib import import_module
import json
from pathlib import Path
import sys
import tempfile
from time import monotonic
from types import MappingProxyType, ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from homeassistant import core, loader
from homeassistant.auth import auth_manager_from_config
from homeassistant.auth.const import GROUP_ID_READ_ONLY
from homeassistant.config_entries import ConfigEntries, ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_LLM_HASS_API
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import area_registry, device_registry, entity_registry, llm

PACKAGE = "_hi_questions_native"
package = ModuleType(PACKAGE)
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/humidity_intelligence")]
sys.modules[PACKAGE] = package
hi = import_module(PACKAGE + ".__init__")
api = import_module(PACKAGE + ".mcp")
reason = import_module(PACKAGE + ".helpers.reason_presentation")
flow = import_module(PACKAGE + ".config_flow")
stability = import_module(PACKAGE + ".helpers.stability")
SCORE, CONTROL, HUMIDITY, OUTPUT, GUIDANCE = api.QUESTIONS
DASHBOARD = "hi_explain_dashboard"


class OtherTool(llm.Tool):
    """In-memory marker for a neighbouring read or action."""
    integration = "example"

    def __init__(self, name, read_only):
        self.name = name
        self.annotations = llm.ToolAnnotations(read_only=read_only)
        self.calls = 0

    async def async_call(self, hass, tool_input, llm_context):
        self.calls += 1
        return llm.ToolResult(data={"other": tool_input.tool_name})


class OtherAPI(llm.API):
    def __init__(self, hass):
        super().__init__(hass=hass, id="example", name="Example")
        self.tools = [OtherTool("example__query", True), OtherTool("example__action", False)]

    async def async_get_api_instance(self, llm_context):
        return llm.APIInstance(self, "Example only", llm_context, self.tools)


class NativeFixture(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        h = self.hass = core.HomeAssistant(directory.name)
        self.addAsyncCleanup(self.stop)
        loader.async_setup(h)
        h.config_entries = ConfigEntries(h, {})
        await h.config_entries.async_initialize()
        device_registry.async_setup(h)
        for module in (area_registry, device_registry, entity_registry):
            await module.async_load(h)
        h.auth = await auth_manager_from_config(h, [], [])
        self.owner = await h.auth.async_create_user("Setup")
        self.reader = await h.auth.async_create_user("Reader", group_ids=[GROUP_ID_READ_ONLY])
        self.denied = await h.auth.async_create_user("Denied")
        self.entry = self.make_entry(api.DOMAIN, {}, {api.CONF_MCP_READ_ONLY: True})
        self.server = self.make_entry("mcp_server", {
            CONF_LLM_HASS_API: [api.DOMAIN], "all_llm_apis": False, "read_only": True,
            "require_admin": False,
        }, {})
        self.runtime = {"config": dict(self.entry.options)}
        h.data[api.DOMAIN] = {self.entry.entry_id: self.runtime}
        self.registry = entity_registry.async_get(h)
        self.entities = {}
        for question in api.QUESTIONS.values():
            for key in question.sources:
                record = self.registry.async_get_or_create(
                    "sensor", api.DOMAIN, f"hi_{self.entry.entry_id}_{key}", config_entry=self.entry,
                )
                self.entities[key] = record.entity_id
        await hi._async_configure_mcp(h, self.entry, self.runtime)
        self.publish()

    def make_entry(self, domain, data, options):
        entry = ConfigEntry(domain=domain, version=1, minor_version=1, title="Example",
                            source="user", unique_id=None, discovery_keys=MappingProxyType({}),
                            subentries_data=[], data=data, options=options)
        self.hass.config_entries._entries[entry.entry_id] = entry
        entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
        return entry

    def publish(self):
        self.now = now = datetime.now(UTC)
        payload = stability.publish_stability_score(self.runtime, observed_at=now)
        self.set("diagnostics", "ok", stability_score=payload, diagnostics_summary={
            "runtime_control": {"mode": "normal", "reason_available": True}})
        self.set("air_control_mode", "normal")
        self.reason = reason.build_display_reason(reason.ReasonFacts(
            "normal", "monitoring_with_degraded_alert", "degraded", "Private example",
            (reason.ReasonLine("why", "system", "normal.no_higher_priority_lane", "selected", "Monitoring"),
             reason.ReasonLine("notice", "safety", "alert.degraded_candidate_not_selected",
                               "unmapped", "Private example")),
        ))
        self.hass.states.async_set("humidifier.shared", "off")
        binding = api.output_binding(self.hass, "humidifier.shared")
        self.lanes = {"schema": 1, "lanes": {
            "level1": {"demand": "requested", "environmental_state": "active", "reconciliation": "isolated", "output_count": 1},
            "level2": {"demand": "inactive", "environmental_state": "inactive", "reconciliation": "inactive_shared_output", "output_count": 1},
        }}
        self.output = dict(configured_owners=["level1", "level2"], reconciliation="isolated",
                           observed="off", last_dispatch_utc=(now - timedelta(minutes=12)).isoformat(),
                           dispatch_result="dispatched_unconfirmed", last_command_intent="turn_on")
        self.runtime.update(runtime_mode="normal", completed_control=dict(
            reason=self.reason, mode="normal", lanes=self.lanes, output_ids=(("humidifier.shared", binding),),
            outputs={"schema": 1, "outputs": {"output_1": self.output}},
            started=now.timestamp() - 1, finished=now.timestamp(), expires=monotonic() + 60))
        self.set("air_control_reason", "Private example", truncated=False,
                 display_reason=self.reason, humidifier_status=self.lanes)
        self.monitor = dict(
            schema_version=2, synthetic=False, state="attention", limits={"truncated": False},
            observation={"basis": "home_assistant_state"}, coverage={"state": "complete"},
            counts=dict(configured=1, mapped=1, reporting=1, conditions=2, affected=1),
            records=[dict(entity_id="Private example", mapping_count=2, reporting_count=2,
                          observation_pending=True)],
            discovery=dict(review_count=0, setup_count=0, lost_count=0, retired_count=0),
            attention=[{"code": k, "entity_id": "Private example"} for k in ("fault", "replace_filter")])
        self.runtime["output_observer"] = SimpleNamespace(active=True, payload=self.monitor)
        self.set("output_status", "attention", source="home_assistant", payload=self.monitor,
                 counts=self.monitor["counts"])
        self.guide = dict(schema=1, entry=api.revision_metadata(self.entry.entry_id)["entry"],
                          airing_advice_paused=False, whole_house_qualified=True, status="mixed", cause=None,
                          qualified_rooms=2, configured_rooms=2, included_rooms=2,
                          temperature_band=[19, 24], outdoor=[20, 40],
                          rooms=[dict(key="a", status="conditional", humidity_position="high",
                                      direction="lower", indoor=[21, 59]),
                                 dict(key="b", status="adverse", humidity_position="low",
                                      direction="lower", indoor=[21, 28])], alert_airing=None)
        self.publish_guidance()

    def ordinary_window_conditions(self, *, gate=None):
        # Guidance requires the same current native gates as Assist.
        native = import_module(PACKAGE + ".outdoor.sensor")
        for key, state in {"co": "on" if gate == "co" else "off", "enabled": "off" if gate == "priority" else "on",
                           "pause": "idle", "manual": "off"}.items():
            domain, suffix = native.NATIVE[key]
            row = self.registry.async_get_or_create(
                domain, api.DOMAIN, f"hi_{self.entry.entry_id}_{suffix}", config_entry=self.entry)
            self.hass.states.async_set(row.entity_id, state)
        normal = reason.build_display_reason(reason.ReasonFacts(
            "normal", "monitoring", "neutral", "Example", (
                reason.ReasonLine("why", "system", "normal.no_higher_priority_lane", "selected", "Monitoring"),
            )))
        if gate == "alert":
            normal = self.reason  # A recorded, unmapped moisture alert still takes priority.
        self.runtime.update(runtime_display_reason=normal, automation_engine=SimpleNamespace(
            guidance_decision_status=lambda: "current"))
        self.runtime["completed_control"]["reason"] = normal
        self.set("air_control_reason", "Example", display_reason=normal, humidifier_status=self.lanes)

    def publish_guidance(self, **changes):
        guide = {**self.guide, **changes}
        self.set("ventilation_guidance", guide["status"], **guide)
        self.runtime["guidance_publication"] = (
            self.now.timestamp() + 30, self.hass.states.get(self.entities["ventilation_guidance"]))

    def set(self, key, value, **attrs):
        self.hass.states.async_set(self.entities[key], value, attrs)

    async def stop(self):
        if hasattr(self, "runtime"):
            hi._stop_mcp(self.runtime)
        await self.hass.async_stop(force=True)
        if core.async_get_hass_or_none() is self.hass:
            core._hass.__dict__.clear()

    async def instance(self, user=None, platform="mcp_server"):
        context = llm.LLMContext(platform=platform, assistant="conversation", language="*",
                                 context=core.Context(user_id=(user or self.reader).id), device_id=None)
        return await llm.async_get_api(self.hass, api.DOMAIN, context)

    async def call(self, name, *, instance=None, **args):
        result = await (instance or await self.instance()).async_call_tool(
            llm.ToolInput(tool_name=name, tool_args=args))
        self.assertNotIn("Private example", json.dumps(result.data))
        self.assertNotIn("humidifier.shared", json.dumps(result.data))
        return result


class NativeAnswers(NativeFixture):
    async def test_no_outputs_did_not_establish_humidifier_demand(self):
        self.lanes["lanes"]["level1"].update(
            demand="inactive", environmental_state="inactive", reconciliation="degraded",
            failure_category="no_outputs", output_count=0,
        )
        self.output["configured_owners"] = ["level2"]
        self.lanes["lanes"]["level2"]["reconciliation"] = "matched_off"
        self.set("air_control_reason", "Example", display_reason=self.reason, humidifier_status=self.lanes)
        result = (await self.call(HUMIDITY)).data
        self.assertEqual(result["lanes"]["level1"]["demand"], "not_established")
        self.assertEqual(result["lanes"]["level2"]["demand"], "inactive")
        self.output["configured_owners"].append("level1")
        self.lanes["lanes"]["level1"]["output_count"] = 1
        self.set("air_control_reason", "Example", display_reason=self.reason, humidifier_status=self.lanes)
        self.assertTrue((await self.call(HUMIDITY)).error)

    async def test_completed_aq_preserves_co_beyond_the_first_display_trigger(self):
        engine_type = import_module(PACKAGE + ".automations.engine").HIAutomationEngine
        telemetry = []
        for kind, value, unit in (("humidity", 50, "%"), ("voc", 420, "ppb"),
                                  ("pm25", 50, "µg/m³"), ("co", 12, "ppm")):
            eid = "sensor.example_" + kind
            telemetry.append(dict(entity_id=eid, sensor_type=kind, level="level1", room="Study"))
            self.hass.states.async_set(eid, str(value), {"unit_of_measurement": unit})
        lane = dict(enabled=True, outputs=["fan.example"], triggers=["voc_bad", "co_warning"],
                    thresholds={"voc_bad": 300, "pm25_high": 35, "co_warning": 10})
        self.hass.config_entries.async_update_entry(self.entry, data={"telemetry": telemetry, "aq": {"level1": lane}})
        engine = self.runtime["automation_engine"] = engine_type(self.hass, self.entry)

        async def evaluate():
            with (patch.object(engine, "_start_aq", new_callable=AsyncMock),
                  patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock)):
                await engine._evaluate()
            decision = self.runtime["completed_control"]
            self.assertEqual(decision["mode"], "air_quality")
            self.set("air_control_mode", decision["mode"])
            self.set("air_control_reason", "Example", display_reason=decision["reason"])

        for order in (["voc_bad", "co_warning"], ["pm25_high", "co_warning"], ["co_warning", "voc_bad"]):
            with self.subTest(order=order):
                lane["triggers"] = order
                await evaluate()
                with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as calls:
                    direct = (await self.call(CONTROL)).data
                    self.assertIn("co_warning", direct["panel"]["triggers"])
                    self.assertIn(order[0], direct["panel"]["triggers"])
                    self.assertEqual(direct["current_alarm"], "not_assessed")
                    for q in ("Why is the fan on?", "Is air quality control active?",
                              "What can the selected equipment do?", "Is the CO alert active?"):
                        answer = (await self.call(DASHBOARD, question=q)).data
                        self.assertIn("carbon monoxide warning", answer["answer"].lower(), q)
                        self.assertIn("alarm", answer["answer"].lower(), q)
                        self.assertIn("clearance", answer["answer"].lower(), q)
                        self.assertNotIn("fan.example", str(answer))
                    calls.assert_not_awaited()
        # A conflicting flag cannot erase a published warning. Older
        # decisions without a separate flag retain the display evidence.
        decision = self.runtime["completed_control"]
        decision["aq_co_warning"] = False
        self.assertTrue((await self.call(CONTROL)).error)
        del decision["aq_co_warning"]
        self.assertIn("co_warning", (await self.call(CONTROL)).data["panel"]["triggers"])
        self.hass.states.async_set("sensor.example_co", "2", {"unit_of_measurement": "ppm"})
        await evaluate()
        self.assertEqual((await self.call(CONTROL)).data["panel"]["triggers"], ["voc_bad"])
        self.runtime["completed_control"]["aq_co_warning"] = "yes"
        self.assertTrue((await self.call(CONTROL)).error)

    async def test_five_bounded_reads_and_no_side_effects(self):
        instance = await self.instance()
        self.assertEqual({t.name for t in instance.tools}, (set(api.QUESTIONS) | {DASHBOARD}))
        self.assertTrue(all(t.annotations.read_only and not t.annotations.destructive
                            and not t.annotations.open_world for t in instance.tools))
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as services:
            self.assertIn((await self.call(SCORE)).data["reason"],
                          {"coverage_below_threshold", "current_telemetry_unavailable"})
            self.assertTrue((await self.call(CONTROL)).data["unmatched_alert"])
            self.ordinary_window_conditions()
            answer = (await self.call(HUMIDITY)).data
            self.assertEqual(len(answer["distinct_outputs"]), 1)
            self.assertEqual(answer["distinct_outputs"][0]["command_attempt"], "unconfirmed")
            self.assertEqual(answer["lanes"]["level1"]["demand"], "requested")
            self.output.update(last_dispatch_utc=self.now.isoformat(), reconciliation="requested")
            self.assertEqual((await self.call(HUMIDITY)).data["distinct_outputs"][0]["command_attempt"], "turn_on")
            report = (await self.call(OUTPUT)).data
            self.assertEqual(report["reports"], {"fault": 1, "replace_filter": 1})
            self.assertEqual(report["awaiting_new_reports"], 1)
            self.assertEqual((await self.call(GUIDANCE)).data["room_evidence"], {"conditional": 1, "adverse": 1})
            services.assert_not_awaited()

    async def test_discovery_and_revocation(self):
        self.assertEqual([t.name for t in (await self.instance(self.denied)).tools], [DASHBOARD])
        self.assertEqual((await self.instance(platform="conversation")).tools, [])
        instance = await self.instance()
        for name in api.QUESTIONS:
            self.assertTrue((await self.call(name, instance=instance, entity_id="unexpected")).error)
        await self.hass.auth.async_update_user(self.reader, group_ids=[])
        for name in api.QUESTIONS:
            self.assertTrue((await self.call(name, instance=instance)).error)
        self.assertEqual([t.name for t in (await self.instance()).tools], [DASHBOARD])
        await self.hass.auth.async_update_user(self.reader, group_ids=[GROUP_ID_READ_ONLY])
        await self.hass.auth.async_deactivate_user(self.reader)
        self.assertTrue((await self.call(SCORE, instance=instance)).error)

    async def test_explanations_available_without_telemetry_or_control_privileges(self):
        instance = await self.instance(self.denied)
        self.assertEqual([t.name for t in instance.tools], [DASHBOARD])
        self.hass.states.async_remove(self.entities["ventilation_guidance"])
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as writes:
            with patch.object(type(self.hass.states), "get", side_effect=AssertionError("static read")):
                for name, clue in (("system", "toggle"), ("stability", "preference"),
                                   ("manual", "entity details"), ("logo", "permission"),
                                   ("outputs", "collapse")):
                    result = await self.call(DASHBOARD, instance=instance, selected=name,
                                             question="What happens if I hold it?")
                    self.assertFalse(result.error)
                    self.assertIn(clue, result.data["answer"])
                reply = await self.call(DASHBOARD, instance=instance, question="Switch off the fan")
                self.assertEqual(reply.data["status"], "refused")
            writes.assert_not_awaited()
        for args in ({"question": "X" * 241}, {"selected": "bad"}, {"layout": "tablet"},
                     {"revision": True}, {"target": "device"}, {"question": []},
                     {"label": "private"}, {"action": "turn_on"}):
            self.assertTrue((await self.call(DASHBOARD, instance=instance, **args)).error)

    async def test_conversation_and_account_free_help_cannot_inherit_live_access(self):
        for user in (None, self.denied, self.reader, self.owner):
            ctx = llm.LLMContext(platform="example_agent", assistant="conversation", language="en",
                                 agent_id="conversation.example", device_id=None,
                                 context=core.Context(user_id=user.id if user else None))
            host = await llm.async_get_api(self.hass, api.DOMAIN, ctx)
            self.assertEqual([t.name for t in host.tools], [DASHBOARD])
            self.assertTrue((await self.call(DASHBOARD, instance=host, topic="humidity")).error)
            static = await self.call(DASHBOARD, instance=host, question="Explain Outputs")
            self.assertEqual(static.data["status"], "explained")
            for k in ("stability", "logo", "humidifier", "outputs", "control"):
                no_live = await self.call(DASHBOARD, instance=host, selected=k, question="Why now?")
                self.assertEqual(no_live.data["status"], "denied")
                self.assertNotIn("evidence", no_live.data)
        original = host.llm_context
        host.llm_context = (await self.instance()).llm_context
        self.assertTrue((await self.call(DASHBOARD, instance=host, question="Explain Outputs")).error)
        host.llm_context = original
        self.assertEqual((await self.call(DASHBOARD, instance=host, question="Explain Outputs")).data["status"],
                         "explained")
        hi._stop_mcp(self.runtime)
        self.assertTrue((await self.call(DASHBOARD, instance=host, question="Explain Outputs")).error)

    async def test_present_questions_and_chip_definition_on_mcp(self):
        self.ordinary_window_conditions()
        client = await self.instance()
        async def ask(question):
            return (await self.call(DASHBOARD, instance=client, question=question)).data

        advice = await ask("What's the window advice at the moment?")
        self.assertEqual(advice["status"], "answered")
        self.assertIn("evidence", advice)
        self.assertEqual((await ask("What is the explanation?"))["status"], "clarify")
        air = await ask("What does HI say about air quality?")
        self.assertEqual(air["status"], "answered")
        self.assertEqual(air["subject"], "aq")
        self.assertIn("evidence", air)
        await self.hass.auth.async_update_user(self.reader, group_ids=[])
        self.assertEqual((await ask("What does HI say about air quality?"))["status"], "denied")
        row = await ask("What about the air quality chip row?")
        self.assertEqual(row["subject"], "pollution")
        self.assertEqual(row["basis"], "card_definition")
        self.assertNotIn("evidence", row)

    async def test_topic_requests_are_stateless_and_keep_their_discovered_authority(self):
        instance = await self.instance()
        old = await self.call(CONTROL, instance=instance)
        new = await self.call(CONTROL, instance=instance, topic="overview")
        self.assertIn("unmatched_alert", old.data)
        self.assertTrue(new.data["evidence"]["unmatched_alert"])
        self.assertEqual(new.data["delivery"], "preserve")
        for name, args in (
            (CONTROL, {"topic": "overview", "room": "Study"}),
            (CONTROL, {"topic": "previous"}),
            (CONTROL, {"topic": "overview", "purpose": "comparison"}),
            (SCORE, {"topic": "stability", "history": "yesterday"}),
            (OUTPUT, {"topic": "humidification"}),
            (GUIDANCE, {"topic": "windows", "room": "not a room"}),
            (DASHBOARD, {"topic": "humidity", "question": "What does the logo mean?"}),
            (DASHBOARD, {"topic": "drift", "room": "Study"}),
            (DASHBOARD, {"topic": "condensation", "selected": "logo"}),
        ):
            self.assertTrue((await self.call(name, instance=instance, **args)).error)
        await self.hass.auth.async_update_user(self.reader, group_ids=[])
        self.assertTrue((await self.call(CONTROL, instance=instance, topic="overview")).error)
        self.assertNotIn("evidence", (await self.call(DASHBOARD, instance=instance, topic="humidity")).data)

    async def test_explanation_requires_explicit_context_on_mcp(self):
        client = await self.instance()
        self.ordinary_window_conditions()
        for phrase in ("Please explain", "Please explain your reason"):
            scoped = (await self.call(DASHBOARD, instance=client, question=phrase, selected="logo")).data
            self.assertIn("evidence", scoped)
            unscoped = (await self.call(DASHBOARD, instance=client, question=phrase)).data
            self.assertEqual(unscoped["status"], "clarify")
            self.assertNotIn("evidence", unscoped)
        await self.hass.auth.async_update_user(self.reader, group_ids=[])
        denied = (await self.call(DASHBOARD, instance=client, question="Please explain", selected="logo")).data
        self.assertEqual(denied["status"], "denied")
        self.assertNotIn("evidence", denied)

    async def test_dashboard_help_checks_identity_expiry_and_source_permission_every_time(self):
        self.ordinary_window_conditions()
        instance = await self.instance()
        async def ask():
            res = await self.call(DASHBOARD, instance=instance, question="Why is it red?", selected="logo")
            return res.data
        snapshot = await ask()
        self.assertNotIn("evidence", snapshot)
        self.assertEqual(snapshot["status"], "unavailable")
        self.assertIn("cannot explain", snapshot["answer"])
        self.assertIn("alert", snapshot["definition"])
        self.runtime["guidance_publication"] = (0, self.runtime["guidance_publication"][1])
        expired = await ask()
        self.assertEqual(expired["status"], "stale")
        self.assertIn("alert", expired["definition"])
        self.assertNotIn("evidence", expired)
        await self.hass.auth.async_update_user(self.reader, group_ids=[])
        denied = await ask()
        self.assertEqual(denied["status"], "denied")
        self.assertNotIn("evidence", denied)
        await self.hass.auth.async_update_user(self.reader, group_ids=[GROUP_ID_READ_ONLY])
        self.hass.states.async_remove(self.entities["ventilation_guidance"])
        missing = await ask()
        self.assertEqual(missing["status"], "unavailable")
        self.assertIn("alert", missing["definition"])
        self.assertNotIn("evidence", missing)
        self.ordinary_window_conditions(gate="co")
        self.publish_guidance(status="co", cause="co", whole_house_qualified=False)
        self.assertEqual((await ask())["status"], "answered")
        instance.llm_context = (await self.instance(self.owner)).llm_context
        self.assertEqual((await ask())["status"], "denied")

    async def test_history_and_definitions_never_request_current_data(self):
        instance = await self.instance()
        with patch.object(api, "_published", side_effect=AssertionError) as read:
            for text, expected in (
                ("Why did Zone 2 run at 3am?", "history_not_read"),
                ("Why did the score fall on Monday?", "history_not_read"),
                ("Why was the logo gold?", "history_not_read"),
                ("Has the score changed in the last 24 hours?", "history_not_read"),
                ("What does 7 Day Drift mean?", "card_definition"),
                ("Explain 7 Day Drift over the past 24 hours", "history_not_read"),
                ("Why is the logo above the status chip?", "card_definition"),
                ("Why is the logo sometimes red?", "card_definition"),
                ("What does a red Stability halo mean?", "card_definition"),
                ("How does the logo work?", "card_definition"),
            ):
                result = await self.call(DASHBOARD, instance=instance, question=text)
                self.assertEqual(result.data["basis"], expected)
            read.assert_not_called()

    async def test_dashboard_uses_published_causes_without_copying_room_text(self):
        self.ordinary_window_conditions()
        instance = await self.instance()
        async def advice():
            return (await self.call(DASHBOARD, instance=instance, selected="logo",
                                    question="Why now?")).data
        for status, direction, hold, phrase in (
            ("conditional", "lower", None, "lower humidity"),
            ("conditional", "higher", None, "raise humidity"),
            ("adverse", "lower", "cold", "too cold"),
            ("adverse", "higher", None, "away from target"),
        ):
            room = dict(status=status, direction=direction, temperature_hold=hold, key="a",
                        indoor=[21, 59], humidity_position="low" if status == "conditional" and direction == "higher" else "high",
                        room="Private example", airing_note="Private example")
            self.publish_guidance(status=status, rooms=[room], qualified_rooms=1, configured_rooms=1, included_rooms=1)
            result = await advice()
            self.assertIn(phrase, result["answer"])
            if status == "conditional":
                self.assertIn("rain", result["answer"])
        self.publish_guidance(status="conditional", rooms=[
            dict(key="a", status="conditional", direction="lower", humidity_position="high", indoor=[21, 59]),
            dict(key="b", status="conditional", direction="higher", humidity_position="low", indoor=[21, 25])])
        self.assertIn("differ", (await advice())["answer"])
        self.publish_guidance(status="incomplete", whole_house_qualified=False, cause="coverage",
                              outdoor_coverage_unconfirmed=True, rooms=[], reason="Private location")
        result = await advice()
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("outdoor readings", result["answer"])
        self.assertNotIn("Private", result["answer"])
        direct = (await self.call(GUIDANCE, instance=instance)).data
        self.assertIs(direct["outdoor_coverage_unconfirmed"], True)
        self.assertEqual(direct["why"], "coverage")
        self.publish_guidance(status="incomplete", whole_house_qualified=False, cause="stale")
        self.assertEqual((await advice())["status"], "stale")
        self.ordinary_window_conditions(gate="co")
        self.publish_guidance(status="co", whole_house_qualified=False, cause="co")
        self.assertIn("CO emergency", (await advice())["answer"])
        self.ordinary_window_conditions(gate="alert")
        self.publish_guidance(status="priority", whole_house_qualified=False, cause="alert")
        self.assertIn("moisture alert", (await advice())["answer"])
        self.ordinary_window_conditions(gate="priority")
        self.publish_guidance(status="priority", whole_house_qualified=False, cause="priority")
        self.assertIn("hold", (await advice())["answer"])
        self.publish_guidance(status="manual")
        self.assertEqual((await advice())["status"], "unavailable")

    async def test_warning_label_is_not_evidence_or_permission_for_a_live_read(self):
        self.ordinary_window_conditions()
        reader, denied = await self.instance(), await self.instance(self.denied)
        control = (await self.call(CONTROL, instance=reader)).data
        label = "Warning · Humidity Danger · Private example"
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as writes:
            for layout in ("v2_mobile", "v2_tablet"):
                async def query(who, text):
                    return (await self.call(DASHBOARD, instance=who, question=text, layout=layout,
                                            revision=71)).data

                definition = await query(denied, f"What does {label} mean?")
                self.assertEqual(definition["status"], "explained")
                self.assertNotIn("evidence", definition)
                for text in (f"Why is {label} showing now?", "Why do I see a warning next to AQ now?"):
                    answer = await query(reader, text)
                    self.assertEqual(answer["evidence"], control)
                    blocked = await query(denied, text)
                    self.assertEqual(blocked["status"], "denied")
                    self.assertNotIn("evidence", blocked)
            writes.assert_not_awaited()

    async def test_dashboard_live_reads_keep_original_five_projections_and_gaps(self):
        self.ordinary_window_conditions()
        instance = await self.instance()
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as writes:
            for selection, live_name in (("manual", None), ("stability", SCORE), ("logo", GUIDANCE),
                                         ("reason", CONTROL), ("humidifier", HUMIDITY), ("outputs", OUTPUT)):
                result = (await self.call(DASHBOARD, instance=instance, selected=selection,
                                          question="Why now?")).data
                if live_name is None:
                    self.assertNotIn("evidence", result)
                    continue
                direct = await self.call(live_name, instance=instance)
                self.assertEqual(result["evidence"], direct.data)
                if live_name == OUTPUT:
                    self.assertIn("1 fault", result["answer"])
                    self.assertIn("1 replace filter", result["answer"])
                    self.assertIn("cannot establish whether", result["answer"])
                if live_name == HUMIDITY:
                    self.assertIn("Level 1 demand was requested", result["answer"])
                    self.assertIn("Level 2 demand was inactive", result["answer"])
                    self.assertIn("Output 1 for level 1 and level 2", result["answer"])
            self.runtime["completed_control"]["expires"] = 0
            for selection in ("reason", "humidifier"):
                result = await self.call(DASHBOARD, instance=instance, selected=selection, question="Why now?")
                self.assertEqual(result.data["status"], "stale")
            self.runtime["output_observer"].active = False
            result = await self.call(DASHBOARD, instance=instance, question="Is everything healthy?")
            self.assertEqual(result.data["status"], "unavailable")
            self.assertNotIn("evidence", result.data)
            writes.assert_not_awaited()

    async def test_incomplete_or_mixed_evidence(self):
        self.set("air_control_mode", "manual_override")
        self.assertTrue((await self.call(CONTROL)).error)
        self.runtime["completed_control"]["expires"] = 0
        self.assertTrue((await self.call(HUMIDITY)).error)
        self.runtime["guidance_publication"] = (0, self.runtime["guidance_publication"][1])
        self.assertTrue((await self.call(GUIDANCE)).error)
        self.monitor["records"][0]["reporting_count"] = 0
        self.assertTrue((await self.call(OUTPUT)).error)
        self.runtime["stability_published"]["published_at"] = "invalid"
        self.assertTrue((await self.call(SCORE)).error)
        self.set("diagnostics", "unavailable")
        self.assertTrue((await self.call(SCORE)).error)

    async def test_renames_and_server_scope(self):
        instance = await self.instance()
        self.registry.async_update_entity(self.entities["diagnostics"], new_entity_id="sensor.hi_changed")
        self.assertTrue((await self.call(SCORE, instance=instance)).error)
        for key, value in (("all_llm_apis", True), ("read_only", False), (CONF_LLM_HASS_API, ["assist"])):
            original = self.server.data
            self.hass.config_entries.async_update_entry(self.server, data={**original, key: value})
            self.assertFalse((await self.instance()).tools)
            self.assertTrue((await self.call(GUIDANCE, instance=instance)).error)
            self.hass.config_entries.async_update_entry(self.server, data=original)

    async def configure_shared(self):
        other = OtherAPI(self.hass)
        self.addCleanup(llm.async_register_api(self.hass, other))
        self.hass.config_entries.async_update_entry(self.server, data={
            "all_llm_apis": True, "require_admin": False, "read_only": False,
        })
        self.hass.config_entries.async_update_entry(self.entry, options={
            api.CONF_MCP_READ_ONLY: True, api.CONF_MCP_SHARED: True,
        })
        await hi._async_options_updated(self.hass, self.entry)
        return other

    async def merged(self, user=None):
        ctx = llm.LLMContext(platform="mcp_server", assistant="conversation", language="*",
                             context=core.Context(user_id=(user or self.reader).id), device_id=None)
        ids = [item.id for item in llm.async_get_apis(self.hass)]
        return await llm.async_get_api(self.hass, ids, ctx)

    async def test_shared_merge_preserves_siblings_and_authority(self):
        self.ordinary_window_conditions()
        with patch.object(self.hass.config_entries, "async_reload", new_callable=AsyncMock) as reload:
            other = await self.configure_shared()
            reload.assert_not_awaited()
        instance = await self.merged()
        tools = {t.name: t for t in instance.tools}
        self.assertEqual(set(tools), (set(api.QUESTIONS) | {DASHBOARD}) | {t.name for t in other.tools})
        for t in other.tools:
            self.assertIs(tools[t.name], t)
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as services:
            for name in api.QUESTIONS:
                self.assertTrue(tools[name].annotations.read_only)
                self.assertFalse((await self.call(name, instance=instance)).error)
                self.assertTrue((await self.call(name, instance=instance, command="run")).error)
            services.assert_not_awaited()
        self.assertEqual([t.calls for t in other.tools], [0, 0])
        self.assertEqual((await self.call("example__query", instance=instance)).data,
                         {"other": "example__query"})
        self.assertCountEqual([t.name for t in (await self.merged(self.denied)).tools],
                              [DASHBOARD, *(t.name for t in other.tools)])
        with patch.object(api._Answers, "sources", side_effect=ValueError):
            self.assertEqual((await self.merged()).tools, other.tools)
        other.requires_admin = True
        with self.assertRaises(Unauthorized):
            await self.merged()
        self.assertEqual(len((await self.merged(self.owner)).tools), len(tools))
        hi._stop_mcp(self.runtime)
        self.assertTrue((await self.call(SCORE, instance=instance)).error)
        self.assertEqual((await self.merged(self.owner)).tools, other.tools)

    async def test_shared_selection_and_revocation_on_cached_calls(self):
        await self.configure_shared()
        instance = await self.merged()
        shared = dict(self.server.data)
        explicit = {**shared, "all_llm_apis": False}
        for ids in ([api.DOMAIN, "example"], ["example", api.DOMAIN], api.DOMAIN):
            for read_only in (True, False):
                data = {**explicit, CONF_LLM_HASS_API: ids, "read_only": read_only}
                self.hass.config_entries.async_update_entry(self.server, data=data)
                self.assertEqual(len((await self.instance()).tools), 6)
        for data in (explicit, {**shared, "all_llm_apis": 1}, {**shared, "read_only": None},
                     {**shared, "require_admin": None}, {**shared, "require_admin": True},
                     *({**explicit, CONF_LLM_HASS_API: ids} for ids in (
                         ["example"], [], [api.DOMAIN, None], [api.DOMAIN, api.DOMAIN]))):
            self.hass.config_entries.async_update_entry(self.server, data=data)
            self.assertFalse((await self.instance()).tools)
            self.assertTrue((await self.call(SCORE, instance=instance)).error)
        self.hass.config_entries.async_update_entry(self.server, data=shared)
        options = flow.HumidityIntelligenceOptionsFlow(self.entry)
        options.hass = self.hass
        await options.async_step_options_mcp({api.CONF_MCP_READ_ONLY: True, api.CONF_MCP_SHARED: False})
        self.assertFalse((await self.call(SCORE, instance=instance)).error)
        saved = (await options.async_step_options_done())["data"]
        self.assertEqual(saved, {api.CONF_MCP_READ_ONLY: True, api.CONF_MCP_SHARED: False})
        self.hass.config_entries.async_update_entry(self.entry, options=dict(saved))
        self.assertTrue((await self.call(SCORE, instance=instance)).error)
        await hi._async_options_updated(self.hass, self.entry)
        self.assertFalse((await self.instance()).tools)
        await options.async_step_options_mcp({api.CONF_MCP_READ_ONLY: False, api.CONF_MCP_SHARED: True})
        self.assertFalse(options._options[api.CONF_MCP_SHARED])

    async def test_shared_name_collision_uses_ha_namespaces(self):
        other = await self.configure_shared()
        other.tools[1].name = SCORE
        merged = await self.merged()
        tools = {t.name: t for t in merged.tools}
        self.assertNotIn(SCORE, tools)
        name = f"humidity-intelligence__{SCORE}"
        self.assertTrue(tools[name].annotations.read_only)
        self.assertFalse(tools[f"example__{SCORE}"].annotations.read_only)
        self.assertFalse((await self.call(name, instance=merged)).error)
        self.assertEqual(other.tools[1].calls, 0)

    async def test_mcp_only_save_preserves_unrelated_options_even_when_unchanged(self):
        await self.configure_shared()
        existing = dict(self.entry.options)
        for changes in ([True], [False, True], [False]):
            options = flow.HumidityIntelligenceOptionsFlow(self.entry)
            options.hass = self.hass
            for shared in changes:
                await options.async_step_options_mcp({**existing, api.CONF_MCP_SHARED: shared})
            with patch.object(flow, "pin_indoor_sources") as pin:
                saved = (await options.async_step_options_done())["data"]
                pin.assert_not_called()
            self.assertEqual(saved, {**existing, api.CONF_MCP_SHARED: changes[-1]})
            self.assertEqual(self.entry.options, existing)
        for mixed in (True, False):
            options = flow.HumidityIntelligenceOptionsFlow(self.entry)
            options.hass = self.hass
            if mixed:
                await options.async_step_options_mcp(existing)
                await options.async_step_options_dependencies({"skip": True})
            with patch.object(flow, "pin_indoor_sources") as pin:
                saved = (await options.async_step_options_done())["data"]
                pin.assert_called_once()
            self.assertEqual(saved["alerts"], [])
            if mixed:
                self.assertTrue(saved["skip_dependencies"])

    async def test_staged_option_disable_reenable_and_unload(self):
        instance = await self.instance()
        options = flow.HumidityIntelligenceOptionsFlow(self.entry)
        options.hass = self.hass
        await options.async_step_options_mcp({api.CONF_MCP_READ_ONLY: False})
        self.assertTrue(self.entry.options[api.CONF_MCP_READ_ONLY])
        with patch.object(self.hass.config_entries, "async_reload", new_callable=AsyncMock) as reload:
            for enabled in (False, True):
                self.hass.config_entries.async_update_entry(self.entry, options={api.CONF_MCP_READ_ONLY: enabled})
                await hi._async_options_updated(self.hass, self.entry)
                self.assertEqual(any(item.id == api.DOMAIN for item in llm.async_get_apis(self.hass)), enabled)
                self.assertTrue((await self.call(SCORE, instance=instance)).error)
            reload.assert_not_awaited()
        self.assertEqual(len((await self.instance()).tools), 6)
        hi._stop_mcp(self.runtime)
        self.assertFalse(any(item.id == api.DOMAIN for item in llm.async_get_apis(self.hass)))

    async def test_shared_output_permission_at_discovery_and_call(self):
        engine = import_module(PACKAGE + ".automations.engine").HIAutomationEngine(self.hass, self.entry)
        lanes = {level: dict(outputs=["humidifier.shared"], demand=level == "level1", environmental_state="active")
                 for level in ("level1", "level2")}
        outputs = {"humidifier.shared": {**self.output, "desired": "on"}}
        engine._humidifier_output_records["humidifier.shared"] = {
            "read_binding": api.output_binding(self.hass, "humidifier.shared")}
        engine._apply_humidifier_output_truth_to_lanes(lanes, outputs)
        engine._publish_humidifier_truth(lanes, outputs)
        cycle = self.runtime["completed_control"]
        cycle.update(lanes=self.runtime["humidifier_status"], outputs=self.runtime["humidifier_reconciliation"],
                     output_ids=self.runtime["humidifier_output_ids"])
        self.set("air_control_reason", "Example", display_reason=self.reason, humidifier_status=cycle["lanes"])
        instance = await self.instance()
        reply = (await self.call(HUMIDITY, instance=instance)).data
        self.assertEqual(reply["lanes"]["level2"]["reconciliation"], "inactive_shared_output")
        self.assertEqual(len(reply["distinct_outputs"]), 1)
        # The user can still read every HI sensor but has lost the shared output.
        permissions = type(self.reader.permissions)
        original = permissions.check_entity
        with patch.object(permissions, "check_entity", lambda p, eid, policy:
                          eid != "humidifier.shared" and original(p, eid, policy)):
            self.assertEqual({t.name for t in (await self.instance()).tools}, (set(api.QUESTIONS) | {DASHBOARD}) - {HUMIDITY})
            self.assertTrue((await self.call(HUMIDITY, instance=instance)).error)
            self.assertFalse((await self.call(CONTROL, instance=instance)).error)
        cycle["lanes"]["lanes"]["level1"]["environmental_state"] = "unknown"
        reply = (await self.call(HUMIDITY)).data
        self.assertEqual(reply["lanes"]["level1"]["demand"], "not_established")
        cycle["reason"]["family"] = "alert"
        self.assertEqual((await self.call(HUMIDITY)).data["lanes"]["level2"]["demand"], "not_established")

    async def test_new_native_co_withdraws_ordinary_control_and_humidification(self):
        self.ordinary_window_conditions()
        domain, suffix = import_module(PACKAGE + ".outdoor.sensor").NATIVE["co"]
        co = self.registry.async_get_entity_id(domain, api.DOMAIN, f"hi_{self.entry.entry_id}_{suffix}")
        client = await self.instance()
        for topic, selected in ((CONTROL, "reason"), (HUMIDITY, "humidifier")):
            query = dict(selected=selected, question="Why now?")
            baseline = (await self.call(topic, instance=client)).data
            self.assertIn("evidence", (await self.call(DASHBOARD, instance=client, **query)).data)
            for signal, active, clear in ((co, "on", "off"),
                                          (self.entities["air_control_mode"], "co_emergency", "normal")):
                self.hass.states.async_set(signal, active)
                direct = await self.call(topic, instance=client)
                dashboard = await self.call(DASHBOARD, instance=client, **query)
                with self.subTest(topic=topic, signal=active, path="fixed"):
                    self.assertTrue(direct.error)
                    self.assertEqual(direct.data, {"status": "unavailable"})
                with self.subTest(topic=topic, signal=active, path="dashboard"):
                    self.assertEqual(dashboard.data["status"], "unavailable")
                    self.assertNotIn("evidence", dashboard.data)
                self.hass.states.async_set(signal, clear)
                self.assertEqual((await self.call(topic, instance=client)).data, baseline)

    async def test_verified_emergency_selection_reaches_both_control_answers(self):
        self.ordinary_window_conditions(gate="co")
        self.runtime["runtime_mode"] = "co_emergency"
        self.set("air_control_mode", "co_emergency")
        client = await self.instance()
        for code, truth in (("co.output_level_selected", "selected"), ("co.output_isolated", "blocked"),
                            ("co.output_unmapped", "unmapped")):
            with self.subTest(code=code):
                structured = reason.build_display_reason(reason.ReasonFacts(
                    "co_emergency", "clearance_unavailable", "critical", "Example", (
                        reason.ReasonLine("why", "safety", "co.clearance_unavailable", "unavailable", "Example"),
                        reason.ReasonLine("action", "safety", code, truth, "Example"),
                    )))
                self.runtime["completed_control"].update(reason=structured, mode="co_emergency")
                self.set("air_control_reason", "Example", display_reason=structured, humidifier_status=self.lanes)
                direct = (await self.call(CONTROL, instance=client)).data
                guide = (await self.call(DASHBOARD, instance=client, selected="reason", question="Why now?")).data
                selected = truth == "selected"
                self.assertEqual("selected emergency ventilation" in guide["answer"], selected)
                self.assertIs(direct["emergency_response_selected"], selected)
                self.assertIs(guide["evidence"]["emergency_response_selected"], selected)
                self.assertEqual(direct["equipment_response"], "unconfirmed")
                self.assertEqual(direct["current_alarm"], "not_assessed")
                self.assertIn("cannot confirm whether a fan ran", guide["answer"])
                if not selected:
                    self.assertIn({"scope": "safety", "status": truth}, direct["limitations"])
                humidification = (await self.call(HUMIDITY, instance=client)).data
                self.assertEqual(humidification["lanes"]["level1"]["demand"], "not_established")

    async def test_manual_alert_observation_and_degraded_alerts_only(self):
        def decision(mode, family, variant, attention, lines):
            structured = reason.build_display_reason(reason.ReasonFacts(family, variant, attention,
                "Example", tuple(reason.ReasonLine(*line, "Example") for line in lines)))
            self.runtime["completed_control"].update(reason=structured, mode=mode)
            self.runtime["runtime_mode"] = mode
            self.set("air_control_mode", mode)
            self.set("air_control_reason", "Shortened", truncated=True, display_reason=structured)
        decision("manual_override", "manual", "manual_override", "hold", [
            ("why", "system", "control.manual_override_active", "blocked"),
            ("next", "system", "control.manual_authority", "blocked"),
            ("notice", "safety", "alert.manual_observation", "observed")])
        reply = (await self.call(CONTROL)).data
        self.assertTrue(reply["manual_alert_observed"] and reply["manual_co_exception"])
        explanation = (await self.call(DASHBOARD, selected="reason", question="Why now?")).data
        self.assertIn("Carbon monoxide emergency protection can still act", explanation["answer"])
        self.assertIn("alert during manual control", explanation["answer"])
        decision("normal", "normal", "monitoring_with_degraded_alert", "degraded", [
            ("why", "system", "normal.alert_only_monitoring", "selected"),
            ("notice", "safety", "alert.degraded_candidate_not_selected", "unmapped")])
        reply = (await self.call(CONTROL)).data
        self.assertTrue(reply["alerts_only"] and reply["unmatched_alert"])
        decision("co_emergency", "co_emergency", "clearance_unavailable", "critical", [
            ("why", "safety", "co.clearance_unavailable", "unavailable"),
            ("action", "safety", "co.output_isolated", "blocked")])
        reply = (await self.call(CONTROL)).data
        self.assertEqual(reply["current_alarm"], "not_assessed")
        self.assertIn({"scope": "safety", "status": "blocked"}, reply["limitations"])
        answer = await self.call(DASHBOARD, selected="reason", question="Why now?")
        self.assertIn("safety response was blocked", answer.data["answer"])
        self.assertIn("lacked evidence to check clearance", answer.data["answer"])
        self.assertIn("not a current alarm check", answer.data["answer"])

    async def test_priority_pause_and_failed_publication_withdraw_routine_guidance(self):
        self.ordinary_window_conditions(gate="alert")
        self.publish_guidance(status="priority", cause="alert",
                              rooms=[{"key": "one", "status": "priority"}, {"key": "two", "status": "steady"}],
                              alert_airing={"rooms": [{"key": "one"}]})
        reply = (await self.call(GUIDANCE)).data
        self.assertEqual(reply["qualified_exceptions"], 1)
        self.assertIn("before_venting", reply)
        self.publish_guidance(status="priority", cause="alert",
                              rooms=[{"status": "priority"}, {"status": "conditional"}])
        reply = (await self.call(GUIDANCE)).data
        self.assertNotIn("qualified_exceptions", reply)
        self.assertIn("before_venting", reply)
        self.hass.config_entries.async_update_entry(self.entry, data={"airing_advice_paused": True})
        self.assertTrue((await self.call(GUIDANCE)).error)
        for status, cause in (("co", "co"), ("priority", "alert"), ("priority", "user_paused")):
            self.ordinary_window_conditions(gate=cause)
            self.publish_guidance(status=status, cause=cause, airing_advice_paused=True)
            reply = await self.call(GUIDANCE)
            self.assertFalse(reply.error)
            self.assertNotIn("room_advice", reply.data)
            self.assertNotIn("qualified_exceptions", reply.data)
            self.assertNotIn("before_venting", reply.data)
            if status == "co":
                self.assertEqual(reply.data["why"], "follow_co_alert")
        self.set("ventilation_guidance", "mixed", **self.guide)
        self.assertTrue((await self.call(GUIDANCE)).error)
        del self.runtime["guidance_publication"]
        self.assertTrue((await self.call(GUIDANCE)).error)

    async def test_movement_retains_historical_partial_under_stronger_warning(self):
        for co in (False, True):
            now = datetime.now(UTC) - timedelta(seconds=1)
            state = {}
            reasons = ["current_co_warning"] if co else []
            def calculated(*args, **kwargs):
                return dict(schema=3, availability="available", score={"display_score": 48,
                    "display_classification": "Poor", "window_score": 48, "score_status": "available"},
                    penalties=dict(coverage_penalty_points=0, drift_unavailable_penalty_points=0,
                                   air_quality_evidence_penalty_points=0), window={}, environmental_evidence="partial",
                    presentation=dict(evidence_status="partial", tone="poor" if co else "incomplete"),
                    caps=dict(cap_condition_active=co, classification_cap_reasons=reasons,
                              score_cap_applied=False, score_cap_ceiling=54 if co else None))
            with patch.object(stability, "_calculate_stability_payload", side_effect=calculated):
                stability.publish_stability_score(state, observed_at=now - timedelta(seconds=83))
                payload = stability.publish_stability_score(state, observed_at=now)
            self.runtime["stability_published"] = state["stability_published"]
            self.set("diagnostics", "ok", stability_score=payload)
            reply = (await self.call(SCORE)).data
            self.assertEqual(reply["recorded_seconds"], 83)
            self.assertEqual(reply["evidence"], "incomplete")
            self.assertIn("partial", reply["recorded_warning"])
            self.assertEqual("current alarm" in reply["recorded_warning"], co)
            self.assertEqual("ceiling" in reply["recorded_warning"], co)
            self.assertIn(reply["recorded_warning"], payload["reading"]["headline"])
            self.assertNotIn("score", reply)
            for colour in ("amber", "white"):
                halo = (await self.call(DASHBOARD, question=f"Why is the Stability halo {colour}?")).data
                self.assertEqual(halo["status"], "unavailable")
                self.assertIn("classification", halo["answer"])
                self.assertIn(reply["recorded_warning"], halo["answer"])
                self.assertEqual(halo["evidence"], reply)
            payload["movement"]["delta_points"] = 5
            self.assertTrue((await self.call(SCORE)).error)

    async def test_new_native_co_vetoes_earlier_alert_and_holds_on_both_mcp_paths(self):
        instance = await self.instance()
        native = import_module(PACKAGE + ".outdoor.sensor")
        for gate in ("alert", "priority", "user_paused"):
            with self.subTest(gate=gate):
                paused = gate == "user_paused"
                self.hass.config_entries.async_update_entry(self.entry, data={"airing_advice_paused": paused})
                self.ordinary_window_conditions(gate=gate)
                self.publish_guidance(status="priority", cause=gate, airing_advice_paused=paused,
                                      rooms=[{"key": "one", "status": "priority"}],
                                      alert_airing={"rooms": [{"key": "one"}]} if gate == "alert" else None)
                original = await self.call(GUIDANCE, instance=instance)
                self.assertFalse(original.error)
                if gate == "alert":
                    self.assertEqual(original.data["qualified_exceptions"], 1)
                query = dict(selected="logo", question="Why now?")
                self.assertIn("evidence", (await self.call(DASHBOARD, instance=instance, **query)).data)
                domain, suffix = native.NATIVE["co"]
                co = self.registry.async_get_entity_id(domain, api.DOMAIN, f"hi_{self.entry.entry_id}_{suffix}")
                self.hass.states.async_set(co, "on")
                direct = await self.call(GUIDANCE, instance=instance)
                dashboard = await self.call(DASHBOARD, instance=instance, **query)
                self.assertTrue(direct.error)
                self.assertEqual(dashboard.data["status"], "unavailable")
                self.assertNotIn("evidence", dashboard.data)
                self.assertNotIn("qualified_exceptions", str((direct.data, dashboard.data)))
                self.publish_guidance(status="co", cause="co", airing_advice_paused=paused)
                self.assertEqual((await self.call(GUIDANCE, instance=instance)).data["why"], "follow_co_alert")
                self.assertIn("CO emergency", (await self.call(DASHBOARD, instance=instance, **query)).data["answer"])

    async def test_registry_restoration_requires_new_humidifier_observation(self):
        eid = "humidifier.shared"
        self.hass.states.async_remove(eid)
        old = self.registry.async_get_or_create("humidifier", "example", "shared", suggested_object_id="shared")
        self.hass.states.async_set(eid, "off")
        cycle = self.runtime["completed_control"]
        cycle["output_ids"] = ((eid, api.output_binding(self.hass, eid)),)
        cached = await self.instance()
        publications = api.Publications(self.hass, self.entry)
        self.assertIs(old, self.registry.async_get_or_create("humidifier", "example", "shared"))
        self.hass.states.async_set(eid, "on")
        self.assertFalse((await self.call(HUMIDITY, instance=cached)).error)
        self.assertEqual(publications.read(self.reader, HUMIDITY)[0].status, "answered")
        self.registry.async_remove(eid)
        self.hass.states.async_remove(eid)
        new = self.registry.async_get_or_create("humidifier", "example", "shared", suggested_object_id="shared")
        self.hass.states.async_set(eid, "on")
        self.assertIsNot(old, new)
        self.assertEqual((new.entity_id, new.id, new.created_at), (eid, old.id, old.created_at))
        self.assertTrue((await self.call(HUMIDITY, instance=cached)).error)
        self.assertNotIn(HUMIDITY, [tool.name for tool in (await self.instance()).tools])
        self.assertEqual(publications.read(self.reader, HUMIDITY)[0].status, "unavailable")
        guide = (await self.call(DASHBOARD, selected="humidifier", question="Why now?")).data
        self.assertNotIn("evidence", guide)
        cycle["output_ids"] = ((eid, api.output_binding(self.hass, eid)),)
        self.assertFalse((await self.call(HUMIDITY)).error)
        self.assertTrue((await self.call(HUMIDITY, instance=cached)).error)
        self.assertEqual(publications.read(self.reader, HUMIDITY)[0].status, "answered")
        # HA replaces the immutable row on an actual name edit. Rebind
        # conservatively on the next completed observation in this case too.
        self.registry.async_update_entity(eid, name="Example")
        self.assertNotIn(HUMIDITY, [tool.name for tool in (await self.instance()).tools])
        cycle["output_ids"] = ((eid, api.output_binding(self.hass, eid)),)
        self.assertFalse((await self.call(HUMIDITY)).error)

    async def test_output_replacement_cannot_reuse_a_previous_observation(self):
        eid = "humidifier.shared"
        state_instance = await self.instance()
        self.hass.states.async_set(eid, "on")
        self.assertTrue((await self.call(HUMIDITY, instance=state_instance)).error)
        self.hass.states.async_remove(eid)
        old = self.registry.async_get_or_create("humidifier", "example", "first", suggested_object_id="shared")
        self.assertEqual(old.entity_id, eid)
        self.hass.states.async_set(eid, "off")
        cycle = self.runtime["completed_control"]
        cycle["output_ids"] = ((eid, api.output_binding(self.hass, eid)),)
        old_instance = await self.instance()
        self.assertFalse((await self.call(HUMIDITY, instance=old_instance)).error)
        self.registry.async_update_entity(eid, new_entity_id="humidifier.renamed")
        self.hass.states.async_remove(eid)
        replacement = self.registry.async_get_or_create("humidifier", "example", "second", suggested_object_id="shared")
        self.assertEqual(replacement.entity_id, eid)
        self.assertNotEqual(old.id, replacement.id)
        self.hass.states.async_set(eid, "off")
        self.assertTrue((await self.call(HUMIDITY, instance=old_instance)).error)
        self.assertNotIn(HUMIDITY, [tool.name for tool in (await self.instance()).tools])
        cycle["output_ids"] = ((eid, api.output_binding(self.hass, eid)),)
        self.assertFalse((await self.call(HUMIDITY)).error)
        self.assertTrue((await self.call(HUMIDITY, instance=old_instance)).error)
