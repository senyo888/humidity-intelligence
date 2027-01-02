"""Native HI household access with synthetic HA entries and disposable local certificates."""

import asyncio
import copy
import json
import socket
import ssl
import tempfile
import time
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import test_mcp_native as fixtures
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from homeassistant.auth.const import GROUP_ID_READ_ONLY


def contexts():
    def issue(label, parent=None):
        k = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label)])
        now = datetime.now(UTC)
        b = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(parent[0].subject if parent else name)
            .serial_number(x509.random_serial_number())
            .public_key(k.public_key())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.BasicConstraints(ca=not parent, path_length=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()), critical=False)
        )
        if parent:
            b = b.add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(parent[1].public_key()), False
            )
            b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(label)]), False)
        return b.sign(parent[1] if parent else k, hashes.SHA256()), k

    root = issue("offline")
    result = []
    with tempfile.TemporaryDirectory() as private:
        for name in ("host.invalid", "panel.invalid", "unpaired.invalid"):
            c, k = issue(name, root)
            ctx = ssl.SSLContext(
                ssl.PROTOCOL_TLS_SERVER if name == "host.invalid" else ssl.PROTOCOL_TLS_CLIENT
            )
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.load_verify_locations(cadata=root[0].public_bytes(serialization.Encoding.PEM).decode())
            p = Path(private) / "one.pem"
            p.write_bytes(
                k.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
                + c.public_bytes(serialization.Encoding.PEM)
            )
            ctx.load_cert_chain(p)
            result.append((ctx, c.fingerprint(hashes.SHA256())))
    return result


async def connect(server, client):
    a, b = socket.socketpair()
    a.setblocking(False)
    b.setblocking(False)
    loop = asyncio.get_running_loop()
    r = asyncio.StreamReader()
    p = asyncio.StreamReaderProtocol(r)
    (transport, _), (cr, cw) = await asyncio.gather(
        loop.connect_accepted_socket(lambda: p, a, ssl=server, ssl_handshake_timeout=3),
        asyncio.open_connection(
            sock=b, ssl=client, server_hostname="host.invalid", ssl_handshake_timeout=3
        ),
    )
    return r, asyncio.StreamWriter(transport, p, r, loop), cr, cw


async def shutdown(pair):
    for writer in pair[1::2]:
        writer.close()
    await asyncio.gather(*(w.wait_closed() for w in pair[1::2]), return_exceptions=True)


native = import_module(fixtures.PACKAGE + ".household")
publications = import_module(fixtures.PACKAGE + ".household_publications")
model = import_module(fixtures.PACKAGE + ".outdoor.model")
Room, evaluate = model.Room, model.evaluate
WindowResponse = import_module(fixtures.PACKAGE + ".outdoor.response").WindowResponse
ReasonLine, ReasonFacts, build_display_reason = (
    fixtures.reason.ReasonLine,
    fixtures.reason.ReasonFacts,
    fixtures.reason.build_display_reason,
)
DOMAIN, NATIVE, AIRING_ADVICE_PAUSED = (
    publications.DOMAIN,
    publications.NATIVE,
    publications.AIRING_ADVICE_PAUSED,
)
TOPIC, DENIED, CHANGED, GAP, EXPIRED = (
    publications.TOPIC,
    native.DENIED,
    native.CHANGED,
    publications.GAP,
    native.EXPIRED,
)
(
    MOVEMENT,
    CONTROL,
    HUMIDIFY,
    MONITOR,
    _,
) = fixtures.api.QUESTIONS
DASHBOARD = native.DASHBOARD
TOPICS = (TOPIC, CONTROL, MOVEMENT, HUMIDIFY, MONITOR)
QUESTIONS = {
    TOPIC: "Why should I open the windows?",
    CONTROL: "Why is the fan running?",
    MOVEMENT: "Has the Stability Score changed?",
    HUMIDIFY: "Is humidification needed?",
    MONITOR: "Are the outputs reporting?",
}
CASES = [
    ([(18, 65)], (4, 65), 1, "cold"),
    ([(21, 65)], (22, 82), 1, "worsen_raise"),
    ([(21, 65)], (19, 40), 1, "help_lower"),
    ([(21, 24)], (20, 51), 1, "help_raise"),
    ([(21, 65)], (19, 40), 86400, "stale_input"),
]
TLS = contexts()


