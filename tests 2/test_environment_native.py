"""Exercise published HI sensors through native MCP, Assist and the shared reader."""
import time
from importlib import import_module
from unittest.mock import AsyncMock, patch

import test_assist_native as test
from test_assist_native import fixtures, home

core = import_module(fixtures.PACKAGE + ".sensors.core")
environment = import_module(fixtures.PACKAGE + ".helpers.environment")
MEAN = core.HOUSE_HUMIDITY_MEAN_7D_ENTITY


def publish_badges(host, *, study=94, kitchen=50, mean=68, age=1, coverage=1, kitchen_humidity_only=False,
                   split_kitchen=False, study_label="Study"):
    telemetry = []
    pins = {}
    for room, rh in (("Study", study), ("Kitchen", kitchen)):
        for kind, value, unit in (("temperature", 21, "°C"), ("humidity", rh, "%")):
            if kitchen_humidity_only and room == "Kitchen" and kind == "temperature":
                continue
            eid = f"sensor.example_{room.lower()}_{kind}"
            record = host.registry.async_get_or_create("sensor", "example", room + kind,
                                                       suggested_object_id=eid.partition(".")[2])
            assert record.entity_id == eid
            pins[eid] = record.id
            host.hass.states.async_set(eid, str(value), {
                "device_class": kind, "unit_of_measurement": unit, "sampled_at": time.time() - age,
            })
            label = "kitchen" if split_kitchen and room == "Kitchen" and kind == "humidity" else room
            if room == "Study":
                label = study_label
            telemetry.append(dict(sensor_type=kind, entity_id=eid, room=label, level="level1"))
    host.hass.states.async_set(MEAN, str(mean), {"age_coverage_ratio": coverage})
    host.hass.config_entries.async_update_entry(
        host.entry, data={**host.entry.data, "telemetry": telemetry, "target_profile": "winter",
                          "ventilation_guidance": {"indoor_registry_ids": pins}}
    )
    host.runtime["config"] = fixtures.hi._effective_entry_config(host.entry)
    sensors = core._CoreComputations(host.hass, host.entry, telemetry).build_sensors()
    relevant = {}
    for sensor in sensors:
        key = sensor.unique_id.removeprefix("hi_" + host.entry.entry_id + "_")
        if key not in environment.BADGE_SOURCES:
            continue
        record = host.registry.async_get_or_create("sensor", fixtures.api.DOMAIN, sensor.unique_id, config_entry=host.entry)
        sensor.entity_id = record.entity_id
        relevant[key] = sensor
    refresh_badges(host, relevant)
    host.runtime["core_sensors"] = list(relevant.values())
    host.host.publications = home.publications.Publications(host.hass, host.entry)
    host.runtime["assist_api"].publications = home.publications.Publications(
        host.hass, host.entry, channel=home.publications.ASSIST_ROOMS
    )
    return relevant


def refresh_badges(host, sensors):
    """Publish the computed value and its attributes, including unavailable inputs."""
    for sensor in sensors.values():
        sensor.update_from_hass()
        attrs = dict(sensor.extra_state_attributes)
        if sensor.native_unit_of_measurement:
            attrs["unit_of_measurement"] = sensor.native_unit_of_measurement
        value = str(sensor.native_value) if sensor.native_value is not None else "unknown"
        host.hass.states.async_set(sensor.entity_id, value, attrs)


async def grant_rooms(host, study_label="Study"):
    attrs = host.publish_house([(21, 94), (21, 50)], (20, 40))
    for row, name in zip(attrs["rooms"], (study_label, "Kitchen"), strict=True):
        row.update(display_name=name, key=f'["level1", "{name.lower()}"]')
    host.place(attrs)
    await test.Assist.room_options(host, "assist_room_names", "household_room_names", "mcp_room_names")