class HouseholdFixture(fixtures.NativeFixture):
    async def configure(self, enabled=True, choices=None):
        form = fixtures.flow.HumidityIntelligenceOptionsFlow(self.entry)
        form.hass = self.hass
        initial = await form.async_step_options_household()
        data = {"household_answers": enabled}
        if choices is not None:
            data["household_connections"] = choices
        await form.async_step_options_household(initial["data_schema"](data))
        saved = (await form.async_step_options_done())["data"]
        with patch.object(self.hass.config_entries, "async_reload", new_callable=AsyncMock) as reload:
            self.hass.config_entries.async_update_entry(self.entry, options=saved)
            await fixtures.hi._async_options_updated(self.hass, self.entry)
            reload.assert_not_awaited()
        return saved

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.auth = self.hass.auth
        self.pins = {}
        for k, (dom, suff) in NATIVE.items():
            rec = self.registry.async_get_or_create(
                dom, DOMAIN, f"hi_{self.entry.entry_id}_{suff}", config_entry=self.entry
            )
            self.pins[k] = rec.entity_id

        assert native.get_household(self.hass, self.entry.entry_id) is None
        await self.configure()
        self.host = native.get_household(self.hass, self.entry.entry_id)
        self.addCleanup(fixtures.hi._stop_household, self.runtime)
        self.reader_token = await self.token(self.reader)
        self.person = self.host.resident(
            self.server, lambda: self.auth.async_validate_access_token(self.reader_token), local_only=True
        )
        self.wire = await self.link()
        self.shared = self.host.offer(self.server, self.wire[1], local_only=True)
        assert not self.host.discover(self.shared)
        choices = self.host.connections()
        assert len(choices) == 1 and TLS[1][1].hex() in next(iter(choices.values()))
        await self.configure(choices=list(choices))
        assert set(self.host.discover(self.shared)) == set(TOPICS) | {DASHBOARD}
        self.publish_house(*CASES[2][:3])
        self.sync_control()

    def sync_control(self):
        reason = self.runtime["runtime_display_reason"]
        self.runtime["completed_control"].update(
            reason=reason, mode=self.runtime["runtime_mode"], lanes=self.lanes
        )
        self.set(
            "air_control_reason", "Private example", display_reason=reason, humidifier_status=self.lanes
        )
        self.set("air_control_mode", self.runtime["runtime_mode"])

    async def link(self, i=1):
        pair = await connect(TLS[0][0], TLS[i][0])
        self.addAsyncCleanup(shutdown, pair)
        return pair

    async def token(self, user):
        refresh = await self.auth.async_create_refresh_token(user, client_id="http://localhost/")
        return self.auth.async_create_access_token(refresh)

    def publish_house(self, inside, outside, age=1, gate=None, opened=False, paused=False,
                      *, representative=True, temperature_target=True, ages=None, locations=None, report_clock=None,
                      unmapped_group=None):
        # Fixture setup only. No state writes occur in the adapter.
        paused = paused or gate == "user_paused"
        if paused != self.entry.data.get(AIRING_ADVICE_PAUSED, False):
            self.hass.config_entries.async_update_entry(self.entry, data={AIRING_ADVICE_PAUSED: paused})
        lines = [ReasonLine("why", "system", "normal.no_higher_priority_lane", "selected", "Monitoring")]
        if gate == "alert":
            lines.append(
                ReasonLine(
                    "notice",
                    "safety",
                    "alert.degraded_candidate_not_selected",
                    "unmapped",
                    "Private notice",
                )
            )
        reason = build_display_reason(
            ReasonFacts(
                "normal",
                "monitoring_with_degraded_alert" if gate == "alert" else "monitoring",
                "degraded" if gate == "alert" else "neutral",
                "Private",
                tuple(lines),
            )
        )
        for k, state in dict(
            mode="normal",
            manual="off",
            enabled="off" if gate == "priority" else "on",
            pause="idle",
            co="on" if gate == "co" else "off",
        ).items():
            self.hass.states.async_set(self.pins[k], state)
        self.hass.states.async_set(self.pins["reason"], "Private", {"display_reason": reason})
        self.runtime.update(
            runtime_mode="normal",
            runtime_display_reason=reason,
            automation_engine=NS(guidance_decision_status=lambda: "current"),
        )
        now = time.time()
        vals = dict(ot=outside[0], oh=outside[1])
        rooms = {}
        for i, (t, h) in enumerate(inside):
            key = str(i)
            vals[key + "t"] = t
            vals[key + "h"] = h
            rooms[key] = Room(
                "Private room " + key,
                key,
                channels={"temperature": {key + "t"}, "humidity": {key + "h"}},
                name="Private",
                combined=key == unmapped_group,
                mapping_issue=key == unmapped_group,
            )

        def sample(k):
            temp = k.endswith("t")
            if vals[k] is None:
                return None
            elapsed = (ages or {}).get(k, age if k == "ot" else 1)
            return NS(
                state=str(vals[k]),
                attributes=dict(
                    unit_of_measurement="°C" if temp else "%",
                    device_class="temperature" if temp else "humidity",
                    sampled_at=now - elapsed if elapsed is not None else None,
                    sample_exposure=(locations or {}).get(k, k[0]),
                ),
            )

        contacts = (
            [dict(position="open_confirmed", kind="window", name="Private opening")] if opened else []
        )
        samples = {}
        a, deadline = evaluate(
            rooms,
            set(),
            ("ot", "oh"),
            representative,
            sample,
            now,
            profile=NS(low=40, high=55, label="Private"),
            temperature_band=[19, 24] if temperature_target else None,
            gate=gate,
            report_clock=report_clock,
            response_samples=samples,
            room_openings={"0": contacts},
        )
        a.update(schema=1, entry=self.host.publications.binding, airing_advice_paused=paused)
        for r in a["rooms"]:
            r["openings"] = contacts
        WindowResponse().update(a, samples, now)
        self.place(a, min(now + 60, deadline) if deadline else now + 60)
        self.runtime["guidance_overshoot"] = (
            self.runtime["guidance_publication"],
            {k: v.overshoot for k, v in samples.items()},
        )
        return a

    def place(self, a, expiry=None):
        self.set("ventilation_guidance", a["status"], **a)
        self.runtime["guidance_publication"] = (
            expiry or time.time() + 60,
            self.hass.states.get(self.entities["ventilation_guidance"]),
        )

    def ask(self, key, topic=TOPIC):
        return self.host.deliver(key, self.host.begin(key, topic))

    def score(self, values, seconds=83, *, warning=False, partial=False, age=1):
        state = {}
        now = datetime.now(UTC) - timedelta(seconds=age)
        for i, value in enumerate(values):
            reasons = ["current_co_warning"] if warning else []

            def calculate(*args, **kwargs):
                return dict(
                    schema=3,
                    availability="available",
                    score={
                        "display_score": value,
                        "display_classification": "Poor",
                        "window_score": value,
                        "score_status": "available",
                    },
                    penalties=dict(
                        coverage_penalty_points=0,
                        drift_unavailable_penalty_points=0,
                        air_quality_evidence_penalty_points=0,
                    ),
                    window={},
                    environmental_evidence="partial" if partial else "complete",
                    presentation=dict(evidence_status="partial" if partial else "complete", tone="poor"),
                    caps=dict(
                        cap_condition_active=warning,
                        classification_cap_reasons=reasons,
                        score_cap_applied=False,
                        score_cap_ceiling=54 if warning else None,
                    ),
                )

            with patch.object(fixtures.stability, "_calculate_stability_payload", side_effect=calculate):
                payload = fixtures.stability.publish_stability_score(
                    state, observed_at=now - timedelta(seconds=seconds * (len(values) - i - 1))
                )
        self.runtime["stability_published"] = state["stability_published"]
        self.set("diagnostics", "ok", stability_score=payload)


class Household(HouseholdFixture):
    async def test_window_reasons(self):
        for indoor, out, age, expected in CASES:
            a = self.publish_house(indoor, out, age)
            answer = asdict(self.host.ask(self.shared, question=QUESTIONS[TOPIC]))
            direct = asdict(self.host.ask(self.person, question="Why is HI recommending ventilation?"))
            assert answer == direct
            assert answer["reason"] == expected, (answer, a["status"], a["cause"])
            assert answer["status"] == ("unavailable" if age > 60 else "answered")
            if answer["status"] == "answered":
                assert set(answer) == {"status", "reason", "answer", "facts"}
                facts = answer["facts"]
                assert sum(facts["room_counts"].values()) == len(indoor)
                assert sum(g["count"] for g in facts["comparisons"]) == len(indoor)
                assert all("rooms" not in g for g in facts["comparisons"])
            else:
                assert set(answer) == {"status", "reason", "answer"}
            if expected.startswith("help"):
                assert "air quality" in answer["answer"] and "rain" in answer["answer"]
            self.assert_private(answer)

    async def test_conditional_without_temperature_band_keeps_precautions(self):
        published = self.publish_house([(21, 65)], (21, 40), temperature_target=False)
        assert published["rooms"][0]["status"] == "conditional"
        reply = self.ask(self.shared)
        assert reply.status == "answered" and "rain" in reply.answer
        assert "temperature target" not in reply.answer
        dashboard = await self.call(DASHBOARD, selected="logo", question="Why now?")
        assert dashboard.data["answer"] == reply.answer
        mcp = (await self.call(TOPIC)).data
        assert mcp["window_details"]["comparisons"][0]["advice"] == "conditional"

    async def test_colour_sample_question_reports_progress_without_assuming_colour(self):
        self.score([40])
        p = self.runtime["stability_published"]
        p.update(availability="insufficient_coverage", movement={"status": "unavailable"},
                 score={"display_score": None, "suppression_reason": "coverage_below_threshold"},
                 window={"valid_samples": 301, "minimum_valid_samples": 303})
        p.pop("reading", None)
        self.set("diagnostics", "ok", stability_score=p)
        for route in (self.shared, self.person):
            reply = self.host.ask(route, question="How many samples are left for the amber Stability Score?")
            assert reply.status == "unavailable" and "verify the colour" in reply.answer
            assert "2 more valid samples" in reply.answer
            assert self.host.discover(route)

    async def test_missing_temperature_target_keeps_qualified_comparison(self):
        self.publish_house([(18, 65)], (4, 65), temperature_target=False)
        answer = self.host.ask(self.shared, question=QUESTIONS[TOPIC])
        assert answer.reason == "uncertain"
        assert "temperature target" in answer.answer
        comparison, = answer.facts["comparisons"]
        assert comparison["advice"] == "uncertain"
        assert "temperature target" in comparison["explanation"]

    async def test_hot_outdoor_hold_preserves_saturation_caution(self):
        published = self.publish_house([(27, 24)], (35, 92))
        self.assertIn("saturation_note", published["rooms"][0])
        answer = self.host.ask(self.shared, question=QUESTIONS[TOPIC])
        assert answer.reason == "hot"
        assert "condensation risk" in answer.answer

    async def test_window_coverage_is_independent_of_reading_quality(self):
        def answer():
            data = asdict(self.host.ask(self.shared, question=QUESTIONS[TOPIC]))
            assert data == asdict(self.host.ask(self.person, question=QUESTIONS[TOPIC]))
            self.assert_private(data)
            return data

        rooms = [(21, 65)] * 9
        published = self.publish_house(rooms, (19, 40), representative=False)
        assert published["qualified_rooms"] == 9 and not published["whole_house_qualified"]
        only = answer()
        assert only["status"] == "unavailable" and only["reason"] == "outdoor_unconfirmed"
        assert "outdoor readings" in only["answer"] and "every room" in only["answer"]

        # Same readings, different confirmation. An old or absent flag must not
        # cause a client to guess a setting from counts or private display text.
        published["reason"] = "Private: Confirm outdoor coverage"
        for marker in (None, "true", 1, False):
            row = dict(published)
            if marker is None:
                del row["outdoor_coverage_unconfirmed"]
            else:
                row["outdoor_coverage_unconfirmed"] = marker
            self.place(row)
            assert answer()["reason"] == "coverage"
        self.publish_house(rooms, (19, 40), representative=True)
        assert answer()["reason"] == "help_lower"

        for age, outside, reason in ((86400, (19, 40), "stale_input"), (1, (None, 40), "unavailable")):
            self.publish_house(rooms, outside, age, representative=False)
            both = answer()
            assert both["status"] == "unavailable" and both["reason"] == reason
            assert "outdoor readings" in both["answer"]
            self.publish_house(rooms, outside, age)
            assert "outdoor readings" not in answer()["answer"]

    async def test_reading_gaps_never_replay_advice_or_source_text(self):
        row = self.publish_house([(21, 65)], (None, 40), representative=False)
        for cause in ("invalid", "alignment", "metadata", "identity", "mapping"):
            self.place(dict(row, cause=cause, timing_basis="value_change",
                            reason="Private label: open the windows now"))
            denied_advice = self.ask(self.person)
            assert denied_advice.status == "unavailable" and denied_advice.reason == cause
            assert "outdoor readings" in denied_advice.answer
            assert "open the windows now" not in denied_advice.answer
            self.assert_private(asdict(denied_advice))
        self.place(dict(row, cause="unrecognised"))
        assert self.ask(self.person) == GAP

    def assert_private(self, reply):
        s = json.dumps(reply).casefold()
        for forbidden in (
            "private",
            "sensor.",
            "level1",
            "room 0",
            "configured_rooms",
            "open_confirmed",
            "contact",
            "closed",
            "occupancy",
            "presence",
            "administrator",
            self.entry.entry_id,
            self.reader.id,
            "hi_explain_",
        ):
            assert forbidden not in s

    async def test_window_mixed(self):
        # Different directions within the same verdict, different reasons within
        # adverse, and mixed verdicts, using the evaluator rather than authored copy.
        for rooms, air, expected in [
            ([(21, 65), (21, 24)], (21, 45), "different_reasons"),
            ([(18, 65), (21, 24)], (4, 65), "different_reasons"),
            ([(21, 65), (21, 24)], (21, 15), "mixed"),
        ]:
            a = self.publish_house(rooms, air)
            r = self.ask(self.shared)
            assert r.reason == expected
            assert "raise" not in r.answer and "lower" not in r.answer
            if any(x["status"] == "conditional" for x in a["rooms"]):
                assert "rain" in r.answer
        a = self.publish_house([(21, 65)], (22, 82), opened=True)
        assert a["rooms"][0]["window_action"] == "consider_closing"
        restricted = self.ask(self.shared)
        assert restricted.reason == "worsen_raise" and "holding off" in restricted.answer
        self.assert_private(asdict(restricted))
        a = self.publish_house([(21, 65)], (22, 82))
        assert self.ask(self.shared) == restricted

    async def test_window_priorities(self):
        for gate, paused, code in (
            ("co", True, "co"),
            ("alert", False, "moisture_alert"),
            ("user_paused", True, "paused"),
            ("priority", False, "hold"),
        ):
            a = self.publish_house([(21, 65)], (19, 40), 86400, gate, paused=paused)
            assert not a["whole_house_qualified"]
            r = self.ask(self.shared)
            assert r == self.ask(self.person)
            assert r.status == "answered" and r.reason == code, (r, gate)
            if gate == "co":
                assert (
                    "Follow the CO alert" in r.answer
                    and "paused" in r.answer
                    and "current alarm" in r.answer
                )
            assert "towards target" not in r.answer
            self.assert_private(asdict(r))
        self.publish_house([(21, 65)], (None, 40))
        missing = self.ask(self.shared)
        assert missing.status == "unavailable" and "reading is unavailable" in missing.answer
        assert missing == self.ask(self.person)
        self.assert_private(asdict(missing))

    async def test_window_qualifications(self):
        for indoor, air, reason, terms in (
            ((21, 65), (19, 40), "help_lower", ["past the target"]),
            ((21, 24), (21, 71), "help_raise", ["past the target"]),
            ((19, 65), (18, 45), "help_lower", ["cool further"]),
            ((24, 25), (25, 45), "help_raise", ["warm further"]),
            ((21, 50), (21, 80), "leave_range", ["in range", "outside the target"]),
            ((21, 45), (21, 45), "steady", ["in the target range"]),
            ((21, 24), (20, 51), "help_raise", []),
        ):
            self.publish_house([indoor], air)
            reply = self.ask(self.person)
            assert reply == self.ask(self.shared)
            assert reply.reason == reason, (reply, indoor, air)
            for term in terms:
                assert term in reply.answer
            if not terms:
                assert "past the target" not in reply.answer
        a = self.publish_house([(19.3, 65)], (14, 40), opened=True)
        assert a["rooms"][0]["airing_note"] == "Watch room temperature"
        r = self.ask(self.shared)
        assert r.status == "answered" and "Watch the room temperature" in r.answer
        self.assert_private(asdict(r))
        self.publish_house([(21, 24)], (20, 51))
        # A previous snapshot's no-overshoot evidence must not suppress a new warning.
        saved = self.runtime["guidance_overshoot"]
        self.publish_house(*CASES[2][:3])
        self.runtime["guidance_overshoot"] = saved
        assert "past the target" in self.ask(self.shared).answer

    async def test_window_contradictions(self):
        for change in (
            {"direction": "higher"},
            {"humidity_position": None},
            {"humidity_position": "low"},
            {"temperature_hold": "cold"},
            {"window_action": "consider_closing"},
        ):
            a = self.publish_house(*CASES[2][:3])
            a["rooms"][0].update(change)
            self.place(a)
            assert self.ask(self.shared) == GAP, change
        for gate in ("co", "alert", "priority"):
            a = self.publish_house(*CASES[2][:3])
            ref = self.host.begin(self.shared, TOPIC)
            self.publish_house([(21, 65)], (19, 40), gate=gate)
            self.place({**a, "cause": gate})
            assert self.host.deliver(self.shared, ref) == CHANGED
            assert self.ask(self.shared) == self.ask(self.person) == GAP

    async def both(self, topic):
        reply = asdict(self.host.ask(self.shared, question=QUESTIONS[topic]))
        personal = self.ask(self.person, topic)
        assert reply == asdict(personal), (reply, personal)
        self.assert_private(reply)
        assert not {
            "entity_id",
            "name",
            "published_at",
            "user_id",
            "recorded_seconds",
            "score",
            "level1",
            "level2",
            "output_ids",
            "configured",
            "affected",
            "records",
            "mapped",
            "reporting",
        } & set(reply.get("facts", {}))
        return reply

    def decide(self, mode, family, variant, attention, lines):
        structured = build_display_reason(
            ReasonFacts(
                family,
                variant,
                attention,
                "Private secret",
                tuple(ReasonLine(*line, "Private example") for line in lines),
            )
        )
        self.runtime.update(runtime_mode=mode, runtime_display_reason=structured)
        self.sync_control()

    async def test_household_access_matrix(self):
        expected = {
            "ventilation_guidance": {TOPIC},
            "air_control_reason": {CONTROL, HUMIDIFY},
            "air_control_mode": {CONTROL},
            "diagnostics": {MOVEMENT, HUMIDIFY},
            "output_status": {MONITOR},
            "humidifier.shared": {HUMIDIFY},
        }
        before = {q: await self.both(q) for q in TOPICS}
        assert [r["status"] for r in before.values()] == [
            "answered",
            "answered",
            "unavailable",
            "answered",
            "answered",
        ]
        permissions = type(self.reader.permissions)
        original = permissions.check_entity
        for suffix, affected in expected.items():
            protected = self.entities.get(suffix, suffix)
            for q in TOPICS:
                ref = self.host.begin(self.person, q)
                with patch.object(
                    permissions,
                    "check_entity",
                    lambda p, eid, policy: eid != protected and original(p, eid, policy),
                ):
                    prediction = asdict(DENIED) if q in affected else before[q]
                    assert asdict(self.host.deliver(self.person, ref)) == prediction, (suffix, q)
                    assert asdict(self.ask(self.person, q)) == prediction
                    assert asdict(self.host.ask(self.shared, question=QUESTIONS[q])) == before[q]
                assert self.host.deliver(self.person, ref) == DENIED
        # Denial must not reveal whether source evidence exists.
        await self.auth.async_update_user(self.reader, group_ids=[])
        with patch.object(publications, "_published", side_effect=AssertionError) as published:
            for q in TOPICS:
                assert self.ask(self.person, q) == DENIED
            published.assert_not_called()

    async def test_household_private_holds(self):
        # Use distinct line shapes, truth codes, and attentions as HI does.
        results = []
        for variant, truth in (
            ("time_outside_window", "observed"),
            ("presence_away", "observed"),
            ("presence_unavailable", "unavailable"),
        ):
            self.decide(
                "global_gate",
                "gate",
                variant,
                "degraded" if truth == "unavailable" else "hold",
                [
                    ("why", "system", "gate." + variant, truth),
                    ("action", "ventilation", "gate.no_output_change", "blocked"),
                ],
            )
            combined = [await self.both(q) for q in (CONTROL, HUMIDIFY, MONITOR, MOVEMENT)]
            assert combined[0]["reason"] == "automatic_hold"
            assert combined[1]["facts"]["demand"] == "unknown"
            assert not any(
                x in json.dumps(combined).lower()
                for x in ("presence", "occupancy", "away", "schedule", "time_outside")
            )
            results.append(combined)
        assert results[0] == results[1] == results[2]

    async def test_household_decisions(self):
        for mode, family, variant, expected in (
            ("air_quality", "air_quality", "trigger_active", "air_quality"),
            ("cooking", "zone", "zone1", "zone"),
            ("bathroom", "zone", "zone2", "zone"),
            ("alert", "alert", "mould_risk", "moisture_alert"),
            ("co_emergency", "co_emergency", "clearance_unavailable", "co_emergency"),
        ):
            self.decide(
                mode,
                family,
                variant,
                "critical" if mode in {"co_emergency", "alert"} else "active",
                [
                    ("why", "system", "control.test", "selected"),
                    ("action", "ventilation", "response.failed", "failed"),
                    ("notice", "humidifier", "humidification.blocked", "blocked"),
                ],
            )
            r = await self.both(CONTROL)
            assert r["facts"]["family"] == expected
            assert "failed" in r["answer"] and "blocked" in r["answer"]
            assert "cannot confirm" in r["answer"]
            if mode == "co_emergency":
                assert "Follow the CO alert" in r["answer"] and "clearance" in r["answer"]
        self.publish()
        r = await self.both(CONTROL)
        assert r["facts"]["unmatched_alert"] and "alert" in r["answer"]
        assert "could not match" in r["answer"] and any(
            x["category"] == "unmapped" for x in r["facts"]["limits"]
        )

    async def test_household_score_movement(self):
        r = await self.both(MOVEMENT)
        assert r["status"] == "unavailable" and "points" not in r["answer"]
        self.score([40])
        r = await self.both(MOVEMENT)
        assert r["reason"] == "baseline" and "points" not in r["answer"]
        self.score([40, 45, 43], warning=True, partial=True)
        r = await self.both(MOVEMENT)
        assert r["facts"]["net_points"] == 3 and r["facts"]["latest_points"] == -2
        assert r["answer"].startswith("HI recorded a carbon monoxide")
        assert all(
            s in r["answer"]
            for s in ("current alarm", "partial", "2 minutes and 46 seconds", "up 3", "down 2")
        ), r
        self.score([40, 42, 41, 44, 44, 46, 49, 48], 600)
        r = await self.both(MOVEMENT)
        assert r["facts"]["reference_advanced"] and "later reading" in r["answer"]
        assert r["facts"]["net_points"] == 6 and r["facts"]["latest_points"] == -1
        self.score([42, 42])
        r = await self.both(MOVEMENT)
        assert r["facts"]["net_points"] == r["facts"]["latest_points"] == 0
        self.score([43, 49], age=9999)
        assert (await self.both(MOVEMENT))["reason"] == "expired"

    async def test_humidity_speed_loss_leaves_household_and_mcp_humidifier_evidence_intact(self):
        module = import_module(fixtures.PACKAGE + ".automations.engine")
        rh, fan = "sensor.example_rh", "fan.example"
        self.hass.states.async_set(rh, "71", {"unit_of_measurement": "%"})
        self.hass.states.async_set(fan, "on", {"percentage": 100})
        cfg = dict(
            target_profile="winter", telemetry=[dict(sensor_type="humidity", entity_id=rh,
                                                    room="Example", level="level2")],
            zones={"zone2": dict(enabled=True, level="level2", rooms=["Example"], outputs=[fan],
                                 triggers=["humidity_high"], thresholds={"humidity_high": 2},
                                 output_level=66, boost_output_level=100)},
        )
        engine = module.HIAutomationEngine(self.hass, NS(entry_id=self.entry.entry_id, data=cfg, options={}))
        self.addAsyncCleanup(engine.async_stop)
        # Use the fixture's real registered humidifier and reader permissions.
        # Seed only the outstanding ventilation selection, without reconciling it.
        self.decide("alert", "alert", "humidity_danger", "critical", [
            ("why", "ventilation", "alert.measurement_at_or_above_threshold", "observed"),
            ("action", "ventilation", "alert.output_level_selected", "selected"),
        ])
        details = engine._inferred_alert_details([])
        engine._track_humidity_response((engine._select_alert_detail(details),))
        cycle = self.runtime["completed_control"]
        stamps = cycle["started"], cycle["finished"], cycle["expires"]
        lanes = cycle["lanes"]
        before = await self.both(HUMIDIFY)
        mcp = (await self.call(HUMIDIFY)).data
        self.assertEqual(before["status"], "answered")
        self.assertIn("lanes", mcp)
        calls = []

        def capture(call):
            calls.append((call.service, call.data["entity_id"], call.data.get("percentage")))

        for service in ("turn_on", "set_percentage", "set_preset_mode"):
            self.hass.services.async_register("fan", service, fixtures.core.callback(capture))
        old = self.hass.states.get(fan)
        self.hass.states.async_set(fan, "on", {"percentage": 66})
        with patch.object(module, "_HUMIDITY_DROP_DELAY", 0):
            await engine._handle_ventilation_change(fan, old, self.hass.states.get(fan))
            await asyncio.wait_for(engine._humidity_recheck_task, 2)
        await self.hass.async_block_till_done()
        self.assertEqual(calls, [("set_percentage", fan, 100)])
        self.assertIs(self.runtime["completed_control"], cycle)
        self.assertIs(cycle["lanes"], lanes)
        self.assertEqual((cycle["started"], cycle["finished"], cycle["expires"]), stamps)
        self.assertEqual(await self.both(HUMIDIFY), before)
        self.assertEqual((await self.call(HUMIDIFY)).data, mcp)

    async def test_household_humidifier_shared_output(self):
        initial = await self.both(HUMIDIFY)
        assert initial["facts"]["demand"] == "mixed"
        assert initial["facts"]["attempt"] == "unconfirmed" and initial["facts"]["observation"] == "off"
        assert "isolation" in initial["answer"] and initial["answer"].count("reported off") == 1
        self.lanes["lanes"]["level2"]["environmental_state"] = "unknown"
        self.output.update(last_dispatch_utc=self.now.isoformat(), dispatch_result="exception")
        self.sync_control()
        r = await self.both(HUMIDIFY)
        assert r["facts"]["demand"] == "present" and r["facts"]["partial"]
        assert r["facts"]["attempt_error"] and r["facts"]["attempt"] == "turn_on"
        assert all(
            s in r["answer"]
            for s in (
                "more humidity",
                "missing",
                "switch on",
                "error",
                "reported off",
                "cannot confirm mist",
            )
        )
        self.lanes["lanes"]["level1"]["demand"] = "inactive"
        self.sync_control()
        assert (await self.both(HUMIDIFY))["facts"]["demand"] == "unknown"
        self.lanes["lanes"]["level2"]["environmental_state"] = "inactive"
        self.output.update(
            observed="unknown", dispatch_result="dispatched_unconfirmed", last_command_intent="turn_off"
        )
        self.sync_control()
        result = await self.both(HUMIDIFY)
        assert result["facts"]["demand"] == "absent" and result["facts"]["observation_incomplete"]
        assert result["facts"]["attempt"] == "turn_off"

    async def test_household_monitoring(self):
        r = await self.both(MONITOR)
        assert r["facts"]["coverage"] == "complete" and r["facts"]["pending"]
        assert set(r["facts"]["attention"]) == {"maintenance", "problem"}
        assert "filter" not in r["answer"] and "waiting" in r["answer"]
        self.monitor["attention"] = []
        self.monitor["counts"].update(conditions=0, affected=0, reporting=0)
        self.monitor["records"][0].update(reporting_count=0, observation_pending=False)
        self.monitor["coverage"]["state"] = "incomplete"
        self.monitor["discovery"].update(setup_count=1, lost_count=1)
        self.set(
            "output_status",
            "attention",
            source="home_assistant",
            payload=self.monitor,
            counts=self.monitor["counts"],
        )
        r = await self.both(MONITOR)
        assert r["facts"]["coverage"] == "incomplete" and r["facts"]["pending"] is False
        assert set(r["facts"]["attention"]) == {"reporting", "setup"}
        assert "cannot confirm" in r["answer"]
        self.runtime["output_observer"].active = False
        assert (await self.both(MONITOR))["status"] == "unavailable"

    async def test_household_no_effects(self):
        original = (dict(self.entry.data), dict(self.entry.options), dict(self.server.data))
        score = copy.deepcopy(self.runtime["stability_published"])
        decision = copy.deepcopy(self.runtime["completed_control"])
        with (
            patch.object(type(self.hass.services), "async_call", new_callable=AsyncMock) as calls,
            patch.object(type(self.hass.states), "async_set", side_effect=AssertionError) as writes,
            patch.object(
                type(self.hass.config_entries), "async_update_entry", side_effect=AssertionError
            ) as edits,
        ):
            for topic in TOPICS:
                r = await self.both(topic)
                assert r["reason"] != "insufficient"
            calls.assert_not_awaited()
            writes.assert_not_called()
            edits.assert_not_called()
        assert original == (dict(self.entry.data), dict(self.entry.options), dict(self.server.data))
        assert (
            self.runtime["stability_published"] == score and self.runtime["completed_control"] == decision
        )

    async def test_household_supersession_and_emergency(self):
        for topic in TOPICS:
            ref = self.host.begin(self.shared, topic)
            self.hass.states.async_set(self.pins["co"], "on")
            assert self.host.deliver(self.shared, ref) == CHANGED, topic
            self.hass.states.async_set(self.pins["co"], "off")
            assert self.host.deliver(self.shared, ref) == DENIED
        for topic in (CONTROL, MOVEMENT, HUMIDIFY, MONITOR):
            ref = self.host.begin(self.person, topic)
            suffix = fixtures.api.QUESTIONS[topic].sources[0]
            row = self.hass.states.get(self.entities[suffix])
            self.hass.states.async_set(
                self.entities[suffix], row.state, dict(row.attributes), force_update=True
            )
            assert self.host.deliver(self.person, ref) == CHANGED, topic
        self.runtime["completed_control"]["expires"] = 0
        assert (await self.both(CONTROL))["reason"] == "expired"
        assert (await self.both(HUMIDIFY))["reason"] == "expired"

    async def test_household_unmapped_and_idle(self):
        self.output.update(observed="on", reconciliation="platform_idle", configured_owners=["level1"])
        lanes = self.lanes["lanes"]
        lanes["level1"].update(reconciliation="platform_idle")
        lanes["level2"].update(output_count=0, failure_category="no_outputs", reconciliation="degraded")
        self.sync_control()
        r = await self.both(HUMIDIFY)
        assert r["facts"]["demand"] == "present" and r["facts"]["partial"]
        assert "idle" in r["answer"] and "platform_idle" in r["facts"]["limitations"]
        assert "missing_mapping" in r["facts"]["limitations"]
        assert "no request elsewhere" not in r["answer"]
        lanes["level1"]["demand"] = "inactive"
        self.sync_control()
        r = await self.both(HUMIDIFY)
        assert r["facts"]["demand"] == "unknown" and r["facts"]["partial"]
        guide = (await self.call(DASHBOARD, selected="humidifier", question="Why now?")).data
        assert "no mapped output" in guide["answer"]
        assert guide["evidence"]["lanes"]["level2"]["demand"] == "not_established"
        # The direct tool and the dashboard use the same demand evidence.
        assert (await self.call(HUMIDIFY)).data["lanes"]["level2"]["demand"] == "not_established"

    async def test_household_co_reading_uncertainty_does_not_describe_the_response(self):
        for evidence in ("observed", "not_confirmed"):
            for code, state in (("co.output_level_selected", "selected"),
                                ("co.output_isolated", "blocked"), ("co.output_unmapped", "unmapped")):
                self.decide("co_emergency", "co_emergency", "threshold_active", "critical", [
                    ("why", "safety", "co.reading_above_threshold", evidence),
                    ("action", "safety", code, state),
                ])
                result = await self.both(CONTROL)
                text = result["answer"]
                self.assertIn("Follow the CO alert", text)
                self.assertIn("not a current alarm check", text)
                self.assertEqual("restored or assumed" in text, evidence == "not_confirmed")
                self.assertEqual("recorded threshold was reached" in text, evidence == "observed")
                self.assertNotIn("safety response was unconfirmed", text)
                self.assertEqual(result["facts"]["emergency_response_selected"], state == "selected")
                self.assertEqual("safety response was blocked" in text, state == "blocked")
                self.assertEqual("could not match" in text, state == "unmapped")

    async def test_household_clearance_vs_selected(self):
        self.decide(
            "co_emergency",
            "co_emergency",
            "clearance_unavailable",
            "critical",
            [
                ("why", "safety", "co.clearance_unavailable", "unavailable"),
                ("action", "safety", "co.output_level_selected", "selected"),
            ],
        )
        r = await self.both(CONTROL)
        for route in (self.shared, self.person):
            control = self.host.ask(route, DASHBOARD, selected="control", question="Why is it red now?")
            assert control.status == "unavailable" and control.answer.startswith(r["answer"])
            assert control.facts == r["facts"] and "verify the colour" in control.answer
        assert r["facts"]["emergency_response_selected"] is True
        assert "lacked evidence" in r["answer"] and "selected emergency ventilation" in r["answer"]
        assert "response was unavailable" not in r["answer"] and "cannot confirm" in r["answer"]

    async def test_household_recovered_baseline(self):
        self.score([42, 47], seconds=7200)
        r = await self.both(MOVEMENT)
        assert r["reason"] == "baseline"
        assert "first" not in r["answer"] and "new baseline" in r["answer"]
        assert "net_points" not in r["facts"]
        native_guide = (await self.call(DASHBOARD, selected="stability", question="Why now?")).data
        assert "new baseline" in native_guide["answer"] and "first score" not in native_guide["answer"]
        self.score([43, 48], warning=True, partial=True)
        for route in (self.shared, self.person):
            colour = self.host.ask(route, question="Why is the Stability Score red now?")
            assert colour.status == "unavailable" and colour.answer.startswith(
                "HI recorded a carbon monoxide"
            )
            assert colour.facts == self.ask(route, MOVEMENT).facts

    async def test_guide_follows_same_sources_without_disclosing_room_data(self):
        for subject, topic in (
            ("logo", TOPIC),
            ("reason", CONTROL),
            ("stability", MOVEMENT),
            ("humidifier", HUMIDIFY),
            ("outputs", MONITOR),
        ):
            for route in (self.person, self.shared):
                assert self.host.ask(route, DASHBOARD, question="Why now?", selected=subject) == self.ask(
                    route, topic
                )
        assert self.host.ask(self.shared, question="Why ventilate?").reason == "clarify"
        assert self.host.ask(self.shared, question="Why is it red?").reason == "clarify"
        assert self.host.ask(self.shared, question="Open the windows").reason == "refused"
        assert (
            self.host.ask(self.shared, DASHBOARD, selected="logo", revision=67).reason
            == "unsupported_revision"
        )
        self.runtime.pop("guidance_publication")
        assert self.host.ask(self.shared, question="Why is the logo red now?").status == "unavailable"
        await self.auth.async_update_user(self.reader, group_ids=[])
        assert self.host.ask(self.person, question="Why is the logo red now?") == DENIED
        for route in (self.person, self.shared):
            reply = self.host.ask(route, DASHBOARD, question="What does this mean?", selected="closing")
            assert reply.reason == "explained"
            self.assert_private_for_guide(reply)

    def assert_private_for_guide(self, reply):
        for text in ("Private", "humidifier.shared", self.entry.entry_id, self.reader.id):
            assert text not in reply.answer

    async def test_disabled_replaced_and_unpaired_connections(self):
        unpaired = await self.link(2)
        assert self.host.offer(self.server, unpaired[1], local_only=False) is None
        assert self.host.offer(self.server, unpaired[3], local_only=True) is None
        other = self.host.offer(self.server, unpaired[1], local_only=True)
        assert not self.host.discover(other)
        for route in (object(), None, other, self.wire[1], self.shared.choice):
            for topic in native.TOOLS:
                assert self.ask(route, topic) == DENIED
        ticket = self.host.begin(self.shared, CONTROL)
        replacement = await self.link()
        new = self.host.offer(self.server, replacement[1], local_only=True)
        assert new and not self.host.discover(new)
        assert self.host.deliver(self.shared, ticket) == DENIED
        await self.configure(choices=[new.choice])
        assert self.host.discover(new)
        old = dict(self.entry.options)
        await self.configure(enabled=False)
        assert native.get_household(self.hass, self.entry.entry_id) is None
        assert self.ask(new) == DENIED
        assert len((await self.instance()).tools) == 6
        self.hass.config_entries.async_update_entry(self.entry, options=old)
        await fixtures.hi._async_options_updated(self.hass, self.entry)
        replacement = native.get_household(self.hass, self.entry.entry_id)
        assert replacement is not self.host
        assert not replacement.discover(new)
        fresh = replacement.offer(self.server, self.wire[1], local_only=True)
        assert fresh and not replacement.discover(fresh)

    async def test_personal_identity_has_no_fallback(self):
        admin = await self.token(self.owner)
        for callback in (
            lambda: self.auth.async_validate_access_token(admin),
            lambda: self.reader.id,
            lambda: None,
        ):
            assert self.host.resident(self.server, callback, local_only=True) is None
        ref = self.host.begin(self.person, DASHBOARD, question="Why now?", selected="stability")
        self.reader_token = await self.token(self.reader)
        assert self.host.deliver(self.person, ref) == DENIED
        assert not self.host.discover(self.person)
        assert self.host.discover(self.shared)
        await self.server._async_process_on_unload(self.hass)
        assert not self.host.discover(self.shared)

    async def test_delivery_lease_rechecks_evidence_and_permission(self):
        first = self.host.begin(self.shared, TOPIC)
        second = self.host.begin(self.shared, TOPIC)
        assert self.host.deliver(self.shared, first) == DENIED
        assert self.host.deliver(self.shared, second, display=True).status == "answered"
        assert self.host.deliver(self.shared, second) == DENIED
        assert self.host.visible(self.shared)
        self.hass.states.async_set(self.pins["co"], "on")
        assert self.host.visible(self.shared) is None
        ref = self.host.begin(self.person, CONTROL)
        with patch.object(native, "monotonic", return_value=time.monotonic() + 11):
            assert self.host.deliver(self.person, ref) == EXPIRED
        ref = self.host.begin(self.shared, DASHBOARD, selected="control", question="Why now?")
        await self.configure(choices=[])
        assert self.host.deliver(self.shared, ref) == DENIED
        assert not self.host.discover(self.shared)

    async def test_local_protocol_and_retirement(self):
        hr, hw, cr, cw = await self.link(2)
        work = asyncio.create_task(self.host.async_serve(self.server, hr, hw, local_only=True))

        async def send(obj):
            cw.write(json.dumps(obj, ensure_ascii=False).encode() + b"\n")
            await cw.drain()
            return json.loads(await asyncio.wait_for(cr.readline(), 2))

        try:
            assert await send({"list": True}) == {"version": 1, **asdict(DENIED)}
            assert await send({"list": 1}) == {"version": 1, **asdict(DENIED)}
            await self.configure(choices=list(self.host.connections()))
            assert set((await send({"list": True}))["tools"]) == set(native.TOOLS)
            for text in (
                *QUESTIONS.values(),
                "What’s the Stability Score?",
                "What does the Close button mean?",
                "Why is the logo red now?",
            ):
                assert await send({"question": text}) == {
                    "version": 1,
                    **asdict(self.host.ask(self.person, question=text)),
                }
            for bad in (
                {"list": 1},
                {"list": 1.0},
                {"list": False},
                {"list": True, "question": "Why now?"},
                {"tool": CONTROL, "user_id": "owner"},
                {"tool": CONTROL, "question": "change settings"},
                {"entity_id": "sensor.example"},
                {"selected": []},
                {"tool": "turn_on"},
            ):
                assert (await send(bad))["reason"] == "invalid_request"
            await self.configure(choices=[self.shared.choice])
            await asyncio.wait_for(work, 2)
            assert not await cr.read()
        finally:
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)

    async def test_discovery_rejects_non_utf8_and_duplicate_fields_without_a_reply(self):
        for raw in ('{"list":true}\n'.encode("utf-16-be"), b'{"list":false,"list":true}\n'):
            hr, hw, cr, cw = await self.link(2)
            work = asyncio.create_task(self.host.async_serve(self.server, hr, hw, local_only=True))
            try:
                cw.write(b'{"list":true}\n')
                await cw.drain()
                assert json.loads(await asyncio.wait_for(cr.readline(), 2)) == {"version": 1, **asdict(DENIED)}
                await self.configure(choices=list(self.host.connections()))
                cw.write(raw)
                await cw.drain()
                assert await asyncio.wait_for(cr.read(1), 2) == b""
                await asyncio.wait_for(work, 2)
                assert cr.at_eof() and self.host.discover(self.shared)
            finally:
                work.cancel()
                await asyncio.gather(work, return_exceptions=True)

    async def test_expected_live_topic_despite_prefix_suffix_or_layout(self):
        for route in (self.shared, self.person):
            for topic, phrase in QUESTIONS.items():
                expected = self.ask(route, topic)
                assert expected.reason != "insufficient"
                for text in ("Bella, " + phrase, phrase[:-1] + " right now?"):
                    for revision in (68, 69, 70, 71, 72, 73, 74, 75, 76, 77):
                        assert self.host.ask(route, question=text, layout="v2_tablet", revision=revision) == expected
            assert self.host.ask(route, question="Why is the fan on now?") == self.ask(route, CONTROL)
            assert (
                self.host.ask(route, question="Why is the fan on and is it reporting?").reason == "clarify"
            )
            assert self.host.ask(route, question="Why is the fan on?", selected="outputs") == self.ask(
                route, MONITOR
            )
            assert (
                self.host.ask(route, question="Why is the fan on?", revision=63).reason
                == "unsupported_revision"
            )

    async def test_window_paraphrases_follow_the_publication_on_both_routes(self):
        phrases = (
            "Should we open the windows?", "Is it a good time to open the windows?",
            "Should we open the windows, please?", "Should I air the house right now, please?",
            "Do I need to open a window?", "Should I air the house?",
            "Would opening the windows help?", "Bella, please should we air the house right now?",
            "Should I open a window?", "Would opening a window help?",
        )
        for gate in ("alert", "co"):
            self.publish_house(*CASES[2][:3], gate=gate)
            for route in (self.shared, self.person):
                expected = self.ask(route)
                assert expected.reason == ("co" if gate == "co" else "moisture_alert")
                for q in phrases:
                    assert self.host.ask(route, question=q) == expected
                    assert self.host.ask(route, DASHBOARD, question=q, layout="standalone") == expected
        for indoor, outside, age, reason in CASES:
            self.publish_house(indoor, outside, age)
            for route in (self.shared, self.person):
                expected = self.ask(route)
                assert expected.reason == reason
                for q in phrases:
                    assert self.host.ask(route, question=q) == expected

    async def test_specific_questions_choose_one_live_result_or_keep_the_guide(self):
        for route in (self.shared, self.person):
            for topic, phrases in (
                (CONTROL, ("What is the fan doing?", "Why is the extractor running?", "Why is the fan on, please?")),
                (MOVEMENT, ("Did the score drop?", "How has my Stability Score changed?")),
                (HUMIDIFY, ("Do I need the humidifier?", "Should we add moisture?")),
                (MONITOR, ("Are my devices reporting?", "Are our outputs reporting now?")),
            ):
                for q in phrases:
                    expected = self.ask(route, topic)
                    assert self.host.ask(route, question=q) == expected
                    assert self.host.ask(route, DASHBOARD, question=q, layout="v2_mobile") == expected
            for q in ("What does the logo mean?", "What does the Close button mean?",
                      "What happens if I hold the logo?", "What does the score mean?"):
                assert self.host.ask(route, question=q).reason == "explained"
            assert self.host.ask(route, question="Did the score drop yesterday?").reason == "unavailable"
            assert self.host.ask(route, question="Is everything working?").reason == "clarify"
            assert self.host.ask(route, question="Please open the windows").reason == "refused"
            assert self.host.ask(route, question="Did the score drop?", layout="standalone").reason == "not_on_layout"

    async def test_alert_colour_withholds_unrelated_ordinary_advice(self):
        for route in (self.person, self.shared):
            self.publish_house(*CASES[2][:3])
            assert self.ask(route).reason == "help_lower"
            red = self.host.ask(route, question="Why is the logo red now?")
            assert red.status == "unavailable" and red.reason == "unverified_colour"
            assert "alert" in red.answer and "lower humidity" not in red.answer
            for gate, reason in (("alert", "moisture_alert"), ("co", "co")):
                self.publish_house(*CASES[2][:3], gate=gate)
                current = self.host.ask(route, question="Why is the logo red now?")
                assert current.status == "answered" and current.reason == reason
                blue = self.host.ask(route, question="Why is the logo blue now?")
                assert blue.status == "unavailable" and blue.reason == reason
                assert blue.answer.startswith(self.ask(route).answer) and "verify the colour" in blue.answer
                if gate == "co":
                    assert "Follow the CO alert" in current.answer

    async def test_denial_then_expiry_then_changed(self):
        for name, arguments in (
            (CONTROL, {}),
            (DASHBOARD, {"question": "Why now?", "selected": "control"}),
        ):
            ref = self.host.begin(self.person, name, **arguments)
            await self.auth.async_update_user(self.reader, group_ids=[])
            with patch.object(native, "monotonic", return_value=time.monotonic() + 11):
                assert self.host.deliver(self.person, ref) == DENIED
            await self.auth.async_update_user(self.reader, group_ids=[GROUP_ID_READ_ONLY])
        ref = self.host.begin(self.person, CONTROL)
        self.runtime["completed_control"]["expires"] = 0
        assert self.host.deliver(self.person, ref) == EXPIRED

    async def test_broken_transport_cannot_prevent_cleanup(self):
        self.shared.owned = True
        ref = self.host.begin(self.shared, TOPIC)
        with patch.object(self.wire[1], "close", side_effect=RuntimeError):
            fixtures.hi._stop_household(self.runtime)
        assert not self.host.routes and self.shared.writer is None and self.person.session is None
        assert self.host.deliver(self.shared, ref) == DENIED
        assert (
            self.host.resident(
                self.server,
                lambda: self.auth.async_validate_access_token(self.reader_token),
                local_only=True,
            )
            is None
        )

    async def test_bound_output_reader_tracks_same_registry_identity_only(self):
        old = self.entities["output_status"]
        original = self.registry.async_get(old)
        pending = self.host.begin(self.shared, MONITOR)
        state = self.hass.states.get(old)
        self.registry.async_remove(old)
        self.hass.states.async_remove(old)
        replacement = self.registry.async_get_or_create(
            "sensor", original.platform, original.unique_id,
            suggested_object_id="example_output_status", config_entry=self.entry,
        )
        # HA can restore a deleted registry ID. There is no continuous sensor.
        self.hass.states.async_set(replacement.entity_id, state.state, dict(state.attributes))
        assert self.host.deliver(self.shared, pending) == CHANGED
        assert self.ask(self.shared, MONITOR).status == "unavailable"

    async def test_mcp_help_does_not_reveal_registry_presence(self):
        instance = await self.instance(self.denied)

        async def answer():
            return (
                await self.call(DASHBOARD, instance=instance, selected="outputs", question="Why now?")
            ).data

        denied = await answer()
        assert denied["status"] == "denied"
        eid = self.entities["output_status"]
        self.hass.states.async_remove(eid)
        assert await answer() == denied
        assert (await self.call(DASHBOARD, selected="outputs", question="Why now?")).data[
            "status"
        ] == "unavailable"
        self.registry.async_remove(eid)
        assert await answer() == denied
        assert self.ask(self.shared, MONITOR).status == "unavailable"

    async def test_sharing_does_not_require_mcp_or_edit_its_selection(self):
        server = dict(self.server.data)
        self.hass.config_entries.async_update_entry(
            self.entry, options={**self.entry.options, fixtures.api.CONF_MCP_READ_ONLY: False}
        )
        await fixtures.hi._async_options_updated(self.hass, self.entry)
        assert self.ask(self.shared).status == "answered"
        assert "mcp_close" not in self.runtime and self.server.data == server
        assert self.host.ask(self.shared, DASHBOARD, selected="control").status == "answered"

    async def test_mcp_dashboard_preserves_window_cautions(self):
        for inside, outside, caution in (
            ([(21, 59)], (19, 40), "past the target"),
            ([(19.3, 65)], (14, 40), "Watch the room temperature"),
        ):
            self.publish_house(inside, outside, opened=True)
            guide = (await self.call(DASHBOARD, selected="logo", question="Why now?")).data
            assert guide["answer"] == self.ask(self.shared).answer
            assert caution in guide["answer"] and "rain" in guide["answer"]
            red = (await self.call(DASHBOARD, selected="logo", question="Why is it red?")).data
            assert red["status"] == "unavailable" and "towards target" not in red["answer"]

    async def test_new_connection_and_control_change_require_separate_approval(self):
        _, writer, *_ = await self.link(2)
        pending = self.host.offer(self.server, writer, local_only=True)
        flow = fixtures.flow.HumidityIntelligenceOptionsFlow(self.entry)
        flow.hass = self.hass
        selected = [self.shared.choice, pending.choice]
        await flow.async_step_options_household({
            "household_answers": True, "household_connections": selected,
        })
        before = dict(self.entry.options)
        requested = not self.runtime["config"].get("alert_only_mode", False)
        await flow.async_step_options_gates({"alert_only_mode": requested})
        review = await flow.async_step_options_done()
        assert review["type"] == "form" and review["step_id"] == "options_done"
        assert dict(self.entry.options) == before
        assert pending.timely_selection is None and not self.host.discover(pending)
        back = await flow.async_step_options_done(review["data_schema"]({}))
        assert back["step_id"] == "init" and set(flow._options["household_connections"]) == set(selected)
        assert self.host.discover(self.shared)
        review = await flow.async_step_options_done()
        result = await flow.async_step_options_done(review["data_schema"]({"action": "save_settings"}))
        assert result["type"] == "create_entry"
        assert result["data"]["alert_only_mode"] is requested
        assert result["data"]["household_connections"] == [self.shared.choice]
        assert pending.timely_selection is None
        with patch.object(self.hass.config_entries, "async_reload", new_callable=AsyncMock) as reload:
            self.hass.config_entries.async_update_entry(self.entry, options=result["data"])
            await fixtures.hi._async_options_updated(self.hass, self.entry)
            reload.assert_awaited_once_with(self.entry.entry_id)
        assert not self.host.discover(pending)

    async def test_deferring_a_new_approval_preserves_explicit_revocation(self):
        _, writer, *_ = await self.link(2)
        pending = self.host.offer(self.server, writer, local_only=True)
        flow = fixtures.flow.HumidityIntelligenceOptionsFlow(self.entry)
        flow.hass = self.hass
        await flow.async_step_options_gates({"alert_only_mode": True})
        await flow.async_step_options_household({
            "household_answers": True, "household_connections": [pending.choice],
        })
        prompt = await flow.async_step_options_done()
        result = await flow.async_step_options_done(prompt["data_schema"]({"action": "save_settings"}))
        assert result["data"]["household_connections"] == []
        self.hass.config_entries.async_update_entry(self.entry, options=result["data"])
        assert not self.host.discover(self.shared) and not self.host.discover(pending)

    async def test_approval_save_time_precedes_listener_and_offer_expiry(self):
        with patch.object(native, "monotonic", return_value=0) as clock:
            _, writer, *_ = await self.link(2)
            offer = self.host.offer(self.server, writer, local_only=True)
            flow = fixtures.flow.HumidityIntelligenceOptionsFlow(self.entry)
            flow.hass = self.hass
            await flow.async_step_options_household({
                "household_answers": True,
                "household_connections": [self.shared.choice, offer.choice],
            })
            clock.return_value = offer.offer_deadline - 1
            saved = (await flow.async_step_options_done())["data"]
            assert not self.host.discover(offer)  # the flow result alone grants nothing
            self.hass.config_entries.async_update_entry(self.entry, options=saved)
            clock.return_value = offer.offer_deadline
            # The idle timeout or a reader can run before the update listener.
            assert self.host.discover(offer)
            await fixtures.hi._async_options_updated(self.hass, self.entry)
            assert self.host.discover(offer)
            _, replacement, *_ = await self.link(2)
            fresh = self.host.offer(self.server, replacement, local_only=True)
            assert not self.host.discover(fresh) and not self.host.discover(offer)

    async def test_final_save_after_deadline_cannot_approve_a_selected_offer(self):
        with patch.object(native, "monotonic", return_value=0) as clock:
            _, writer, *_ = await self.link(2)
            offer = self.host.offer(self.server, writer, local_only=True)
            flow = fixtures.flow.HumidityIntelligenceOptionsFlow(self.entry)
            flow.hass = self.hass
            await flow.async_step_options_household({
                "household_answers": True,
                "household_connections": [self.shared.choice, offer.choice],
            })
            clock.return_value = offer.offer_deadline
            result = await flow.async_step_options_done()
            assert result["type"] == "abort" and result["reason"] == "household_connection_unavailable"
            assert offer.choice not in self.entry.options["household_connections"]
            assert not self.host.discover(offer) and self.host.discover(self.shared)

    async def test_offer_lost_while_selecting_does_not_silently_save(self):
        _, writer, *_ = await self.link(2)
        offer = self.host.offer(self.server, writer, local_only=True)
        flow = fixtures.flow.HumidityIntelligenceOptionsFlow(self.entry)
        flow.hass = self.hass
        schema = (await flow.async_step_options_household())["data_schema"]
        selected = schema({"household_answers": True, "household_connections": [offer.choice]})
        self.host.disconnect(offer)
        result = await flow.async_step_options_household(selected)
        assert result["type"] == "abort" and result["reason"] == "household_connection_unavailable"
        assert self.host.discover(self.shared)

    async def test_direct_idle_offer_expires_without_a_first_request(self):
        hr, hw, cr, _ = await self.link(2)
        self.host.offer_timeout = 0.05
        before = self.host.connections()
        await asyncio.wait_for(self.host.async_serve(self.server, hr, hw, local_only=True), 1)
        assert await asyncio.wait_for(cr.read(1), 1) == b""
        assert self.host.connections() == before
        assert self.host.discover(self.shared) and self.host.discover(self.person)

    async def test_direct_stream_approved_while_idle_survives_the_offer_deadline(self):
        hr, hw, cr, cw = await self.link(2)
        self.host.offer_timeout = 0.1
        with patch.object(native, "monotonic", return_value=0) as clock:
            work = asyncio.create_task(self.host.async_serve(self.server, hr, hw, local_only=True))
            try:
                await asyncio.sleep(0)
                choices = list(self.host.connections())
                assert len(choices) == 2
                await self.configure(choices=choices)
                clock.return_value = 1
                await asyncio.sleep(0.15)
                cw.write(b'{"list":true}\n')
                await cw.drain()
                assert json.loads(await asyncio.wait_for(cr.readline(), 1))["tools"] == list(native.TOOLS)
                await self.configure(choices=[self.shared.choice])
                await asyncio.wait_for(work, 1)
                assert not await cr.read(1)
            finally:
                work.cancel()
                await asyncio.gather(work, return_exceptions=True)