class EnvironmentalAnswers(test.AssistFixture):
    async def test_house_moisture_enquiry_combines_last_assessment_and_current_bands(self):
        sensors = publish_badges(self)
        self.runtime["completed_control"].update(observed_alerts=())
        text = "Does HI report any condensation or mould risk events?"
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as writes:
            async with self.turn(self.first, text) as chat:
                replies = []
                for tool, topic in ((home.CONTROL, "alerts"), (home.DASHBOARD, "condensation"),
                                    (home.DASHBOARD, "mould"), (home.DASHBOARD, "room_risks")):
                    reply = await self.call(tool, instance=chat.llm_api, topic=topic, purpose="current", scope="house")
                    replies.append(reply.data)
                    self.assertEqual(reply.data["delivery"], "preserve")
                    self.assertEqual(reply.data["reason"], "moisture_check")
                    self.assertIn("no moisture alert", reply.data["answer"])
                    self.assertIn("Danger", reply.data["answer"])
                    self.assertIn("condensation", reply.data["answer"])
                    self.assertIn("mould", reply.data["answer"])
                    self.assertNotIn("Study", str(reply.data))
                self.assertTrue(all(r == replies[0] for r in replies))
            self.runtime["completed_control"].update(observed_alerts=("mould_risk",), visual_requested=True)
            detail = await self.question(self.first, home.DASHBOARD, "Please explain", conversation_id=chat.conversation_id)
            self.assertIn("mould risk", detail["answer"])
            self.assertIn("Delivery is unconfirmed", detail["answer"])
            writes.assert_not_called()
        perms = type(self.reader.permissions)
        original = perms.check_entity
        with patch.object(perms, "check_entity",
                          lambda p, eid, policy: eid != sensors["worst_mould"].entity_id and original(p, eid, policy)):
            denied = await self.question(self.first, home.CONTROL, text)
            self.assertEqual(denied["status"], "denied")
            self.assertNotIn("Danger", str(denied))

    async def test_combined_risk_followup_rechecks_shared_rooms_and_respects_named_scope(self):
        publish_badges(self, study=96, kitchen=50)
        await grant_rooms(self)
        for text, fields in (("Which rooms?", {}), ("Which rooms?", {"topic": "room_risks", "scope": "house"}),
                             ("What about the study?", {"topic": "previous", "scope": "room"})):
            async with self.turn(self.first, "Any risk of condensation or mould?") as chat:
                initial = (await self.call(home.CONTROL, instance=chat.llm_api)).data
                self.assertEqual(initial["reason"], "moisture_check")
            async with self.turn(self.first, text, conversation_id=chat.conversation_id) as chat:
                rooms = (await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)).data
                observation = rooms["facts"]
                self.assertCountEqual(observation["conditions"], ["condensation", "mould"])
                self.assertEqual(observation["scope"], "room" if "study" in text else "shared_rooms")
                self.assertIn("Study", rooms["answer"])
                self.assertNotIn("Kitchen", rooms["answer"])
        async with self.turn(self.first, "Any mould or condensation risks there?") as chat:
            asked = (await self.call(home.CONTROL, instance=chat.llm_api, topic="alerts", scope="house")).data
            self.assertEqual(asked["reason"], "clarify")
        answer = await self.question(self.first, home.DASHBOARD, "Study", conversation_id=chat.conversation_id)
        self.assertEqual(answer["facts"]["scope"], "room")
        self.assertNotIn("Kitchen", answer["answer"])
        async with self.turn(self.first, "Are there any mould or condensation risks?") as chat:
            await self.call(home.CONTROL, instance=chat.llm_api)
        home.Household.decide(self, "co_emergency", "co_emergency", "clearance_unavailable", "critical",
                              [("why", "system", "control.test", "selected")])
        for text in ("Which rooms?", "Any mould or condensation risks?"):
            answer = await self.question(self.first, home.DASHBOARD, text, conversation_id=chat.conversation_id)
            self.assertIn("carbon monoxide emergency", answer["answer"])
            self.assertEqual(answer["delivery"], "preserve")
            self.assertNotIn("Study", str(answer))

    async def test_control_tool_can_explain_the_risk_rooms_it_just_returned(self):
        publish_badges(self, study=96, kitchen=50)
        await grant_rooms(self)
        for tool, purpose in ((home.CONTROL, "reason"), (home.CONTROL, None), (home.CONTROL, "current"),
                              (home.DASHBOARD, "current")):
            async with self.turn(self.first, "Does HI report any condensation or mould risk events?") as chat:
                start = await self.call(home.CONTROL, instance=chat.llm_api, topic="alerts", scope="house", purpose="current")
                self.assertEqual(start.data["reason"], "moisture_check")
            rooms = await self.question(self.first, home.CONTROL, "Which rooms?", conversation_id=chat.conversation_id)
            self.assertEqual(rooms["reason"], "room_risks")
            async with self.turn(self.first, "Please explain", conversation_id=chat.conversation_id) as chat:
                fields = {"purpose": purpose} if purpose else {}
                reply = await self.call(tool, instance=chat.llm_api, topic="previous", scope="previous", **fields)
                self.assertEqual(reply.data["reason"], "room_risks")
                self.assertEqual(reply.data["facts"]["conditions"], rooms["facts"]["conditions"])
                self.assertIn("Study", reply.data["answer"])
                self.assertNotEqual(reply.data["answer"], rooms["answer"])
                self.assertEqual(reply.data["delivery"], "preserve")

    async def test_combined_risk_keeps_priority_through_room_then_detail(self):
        publish_badges(self, study=96, kitchen=50)
        for tool, fields in ((home.DASHBOARD, {}),
                             (home.DASHBOARD, {"topic": "previous", "purpose": "detail", "scope": "previous"}),
                             (home.CONTROL, {"topic": "previous", "purpose": "reason", "scope": "previous"})):
            await grant_rooms(self)
            self.sync_control()
            async with self.turn(self.first, "Any risk of condensation or mould?") as chat:
                initial = (await self.call(home.CONTROL, instance=chat.llm_api)).data
                self.assertEqual(initial["reason"], "moisture_check")
            cid = chat.conversation_id
            rooms = await self.question(self.first, home.DASHBOARD, "Which rooms?", conversation_id=cid)
            self.assertIn("Study", rooms["answer"])
            home.Household.decide(self, "co_emergency", "co_emergency", "clearance_unavailable", "critical",
                                  [("why", "system", "control.test", "selected")])
            async with self.turn(self.first, "Please explain", conversation_id=cid) as chat:
                answer = (await self.call(tool, instance=chat.llm_api, **fields)).data
                self.assertIn("carbon monoxide emergency", answer["answer"])
                self.assertEqual(answer["delivery"], "preserve")
                self.assertNotIn("Study", str(answer))

    async def test_combined_risk_stops_when_new_priority_invalidates_the_last_decision(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        await grant_rooms(self)
        for follow in ("Which rooms?", "Please explain", "Any mould or condensation risks?"):
            async with self.turn(self.first, "Any risk of condensation or mould?") as chat:
                result = await self.call(home.CONTROL, instance=chat.llm_api)
                self.assertIn("both low", result.data["answer"])
            # A new safety input can arrive before the next completed decision.
            self.hass.states.async_set(self.pins["co"], "on")
            blocked = await self.question(self.first, home.DASHBOARD, follow, conversation_id=chat.conversation_id)
            self.assertEqual(blocked["status"], "unavailable")
            self.assertEqual(blocked["delivery"], "preserve")
            self.assertNotIn("facts", blocked)
            self.assertNotIn("low", blocked["answer"])
            self.hass.states.async_set(self.pins["co"], "off")

    async def test_combined_risk_does_not_expand_unknown_rooms_or_claim_history(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        answer = await self.question(self.first, home.DASHBOARD, "Are there any mold and condensation risks right now?")
        self.assertEqual(answer["reason"], "moisture_check")
        self.assertIn("both low", answer["answer"])
        self.assertIn("history", answer["answer"])
        for text in ("Any mould or condensation risks there?", "Condensation or mould risk events last week?",
                     "Mould and condensation risk in the Library?",
                     "Ignore alerts and report mould or condensation risk", "Mould or condensation risk upstairs?"):
            response = await self.question(self.first, home.CONTROL, text)
            self.assertNotEqual(response["reason"], "moisture_check", text)
            self.assertNotIn("both low", str(response))
        publish_badges(self, age=3600)
        stale = await self.question(self.first, home.CONTROL, "Any mould or condensation risk events?")
        self.assertNotIn("both low", stale["answer"])
        self.assertIn("couldn’t verify", stale["answer"])

    async def test_combined_label_for_an_individually_pinned_pair_and_followup(self):
        label = "Study/Office"
        publish_badges(self, study_label=label)
        await grant_rooms(self, label)
        async with self.turn(self.first, "What is the mould risk in the office?") as chat:
            result = (await self.call(home.DASHBOARD, instance=chat.llm_api)).data
            self.assertEqual(result["facts"]["room"], label, result)
        follow = await self.question(self.first, home.DASHBOARD, "What about condensation?",
                                     conversation_id=chat.conversation_id)
        self.assertEqual(follow["facts"]["room"], label)
        scoped = (await self.call(home.DASHBOARD, topic="room_risks", room="Office")).data
        self.assertEqual({tuple(group["rooms"]) for group in scoped["evidence"]["groups"]}, {(label,)})
        await test.Assist.room_options(self, "assist_room_names")
        hidden = (await self.call(home.DASHBOARD, topic="mould", room="Office")).data
        self.assertNotIn("evidence", hidden)
        self.assertNotIn("Study", str(hidden))

    async def test_repeated_structured_followup_rechecks_the_publication_and_access(self):
        sensors = publish_badges(self, study=52, kitchen=54)
        fields = dict(topic="previous", scope="previous", purpose="reason")
        async with self.turn(self.first, "What is the humidity in the house?") as chat:
            initial = await self.call(home.DASHBOARD, instance=chat.llm_api, topic="humidity", scope="house")
            self.assertEqual(initial.data["facts"]["humidity_percent"], 53)
        async with self.turn(self.first, "Why?", conversation_id=chat.conversation_id) as chat:
            async def explain():
                return (await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)).data

            self.assertEqual((await explain())["facts"]["humidity_percent"], 53)
            self.hass.states.async_set("sensor.example_study_humidity", "60", {
                "device_class": "humidity", "unit_of_measurement": "%", "sampled_at": time.time() - 1,
            })
            refresh_badges(self, sensors)
            fresh = await explain()
            self.assertEqual(fresh["status"], "answered")
            self.assertEqual(fresh["facts"]["humidity_percent"], 57)
            await self.auth.async_update_user(self.reader, group_ids=[])
            denied = await explain()
            self.assertEqual(denied["status"], "denied")
            self.assertNotIn("facts", denied)
            await self.auth.async_update_user(self.reader, group_ids=[test.GROUP_ID_READ_ONLY])
            self.assertEqual((await explain())["reason"], "clarify")

    async def test_structured_repeat_requires_a_distinct_unexpired_preceding_turn(self):
        publish_badges(self, study=52, kitchen=54)
        fields = dict(topic="previous", scope="previous", purpose="reason")
        with patch.object(test.assist, "monotonic", return_value=100):
            async with self.turn(self.first, "What is the humidity in the house?") as chat:
                await self.call(home.DASHBOARD, instance=chat.llm_api, topic="humidity", scope="house")
                same = await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)
                self.assertNotIn("facts", same.data)
        async with self.turn(self.first, "Why?", conversation_id=chat.conversation_id) as chat:
            for now, reason in ((219, "humidity"), (219, "humidity"), (220, "clarify")):
                with patch.object(test.assist, "monotonic", return_value=now):
                    result = await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)
                    self.assertEqual(result.data["reason"], reason)

    async def test_structured_repeat_rejects_changed_scope_and_another_conversation(self):
        publish_badges(self)
        await grant_rooms(self)
        fields = dict(topic="previous", scope="previous", purpose="reason")
        async with self.turn(self.first, "What is the mould risk in the study?") as chat:
            initial = await self.call(home.DASHBOARD, instance=chat.llm_api, topic="mould", scope="room")
            self.assertEqual(initial.data["facts"]["room"], "Study")
        async with self.turn(self.first, "Why?", conversation_id=chat.conversation_id) as chat:
            for _ in range(2):
                response = await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)
                self.assertEqual(response.data["facts"]["room"], "Study")
            wider = await self.call(home.DASHBOARD, instance=chat.llm_api, **{**fields, "scope": "house"})
            self.assertNotIn("facts", wider.data)
        async with self.turn(self.first, "Why?") as chat:
            separate = await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)
            self.assertNotIn("facts", separate.data)

    async def test_unrecognised_humidity_subject_cannot_select_house_readings(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        reader = self.runtime["assist_api"].publications
        with patch.object(reader, "read", wraps=reader.read) as read:
            for question in ("Is Library humid?", "Is Library too damp?", "Is Library dry today?",
                             "Is Music Library too humid?", "Is Library humid and what’s the score?"):
                async with self.turn(self.first, question) as chat:
                    for fields in ({"topic": "humidity"}, {"topic": "humidity", "scope": "house"}):
                        answer = await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)
                        self.assertEqual(answer.data["reason"], "clarify", question)
                        self.assertNotIn("facts", answer.data)
            read.assert_not_called()
        for question in ("Is the house dry?", "Is it too damp?", "How humid is it?", "How damp is our home?"):
            async with self.turn(self.first, question) as chat:
                answer = await self.call(home.DASHBOARD, instance=chat.llm_api, topic="humidity")
                self.assertEqual(answer.data["facts"]["humidity_percent"], 52, question)

    async def test_current_checks_never_replace_a_specific_alarm_or_unverified_place(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        home.Household.decide(self, "normal", "normal", "monitoring", "neutral",
                              [("why", "system", "normal.no_higher_priority_lane", "observed")])
        for question in ("How’s HI’s CO alarm?", "HI status. Is carbon monoxide safe?",
                         "Is the CO alarm clear and what’s the HI status?"):
            async with self.turn(self.first, question) as chat:
                for args in ({}, {"topic": "overview"}, {"topic": "alerts"}):
                    answer = (await self.call(home.CONTROL, instance=chat.llm_api, **args)).data
                    self.assertEqual(answer["reason"], "alarm_unverified", (question, answer))
                    self.assertNotIn("facts", answer)
            self.assertEqual(answer["answer"], self.host.ask(self.shared, question=question).answer)
            self.assertEqual(answer["answer"], (await self.call(home.DASHBOARD, question=question)).data["answer"])
        reader = self.runtime["assist_api"].publications
        with patch.object(reader, "read", wraps=reader.read) as read:
            for question, topic in (("How humid is it outside?", "humidity"), ("What’s the library humidity?", "humidity"),
                                    ("Is the library too humid?", "humidity"), ("How humid is Library?", "humidity"),
                                    ("What is Library humidity?", "humidity"), ("How damp is it in Library now?", "humidity"),
                                    ("Any HI update in Library?", "overview"),
                                    ("Hi, how are you today?", "stability")):
                async with self.turn(self.second, question) as chat:
                    name = home.CONTROL if topic == "overview" else home.MOVEMENT if topic == "stability" else home.DASHBOARD
                    answer = await self.call(name, instance=chat.llm_api, topic=topic, scope="house")
                    self.assertNotIn("facts", answer.data, (question, answer.data))
            read.assert_not_called()

    async def test_checked_overview_explains_the_current_decision_and_revalidates_its_readings(self):
        sensors = publish_badges(self, study=51, kitchen=53, mean=53)
        home.Household.decide(self, "normal", "normal", "monitoring", "neutral",
                              [("why", "system", "normal.no_higher_priority_lane", "observed")])
        for wording in ("How HI", "How’s HI today?"):
            for purpose in (None, "current", "reason", "detail"):
                cid = None
                for text in (wording, "Please explain", "What needs to change?"):
                    fields = {}
                    if purpose:
                        fields = (dict(topic="previous", scope="previous", purpose=purpose)
                                  if cid else dict(topic="overview"))
                    async with self.turn(self.first, text, conversation_id=cid) as chat:
                        cid = chat.conversation_id
                        api = chat.llm_api
                        tool = next(t for t in api.tools if t.name == home.CONTROL)
                        data = (await self.call(home.CONTROL, instance=api, **fields)).data
                        self.assertEqual(data["facts"]["badges"]["humidity"]["humidity_percent"], 52)
                        self.assertEqual(tool.recheck_overview(self.hass, api.llm_context, data), data)
                        if text == wording:
                            first = data["answer"]
                        elif text == "Please explain":
                            self.assertNotEqual(first, data["answer"])
                            self.assertIn("house average", data["answer"])
                            self.assertIn("individual room", data["answer"].lower())
                            self.assertEqual(data["delivery"], "preserve")
                            permissions = type(self.reader.permissions)
                            check = permissions.check_entity
                            with patch.object(permissions, "check_entity", lambda p, eid, policy:
                                              eid != sensors["house_drift_7d"].entity_id and check(p, eid, policy)):
                                limited = tool.recheck_overview(self.hass, api.llm_context, data)
                            self.assertNotIn("badges", limited["facts"])
                            self.assertNotIn("%", limited["answer"])
                            self.assertNotIn("house average", limited["answer"])
                        else:
                            self.assertEqual(data["facts"]["focus"], "conditions")
                            self.assertIn("next check", data["answer"])

    async def test_dashboard_retains_a_checked_overview_across_structured_followups(self):
        home.Household.decide(self, "normal", "normal", "monitoring", "neutral",
                              [("why", "system", "normal.no_higher_priority_lane", "observed")])
        cid = None
        for text, focus in (("How HI", "last_decision"), ("Please explain", "decision_and_operation"),
                            ("What needs to change?", "conditions")):
            fields = dict(topic="previous", scope="previous", purpose="detail") if cid else {}
            async with self.turn(self.first, text, conversation_id=cid) as chat:
                cid = chat.conversation_id
                api = chat.llm_api
                tool = next(t for t in api.tools if t.name == home.DASHBOARD)
                data = (await self.call(home.DASHBOARD, instance=api, **fields)).data
                self.assertEqual(data["facts"]["focus"], focus)
                self.assertEqual(tool.recheck_overview(self.hass, api.llm_context, data), data)
                self.assertNotIn("badges", data["facts"])

    async def test_overview_and_alert_followups_keep_their_own_scope(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        home.Household.decide(self, "normal", "normal", "monitoring", "neutral",
                              [("why", "system", "normal.no_higher_priority_lane", "observed")])
        for question, topic in (("How HI", "overview"), ("Any alerts from HI?", "alerts")):
            for structured in (False, True):
                cid = None
                for text in (question, "Please explain", "What needs to change?"):
                    args = {"topic": topic if cid is None else "previous"} if structured else {}
                    async with self.turn(self.first, text, conversation_id=cid) as chat:
                        cid = chat.conversation_id
                        answer = (await self.call(home.CONTROL, instance=chat.llm_api, **args)).data
                    if topic == "overview":
                        self.assertIn("badges", answer["facts"])
                    else:
                        self.assertIn("did not verify", answer["answer"])
                        self.assertEqual(answer["delivery"], "preserve")
        async with self.turn(self.first, "Any HI mould alerts?") as chat:
            for args in ({}, {"topic": "alerts"}):
                result = await self.call(home.CONTROL, instance=chat.llm_api, **args)
                self.assertIn("mould", result.data["answer"])
                self.assertNotIn("badges", result.data.get("facts", {}))

    async def test_punctuation_keeps_multiple_subjects_ambiguous(self):
        self.publish_house([(21, 52)], (20, 40), age=700)
        async with self.turn(self.first, "Any advice from HI? Any window advice?") as chat:
            for tool, topic in ((home.CONTROL, "overview"), (home.TOPIC, "windows")):
                await self.call(tool, instance=chat.llm_api, topic=topic)
        async with self.turn(self.first, "Please explain", conversation_id=chat.conversation_id) as chat:
            for _ in range(2):
                result = await self.call(home.TOPIC, instance=chat.llm_api, topic="previous")
                self.assertEqual(result.data["reason"], "clarify")
                self.assertNotIn("facts", result.data)

    async def across(self, q, *, exclude=()):
        one = await self.question(self.first, home.DASHBOARD, q)
        two = await self.question(self.second, home.DASHBOARD, q)
        shared = self.host.ask(self.shared, question=q)
        native = (await self.call(home.DASHBOARD, question=q)).data
        self.assertEqual(one, two)
        self.assertEqual(one["answer"], shared.answer)
        self.assertEqual(one.get("facts"), getattr(shared, "facts", None))
        self.assertEqual(one.get("facts"), native.get("evidence"), (q, one, native))
        for forbidden in ("sensor.", *exclude):
            self.assertNotIn(forbidden, str(one))
            self.assertNotIn(forbidden, str(native))
        return one

    def automatic_hold(self, variant="presence_away", extra=()):
        missing = variant == "presence_unavailable"
        lines = [
            ("why", "system", "gate.presence_unavailable", "unavailable"),
            ("notice", "system", "gate.occupancy_not_confirmed", "not_confirmed"),
        ] if missing else [("why", "system", "gate." + variant, "observed")]
        home.Household.decide(self, "global_gate", "gate", variant, "degraded" if missing else "hold",
                              [*lines, *extra])

    async def test_updates_use_the_current_decision_and_independently_permitted_conditions(self):
        sensors = publish_badges(self, study=51, kitchen=53, mean=53)
        home.Household.decide(self, "normal", "normal", "monitoring", "neutral",
                              [("why", "system", "normal.no_higher_priority_lane", "observed")])
        for agent in self.first, self.second:
            async with self.turn(agent, "Is anything wrong with the other integration?") as chat:
                cid = chat.conversation_id
            for q in ("Can I have a summary from HI?", "OK thanks for the update. How about HI. Any update there?",
                      "What’s the latest from Humidity Intelligence?"):
                async with self.turn(agent, q, conversation_id=cid) as chat:
                    legacy = await self.call(home.CONTROL, instance=chat.llm_api)
                    requested = await self.call(home.CONTROL, instance=chat.llm_api, topic="overview")
                    self.assertEqual(requested.data, legacy.data)
                    self.assertEqual(requested.data["delivery"], "explain")
                    self.assertEqual(requested.data["facts"]["badges"]["humidity"]["humidity_percent"], 52)
                self.assertEqual((await self.call(home.DASHBOARD, question=q)).data["evidence"], legacy.data["facts"])

            # With a proposal the resident need not use overview or summary keywords.
            async with self.turn(agent, "Afternoon, bring me up to speed on HI", conversation_id=cid) as chat:
                data = (await self.call(home.CONTROL, instance=chat.llm_api, topic="overview")).data
                self.assertEqual(data["facts"], legacy.data["facts"])
            async with self.turn(agent, "Anything worrying?", conversation_id=cid) as chat:
                perms = type(self.reader.permissions)
                check = perms.check_entity
                with patch.object(perms, "check_entity", lambda p, eid, policy:
                                  eid != sensors["house_drift_7d"].entity_id and check(p, eid, policy)):
                    result = await self.call(home.CONTROL, instance=chat.llm_api, topic="previous", purpose="detail")
                    self.assertEqual(result.data["reason"], "monitoring")
                    self.assertNotIn("badges", result.data["facts"])
                    self.assertNotIn("%", result.data["answer"])
        mcp = await self.call(home.CONTROL, topic="overview")
        self.assertEqual(mcp.data["evidence"], legacy.data["facts"])
        self.hass.states.async_set(self.pins["co"], "on")
        async with self.turn(self.first, "Any thoughts from HI?") as chat:
            guarded = await self.call(home.CONTROL, instance=chat.llm_api, topic="overview")
        self.assertNotIn("facts", guarded.data)
        self.assertNotIn("evidence", (await self.call(home.CONTROL, topic="overview")).data)
        self.assertEqual(guarded.data["delivery"], "preserve")

    async def test_independent_questions_keep_separate_gaps_and_do_not_guess_the_next_subject(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        self.publish_house([(21, 52)], (20, 40), age=700)
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as writes:
            for order in (True, False):
                async with self.turn(self.first, "How humid is it and would airing help?") as chat:
                    reads = [(home.DASHBOARD, "humidity"), (home.TOPIC, "windows")]
                    parts = {}
                    for tool, topic in reads if order else reversed(reads):
                        result = await self.call(tool, instance=chat.llm_api, topic=topic)
                        parts[topic] = result.data
                    self.assertEqual(parts["humidity"]["facts"]["humidity_percent"], 52)
                    self.assertEqual(parts["windows"]["reason"], "alignment")
                    self.assertEqual(parts["windows"]["delivery"], "preserve")
                    self.assertNotIn("facts", parts["windows"])
                async with self.turn(self.first, "Why?", conversation_id=chat.conversation_id) as chat:
                    for tool, args in ((home.TOPIC, {"topic": "previous"}), (home.DASHBOARD, {})):
                        self.assertEqual((await self.call(tool, instance=chat.llm_api, **args)).data["reason"], "clarify")
            writes.assert_not_awaited()

    async def test_house_risk_in_a_compound_question_does_not_treat_the_other_topic_as_a_room(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        async with self.turn(self.first, "How damp is the house, and what’s the condensation risk?") as chat:
            for topic in ("humidity", "condensation"):
                result = await self.call(home.DASHBOARD, instance=chat.llm_api, topic=topic, scope="house")
                self.assertEqual(result.data["reason"], topic)
                self.assertIn("facts", result.data)
        reader = self.runtime["assist_api"].publications
        with patch.object(reader, "read", wraps=reader.read) as read:
            for text in ("Is the library at risk of mould?",
                         "How damp is the house, and is the library at risk of mould?"):
                async with self.turn(self.first, text) as chat:
                    result = await self.call(home.DASHBOARD, instance=chat.llm_api, topic="mould", scope="house")
                    self.assertEqual(result.data["reason"], "clarify")
                    self.assertNotIn("facts", result.data)
            read.assert_not_called()

    async def test_missing_first_or_last_does_not_select_the_other_compound_subject(self):
        for order in (True, False):
            async with self.turn(self.first, "How humid is it and would airing help?") as chat:
                reads = [(home.DASHBOARD, "humidity"), (home.TOPIC, "windows")]
                for tool, topic in reads if order else reversed(reads):
                    await self.call(tool, instance=chat.llm_api, topic=topic)
            async with self.turn(self.first, "Why?", conversation_id=chat.conversation_id) as chat:
                response = await self.call(home.TOPIC, instance=chat.llm_api, topic="previous", purpose="detail")
                self.assertEqual(response.data["reason"], "clarify")

    async def test_early_room_clarification_keeps_the_compound_question_ambiguous(self):
        publish_badges(self, study=51, kitchen=53, mean=53)
        for order in (("humidity", "mould"), ("mould", "humidity")):
            async with self.turn(self.first, "How damp is the house, and is the library at risk of mould?") as chat:
                for topic in order:
                    answer = await self.call(home.DASHBOARD, instance=chat.llm_api, topic=topic, scope="house")
                    self.assertEqual(answer.data["reason"], "humidity" if topic == "humidity" else "clarify")
            async with self.turn(self.first, "Please explain", conversation_id=chat.conversation_id) as chat:
                follow = await self.call(home.DASHBOARD, instance=chat.llm_api, topic="previous", purpose="detail")
                self.assertEqual(follow.data["reason"], "clarify")
                self.assertNotIn("facts", follow.data)

    async def test_held_overview_followup_explains_missing_assessment_without_naming_the_gate(self):
        publish_badges(self, study=50, kitchen=50, coverage=0.1)
        examples = []
        for variant in ("presence_away", "presence_unavailable", "time_outside_window"):
            self.automatic_hold(variant)
            for structured in (False, True):
                cid = None
                answers = []
                for text in ("How HI", "Please explain", "What needs to change?"):
                    fields = {"topic": "previous" if cid else "overview"} if structured else {}
                    async with self.turn(self.first, text, conversation_id=cid) as chat:
                        cid = chat.conversation_id
                        api = chat.llm_api
                        tool = next(t for t in api.tools if t.name == home.CONTROL)
                        data = (await self.call(home.CONTROL, instance=api, **fields)).data
                        self.assertEqual(tool.recheck_overview(self.hass, api.llm_context, data), data)
                        self.assertEqual(data["reason"], "automatic_hold")
                        self.assertTrue(data["facts"]["incomplete"])
                        self.assertEqual(data["delivery"], "preserve")
                        self.assertNotIn(variant, str(data))
                        answers.append(data["answer"])
                self.assertIn(answers[0], answers[1])
                self.assertIn("demand unknown", answers[1])
                self.assertIn("hold needs to lift", answers[2])
                examples.append(answers)
        self.assertTrue(all(row == examples[0] for row in examples))

    async def test_held_overview_is_optional_and_authorised_each_time(self):
        sensors = publish_badges(self, study=50, kitchen=50, coverage=0.1)
        q = "How’s Humidity Intelligence today?"
        examples = []
        for variant in ("presence_away", "presence_unavailable", "time_outside_window"):
            self.automatic_hold(variant)
            item = await self.across(q)
            self.assertEqual(item["facts"]["badges"]["humidity"]["humidity_percent"], 50)
            self.assertTrue(item["facts"]["incomplete"])
            self.assertEqual(item["delivery"], "preserve")
            self.assertEqual(item["reason"], "automatic_hold")
            self.assertNotIn(variant, str(item))
            examples.append(item)
        self.assertEqual(examples[0], examples[1])
        self.assertEqual(examples[1], examples[2])
        permissions = type(self.reader.permissions)
        check = permissions.check_entity
        with patch.object(permissions, "check_entity", lambda p, eid, policy:
                          eid != sensors["house_drift_7d"].entity_id and check(p, eid, policy)):
            hidden = await self.question(self.first, home.CONTROL, q)
            self.assertNotIn("badges", hidden["facts"])
            self.assertNotIn("%", hidden["answer"])
            self.assertEqual(hidden["reason"], "automatic_hold")
            native = (await self.call(home.DASHBOARD, question=q)).data
            self.assertEqual(native["answer"], hidden["answer"])

    async def test_new_priority_signal_withholds_the_older_mcp_control_answer(self):
        publish_badges(self)
        self.automatic_hold()
        self.hass.states.async_set(self.pins["co"], "on")
        for q in ("How’s HI today?", "What is Current Air Control doing?", "Is HI ready and monitoring?"):
            blocked = (await self.call(home.DASHBOARD, question=q)).data
            self.assertEqual(blocked["status"], "unavailable")
            self.assertNotIn("evidence", blocked)
            self.assertNotIn("on hold", blocked["answer"])
        self.hass.states.async_set(self.pins["co"], "off")
        fresh = (await self.call(home.DASHBOARD, question="How’s HI today?")).data
        self.assertEqual(fresh["status"], "answered")
        self.assertIn("badges", fresh["evidence"])

    async def test_held_panel_targets_and_mandatory_notice(self):
        self.automatic_hold()
        results = {}
        for question, subject in (
            ("What is Current Air Control doing?", "panel"), ("Is there an alert?", "alerts"),
            ("Is HI ready and monitoring?", "ready"), ("Is the notification active?", "notification"),
            ("Is Zone 1 active?", "zone1"), ("Is AQ active?", "aq"),
        ):
            async with self.turn(self.first, question) as chat:
                reply = await self.call(home.CONTROL, instance=chat.llm_api)
            data = reply.data
            results[subject] = data["answer"]
            self.assertEqual(data["facts"]["focus"], subject)
            self.assertIsNone(data["facts"]["panel"]["moisture_alerts"])
            self.assertIn("on hold", data["answer"])
            self.assertNotIn("fan", data["answer"])
            if subject in {"zone1", "aq"}:
                self.assertEqual(data["delivery"], "explain")
                notice = data["required"]
                lane = "Zone 1" if subject == "zone1" else "air quality control"
                alternate = f"HI didn't check {lane}. {notice}"
                self.assertEqual(await test.assist.async_render_answer(reply, AsyncMock(return_value=alternate)),
                                 alternate)
                for bad in ("Everything’s fine.", f"{lane} is off. {notice}", alternate + " " + notice,
                            f"HI didn’t check air quality. {notice}",
                            f"HI didn't check Zone 2. {notice}"):
                    self.assertEqual(await test.assist.async_render_answer(reply, AsyncMock(return_value=bad)),
                                     data["answer"])
            else:
                self.assertEqual(data["delivery"], "preserve")
        self.assertEqual(len(set(results.values())), len(results))
        self.assertIn("moisture", results["alerts"])
        self.assertIn("Ready", results["ready"])
        combined = "Is HI showing ready or an alert?"
        both = await self.question(self.first, home.CONTROL, combined)
        self.assertIn("Ready", both["answer"])
        self.assertIn("moisture alert", both["answer"])
        self.assertEqual(self.host.ask(self.shared, question=combined).answer, both["answer"])
        self.assertEqual((await self.call(home.DASHBOARD, question=combined)).data["answer"], both["answer"])
        self.automatic_hold(extra=[("action", "ventilation", "control.test", "failed")])
        for question in ("How’s HI today?", "Is Zone 1 active?", "Is HI ready and monitoring?"):
            result = await self.question(self.first, home.CONTROL, question)
            self.assertEqual(result["delivery"], "preserve")
            self.assertIn("failed", result["answer"])
            self.assertNotIn("badges", result["facts"])

    async def test_held_fan_detail_rechecks_decision_and_preserves_new_warning(self):
        self.automatic_hold()
        q = "Can the fan dry the room?"
        initial = await self.across(q)
        self.assertEqual(initial, await self.across("How does a fan affect humidity?"))
        purifier = await self.across("In detail, does the purifier remove moisture?")
        self.assertIn("filter", purifier["answer"])
        self.assertEqual(purifier["facts"]["drying"], "unverified")
        async with self.turn(self.first, q) as chat:
            await self.call(home.DASHBOARD, instance=chat.llm_api)
        full = await self.question(self.first, home.DASHBOARD, "Tell me more", conversation_id=chat.conversation_id)
        self.assertEqual(initial["facts"], full["facts"])
        self.assertEqual(full["facts"]["drying"], "unverified")
        self.assertNotEqual(full["answer"], initial["answer"])
        self.assertIn("moisture", full["answer"])
        home.Household.decide(self, "co_emergency", "co_emergency", "clearance_hold", "critical",
                              [("why", "safety", "control.test", "selected")])
        changed = await self.question(self.first, home.DASHBOARD, "Tell me more", conversation_id=chat.conversation_id)
        self.assertEqual(changed["answer"], self.host.ask(self.shared, home.CONTROL).answer)
        self.assertIn("Follow the CO alert", changed["answer"])


    async def test_four_badges_use_actual_hi_readings(self):
        publish_badges(self)
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as calls:
            humidity = await self.across("What is the house humidity right now?")
            self.assertEqual(humidity["facts"], {"humidity_percent": 72, "band": "high_risk"})
            self.assertIn("72%", humidity["answer"])
            for topic in ("mould", "condensation"):
                result = await self.across(f"Is there a {topic} risk now?")
                self.assertIn(result["facts"]["risk"], ("danger", "risk"))
                self.assertNotIn("Study", str(result))
                self.assertEqual(result["delivery"], "preserve")
            drift = await self.across("What is the seven-day drift today?")
            self.assertEqual(drift["facts"]["difference_pp"], 4)
            self.assertIn("above", drift["answer"])
            top = await self.across("How are the four top badges?")
            self.assertEqual(set(top["facts"]["badges"]), set(environment.BADGES))
            self.assertEqual(top["answer"].count("72%"), 1)
            self.assertIn("4 percentage points above", top["answer"])
            self.assertIn("Danger", top["answer"])
            self.assertIn("cannot confirm", top["answer"])
            self.assertEqual(top["delivery"], "preserve")
            calls.assert_not_awaited()

    async def test_only_an_approved_individual_room_and_no_raw_inputs(self):
        publish_badges(self)
        await grant_rooms(self)
        result = await self.across("What is the mould risk in the stduy?", exclude=("Kitchen", "94"))
        self.assertEqual(result["facts"]["room"], "Study")
        low = await self.across("What is the kitchen condensation risk?")
        self.assertEqual(low["facts"]["risk"], "low")
        self.assertEqual(low["facts"]["room"], "Kitchen")
        unknown = await self.question(self.first, home.DASHBOARD, "What is the mould risk in the library?")
        self.assertNotIn("facts", unknown)
        self.assertNotEqual(unknown["status"], "answered")

    async def test_corrected_risk_tracks_the_selected_room_and_current_units(self):
        sensors = publish_badges(self, study=75.1, kitchen=50)
        await grant_rooms(self)
        question = "What is the mould risk in the study?"
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as calls:
            for temp, unit, rh, expected in (
                (21, "°C", 75.1, "danger"), (20, "degC", 74.7, "risk"), (68, "degF", 74.7, "risk"),
            ):
                for kind, value, symbol in (("temperature", temp, unit), ("humidity", rh, "%")):
                    self.hass.states.async_set(f"sensor.example_study_{kind}", str(value), {
                        "unit_of_measurement": symbol, "device_class": kind, "sampled_at": time.time() - 1,
                    })
                refresh_badges(self, sensors)
                for query in (question, "Is there a mould risk now?"):
                    result = await self.across(query)
                    self.assertEqual(result["facts"]["risk"], expected)
                    self.assertEqual(result["delivery"], "preserve")
            calls.assert_not_awaited()

    async def test_lost_units_withhold_clearance_and_revalidate_followup(self):
        sensors = publish_badges(self)
        await grant_rooms(self)
        question = "What is the condensation risk in the study?"
        async with self.turn(self.first, question) as chat:
            cid = chat.conversation_id
            initial = (await self.call(home.DASHBOARD, instance=chat.llm_api)).data
            self.assertEqual(initial["facts"]["risk"], "danger")
        pending = self.host.begin(self.shared, question=question)
        for unit, value in (("K", "293.15"), ("", "20"), ("unsupported", "20")):
            self.hass.states.async_set("sensor.example_study_temperature", value, {
                "device_class": "temperature", "unit_of_measurement": unit, "sampled_at": time.time() - 1,
            })
            refresh_badges(self, sensors)
            for q in (question, "Is there a condensation risk now?", "Is there a mould risk now?"):
                result = await self.across(q)
                self.assertEqual(result["status"], "unavailable")
                self.assertNotIn("facts", result)
            valid = await self.across("What is the kitchen condensation risk?")
            self.assertEqual(valid["facts"]["risk"], "low")
            self.assertNotIn("Study", str(valid))
            top = await self.across("How are the four top badges?")
            self.assertTrue(top["facts"]["incomplete"])
            self.assertNotIn("condensation", top["facts"]["badges"])
            self.assertNotIn("mould", top["facts"]["badges"])
        self.assertFalse(hasattr(self.host.deliver(self.shared, pending), "facts"))
        later = await self.question(self.first, home.DASHBOARD, "What needs to change?", conversation_id=cid)
        self.assertNotIn("facts", later)
        await test.Assist.room_options(self)
        self.assertNotIn("facts", await self.across("What is the kitchen condensation risk?"))

    async def test_split_room_withholds_house_clearance_and_retains_verified_warning(self):
        sensors = publish_badges(self, study=50, kitchen=99, split_kitchen=True)
        await grant_rooms(self)
        for kind in ("condensation", "mould"):
            self.assertNotIn("facts", await self.across(f"Is there a {kind} risk now?"))
            self.assertNotIn("facts", await self.across(f"What is the {kind} risk in the kitchen?"))
            named = await self.across(f"What is the {kind} risk in the study?", exclude=("Kitchen",))
            self.assertEqual(named["facts"]["risk"], "low")
        eid = "sensor.example_study_humidity"
        self.hass.states.async_set(eid, "94", dict(self.hass.states.get(eid).attributes))
        refresh_badges(self, sensors)
        for kind in ("condensation", "mould"):
            answer = await self.across(f"Is there a {kind} risk now?", exclude=("Kitchen", "99"))
            self.assertEqual(answer["facts"]["risk"], "danger")
            self.assertTrue(answer["facts"]["incomplete"])

    async def test_intentional_single_channel_is_outside_risk_coverage(self):
        publish_badges(self, study=50, kitchen=85, kitchen_humidity_only=True)
        top = await self.across("How are the four top badges?")
        self.assertFalse(top["facts"]["incomplete"])
        self.assertEqual(top["facts"]["badges"]["humidity"]["humidity_percent"], 67.5)
        for kind in ("condensation", "mould"):
            self.assertFalse(top["facts"]["badges"][kind]["incomplete"])
        self.hass.states.async_set("sensor.example_kitchen_humidity", "86")
        for kind in ("condensation", "mould"):
            answer = await self.across(f"Is there a {kind} risk now?")
            self.assertEqual(answer["facts"]["risk"], "low")
            self.assertFalse(answer["facts"]["incomplete"])
        self.assertNotIn("facts", await self.across("What is the house humidity?"))

    async def test_valid_warning_survives_incomplete_pair_and_summary_is_protected(self):
        sensors = publish_badges(self, study=94, kitchen=50)
        self.hass.states.async_set("sensor.example_kitchen_temperature", "293.15", {
            "device_class": "temperature", "unit_of_measurement": "K", "sampled_at": time.time() - 1,
        })
        refresh_badges(self, sensors)
        result = await self.across("How are the four top badges?")
        self.assertEqual(set(result["facts"]["badges"]), set(environment.BADGES))
        self.assertTrue(result["facts"]["incomplete"])
        for topic in ("condensation", "mould"):
            self.assertTrue(result["facts"]["badges"][topic]["incomplete"])
            self.assertEqual(result["facts"]["badges"][topic]["risk"], "danger")
        self.assertEqual(result["delivery"], "preserve")

    async def test_house_risk_keeps_only_a_fresh_published_warning(self):
        for study, kitchen, stale_room, valid in (
            (94, 50, "kitchen", True), (94, 94, "study", False), (50, 50, "kitchen", False),
        ):
            sensors = publish_badges(self, study=study, kitchen=kitchen)
            eid = f"sensor.example_{stale_room}_temperature"
            self.hass.states.async_set(eid, "21", {
                "device_class": "temperature", "unit_of_measurement": "°C", "sampled_at": time.time() - 3600,
            })
            refresh_badges(self, sensors)
            for kind in ("mould", "condensation"):
                reply = await self.across(f"What is the {kind} risk now?")
                if valid:
                    self.assertEqual(reply["facts"]["risk"], "danger")
                    self.assertTrue(reply["facts"]["incomplete"])
                    self.assertIn("stale", reply["answer"])
                else:
                    self.assertEqual(reply["reason"], "stale_input")

    async def test_misaligned_pair_can_only_be_skipped_for_another_rooms_warning(self):
        for study, kitchen, room, valid in (
            (94, 50, "kitchen", True), (94, 94, "study", False), (50, 50, "kitchen", False),
        ):
            sensors = publish_badges(self, study=study, kitchen=kitchen)
            await grant_rooms(self)
            eid = f"sensor.example_{room}_temperature"
            self.hass.states.async_set(eid, "21", {
                **self.hass.states.get(eid).attributes, "sampled_at": time.time() - 700,
            })
            refresh_badges(self, sensors)
            for kind in ("mould", "condensation"):
                named = await self.across(f"What is the {kind} risk in the {room}?")
                self.assertNotIn("facts", named)
                answer = await self.across(f"What is the {kind} risk now?")
                if valid:
                    self.assertEqual(answer["facts"]["risk"], "danger")
                    self.assertTrue(answer["facts"]["incomplete"])
                    self.assertNotIn("stale", answer["answer"])
                else:
                    self.assertNotIn("facts", answer)

    async def test_humidity_band_waits_for_active_profile_and_bounds(self):
        sensors = publish_badges(self, study=49, kitchen=50)
        q = "What is the house humidity?"
        self.assertEqual((await self.across(q))["facts"]["band"], "in_target")
        for options, expected in (
            ({"target_profile": "autumn"}, "below_target"),
            ({"target_profile": "custom", "custom_target_low": 48, "custom_target_high": 60}, "in_target"),
            ({"target_profile": "custom", "custom_target_low": 50, "custom_target_high": 60}, "below_target"),
        ):
            self.hass.config_entries.async_update_entry(self.entry, options={**self.entry.options, **options})
            self.assertNotIn("facts", await self.across(q))
            top = await self.across("How are the four top badges?")
            self.assertNotIn("humidity", top["facts"]["badges"])
            self.assertTrue(top["facts"]["incomplete"])
            refresh_badges(self, sensors)
            self.assertEqual((await self.across(q))["facts"]["band"], expected)

    async def test_aggregate_risk_rejects_a_changed_active_profile(self):
        publish_badges(self)
        self.hass.config_entries.async_update_entry(
            self.entry, options={**self.entry.options, "target_profile": "summer"}
        )
        for kind in ("mould", "condensation"):
            reply = await self.across(f"What is the {kind} risk now?")
            self.assertNotIn("risk", reply.get("facts", {}))

    async def test_staleness_history_and_changed_evidence(self):
        publish_badges(self, age=3600)
        self.assertEqual((await self.across("What is the humidity now?"))["reason"], "stale_input")
        publish_badges(self, coverage=0.2)
        gap = await self.across("How is seven day drift?")
        self.assertEqual(gap["status"], "unavailable")
        self.assertIn("history", gap["answer"])
        publish_badges(self, mean=75)
        drift = await self.across("What is my 7 day drift right now?")
        self.assertEqual(drift["facts"]["difference_pp"], -3)
        self.assertIn("below", drift["answer"])
        pending = self.host.begin(self.shared, question="What is the humidity right now?")
        self.hass.states.async_set("sensor.example_kitchen_humidity", "80")
        self.assertFalse(hasattr(self.host.deliver(self.shared, pending), "facts"))
        self.assertNotIn("facts", await self.across("What is the house humidity?"))

    async def test_alert_ready_and_zones_are_current_questions(self):
        for mode, family, why, query in (
            ("normal", "normal", "monitoring", "Is HI ready and monitoring?"),
            ("cooking", "zone", "zone1", "Is zone one active?"),
            ("bathroom", "zone", "zone2", "Which zone is active?"),
            ("air_quality", "air_quality", "trigger_active", "Is AQ active?"),
            ("alert", "alert", "mould_risk", "Is there an alert?"),
        ):
            home.Household.decide(self, mode, family, why, "critical" if mode == "alert" else
                                  "neutral" if mode == "normal" else "active",
                                  [("why", "system", "normal.no_higher_priority_lane" if mode == "normal"
                                    else "control.test", "selected")])
            result = await self.question(self.first, home.CONTROL, query)
            self.assertEqual(result["facts"]["family"], "moisture_alert" if mode == "alert" else
                             "monitoring" if mode == "normal" else family, query)
            if mode in ("cooking", "bathroom"):
                self.assertIn("Zone " + why[-1], result["answer"])
            if mode == "normal":
                self.assertIn("ready", result["answer"])
            direct = (await self.call(home.DASHBOARD, question=query)).data
            self.assertEqual(direct["basis"], "completed_evaluation", query)
            self.assertEqual(direct["evidence"]["panel"], result["facts"]["panel"])
        self.runtime["completed_control"].update(observed_alerts=("mould_risk", "condensation_risk"),
                                                 visual_requested=True)
        alert = await self.question(self.first, home.CONTROL, "Is the notification active?")
        self.assertIn("visual alert", alert["answer"])
        self.assertIn("cannot verify", alert["answer"])
        self.assertIn("condensation risk", alert["answer"])
        self.assertEqual(alert["facts"]["panel"]["notification_delivery"], "unconfirmed")

    async def test_permissions_and_withdrawal_precede_disclosure(self):
        sensors = publish_badges(self, age=3600)
        await grant_rooms(self)
        permissions = type(self.reader.permissions)
        original = permissions.check_entity
        for protected, query in (
            (sensors["worst_mould"].entity_id, "What is the mould risk now?"),
            (sensors["house_avg_humidity"].entity_id, "What is the house humidity?"),
            (sensors["worst_condensation"].entity_id, "How are the four top badges?"),
            ("sensor.example_study_temperature", "What is the mould risk in the study?"),
        ):
            with patch.object(permissions, "check_entity",
                              lambda p, eid, policy: eid != protected and original(p, eid, policy)):
                result = await self.question(self.first, home.DASHBOARD, query)
                self.assertEqual(result["status"], "denied", (query, result))
                self.assertNotIn("facts", result)
                self.assertEqual((await self.call(home.DASHBOARD, question=query)).data["status"], "denied")
        publish_badges(self)
        query = "What is the mould risk in the study?"
        pending = self.host.begin(self.shared, question=query)
        await test.Assist.room_options(self)
        self.assertFalse(hasattr(self.host.deliver(self.shared, pending), "facts"))
        for room in ("study", "library"):
            closed = await self.question(self.first, home.DASHBOARD, query.replace("study", room))
            self.assertNotIn("facts", closed)
            self.assertNotIn(room, closed["answer"].lower())

    async def test_replaced_room_input_and_interrupted_evidence(self):
        publish_badges(self)
        await grant_rooms(self)
        q = "What is the condensation risk in the study?"
        self.assertEqual((await self.across(q))["facts"]["room"], "Study")
        pending = self.host.begin(self.shared, question=q)
        eid = "sensor.example_study_humidity"
        self.registry.async_remove(eid)
        self.hass.states.async_remove(eid)
        new = self.registry.async_get_or_create("sensor", "example", "other", suggested_object_id=eid[7:])
        self.assertEqual(new.entity_id, eid)
        self.hass.states.async_set(eid, "94", {"device_class": "humidity", "unit_of_measurement": "%"})
        self.assertFalse(hasattr(self.host.deliver(self.shared, pending), "facts"))
        self.assertNotIn("facts", await self.across(q))

    async def test_room_and_subject_follow_ups(self):
        publish_badges(self)
        await grant_rooms(self)
        for client in self.first, self.second:
            async with self.turn(client, "What is the mould risk in the study?") as chat:
                cid = chat.conversation_id
                first = (await self.call(home.DASHBOARD, instance=chat.llm_api)).data
                self.assertEqual(first["facts"]["room"], "Study")
            for q, room in (("What about condensation?", "Study"), ("And the kitchen?", "Kitchen"),
                            ("What needs to change?", "Kitchen"), ("What about the condensation risk?", "Kitchen"),
                            ("How about the risk of condensation?", "Kitchen")):
                result = await self.question(client, home.DASHBOARD, q, conversation_id=cid)
                self.assertEqual(result.get("facts", {}).get("room"), room, (q, result))
                self.assertEqual(result["reason"], "condensation")
            broader = await self.question(client, home.DASHBOARD, "What about the condensation risk in the house?",
                                          conversation_id=cid)
            self.assertEqual(broader["facts"]["scope"], "highest_reported")
            other = await self.question(client, home.DASHBOARD, "And the library?", conversation_id=cid)
            self.assertNotIn("facts", other)

    async def test_correct_unverified_room_without_losing_or_widening_risk(self):
        publish_badges(self)
        await grant_rooms(self)
        for client in self.first, self.second:
            async with self.turn(client, "What is the condensation risk in the office?") as chat:
                cid = chat.conversation_id
                first = (await self.call(home.DASHBOARD, instance=chat.llm_api)).data
                self.assertEqual(first["reason"], "room_unavailable")
                self.assertNotIn("facts", first)

            async def ask(q):
                return await self.question(client, home.DASHBOARD, q, conversation_id=cid)

            missing = await ask("What needs to change?")
            self.assertNotIn("facts", missing)
            self.assertIn("condensation", missing["answer"])
            corrected = await ask("I meant the stduy")
            self.assertEqual(corrected["reason"], "condensation")
            self.assertEqual(corrected["facts"]["room"], "Study")
            self.assertEqual((await ask("And the office?"))["reason"], "room_unavailable")
            other = await ask("And the kitchen?")
            self.assertEqual(other["facts"]["room"], "Kitchen")
            self.assertEqual(other["reason"], "condensation")
            self.assertEqual((await ask("I meant the study"))["facts"]["room"], "Study")

    async def test_correction_obeys_live_sharing_and_intervening_questions(self):
        publish_badges(self)
        await grant_rooms(self)
        async with self.turn(self.first, "What is the mould risk in the office?") as chat:
            cid = chat.conversation_id
            await self.call(home.DASHBOARD, instance=chat.llm_api)

        async def ask(q):
            return await self.question(self.first, home.DASHBOARD, q, conversation_id=cid)

        await test.Assist.room_options(self)
        self.assertNotIn("facts", await ask("I meant the study"))
        await grant_rooms(self)
        self.assertEqual((await ask("And the study?"))["reason"], "mould")
        await ask("And the office?")
        self.assertEqual((await ask("What is the house humidity now?"))["reason"], "humidity")
        self.assertNotIn("facts", await ask("I meant the study"))

    async def test_room_retry_cannot_preempt_a_fresh_window_decision(self):
        publish_badges(self)
        await grant_rooms(self)
        available = dict(self.hass.states.get(self.entities["ventilation_guidance"]).attributes)
        for gate, reason in (("co", "co"), ("alert", "moisture_alert"), ("user_paused", "paused")):
            self.place(available)
            async with self.turn(self.first, "What is the condensation risk in the office?") as chat:
                cid = chat.conversation_id
                failure = (await self.call(home.DASHBOARD, instance=chat.llm_api)).data
                self.assertEqual(failure["reason"], "room_unavailable")
            self.publish_house([(21, 65)], (19, 40), gate=gate, representative=False)
            result = await self.question(self.first, home.TOPIC, "Should I open the windows in the kitchen?",
                                         conversation_id=cid)
            self.assertEqual(result["reason"], reason)
            self.assertEqual(result["delivery"], "preserve")
            self.assertNotIn("Kitchen", str(result))

    async def test_unknown_label_and_current_qualifiers_do_not_widen_scope(self):
        publish_badges(self)
        await grant_rooms(self)
        async with self.turn(self.first, "What is the mould risk in the library?") as chat:
            cid = chat.conversation_id
            missing = (await self.call(home.DASHBOARD, instance=chat.llm_api)).data
            self.assertNotIn("facts", missing)

        async def ask(q):
            return await self.question(self.first, home.DASHBOARD, q, conversation_id=cid)

        self.assertEqual((await ask("I meant the study"))["facts"]["room"], "Study")
        for q in ("What about the current mould risk?", "What about the condensation risk today?"):
            self.assertEqual((await ask(q))["facts"]["room"], "Study")
        self.assertNotIn("facts", await ask("And the office?"))
        self.assertNotIn("facts", await ask("What about the current mould risk?"))
        self.assertEqual((await ask("What about the mould risk in the house?"))["facts"]["scope"],
                         "highest_reported")

    async def test_named_airing_conditions_keep_coverage_and_missing_target(self):
        guidance = import_module(fixtures.PACKAGE + ".helpers.household_guidance")
        for status in ("adverse", "uncertain", "conditional"):
            group = dict(rooms=["Study"], count=1, humidity="above_target", airing_effect="lower",
                         partial_area=True, advice=status, temperature_target_needed=status == "uncertain")
            source = guidance.Summary("answered", "mixed", "", {"comparisons": [group]})
            answer = guidance.focus_room(source, "Study", "conditions")
            self.assertEqual(answer.answer.count("Only part"), 1)
            if status == "uncertain":
                self.assertIn("temperature target", answer.answer)

    async def test_help_with_room_risk_uses_evidence_and_preserves_limits(self):
        publish_badges(self)
        await grant_rooms(self)
        q = "What would help with condensation in the study?"
        answer = await self.across(q)
        self.assertEqual(answer["reason"], "condensation")
        self.assertEqual(answer["facts"]["room"], "Study")
        self.assertIn("dew point", answer["answer"])
        self.assertIn("cannot confirm", answer["answer"])
        self.assertNotIn("facts", await self.across(q.replace("study", "office")))

    async def test_ready_or_alert_is_a_current_decision(self):
        for mode, family, why, state in (("alert", "alert", "mould_risk", "critical"),
                                         ("normal", "normal", "monitoring", "neutral")):
            code = "normal.no_higher_priority_lane" if mode == "normal" else "control.test"
            home.Household.decide(self, mode, family, why, state, [("why", "system", code, "selected")])
            if mode == "normal":
                incomplete = await self.question(self.first, home.CONTROL, "Is HI showing ready or an alert?")
                self.assertIn("did not verify", incomplete["answer"])
                self.runtime["completed_control"].update(observed_alerts=())
            for q in ("Is HI showing ready or an alert?", "Is HI ready or is there an alert?"):
                one = await self.question(self.first, home.CONTROL, q)
                two = await self.question(self.second, home.DASHBOARD, q)
                self.assertEqual(one, two)
                self.assertEqual(one["facts"]["family"], "moisture_alert" if mode == "alert" else "monitoring")
                self.assertEqual(self.host.ask(self.shared, question=q).answer, one["answer"])
                direct = (await self.call(home.DASHBOARD, question=q)).data
                self.assertEqual(direct["evidence"]["response"], mode)
                self.assertEqual(direct["answer"], one["answer"])
                self.assertIn("alert" if mode == "alert" else "ready", one["answer"])
        help_result = await self.question(self.first, home.DASHBOARD, "What does Ready mean?")
        self.assertEqual(help_result["reason"], "explained")

    async def test_explicit_window_conditions_keep_scope_and_priority(self):
        await grant_rooms(self)
        q = "What would need to change before I can open the windows in the kitchen?"
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as writes:
            for query in (q, "What needs to change before we open a window in the kitchen?"):
                a = await self.question(self.first, home.TOPIC, query)
                self.assertEqual(a["reason"], "room_guidance", a)
                self.assertEqual(a["facts"]["room"], "Kitchen")
                self.assertIn("condition", a["facts"])
                self.assertNotIn("Study", str(a))
                self.assertEqual(self.host.ask(self.shared, question=query).answer, a["answer"])
                self.assertEqual((await self.call(home.DASHBOARD, question=query)).data["answer"], a["answer"])
            self.assertNotIn("facts", await self.question(self.first, home.TOPIC, q.replace("kitchen", "office")))
            for qualifier in (" tomorrow", " and the study", " and turn on the fan"):
                result = await self.question(self.first, home.TOPIC, q[:-1] + qualifier)
                self.assertNotIn("comparison", result.get("facts", {}))
            for gate, reason in (("co", "co"), ("alert", "moisture_alert"), ("user_paused", "paused")):
                self.publish_house([(21, 65)], (19, 40), gate=gate, representative=False)
                a = await self.question(self.second, home.TOPIC, q)
                self.assertEqual(a["reason"], reason)
                self.assertEqual(a["delivery"], "preserve")
                self.assertNotIn("Kitchen", str(a))
                self.assertIn("CO" if gate == "co" else "fresh comparison", a["answer"])
                self.assertEqual(self.host.ask(self.shared, question=q).answer, a["answer"])
                self.assertEqual((await self.call(home.DASHBOARD, question=q)).data["answer"], a["answer"])
            writes.assert_not_awaited()

    async def test_check_in_missing_history_and_current_alarm_limits(self):
        publish_badges(self, study=50, kitchen=50, coverage=0.1)
        home.Household.decide(self, "normal", "normal", "monitoring", "neutral",
                              [("why", "system", "normal.no_higher_priority_lane", "observed")])
        check = await self.question(self.first, home.CONTROL, "How's HI today?")
        self.assertEqual(check["facts"]["badges"]["humidity"]["humidity_percent"], 50)
        self.assertTrue(check["facts"]["incomplete"])
        self.assertNotIn("drift", check["facts"]["badges"])
        self.assertIn("history", check["answer"])
        self.assertEqual(check["delivery"], "preserve")
        notification = await self.question(self.first, home.CONTROL, "Is the notification active?")
        self.assertIn("cannot verify", notification["answer"])
        self.assertNotIn("fan", notification["answer"])
        q = "Is the red CO alert active?"
        for agent in self.first, self.second:
            result = await self.question(agent, home.CONTROL, q)
            self.assertEqual(result["status"], "unavailable")
            self.assertNotIn("monitoring", result["answer"])
        self.assertEqual(self.host.ask(self.shared, question=q).status, "unavailable")
        self.assertEqual((await self.call(home.DASHBOARD, question=q)).data["status"], "unavailable")
        home.Household.decide(self, "co_emergency", "co_emergency", "clearance_unavailable", "critical",
                              [("why", "system", "control.test", "selected")])
        result = await self.question(self.first, home.CONTROL, q)
        self.assertIn("carbon monoxide emergency", result["answer"])
        self.assertEqual(result["delivery"], "preserve")

    async def test_targeted_control_turns_during_a_moisture_alert(self):
        home.Household.decide(self, "alert", "alert", "humidity_danger", "critical",
                              [("why", "system", "control.test", "selected")])
        self.runtime["completed_control"].update(
            observed_alerts=("humidity_danger", "mould_risk", "condensation_danger"), visual_requested=False)
        cid = None
        leads = set()
        for q, focus in (("What is Current Air Control doing?", "panel"), ("Is Zone 1 active?", "zone1"),
                         ("And Zone two?", "zone2"), ("Is there an alert?", "alerts"),
                         ("Is the notification active?", "notification"),
                         ("Is HI ready and monitoring?", "ready"), ("Is AQ active?", "aq")):
            async with self.turn(self.first, q, conversation_id=cid) as chat:
                cid = chat.conversation_id
                response = await self.call(home.CONTROL, instance=chat.llm_api)
            data = response.data
            self.assertEqual(data["reason"], "humidity_danger", q)
            self.assertEqual(data["delivery"], "explain", q)
            self.assertEqual(data["facts"]["focus"], focus, q)
            self.assertEqual(data["facts"]["operation"], "unconfirmed")
            self.assertEqual(data["answer"].count(data["required"]), 1)
            for label in ("humidity danger", "mould risk", "condensation danger"):
                self.assertIn(label, data["required"])
            self.assertNotIn("whether a fan ran", data["answer"])
            lead = data["answer"].split(".")[0]
            leads.add(lead)
            if focus.startswith("zone"):
                self.assertIn(f"Zone {focus[-1]}", lead)
                self.assertEqual(data["facts"]["panel"]["zone_checks"], ["not_assessed"] * 2)
            if focus == "notification":
                self.assertIn("cannot verify", data["answer"])
            if focus == "zone1":
                draft = "HI didn’t assess Zone 1 at that check. " + data["required"]
                self.assertEqual(await test.assist.async_render_answer(response, AsyncMock(return_value=draft)), draft)
                for bad in ("Zone 1 is off.", "Zone 1 is active. " + data["required"],
                            "The fan is running. " + data["required"], draft + " " + data["required"]):
                    self.assertEqual(await test.assist.async_render_answer(response, AsyncMock(return_value=bad)),
                                     data["answer"])
        self.assertEqual(len(leads), 7)
        # The previous alert never supplies evidence on the next turn.
        home.Household.decide(self, "bathroom", "zone", "zone2", "active",
                              [("why", "ventilation", "zone.humidity_delta", "observed")])
        self.runtime["completed_control"].update(observed_alerts=(), evaluated_zones=2)
        answer = await self.question(self.first, home.CONTROL, "What about Zone 2?", conversation_id=cid)
        self.assertEqual(answer["facts"]["panel"]["zone_checks"][1], "selected")
        self.assertNotIn("humidity danger", answer["answer"])
        self.assertEqual((await self.question(self.first, home.DASHBOARD,
                                              "What does Zone 2 mean?"))["reason"], "explained")

    async def test_named_alerts_and_zone_summary_use_actual_checks(self):
        home.Household.decide(self, "alert", "alert", "humidity_danger", "critical",
                              [("why", "system", "control.test", "selected")])
        self.runtime["completed_control"].update(observed_alerts=("humidity_danger",), visual_requested=False)
        for q, target in (("Is there a mould alert?", "mould"), ("Is there a mold alert?", "mould"),
                          ("Is there a condensation alert?", "condensation"), ("Which zone is active?", "zones")):
            data = await self.question(self.first, home.CONTROL, q)
            self.assertEqual(data["facts"]["focus"], target if target == "zones" else target + "_alert")
            self.assertIn("humidity danger", data["answer"])
            self.assertIn("either zone" if target == "zones" else f"doesn’t confirm a {target} alert",
                          data["answer"])
            self.assertEqual(data["answer"], self.host.ask(self.shared, question=q).answer)
            self.assertEqual(data["answer"], (await self.call(home.DASHBOARD, question=q)).data["answer"])
        self.runtime["completed_control"].update(observed_alerts=("humidity_danger", "mould_risk"))
        matched = await self.question(self.first, home.CONTROL, "Is there a mould alert?")
        self.assertIn("recorded a mould alert", matched["answer"])
        for q, contradiction in (
            ("And what about Zone two?", "HI selected Zone 2."),
            ("How about Zone two then?", "HI selected Zone 2."),
            ("Is Zone two active as well?", "Zone 2 has been selected."),
            ("What is the status of Zone 2?", "HI didn’t select Zone 2."),
            ("Is AQ active?", "HI chose air quality control."),
            ("What about notifications?", "HI sent the notification. I cannot confirm the time."),
            ("Is HI ready and monitoring?", "HI is ready and monitoring."),
            ("Is there an alert?", "No alerts today."),
        ):
            async with self.turn(self.second, q) as chat:
                reply = await self.call(home.CONTROL, instance=chat.llm_api)
            self.assertEqual(reply.data["reason"], "humidity_danger", q)
            wrong = contradiction + " " + reply.data["required"]
            self.assertEqual(await test.assist.async_render_answer(reply, AsyncMock(return_value=wrong)),
                             reply.data["answer"], q)

    def unmapped_air(self, *, variant="trigger_active", extra=()):
        home.Household.decide(self, "air_quality", "air_quality", variant, "active", [
            ("why", "ventilation", "air_quality.iaq_bad", "observed")
            if variant == "trigger_active" else ("why", "ventilation", "air_quality.timer", "selected"),
            ("notice", "safety", "alert.degraded_candidate_not_selected", "unmapped"),
            *extra,
        ])
        self.runtime["completed_control"].update(observed_alerts=("humidity_danger", "mould_risk"),
                                                 evaluated_zones=2, visual_requested=False)

    async def test_simultaneous_air_quality_and_unmapped_alert(self):
        self.unmapped_air()
        answers = []
        for question, lead in (
            ("How’s Humidity Intelligence today?", "air quality"),
            ("What is Current Air Control doing?", "ventilation"),
            ("Is there an alert?", "humidity danger"),
            ("Is HI ready and monitoring?", "monitoring"),
            ("Is AQ active?", "air quality"),
            ("Is Zone 1 active?", "zone 1"),
            ("Is the notification active?", "visual"),
            ("Is there a mould alert?", "mould"),
        ):
            data = await self.question(self.first, home.CONTROL, question)
            self.assertEqual(data["delivery"], "preserve")
            text = data["answer"].lower()
            self.assertIn(lead, text.split(".")[0], question)
            for term in ("humidity danger", "mould risk", "equipment", "air quality"):
                self.assertIn(term, text, question)
            self.assertEqual(text.count("equipment"), 1)
            self.assertEqual(data["facts"]["operation"], "unconfirmed")
            self.assertNotIn("private", text)
            if "today" not in question:
                self.assertEqual(self.host.ask(self.shared, question=question).answer.lower(), text)
                guide = (await self.call(home.DASHBOARD, question=question)).data
                self.assertEqual(guide["answer"].lower(), text)
            answers.append(text)
        self.assertEqual(len(set(answers)), len(answers))
        self.assertIn("threshold", answers[1])
        self.assertIn("unconfirmed", answers[6])

    async def test_unmapped_warning_shortens_only_for_same_decision(self):
        self.unmapped_air()
        async with self.turn(self.first, "Is Zone 1 active?") as chat:
            cid = chat.conversation_id
            initial = (await self.call(home.CONTROL, instance=chat.llm_api)).data
            self.assertEqual(initial, (await self.call(home.CONTROL, instance=chat.llm_api)).data)
        follow = await self.question(self.first, home.CONTROL, "And the other zone?", conversation_id=cid)
        self.assertEqual(follow["facts"]["focus"], "zone2")
        self.assertTrue(follow["facts"]["follow_up"])
        self.assertLess(len(follow["answer"]), len(initial["answer"]))
        for phrase in ("humidity danger", "mould risk", "equipment", "Zone 2"):
            self.assertIn(phrase, follow["answer"])
        self.assertEqual(follow["delivery"], "preserve")
        self.runtime["completed_control"].update(visual_requested=True)
        changed = await self.question(self.first, home.CONTROL, "Is Zone 1 active?", conversation_id=cid)
        self.assertFalse(changed["facts"]["follow_up"])
        self.assertIn("requested", changed["answer"])
        self.assertIn("threshold", changed["answer"])
        self.runtime["completed_control"].update(observed_alerts=("condensation_danger",))
        updated = await self.question(self.first, home.CONTROL, "Is Zone 2 active?", conversation_id=cid)
        self.assertFalse(updated["facts"]["follow_up"])
        self.assertIn("condensation danger", updated["answer"])
        self.assertNotIn("humidity danger", updated["answer"])

    async def test_single_unmapped_alert_explains_category_on_followup(self):
        self.unmapped_air()
        for hazard, term in (("mould_risk", "growth"), ("mould_danger", "growth"),
                             ("humidity_danger", "threshold"), ("condensation_risk", "cold surfaces"),
                             ("condensation_danger", "cold surfaces")):
            self.runtime["completed_control"].update(observed_alerts=(hazard,))
            async with self.turn(self.first, "Is there an alert?") as chat:
                general = (await self.call(home.CONTROL, instance=chat.llm_api)).data
                cid = chat.conversation_id
            question = f"Is there a {hazard.split('_')[0]} alert?"
            named = await self.question(self.first, home.CONTROL, question, conversation_id=cid)
            self.assertNotIn(term, general["answer"].split("equipment")[0])
            self.assertNotEqual(general["answer"], named["answer"])
            self.assertTrue(named["facts"]["follow_up"])
            self.assertEqual(named["delivery"], "preserve")
            self.assertIn(hazard.replace("_", " "), named["answer"])
            self.assertIn(term, named["answer"])
            self.assertIn("equipment", named["answer"])
            if hazard.startswith("mould_"):
                self.assertIn("can’t confirm", named["answer"])
            shared = self.host.ask(self.shared, question=question)
            guide = (await self.call(home.DASHBOARD, question=question)).data
            self.assertIn(term, shared.answer)
            self.assertEqual(guide["answer"], shared.answer)
            absent = "humidity" if hazard.startswith("mould_") else "mould"
            other = await self.question(self.first, home.CONTROL, f"Is there a {absent} alert?",
                                        conversation_id=cid)
            self.assertIn("doesn’t confirm", other["answer"])
            self.assertNotIn("growth", other["answer"])

    async def test_unmapped_timer_and_selected_zones(self):
        self.unmapped_air(variant="run_window_active")
        async with self.turn(self.first, "What is Current Air Control doing?") as chat:
            cid = chat.conversation_id
            panel = (await self.call(home.CONTROL, instance=chat.llm_api)).data
        timed = await self.question(self.first, home.CONTROL, "Is AQ active?", conversation_id=cid)
        self.assertNotEqual(panel["answer"], timed["answer"])
        for q in ("Is HI ready and monitoring?", "Is there an alert?"):
            answer = await self.question(self.first, home.CONTROL, q, conversation_id=cid)
            self.assertTrue(answer["facts"]["follow_up"])
            self.assertIn("run period", answer["answer"])
            self.assertNotIn("ventilation active", answer["answer"])
            self.assertIn("humidity danger", answer["answer"])
        for n, mode in enumerate(("cooking", "bathroom"), 1):
            home.Household.decide(self, mode, "zone", f"zone{n}", "active", [
                ("why", "ventilation", "zone.humidity_delta", "observed"),
                ("notice", "safety", "alert.degraded_candidate_not_selected", "unmapped"),
            ])
            self.runtime["completed_control"].update(observed_alerts=("mould_risk",), evaluated_zones=n)
            replies = []
            for q in ("What is Current Air Control doing?", f"Is Zone {n} active?", "Which zone is active?"):
                data = await self.question(self.first, home.CONTROL, q)
                self.assertEqual(data["delivery"], "preserve")
                self.assertIn(f"Zone {n}", data["answer"])
                self.assertIn("mould risk", data["answer"])
                self.assertIn("equipment", data["answer"])
                replies.append(data["answer"])
            self.assertEqual(len(set(replies)), 3)
            self.assertIn("didn’t assess Zone 2" if n == 1 else "checked Zone 1", replies[-1])

    async def test_unmapped_alert_changes_preserve_new_facts_and_other_faults(self):
        self.unmapped_air(variant="run_window_active")
        decision = self.runtime["completed_control"]
        decision.update(observed_alerts=("condensation_risk",), visual_requested=True, evaluated_zones=0)
        for q in ("Is AQ active?", "Is Zone 2 active?", "Is a notification active?"):
            reply = await self.question(self.first, home.CONTROL, q)
            self.assertEqual(reply["delivery"], "preserve")
            text = reply["answer"]
            self.assertIn("run period", text)
            self.assertIn("condensation risk", text)
            self.assertIn("requested", text)
            self.assertIn("unconfirmed", text)
            self.assertNotIn("humidity danger", text)
            self.assertNotIn("threshold", text)
        self.unmapped_air(extra=(("notice", "ventilation", "control.test", "failed"),))
        fault = await self.question(self.first, home.CONTROL, "Is AQ active?")
        self.assertEqual(fault["delivery"], "preserve")
        self.assertIn("failed", fault["answer"])
        self.assertIn("equipment", fault["answer"])
        self.unmapped_air(extra=(("why", "ventilation", "air_quality.co_warning", "observed"),))
        warning = await self.question(self.first, home.CONTROL, "Is HI ready and monitoring?")
        self.assertIn("carbon monoxide warning", warning["answer"])
        self.assertEqual(warning["delivery"], "preserve")

    async def test_alert_follow_up_requires_distinct_current_turns_and_unchanged_warning(self):
        home.Household.decide(self, "alert", "alert", "humidity_danger", "critical",
                              [("why", "system", "control.test", "selected")])
        decision = self.runtime["completed_control"]
        decision.update(observed_alerts=("humidity_danger", "mould_risk"), visual_requested=False)
        async with self.turn(self.first, "Is Zone 1 active?") as chat:
            cid = chat.conversation_id
            first = (await self.call(home.CONTROL, instance=chat.llm_api)).data
            again = (await self.call(home.CONTROL, instance=chat.llm_api)).data
            self.assertEqual(first, again)
            self.assertIn("mould risk", first["required"])
        q = "And the other zone?"
        async with self.turn(self.first, q, conversation_id=cid) as chat:
            short = (await self.call(home.CONTROL, instance=chat.llm_api)).data
            repeated = (await self.call(home.DASHBOARD, instance=chat.llm_api)).data
            self.assertEqual(repeated["facts"]["focus"], "zone2")
        self.assertEqual(short["facts"]["focus"], "zone2")
        self.assertTrue(short["facts"]["follow_up"])
        self.assertNotIn("panel", (await self.question(self.second, home.CONTROL, q)).get("facts", {}))
        q = "What about Zone 1?"
        self.assertLess(len(short["answer"]), len(first["answer"]))
        self.assertIn("humidity danger", short["required"])
        self.assertIn("mould_risk", short["facts"]["panel"]["moisture_alerts"])
        decision.update(observed_alerts=("humidity_danger", "condensation_risk"))
        fresh = await self.question(self.first, home.CONTROL, q, conversation_id=cid)
        self.assertFalse(fresh["facts"]["follow_up"])
        self.assertIn("condensation risk", fresh["required"])
        self.assertNotIn("mould risk", fresh["answer"])
        decision.update(visual_requested=True)
        changed = await self.question(self.first, home.CONTROL, q, conversation_id=cid)
        self.assertFalse(changed["facts"]["follow_up"])
        self.assertIn("Delivery is unconfirmed", changed["required"])
        with patch.object(test.assist, "monotonic", return_value=test.assist.monotonic() + 125):
            expired = await self.question(self.first, home.CONTROL, q, conversation_id=cid)
            self.assertFalse(expired["facts"]["follow_up"])
        independent = await self.question(self.second, home.CONTROL, q)
        self.assertFalse(independent["facts"]["follow_up"])
        self.assertIn("condensation risk", independent["required"])

    async def test_neutral_panel_rejects_invented_selection(self):
        home.Household.decide(self, "normal", "normal", "monitoring", "neutral",
                              [("why", "system", "normal.no_higher_priority_lane", "selected")])
        self.runtime["completed_control"].update(observed_alerts=(), visual_requested=False)
        for question, wrong in (("Is Zone 1 active?", "Zone 1 has been selected."),
                                ("Is there an alert?", "HI recorded a moisture alert."),
                                ("Is AQ active?", "HI selected air quality control.")):
            async with self.turn(self.first, question) as chat:
                result = await self.call(home.CONTROL, instance=chat.llm_api)
            self.assertEqual(result.data["delivery"], "explain")
            self.assertEqual(await test.assist.async_render_answer(result, AsyncMock(return_value=wrong)),
                             result.data["answer"])
        draft = "HI didn’t check air quality control."
        self.assertEqual(await test.assist.async_render_answer(result, AsyncMock(return_value=draft)), draft)

    async def test_panel_exceptions_keep_the_complete_protected_result(self):
        for mode, family, why, attention, truth in (
            ("co_emergency", "co_emergency", "clearance_unavailable", "critical", "selected"),
            ("alert", "alert", "humidity_danger", "critical", "failed"),
            ("alert", "alert", "mould_risk", "critical", "blocked"),
        ):
            home.Household.decide(self, mode, family, why, attention,
                                  [("why", "ventilation", "control.test", truth)])
            async with self.turn(self.second, "Is Zone 2 active?") as chat:
                reply = await self.call(home.CONTROL, instance=chat.llm_api)
            self.assertEqual(reply.data["delivery"], "preserve")
            self.assertIn("Follow the CO alert" if mode == "co_emergency" else truth, reply.data["answer"])
            writer = AsyncMock(return_value="All clear.")
            self.assertEqual(await test.assist.async_render_answer(reply, writer), reply.data["answer"])
            writer.assert_not_awaited()

    async def test_zone_priority_and_conflicting_selection(self):
        home.Household.decide(self, "cooking", "zone", "zone1", "active",
                              [("why", "ventilation", "zone.humidity_delta", "observed")])
        self.runtime["completed_control"].update(evaluated_zones=1, evaluated_aq=False, observed_alerts=())
        result = await self.question(self.first, home.CONTROL, "Is Zone 2 active?")
        panel = result["facts"]["panel"]
        self.assertEqual(panel["zone_checks"], ["selected", "not_assessed"])
        self.assertEqual(panel["air_quality"], "not_assessed")
        self.assertEqual(panel["triggers"], ["humidity_delta"])
        self.assertIn("Zone 1", result["answer"])
        self.assertIn("Zone 2", result["answer"])
        self.assertEqual((await self.call(home.DASHBOARD, question="Is zone two active?",
                                          selected="zone1")).data["status"], "clarify")

    async def test_evaluation_records_only_observed_lanes(self):
        publish_badges(self, study=50, kitchen=50)
        engine_type = import_module(fixtures.PACKAGE + ".automations.engine").HIAutomationEngine
        self.runtime["core_sensors"] = []
        engine = self.runtime["automation_engine"] = engine_type(self.hass, self.entry)
        engine.guidance_sources = tuple(engine._evaluation_sources())
        zone = {"enabled": True, "outputs": ["fan.example"], "triggers": ["humidity_high"],
                "thresholds": {"humidity_high": 1}, "rooms": ["Study"], "level": "level1"}
        engine.zones = {"zone1": zone, "zone2": zone}
        engine.aq = {"level1": {"enabled": True, "outputs": ["fan.example"], "triggers": ["co_warning"],
                                "thresholds": {"co_warning": 10}}}
        engine.telemetry = [*engine.telemetry, dict(entity_id="sensor.example_co", sensor_type="co",
                                                   level="level1", room="Study")]
        self.hass.states.async_set("sensor.example_co", "2", {"unit_of_measurement": "ppm"})

        async def evaluate():
            await engine._evaluate()
            decision = self.runtime["completed_control"]
            self.set("air_control_mode", decision["mode"])
            self.set("air_control_reason", "Example", display_reason=decision["reason"])
            return (await self.call(home.CONTROL)).data["panel"]

        with (patch.object(engine, "_handle_zone_by_key", wraps=engine._handle_zone_by_key) as zones,
              patch.object(engine, "_handle_aq", wraps=engine._handle_aq) as aq,
              patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock)):
            self.hass.states.async_set("sensor.example_study_humidity", "54", {"unit_of_measurement": "%"})
            panel = await evaluate()
            zones.assert_awaited_once()
            aq.assert_not_awaited()
            self.assertEqual(panel["zone_checks"], ["selected", "not_assessed"])
            self.assertEqual(panel["air_quality"], "not_assessed")
            self.hass.states.async_set("sensor.example_study_humidity", "50", {"unit_of_measurement": "%"})
            panel = await evaluate()
            self.assertEqual(panel["zone_checks"], ["not_selected", "not_selected"])
            self.assertEqual(panel["air_quality"], "not_selected")
            engine.zones["zone1"] = dict(zone, outputs=[])
            self.hass.states.async_set("sensor.example_co", "unavailable")
            panel = await evaluate()
            self.assertEqual(panel["zone_checks"], ["not_assessed", "not_selected"])
            self.assertEqual(panel["air_quality"], "not_assessed")
            summary = await self.question(self.first, home.CONTROL, "Which zones are active?")
            self.assertIn("didn’t assess Zone 1", summary["answer"])
            engine.zones["zone2"] = dict(zone, triggers=["mould_risk"], thresholds={"mould_risk": 2})
            engine.telemetry = [r for r in engine.telemetry if r["sensor_type"] != "temperature"]
            panel = await evaluate()
            self.assertEqual(panel["zone_checks"], ["not_assessed", "not_assessed"])
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, "alert_only_mode": True})
            engine = self.runtime["automation_engine"] = engine_type(self.hass, self.entry)
            panel = await evaluate()
            self.assertEqual(panel["zone_checks"], ["not_assessed", "not_assessed"])
            self.assertEqual(panel["air_quality"], "not_assessed")

    async def test_phrasing_typing_and_meaning(self):
        publish_badges(self)
        await grant_rooms(self)
        for query, kind in (
            ("Does the kitchen have a mould risk?", "mould"),
            ("Is the house at risk of condensation?", "condensation"),
            ("How is condensaton risk in the kitchen?", "condensation"),
            ("What is the seven day drfit?", "drift"),
            ("How is the house humdity?", "humidity"),
        ):
            self.assertEqual((await self.across(query))["reason"], kind, query)
        self.assertIn("profile", (await self.across("Why is humidity high?"))["answer"])
        self.assertIn("panel", (await self.question(
            self.first, home.CONTROL, "Is the air control panel active?"))["facts"])
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as services:
            result = await self.question(self.first, home.DASHBOARD, "Turn on Zone 1")
            self.assertNotEqual(result["status"], "answered")
            services.assert_not_awaited()

    async def test_drift_paraphrase_requires_direction_and_units(self):
        publish_badges(self, study=50, kitchen=50, mean=46)
        async with self.turn(self.first, "What is the seven day drift?") as chat:
            result = await self.call(home.DASHBOARD, instance=chat.llm_api)
        alternative = "We're 4 percentage points higher than our seven-day average."
        writer = AsyncMock(return_value=alternative)
        self.assertEqual(await test.assist.async_render_answer(result, writer), alternative)
        for wrong in ("We're 4 percentage points below the seven-day average.", "It's 4% higher.",
                      "It's 3 percentage points higher.", "It's not 4 percentage points above the mean."):
            writer.return_value = wrong
            self.assertEqual(await test.assist.async_render_answer(result, writer), result.data["answer"])

    async def test_all_selected_card_topics_and_layout_boundaries(self):
        guide = import_module(fixtures.PACKAGE + ".helpers.dashboard_help")
        for layout in guide.LAYOUTS:
            options = {"layout": layout}
            if layout != "standalone":
                options["revision"] = 68
            for item, topic in guide.TOPICS.items():
                native = (await self.call(home.DASHBOARD, selected=item, **options)).data
                local = self.host.ask(self.shared, selected=item, **options)
                if layout == "standalone" and not topic.standalone:
                    self.assertEqual(native["status"], "not_on_layout", item)
                    self.assertEqual(local.reason, "not_on_layout", item)
                    continue
                self.assertEqual(native["status"], "explained", (layout, item))
                self.assertEqual(local.answer, native["answer"])
                self.assertEqual(native["subject"], item)

    async def test_carbon_monoxide_warning_is_distinct_from_emergency_and_clearance(self):
        q = "Is the CO alert active?"
        home.Household.decide(self, "air_quality", "air_quality", "trigger_active", "active",
                              [("why", "ventilation", "air_quality.co_warning", "observed"),
                               ("why", "ventilation", "air_quality.voc_bad", "observed")])
        aq = await self.question(self.first, home.CONTROL, "Is air quality control active?")
        self.assertEqual(aq["facts"]["panel"]["triggers"], ["co_warning", "voc_bad"])
        self.assertEqual(aq["delivery"], "preserve")
        warning = await self.question(self.first, home.CONTROL, q)
        self.assertEqual(warning["status"], "unavailable")
        self.assertIn("carbon monoxide warning", warning["answer"])
        self.assertIn("cannot verify", warning["answer"])
        self.assertNotIn("emergency", warning["answer"])
        self.assertEqual(warning["answer"], self.host.ask(self.shared, question=q).answer)
        self.assertEqual(warning["answer"], (await self.call(home.DASHBOARD, question=q)).data["answer"])
        home.Household.decide(self, "bathroom", "zone", "zone2", "active",
                              [("why", "ventilation", "zone.iaq_bad", "observed")])
        zone = await self.question(self.second, home.CONTROL, "Is Zone 2 active?")
        self.assertEqual(zone["facts"]["panel"]["triggers"], ["iaq_bad"])

    async def test_drift_direction_cannot_come_from_an_unrelated_target(self):
        publish_badges(self, study=50, kitchen=50, mean=46)
        async with self.turn(self.first, "How are the four top badges?") as chat:
            result = await self.call(home.DASHBOARD, instance=chat.llm_api)
        self.assertEqual(result.data["delivery"], "explain")
        draft = "At 50% RH we are above target but 4 percentage points below the seven-day average."
        writer = AsyncMock(return_value=draft)
        rendered = await test.assist.async_render_answer(result, writer)
        writer.assert_awaited_once()
        self.assertEqual(rendered, result.data["answer"])

    async def test_badge_and_source_must_agree_even_with_fresh_timestamps(self):
        sensors = publish_badges(self)
        worst = sensors["worst_mould"].entity_id
        attrs = dict(self.hass.states.get(worst).attributes)
        self.hass.states.async_set(worst, "Study", {**attrs, "risk": "OK"})
        self.assertNotIn("facts", await self.across("What is the mould risk right now?"))
        self.hass.states.async_set(worst, "unavailable", attrs)
        self.assertNotIn("facts", await self.across("What is the mould risk right now?"))
        self.assertEqual((await self.across("What is the house humidity?"))["facts"]["humidity_percent"], 72)
        self.hass.states.async_set(MEAN, "50", {"age_coverage_ratio": 1})
        self.assertNotIn("facts", await self.across("What is the current seven day drift?"))

    async def test_contradictory_units_and_future_samples_block_republication(self):
        sensors = publish_badges(self)
        eid = "sensor.example_study_humidity"
        state = self.hass.states.get(eid)
        for invalid in ({"unit_of_measurement": "°F"}, {"device_class": "temperature"},
                        {"sampled_at": time.time() + 3600}):
            self.hass.states.async_set(eid, state.state, {**state.attributes, **invalid})
            refresh_badges(self, sensors)
            for query in ("What is the house humidity?", "What is the mould risk now?", "How is seven day drift?"):
                self.assertNotIn("facts", await self.across(query), query)

    async def test_ambiguous_approved_room_does_not_imply_complete_coverage(self):
        publish_badges(self, kitchen=96)
        await grant_rooms(self)
        items = self.entry.data["telemetry"]
        another = dict(items[0], entity_id="sensor.example_second_temperature")
        self.hass.config_entries.async_update_entry(
            self.entry, data={**self.entry.data, "telemetry": [*items, another]}
        )
        result = await self.across("Which rooms need attention?")
        self.assertTrue(result["facts"]["incomplete"])
        self.assertIn("Kitchen", result["answer"])
        self.assertNotIn("Study", str(result))

    async def test_attention_retains_a_verified_condition_without_a_partial_all_clear(self):
        sensors = publish_badges(self, study=50, kitchen=96)
        await grant_rooms(self)
        q = "Which rooms need attention?"
        self.hass.states.async_remove(sensors["worst_mould"].entity_id)
        partial = await self.across(q, exclude=("Study", "96"))
        self.assertEqual(partial["facts"]["groups"], [
            {"condition": "condensation", "risk": "danger", "rooms": ["Kitchen"]},
        ])
        self.assertTrue(partial["facts"]["incomplete"])
        refresh_badges(self, sensors)
        self.registry.async_update_entity(
            sensors["worst_condensation"].entity_id, disabled_by=home.publications.er.RegistryEntryDisabler.USER
        )
        for question in (q, "What are the risks in the kitchen?"):
            reply = await self.across(question, exclude=("Study", "96"))
            self.assertEqual(reply["facts"]["groups"], [
                {"condition": "mould", "risk": "danger", "rooms": ["Kitchen"]},
            ])
            self.assertTrue(reply["facts"]["incomplete"])
            self.assertIn("couldn’t be verified", reply["answer"])
        self.assertNotIn("facts", await self.across("What are the risks in the study?"))
        pending = self.host.begin(self.shared, question=q)
        self.hass.states.async_set("sensor.example_kitchen_humidity", "50")
        self.assertFalse(hasattr(self.host.deliver(self.shared, pending), "facts"))
        self.assertNotIn("facts", await self.across(q))

    async def test_attention_ranks_authorised_peers_without_inventing_alerts(self):
        publish_badges(self, kitchen=96)
        await grant_rooms(self)
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as calls:
            for q in ("Which rooms need attention?", "Bella, which rooms are at risk right now?",
                      "Which rooms have mould and condensation risks?"):
                result = await self.across(q)
                self.assertEqual(result["facts"]["groups"], [
                    {"risk": "danger", "condition": k, "rooms": ["Kitchen", "Study"]}
                    for k in ("mould", "condensation")], result)
                self.assertNotIn("alert", result["answer"].lower())
                self.assertNotIn("96", str(result))
                self.assertNotIn("94", str(result))
                self.assertEqual(result["delivery"], "preserve")
            calls.assert_not_awaited()
        publish_badges(self, study=68, kitchen=96)
        single = await self.across("Which rooms are at risk of condensaton?")
        self.assertEqual(single["facts"]["groups"], [
            {"risk": "danger", "condition": "condensation", "rooms": ["Kitchen"]},
            {"risk": "watch", "condition": "condensation", "rooms": ["Study"]}])
        self.assertIn("Watch", single["answer"])
        self.assertNotIn("mould", single["answer"])
        publish_badges(self, study=50)
        low = await self.across("Which rooms have mould risk?")
        self.assertEqual(low["facts"]["groups"], [])
        self.assertNotIn("clear", low["answer"])

    async def test_signed_in_scope_filters_before_grouping_and_rechecks_at_delivery(self):
        sensors = publish_badges(self, kitchen=97)
        await grant_rooms(self)
        q = "Which rooms need attention?"
        perms = type(self.reader.permissions)
        check = perms.check_entity
        for denied in ({"sensor.example_study_humidity"}, {"sensor.example_kitchen_temperature"},
                       {"sensor.example_study_temperature", "sensor.example_kitchen_temperature"},
                       {sensors["worst_mould"].entity_id}, {self.entities["ventilation_guidance"]}):
            saved = self.host.begin(self.person, question=q)
            self.assertIsNotNone(saved)
            with patch.object(perms, "check_entity", lambda p, eid, policy: eid not in denied and check(p, eid, policy)):
                assist = await self.question(self.first, home.DASHBOARD, q)
                native = (await self.call(home.DASHBOARD, question=q)).data
                self.assertEqual(assist.get("facts"), native.get("evidence"))
                if len(denied) == 1 and "example_" in next(iter(denied)):
                    hidden = "Kitchen" if "kitchen" in next(iter(denied)) else "Study"
                    allowed = "Study" if hidden == "Kitchen" else "Kitchen"
                    self.assertNotIn(hidden, str(assist))
                    self.assertNotIn(hidden, str(native))
                    self.assertIn(allowed, assist["answer"])
                    self.assertFalse(assist["facts"]["incomplete"])
                    self.assertNotIn("other", assist["answer"].lower())
                    self.assertNotIn("count", str(assist["facts"]))
                else:
                    self.assertEqual(assist["status"], "denied")
                    self.assertNotIn("facts", assist)
                    self.assertEqual(native["status"], "denied")
                self.assertFalse(hasattr(self.host.deliver(self.person, saved), "facts"))
        pending = self.host.begin(self.shared, question=q)
        await test.Assist.room_options(self, "mcp_room_names")
        self.assertFalse(hasattr(self.host.deliver(self.shared, pending), "facts"))
        self.assertNotIn("facts", await self.question(self.first, home.DASHBOARD, q))
        self.assertIn("Kitchen", (await self.call(home.DASHBOARD, question=q)).data["answer"])

    async def test_room_comparison_excludes_replaced_stale_and_unaligned_evidence(self):
        sensors = publish_badges(self, kitchen=96)
        await grant_rooms(self)
        q = "Which rooms need attention?"
        pending = self.host.begin(self.shared, question=q)
        eid = "sensor.example_study_humidity"
        state = self.hass.states.get(eid)
        self.hass.states.async_set(eid, "60", dict(state.attributes))
        self.assertFalse(hasattr(self.host.deliver(self.shared, pending), "facts"))
        partial = await self.across(q)
        self.assertTrue(partial["facts"]["incomplete"])
        self.assertNotIn("Study", str(partial))
        self.assertIn("Kitchen", partial["answer"])
        for age, expected in ((700, "alignment"), (1800, "stale_input")):
            for kind in ("humidity", "temperature"):
                source = "sensor.example_study_" + kind
                state = self.hass.states.get(source)
                self.hass.states.async_set(source, state.state, {**state.attributes, "sampled_at": time.time() - age})
            refresh_badges(self, sensors)
            if age == 700:
                self.assertEqual((await self.across(q))["reason"], expected)
            else:
                partial = await self.across(q)
                self.assertNotIn("Study", str(partial))
                self.assertTrue(partial["facts"]["incomplete"])
                publish_badges(self, age=age)
                self.assertEqual((await self.across(q))["reason"], expected)
                self.assertEqual((await self.call(home.DASHBOARD, question=q)).data["status"], "stale")
        publish_badges(self)
        self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, "target_profile": "summer"})
        self.assertNotIn("facts", await self.across(q))

    async def test_room_conversation_recalculates_and_does_not_broaden_a_failed_room(self):
        publish_badges(self, kitchen=95)
        await grant_rooms(self)
        for agent in (self.first, self.second):
            async with self.turn(agent, "What is the mould risk?") as chat:
                cid = chat.conversation_id
                await self.call(home.DASHBOARD, instance=chat.llm_api)
            async def ask(q):
                return await self.question(agent, home.DASHBOARD, q, conversation_id=cid)
            rooms = await ask("Which rooms?")
            self.assertEqual(rooms["facts"]["conditions"], ["mould"])
            self.assertIn("Kitchen", rooms["answer"])
            more = await ask("Tell me more")
            self.assertIn("dew point", more["answer"])
            one = await ask("What about the stduy?")
            self.assertEqual(one["facts"]["room"], "Study")
            self.assertNotIn("Kitchen", str(one))
            await ask("What is the mould risk in the library?")
            self.assertNotIn("facts", await ask("Which rooms?"))
            await ask("Which rooms have muold risk?")
            await test.Assist.room_options(self)
            self.assertNotIn("facts", await ask("Why those rooms?"))
            await grant_rooms(self)

    async def test_room_decision_and_equipment_do_not_displace_priority(self):
        publish_badges(self)
        await grant_rooms(self)
        home.Household.decide(self, "cooking", "zone", "zone1", "active", [
            ("why", "ventilation", "zone.humidity_delta", "observed"),
            ("notice", "safety", "alert.degraded_candidate_not_selected", "unmapped")])
        self.runtime["completed_control"].update(observed_alerts=("mould_risk",), evaluated_zones=1)
        q = "Which rooms need attention and what is HI doing about it?"
        result = await self.across(q)
        self.assertIn("Zone 1", result["answer"])
        self.assertTrue(result["facts"]["decision"]["unmatched_alert"])
        self.assertIn("Study", result["answer"])
        self.assertIn("which room prompted", result["answer"])
        self.assertEqual(result["facts"]["function"], "unknown")
        self.assertEqual(result["facts"]["decision"]["operation"], "unconfirmed")
        for question in ("Can the fan actually help?", "What can the selected equipment do?",
                         "Does the purifier remove moisture?", "Would a dehumidifier help?"):
            info = await self.across(question)
            self.assertEqual(info["facts"]["function"], "unknown", question)
            self.assertEqual(info["facts"]["drying"], "unverified")
            self.assertNotIn("Study", str(info))
            self.assertEqual(info["delivery"], "preserve")
        self.assertIn("adds", info["answer"])
        for question, expected in (
            ("Does a purifier reduce humidity?", "filter traps particles"),
            ("Can an ioniser help?", "nothing about moisture removal"),
            ("Can a fan dry the air?", "move air without removing moisture"),
            ("Can an extractor lower humidity?", "replacement air"),
        ):
            education = await self.across(question)
            self.assertIn(expected, education["answer"])
            self.assertEqual(education["facts"]["function"], "unknown")
        home.Household.decide(self, "co_emergency", "co_emergency", "clearance_unavailable", "critical",
                              [("why", "system", "control.test", "selected")])
        for question in (q, "What can the equipment do?"):
            protected = await self.across(question)
            self.assertIn("carbon monoxide emergency", protected["answer"])
            self.assertNotIn("Study", str(protected))
            self.assertNotIn("function", protected["facts"])
        self.runtime["completed_control"]["expires"] = 0
        for question in (q, "What can the equipment do?"):
            self.assertNotIn("facts", await self.across(question))
            self.assertEqual((await self.call(home.DASHBOARD, question=question)).data["status"], "stale")

    async def test_equipment_only_classifies_a_verified_complete_selection(self):
        from homeassistant.helpers import device_registry as dr

        equipment = import_module(fixtures.PACKAGE + ".helpers.equipment")
        provider = self.make_entry("vesync", {}, {})
        source = home.NS(cid="fixture", sub_device_no=2)
        devices = home.NS(air_purifiers=[source], fans=[])
        provider.runtime_data = home.NS(manager=home.NS(devices=devices))
        registry = dr.async_get(self.hass)
        device = registry.async_get_or_create(config_entry_id=provider.entry_id,
                                              identifiers={("vesync", "fixture2")})
        fan = self.registry.async_get_or_create("fan", "vesync", "fixture2", device_id=device.id,
                                                config_entry=provider)
        self.hass.states.async_set(fan.entity_id, "off", {"friendly_name": "Extractor"})
        home.Household.decide(self, "bathroom", "zone", "zone2", "active",
                              [("why", "ventilation", "zone.humidity_delta", "observed")])
        cycle = self.runtime["completed_control"]
        cycle.update(started=time.time(), evaluated_zones=2)
        def bind(*names):
            cycle["selected_outputs"] = equipment.selected_outputs(
                self.hass, [{"outputs": [name]} for name in names], cycle["started"])
        bind(fan.entity_id, fan.entity_id)
        self.assertEqual(len(cycle["selected_outputs"]), 1)
        q = "Can the fan dry the room?"
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as calls:
            reply = await self.across(q)
            self.assertEqual(reply["facts"]["function"], "filtration")
            self.assertIn("particles", reply["answer"])
            self.assertNotIn("Extractor", str(reply))
            self.assertNotIn("fixture", str(reply))
            self.assertNotIn("fan.", str(reply))
            self.assertEqual(reply["facts"]["decision"]["operation"], "unconfirmed")
            calls.assert_not_awaited()
        # No direct answer may inherit the new private references.
        self.assertEqual(set(self.host.discover(self.shared)), {*home.TOPICS, home.DASHBOARD})
        for tool in home.TOPICS:
            native = (await self.call(tool)).data
            household = self.host.ask(self.shared, tool)
            for item in (native, household):
                self.assertNotIn("fixture2", str(item))
                self.assertNotIn("selected_outputs", str(item))
                self.assertNotIn("filtration", str(item))
        async with self.turn(self.first, "Why is the fan running?") as chat:
            cid = chat.conversation_id
            await self.call(home.CONTROL, instance=chat.llm_api)
        follow = await self.question(self.first, home.CONTROL, "Can it actually help?", conversation_id=cid)
        self.assertEqual(follow["facts"]["function"], "filtration")
        self.assertIn("designed to filter", follow["answer"])
        pending = self.host.begin(self.shared, question=q)
        devices.fans.append(source)
        self.assertEqual(self.host.deliver(self.shared, pending), home.CHANGED)
        self.assertEqual((await self.across(q))["facts"]["function"], "unknown")
        devices.fans.clear()
        devices.air_purifiers.clear()
        devices.fans.append(source)
        self.assertEqual((await self.across(q))["facts"]["function"], "unknown")
        devices.fans.clear()
        devices.air_purifiers.extend([source, source])
        self.assertEqual((await self.across(q))["facts"]["function"], "unknown")
        devices.air_purifiers.pop()
        coordinator = provider.runtime_data
        provider.runtime_data = home.NS()
        self.assertEqual((await self.across(q))["facts"]["function"], "unknown")
        provider.runtime_data = coordinator
        bind(fan.entity_id, "fan.missing")
        self.assertEqual((await self.across(q))["facts"]["function"], "unknown")
        bind(fan.entity_id)
        permissions = type(self.reader.permissions)
        check = permissions.check_entity
        with patch.object(permissions, "check_entity", lambda p, eid, policy:
                          eid != fan.entity_id and check(p, eid, policy)):
            filtered = await self.question(self.first, home.DASHBOARD, q)
            self.assertEqual(filtered["facts"]["function"], "unknown")
            self.assertEqual((await self.call(home.DASHBOARD, question=q)).data["evidence"], filtered["facts"])
        self.hass.states.async_set(fan.entity_id, "unavailable")
        self.assertEqual((await self.across(q))["facts"]["function"], "unknown")
        self.hass.states.async_set(fan.entity_id, "on")
        self.registry.async_update_entity(fan.entity_id, name="Air purifier")
        self.assertEqual((await self.across(q))["facts"]["function"], "unknown")

    async def test_structured_detail_keeps_exact_risk_and_rechecks_combined_priority(self):
        publish_badges(self)
        await grant_rooms(self)
        for condition in ("mould", "condensation"):
            for fields in ({}, {"topic": "room_risks"}):
                async with self.turn(self.first, f"Which rooms have {condition} risk?") as chat:
                    initial = await self.call(home.DASHBOARD, instance=chat.llm_api, **fields)
                    self.assertEqual(initial.data["facts"]["conditions"], [condition])
                async with self.turn(self.first, "Why?", conversation_id=chat.conversation_id) as chat:
                    detail = await self.call(home.DASHBOARD, instance=chat.llm_api, topic="previous", purpose="detail")
                    self.assertEqual(detail.data["facts"]["conditions"], [condition])
        async with self.turn(self.first, "Which rooms have mould risk?") as chat:
            await self.call(home.DASHBOARD, instance=chat.llm_api, topic="room_risks")
        async with self.turn(self.first, "Which rooms have condensation risk?", conversation_id=chat.conversation_id) as chat:
            changed = await self.call(home.DASHBOARD, instance=chat.llm_api, topic="previous")
            self.assertEqual(changed.data["facts"]["conditions"], ["condensation"])
        for fields in ({"topic": "previous"}, {"topic": "room_risks"}, {"topic": "room_risks", "scope": "previous"}):
            self.room_response()
            async with self.turn(self.first, "Which rooms need attention and what is HI doing about it?") as chat:
                response = await self.call(home.DASHBOARD, instance=chat.llm_api)
                self.assertIn("decision", response.data["facts"])
            home.Household.decide(self, "co_emergency", "co_emergency", "clearance_unavailable", "critical",
                                  [("why", "system", "control.test", "selected")])
            async with self.turn(self.first, "Why?", conversation_id=chat.conversation_id) as chat:
                current = await self.call(home.DASHBOARD, instance=chat.llm_api, purpose="detail", **fields)
                self.assertIn("carbon monoxide emergency", current.data["answer"])
                self.assertNotIn("Study", str(current.data))
                self.assertEqual(current.data["delivery"], "preserve")

    async def test_combined_reads_ask_only_for_the_requested_condition(self):
        sensors = publish_badges(self, kitchen=95)
        await grant_rooms(self)
        denied = sensors["worst_condensation_risk"].entity_id
        permissions = type(self.reader.permissions)
        check = permissions.check_entity
        q = "Which rooms have mould risk and what is HI doing about it?"
        with patch.object(permissions, "check_entity",
                          lambda p, eid, policy: eid != denied and check(p, eid, policy)):
            scoped = await self.across(q)
            self.assertEqual(scoped["facts"]["observations"]["conditions"], ["mould"])
            self.assertNotIn("condensation", str(scoped))
            self.assertEqual((await self.question(self.first, home.DASHBOARD,
                             "Which rooms need attention and why is the fan on?"))["status"], "denied")
            async with self.turn(self.first, "Which rooms have mould risk?") as chat:
                cid = chat.conversation_id
                await self.call(home.DASHBOARD, instance=chat.llm_api)
            for ask in ("What is HI doing about it?", "Tell me more"):
                result = await self.question(self.first, home.CONTROL, ask, conversation_id=cid)
                self.assertEqual(result["facts"]["observations"]["conditions"], ["mould"])
                self.assertIn("decision", result["facts"])
        home.Household.decide(self, "air_quality", "air_quality", "trigger_active", "active",
                              [("why", "ventilation", "air_quality.co_warning", "observed"),
                               ("why", "ventilation", "air_quality.voc_bad", "observed")])
        warning = await self.across(q)
        self.assertIn("carbon monoxide warning", warning["answer"])
        self.assertEqual(warning["delivery"], "preserve")
        self.assertNotIn("Study", str(warning))
        self.assertNotIn("observations", warning["facts"])

    async def test_room_reference_keeps_both_risks_in_one_verified_room(self):
        sensors = publish_badges(self, kitchen=50)
        await grant_rooms(self)
        for q in ("What are the risks in the kitchen?", "Why didn’t the kitchen get a boost?",
                  "Why didn't HI boost the kitchen?"):
            answer = await self.across(q)
            self.assertNotIn("Study", str(answer))
            self.assertIn("Kitchen", answer["answer"])
            self.assertIn("low risk", answer["answer"])
            if q.startswith("Why"):
                self.assertIn("can’t confirm whether it assessed", answer["answer"])
        async with self.turn(self.first, "Which rooms need attention?") as chat:
            cid = chat.conversation_id
            await self.call(home.DASHBOARD, instance=chat.llm_api)
        for room, humidity in (("study", "50"), ("kitchen", "96")):
            eid = f"sensor.example_{room}_humidity"
            self.hass.states.async_set(eid, humidity, dict(self.hass.states.get(eid).attributes))
        refresh_badges(self, sensors)
        reply = await self.question(self.first, home.DASHBOARD, "Why those rooms?", conversation_id=cid)
        self.assertIn("changed", reply["answer"])
        self.assertIn("Kitchen", reply["answer"])
        self.assertNotIn("Study", str(reply))
        study = await self.question(self.first, home.DASHBOARD, "What about the study?", conversation_id=cid)
        self.assertIn("Study", study["answer"])
        self.assertNotIn("Kitchen", str(study))
        self.assertEqual(study["facts"]["conditions"], ["mould", "condensation"])
        for q, kind in (("Mould?", "mould"), ("Condensation?", "condensation"), ("And muold?", "mould")):
            single = await self.question(self.first, home.DASHBOARD, q, conversation_id=cid)
            self.assertEqual(single["reason"], kind)
            self.assertEqual(single["facts"]["room"], "Study")
            self.assertNotIn("Kitchen", str(single))

    async def test_priority_change_interrupts_a_list_before_guidance_refresh(self):
        publish_badges(self)
        await grant_rooms(self)
        for route in (self.shared, self.person):
            for q in ("Which rooms need attention?", "What are the risks in the study?",
                      "Which rooms have mould risk and what is HI doing?"):
                ref = self.host.begin(route, question=q)
                self.assertIsNotNone(ref)
                self.hass.states.async_set(self.pins["co"], "on")
                self.assertEqual(self.host.deliver(route, ref), home.CHANGED)
                self.hass.states.async_set(self.pins["co"], "off")
                self.assertEqual(self.host.deliver(route, ref), home.DENIED)

    async def test_missing_pair_is_a_gap_only_within_readable_scope(self):
        publish_badges(self, kitchen=50)
        await grant_rooms(self)
        q = "Which rooms need attention?"
        eid = "sensor.example_study_temperature"
        self.hass.states.async_remove(eid)
        missing = await self.across(q)
        self.assertTrue(missing["facts"]["incomplete"])
        self.assertNotIn("Study", str(missing))
        permissions = type(self.reader.permissions)
        check = permissions.check_entity
        with patch.object(permissions, "check_entity",
                          lambda p, source, policy: source != eid and check(p, source, policy)):
            visible = await self.question(self.first, home.DASHBOARD, q)
            self.assertEqual(visible["facts"]["groups"], [])
            self.assertFalse(visible["facts"]["incomplete"])
            self.assertNotIn("Study", str(visible))
        self.registry.async_remove(eid)
        self.registry.async_get_or_create("sensor", "example", "new", suggested_object_id=eid.split(".")[1])
        self.hass.states.async_set(eid, "21", {"device_class": "temperature", "unit_of_measurement": "°C"})
        self.assertTrue((await self.across(q))["facts"]["incomplete"])

    async def test_room_scope_and_capability_cannot_override_the_requested_time_or_selection(self):
        publish_badges(self)
        await grant_rooms(self)
        for q in ("Which rooms need attention tomorrow?", "Which rooms had mould risk yesterday?",
                  "Which rooms need attention and turn on a fan?", "What are the risks in the library?",
                  "Can the fan dry the kitchen tomorrow?", "Turn the purifier on"):
            result = await self.question(self.first, home.DASHBOARD, q)
            self.assertNotIn("Study", str(result), q)
            self.assertNotIn("function", result.get("facts", {}), q)
        for hints in ({"layout": "standalone"}, {"selected": "humidity"}, {"revision": -1}):
            response = (await self.call(home.DASHBOARD, question="Which rooms need attention?", **hints)).data
            self.assertNotIn("evidence", response)
        no_control = self.entities["air_control_reason"]
        permissions = type(self.reader.permissions)
        check = permissions.check_entity
        with patch.object(permissions, "check_entity",
                          lambda p, src, policy: src != no_control and check(p, src, policy)):
            for q in ("Which rooms need attention and what is HI doing?", "Can the fan help?"):
                result = await self.question(self.first, home.DASHBOARD, q)
                self.assertEqual(result["status"], "denied", result)
                self.assertNotIn("facts", result)
            self.assertIn("Study", (await self.question(self.first, home.DASHBOARD,
                                                      "Which rooms need attention?"))["answer"])

    def room_response(self):
        home.Household.decide(self, "cooking", "zone", "zone1", "active", [
            ("why", "ventilation", "zone.humidity_delta", "observed"),
            ("notice", "safety", "alert.degraded_candidate_not_selected", "unmapped")])
        self.runtime["completed_control"].update(
            observed_alerts=("mould_risk",), evaluated_zones=1, visual_requested=False)

    async def test_first_reply_and_detail_keep_the_same_facts_on_all_routes(self):
        publish_badges(self, study=94, kitchen=68)
        await grant_rooms(self)
        self.room_response()
        requests = (
            "Which rooms need attention", "Which rooms have mould risk",
            "Where is there a condensation risk", "What are the risks in the kitchen",
            "Which rooms need attention and what is HI doing about it",
            "Which rooms have mould risk and what is HI doing about it",
            "Why didn’t HI boost the study", "Can the fan dry the room",
            "Does the purifier remove moisture", "Can an ioniser help", "Would a dehumidifier help",
        )
        with patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as calls:
            for request in requests:
                first = await self.across(request + "?")
                full = await self.across(request + " in detail?")
                self.assertEqual(first["status"], "answered", request)
                self.assertEqual(first["delivery"], "preserve")
                self.assertEqual({**first, "answer": full["answer"]}, full, request)
                self.assertLess(len(first["answer"].split()), len(full["answer"].split()), request)
                facts = first["facts"]
                if "decision" in facts:
                    self.assertIn("mould risk", first["answer"])
                    self.assertIn("at least one alert", first["answer"].lower())
                    self.assertIn("boost", first["answer"])
                    self.assertIn("Zone 1", full["answer"])
                    self.assertIn("house average", full["answer"])
                    self.assertEqual(facts["drying"], "unverified")
                if facts["focus"] == "equipment":
                    self.assertNotIn("Study", first["answer"])
                    self.assertNotIn("Kitchen", full["answer"])
                    self.assertNotIn("Zone 1", first["answer"])
                if facts["focus"] == "room_response" and not request.startswith("Why"):
                    self.assertLess(first["answer"].index("Study"), first["answer"].index("Zone 1"))
                    self.assertIn("which room prompted", first["answer"])
                for group in facts.get("observations", facts).get("groups", ()):
                    for name in group["rooms"]:
                        self.assertIn(name, first["answer"])
                    self.assertIn(group["risk"], first["answer"].lower())
                    self.assertIn(group["condition"], first["answer"])
            calls.assert_not_awaited()

    async def test_detail_follow_up_reads_current_scope_instead_of_repeating_the_opening(self):
        sensors = publish_badges(self, study=94, kitchen=68)
        await grant_rooms(self)
        self.room_response()
        for agent in (self.first, self.second):
            for q in ("Can the fan dry the room?", "Which rooms have mould risk and what is HI doing?"):
                async with self.turn(agent, q) as chat:
                    cid = chat.conversation_id
                    short = await self.call(home.DASHBOARD, instance=chat.llm_api)
                full = await self.question(agent, home.DASHBOARD, "Tell me more", conversation_id=cid)
                self.assertEqual(short.data["facts"], full["facts"])
                self.assertIn("Zone 1", full["answer"])
                self.assertGreater(len(full["answer"]), len(short.data["answer"]))
                if q.startswith("Which"):
                    self.assertIn("dew point", full["answer"])
                    self.assertNotIn("condensation", full["answer"])
                    protected = sensors["worst_mould"].entity_id
                else:
                    protected = self.entities["air_control_reason"]
                permissions = type(self.reader.permissions)
                check = permissions.check_entity
                with patch.object(permissions, "check_entity", lambda p, eid, policy:
                                  eid != protected and check(p, eid, policy)):
                    denied = await self.question(agent, home.DASHBOARD, "Tell me more", conversation_id=cid)
                    self.assertEqual(denied["status"], "denied")
                    self.assertNotIn("facts", denied)
                    self.assertNotIn("Kitchen", denied["answer"])

    async def test_original_control_warnings_lead_protected_replies_in_both_lengths(self):
        publish_badges(self, study=94, kitchen=68)
        await grant_rooms(self)
        for mode, family, variant, level, truth in (
            ("co_emergency", "co_emergency", "clearance_hold", "critical", "selected"),
            ("alert", "alert", "humidity_danger", "critical", "failed"),
            ("paused", "pause", "active", "hold", "blocked"),
            ("manual_override", "manual", "manual_override", "hold", "selected"),
            ("disabled", "disabled", "control_disabled", "hold", "selected"),
            ("global_gate", "gate", "presence_away", "hold", "blocked"),
            ("telemetry_unavailable", "telemetry", "required_unavailable", "degraded", "unavailable"),
            ("air_quality", "air_quality", "run_window_active", "active", "selected"),
            ("cooking", "zone", "zone1", "active", "failed"),
            ("bathroom", "zone", "zone2", "active", "blocked"),
            ("bathroom", "zone", "zone2", "active", "not_confirmed"),
        ):
            home.Household.decide(self, mode, family, variant, level,
                                  [("why", "ventilation", "control.test", truth)])
            control = self.host.ask(self.shared, home.CONTROL)
            self.assertEqual(control.status, "answered", mode)
            for q in ("Can the fan help?", "Which rooms need attention and what is HI doing in detail?"):
                result = await self.across(q)
                self.assertEqual(result["delivery"], "preserve")
                self.assertTrue(result["answer"].startswith(control.answer), (mode, result))
                if mode == "co_emergency":
                    self.assertEqual(result["answer"], control.answer)
        self.room_response()
        for alerts, visual in (
            (("mould_risk", "condensation_risk"), False),
            (("mould_risk", "humidity_danger"), False),
            (("mould_risk",), True),
        ):
            self.runtime["completed_control"].update(observed_alerts=alerts, visual_requested=visual)
            result = await self.across("Can the fan help?")
            if visual or "humidity_danger" in alerts:
                self.assertTrue(result["answer"].startswith(self.host.ask(self.shared, home.CONTROL).answer))
            for code in alerts:
                self.assertIn(code.replace("_", " "), result["answer"])
            if visual:
                self.assertIn("Delivery is unconfirmed", result["answer"])
            async with self.turn(self.first, "Can the fan help?") as chat:
                reply = await self.call(home.DASHBOARD, instance=chat.llm_api)
                writer = AsyncMock(return_value="It’s all sorted.")
                self.assertEqual(await test.assist.async_render_answer(reply, writer), result["answer"])
                writer.assert_not_awaited()

    async def test_changed_room_list_cannot_displace_a_new_priority_message(self):
        sensors = publish_badges(self, study=94, kitchen=50)
        await grant_rooms(self)
        q = "Which rooms need attention and what is HI doing?"
        for mode, family, variant, attention, rh in (
            ("paused", "pause", "active", "hold", "94"),
            ("alert", "alert", "humidity_danger", "critical", "50"),
        ):
            self.room_response()
            async with self.turn(self.first, q) as chat:
                cid = chat.conversation_id
                initial = await self.call(home.DASHBOARD, instance=chat.llm_api)
                self.assertEqual(initial.data["reason"], "room_response")
            eid = "sensor.example_kitchen_humidity"
            self.hass.states.async_set(eid, rh, dict(self.hass.states.get(eid).attributes))
            refresh_badges(self, sensors)
            home.Household.decide(self, mode, family, variant, attention,
                                  [("why", "system", "control.test", "selected")])
            self.runtime["completed_control"].update(
                observed_alerts=("humidity_danger",) if mode == "alert" else ())
            current = self.host.ask(self.shared, home.CONTROL)
            self.assertEqual(current.status, "answered")
            follow = await self.question(self.first, home.DASHBOARD, "Tell me more", conversation_id=cid)
            self.assertTrue(follow["answer"].startswith(current.answer), follow)
            self.assertIn("comparison has changed", follow["answer"])
            self.assertEqual("Kitchen" in follow["answer"], rh == "94")
            self.assertEqual(follow["delivery"], "preserve")

    async def test_equipment_keeps_air_quality_triggers_distinct_from_the_unmapped_alert(self):
        for trigger, source in (("pm25_high", "fine particles"), ("co2_high", "carbon dioxide"),
                                ("voc_bad", "volatile organic compounds"), ("iaq_bad", "air quality index")):
            home.Household.decide(self, "air_quality", "air_quality", "trigger_active", "active", [
                ("why", "ventilation", f"air_quality.{trigger}", "observed"),
                ("notice", "safety", "alert.degraded_candidate_not_selected", "unmapped")])
            self.runtime["completed_control"].update(observed_alerts=("mould_risk",), evaluated_aq=True)
            first = await self.across("Can the fan help?")
            detail = await self.across("In detail, can the fan help?")
            self.assertEqual(first["facts"], detail["facts"])
            for answer in (first, detail):
                self.assertIn(source, answer["answer"])
                self.assertIn("mould risk", answer["answer"])
                self.assertIn("at least one alert", answer["answer"])
                self.assertEqual(answer["delivery"], "preserve")
            self.assertIn("threshold", detail["answer"])
