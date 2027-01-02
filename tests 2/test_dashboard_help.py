"""Resident questions for revisions 68 through 77. Older TRB/SBR cases use current history routes."""
import sys
import unittest
from importlib import import_module
from pathlib import Path
from types import ModuleType

PACKAGE = "_hi_card_help"
package = ModuleType(PACKAGE)
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/humidity_intelligence")]
sys.modules[PACKAGE] = package
guide = import_module(PACKAGE + ".helpers.dashboard_help")
revision = import_module(PACKAGE + ".ui.revision")
ask = guide.explain_dashboard


class DashboardHelp(unittest.TestCase):
    def test_sample_questions_distinguish_collected_from_remaining(self):
        for question, expected in (
            ("How many samples do we have?", "collected"),
            ("How many samples have we collected?", "collected"),
            ("How many samples do we still need?", "remaining"),
            ("How many samples until we have a score?", "remaining"),
        ):
            with self.subTest(question=question):
                self.assertEqual(ask(question)["sample_count"], expected)

    def test_general_control_keeps_recorded_moisture_warning(self):
        live = import_module(PACKAGE + ".helpers.dashboard_live")
        data = {
            "basis": "last_completed_decision", "response": "air_quality",
            "why": "trigger_active", "attention": "degraded",
            "panel": {"triggers": ["voc_bad"], "moisture_alerts": ["mould_risk"]},
            "limitations": [{"scope": "safety", "status": "unmapped"}],
            "unmatched_alert": True, "manual_alert_observed": False,
            "manual_co_exception": False, "alerts_only": False,
        }
        text = live.describe_publication(ask("Why is the fan on?"), data, None)["answer"]
        for fact in ("air quality", "mould", "equipment", "cannot confirm"):
            self.assertIn(fact, text)

    def test_topic_choices_start_new_live_questions_without_reading_data(self):
        for q, item in (
            ("How’s HI doing today?", "control"),
            ("What's HI doing?", "control"),
            ("Mechanical ventilation", "control"),
            ("Is there a score yet?", "stability"),
            ("What is HI’s stability score?", "stability"),
            ("Give me a quick HI update", "control"),
            ("And the extractor fan?", "control"),
            ("Could you tell me where we're at with the stability score?", "stability"),
            ("Stabilty score", "stability"),
            ("Stabillity score", "stability"),
            ("Could you give me the lowdown on humidification?", "humidifier"),
            ("How are we doing with output monitoring?", "outputs"),
            ("Should we let some fresh air in?", "logo"),
        ):
            answer = ask(q)
            self.assertEqual(answer.get("live_question"), guide.TOPICS[item].live, q)
            self.assertEqual(answer["status"], "denied")
        for q in ("Stability score or windows?", "Outputs and fan", "Score and turn off the fan"):
            self.assertEqual(ask(q)["status"], "clarify", q)
        for q in ("Stability score yesterday?", "Set my score", "Open the windows",
                  "How do I read the stability score?", "What does the halo mean?",
                  "Fan speed setting", "Store", "Fans", "My football score"):
            self.assertNotIn("live_question", ask(q), q)
        self.assertEqual(ask("Stability Score", selected="stability")["status"], "explained")
        self.assertEqual(ask("Outputs and controls")["subject"], "adaptive")
        self.assertEqual(ask("What is Outputs and controls?")["subject"], "adaptive")
        self.assertEqual(ask("Humidifier and isolation chips")["subject"], "humidifier")
        self.assertEqual(ask("Stability Score", layout="v2_mobile")["status"], "explained")

    def test_card_revision_and_scope_are_never_inferred_from_the_installed_version(self):
        self.assertEqual(revision.UI_LAYOUT_REVISIONS,
                         {"v2_mobile": guide.GUIDE_REVISION, "v2_tablet": guide.GUIDE_REVISION})
        for layout in revision.UI_LAYOUT_REVISIONS:
            for rev in (68, 69, 70, 71, 72, 73, 74, 75, 76, 77):
                result = ask("Explain Manual", layout=layout, revision=rev)
                self.assertEqual(result["guide"], f"full_cards_{rev}")
                self.assertEqual(result["status"], "explained")
            for rev in (66, 67, 0, 78):
                self.assertEqual(ask("Explain Manual", layout=layout, revision=rev)["status"],
                                 "unsupported_revision")
        self.assertEqual(ask("Explain Manual", layout="standalone")["status"], "not_on_layout")
        self.assertEqual(ask("Explain logo and AQ", layout="standalone")["status"], "not_on_layout")
        self.assertEqual(ask("Explain the logo", layout="standalone", revision=68)["status"],
                         "unsupported_revision")
        for topic in guide.TOPICS:
            self.assertEqual(ask(selected=topic)["status"], "explained")

    def test_general_guide_identifies_live_requests_without_supplying_private_answers(self):
        for phrase, tool in (
            ("Should we open the windows?", "hi_explain_ventilation_guidance"),
            ("What is the fan doing?", "hi_explain_control"),
            ("How has my Stability Score changed?", "hi_explain_stability"),
            ("Should we add moisture?", "hi_get_humidification"),
            ("Are my devices reporting?", "hi_get_output_monitoring"),
        ):
            response = ask(phrase)
            self.assertEqual((response["status"], response["live_question"]), ("denied", tool))
            self.assertNotIn("facts", response)

    def test_conflicting_questions_cannot_choose_a_different_live_result(self):
        for q, selection in (
            ("Should we open the windows and did the score drop?", None),
            ("Should we open the windows and turn on the fan?", None),
            ("Should we open the windows now or turn on the fan?", None),
            ("Should I air the house or are my outputs reporting?", "logo"),
            ("Did the score drop?", "logo"),
            ("Should we open the windows?", "stability"),
        ):
            response = ask(q, selected=selection)
            self.assertEqual(response["status"], "clarify")
            self.assertNotIn("live_question", response)
        self.assertEqual(ask("Explain Outputs and controls")["status"], "explained")
        self.assertIn("Whole house", ask("What happens if I tap the logo?")["answer"])

    def test_control_help_distinguishes_saved_and_current_warning_displays(self):
        for layout in revision.UI_LAYOUT_REVISIONS:
            for rev in (68, 69, 70, 71, 72, 73, 74, 75, 76, 77):
                answer = ask("Explain Current Air Control", layout=layout, revision=rev)
                self.assertEqual(answer["subject"], "control")
                self.assertEqual("amber Warning" in answer["answer"], rev >= 70)
                self.assertEqual("turn the status red" in answer["answer"], rev < 70)

    def test_warning_chip_definition_keeps_other_warnings_and_live_reads_separate(self):
        for question in ("What does the amber Warning chip mean?", "Warning · Humidity Danger",
                         "Explain the warning chip", "What does the warning beside AQ mean?",
                         "Warning next to Zone 2", "Warning · Mould Risk"):
            answer = ask(question, layout="v2_mobile", revision=70)
            self.assertEqual((answer["status"], answer["subject"]), ("explained", "control"), question)
            self.assertNotIn("live_question", answer)
        self.assertEqual(ask("Explain the output warning chip")["subject"], "outputs")
        for text in ("Why is an output warning next to AQ?", "Why is the warning next to AQ and is the fan on?"):
            self.assertNotEqual(ask(text).get("control_focus"), "alerts")
        self.assertEqual(ask("What does amber mean?")["status"], "clarify")
        self.assertEqual(ask("Explain the warning chip", selected="outputs")["subject"], "outputs")
        self.assertEqual(ask("What does the warning chip mean?", layout="standalone")["status"],
                         "not_on_layout")

    def test_warning_labels_are_definitions_and_current_explanations_need_evidence(self):
        for layout in ("v2_mobile", "v2_tablet"):
            for text in ("Warning · Humidity Danger · Example Room",
                         "What does Warning · Mould Risk · Example Room mean?",
                         "Explain the warning condensation danger in Example Room"):
                result = ask(text, layout=layout)
                self.assertEqual((result["status"], result["subject"]), ("explained", "control"))
                self.assertNotIn("Example Room", result["answer"])
                self.assertNotIn("live_question", result)
            for question in (
                "Why is the warning beside AQ there now?",
                "Why is it showing a warning next to AQ?",
                "Why is there a humidity warning next to AQ?",
                "How come I see an amber warning alongside Zone 1?",
                "Why is the warning showing next to AQ now?",
                "Why do I see a warning next to AQ now?",
                "Why is the warning alongside AQ there now?",
                "Why is Warning · Humidity Danger · Example Room showing now?",
                "Why is Warning · Condensation Risk · Example Room showing?",
            ):
                result = ask(question, layout=layout)
                self.assertEqual(result["status"], "denied")
                self.assertEqual(result["live_question"], "hi_explain_control")
                self.assertEqual(result["control_focus"], "alerts")
                self.assertEqual(ask(question, selected="outputs")["status"], "clarify")
                self.assertEqual(ask(question, layout="standalone")["status"], "not_on_layout")

    def test_top_row_uses_the_badges_own_meanings(self):
        for noun, layout in (("circles", "v2_mobile"), ("tiles", "v2_tablet")):
            text = ask(f"What are the four {noun} at the top?", layout=layout, revision=68)["answer"]
            labels = [text.index(k) for k in ("Humidity", "Condensation", "Mould", "7 Day Drift")]
            self.assertEqual(labels, sorted(labels))
            self.assertIn("damp room", text)
        for question, term in [
            ("Is my humidity only 25%?", "history coverage"),
            ("What does a negative drift mean?", "negative lower"),
            ("What is condensation risk?", "dew point"),
            ("Is Watch on Mould proof?", "does not mean"),
            ("What does the humidity badge show?", "0–100%"),
        ]:
            self.assertIn(term, ask(question)["answer"])

    def test_time_and_visible_labels_preserve_the_question(self):
        for when in ("last night", "before breakfast", "during the night", "in the past"):
            past = ask(f"What caused the warning next to AQ {when}?")
            self.assertEqual(past["basis"], "history_not_read")
            self.assertNotIn("live_question", past)
        for location in ("next to", "alongside", "beside"):
            earlier = ask(f"Why is there a warning {location} AQ at midnight?")
            self.assertEqual(earlier["status"], "clarify")
            self.assertNotIn("live_question", earlier)
            photo = ask(f"Why is there a warning {location} AQ in this old screenshot?")
            self.assertEqual(photo["basis"], "snapshot_not_supplied")
            self.assertNotIn("live_question", photo)
            now = ask(f"Why is there a warning {location} AQ now?")
            self.assertEqual(now["control_focus"], "alerts")
        self.assertEqual(ask("What is mould risk?")["status"], "explained")
        self.assertEqual(ask("What is mould risk currently?")["status"], "denied")
        self.assertEqual(ask("What does × do?")["subject"], "close")

    def test_today_requests_a_current_badge_without_changing_the_definition(self):
        for label, kind in (("mould risk", "mould"), ("mold risk", "mould"),
                            ("condensation risk", "condensation"), ("humidity", "humidity"), ("drift", "drift")):
            with self.subTest(label=label):
                self.assertEqual(ask(f"What is {label}?")["basis"], "card_definition")
                current = ask(f"What is {label} today, please?")
                self.assertEqual(current["basis"], "live_access_required")
                self.assertEqual(current["live_badge"], kind)

    def test_drift_colour_requires_layout_and_magnitude(self):
        for layout, clue in (("v2_mobile", "6.5 pp"), ("v2_tablet", "6 pp")):
            result = ask("Why is it red?", selected="drift", layout=layout)
            self.assertEqual(result["status"], "unavailable")
            self.assertIn(clue, result["answer"])
            self.assertIn("signed pp", result["answer"])
        mobile = ask("Explain Drift", layout="v2_mobile")["answer"]
        self.assertIn("glows red from 5 pp", mobile)
        self.assertIn("value turns red from 6 pp", mobile)
        self.assertIn("border from 6.5 pp", mobile)

    def test_selected_subject_and_ambiguity(self):
        for query in ("What is that?", "Why is it red?", "The purple one", "The drop at the top", "Is it running?",
                      "What does Closed mean?", "Why is there a dash or a percentage where the score should be?"):
            self.assertEqual(ask(query)["status"], "clarify", query)
        for subject, term in [("closing", "advice"), ("close", "dismisses"), ("contact", "position")]:
            result = ask("What does Closed mean?", selected=subject)
            self.assertEqual(result["status"], "explained")
            self.assertIn(term, result["answer"])
        self.assertIn("room", ask("The logo says most rooms are on target. Why does this room say open the window?")["answer"])
        self.assertIn("priority", ask("The blue logo sits above a purple AQ chip. Which matters?")["answer"])
        self.assertEqual(ask("Why is HI recommending ventilation?")["live_question"], "hi_explain_ventilation_guidance")
        effort = ask("Is it running?", selected="effort")
        self.assertEqual(effort["status"], "unavailable")
        self.assertIn("coverage", effort["answer"])
        self.assertIn("airflow", effort["answer"])

    def test_full_and_standalone_navigation(self):
        self.assertIn("Whole house", ask("What if I tap the logo?", layout="v2_mobile")["navigation"])
        for layout in ("v2_mobile", "v2_tablet", "standalone"):
            live = ask("Why is the logo red now?", layout=layout, selected="logo")
            assert live["basis"] == "live_access_required"
            for query in ("And if I tap it now?", "What if I hold it right now?"):
                now = ask(query, layout=layout, selected="logo")
                assert now["status"] == "explained" and "live_question" not in now
            tap = ask("What about tapping it?", layout=layout, selected="logo")
            assert tap["status"] == "explained"
            assert ("compact graph" if layout == "standalone" else "Whole house") in tap["answer"]
            hold = ask("What about holding it?", layout=layout, selected="logo")
            assert hold["status"] == "explained" and "shared pause" in hold["answer"]
            result = ask("What happens if I hold it?", layout=layout, selected="logo")
            self.assertIn("shared pause", result["answer"])
            self.assertIn("confirmation", result["answer"])
        compact = ask("Where do I tap the headline?", layout="standalone")
        self.assertIn("compact graph", compact["navigation"])
        self.assertNotIn("status chip", compact["answer"])
        self.assertIn("coverage", ask("What is System effort?")["answer"])
        self.assertIn("ten minutes", ask("What is the target graph?")["answer"])
        for label in ("Gold", "teal", "rust", "blue", "grey", "Pink-purple", "Red"):
            self.assertIn(label, ask("Explain the logo")["answer"])

    def test_status_reason_and_measurement_strips(self):
        for phrase, key, meaning in (
            ("What is a gate?", "control", "restricts"),
            ("What about telemetry unavailable?", "control", "UNKNOWN"),
            ("Which action won?", "reason", "CO emergency"),
            ("Explain humidifier Requested", "humidifier", "mist"),
            ("Explain temperature slopes", "temperature", "trend"),
            ("Why the humidity delta?", "humidity_strip", "named room"),
            ("What is an IAQ index?", "pollution", "concentrations"),
            ("What is the PM2.5 chip?", "pollution", "units"),
            ("Explain the readings", "readings", "Missing"),
        ):
            result = ask(phrase)
            self.assertEqual(result["subject"], key)
            self.assertIn(meaning, result["answer"])

    def test_history_destinations_and_limits(self):
        for label, route in [("Ready", "house humidity"), ("Zone 1", "fallback"),
                             ("Zone 2", "fallback"), ("AQ", "IAQ, PM2.5, VOC and CO"),
                             ("Mould", "room timeline"), ("Condensation", "room timeline"),
                             ("Drift", "recorded drift")]:
            response = ask(f"Where does {label} history lead?")
            self.assertIn(route, response["navigation"])
        past = ask("What happened to Zone 2 last night?")
        self.assertEqual(past["basis"], "history_not_read")
        self.assertIn("Current Air Control", past["answer"])
        self.assertIn("cannot verify", ask("What's on my screen?", selected="zone2")["answer"])

    def test_controls_outputs_and_updates(self):
        for item, clue in [("system", "entity details"), ("manual", "ownership"),
                           ("stability", "preference")]:
            self.assertIn(clue, ask("What happens if I hold it?", selected=item)["answer"])
        self.assertIn("Unknown", ask("Explain System")["answer"])
        self.assertIn("Sampling continues", ask("Explain Stability")["answer"])
        self.assertIn("72-hour", ask("Explain Stability")["answer"])
        for term in ("collapse", "zero", "operate equipment", "alert-only"):
            self.assertIn(term, ask("Explain Outputs")["answer"])
        self.assertIn("Several reports", ask("What is adaptive monitoring?")["answer"])
        self.assertIn("saved card", ask("Which update indicator is this?")["answer"])
        for command in ("Turn off the fan", "Toggle Manual", "Open the windows", "Pause advice"):
            self.assertEqual(ask(command)["status"], "refused")

    def test_general_help_cannot_grant_access_or_echo_user_content(self):
        for key in ("logo", "reason", "stability", "outputs", "humidifier"):
            reply = ask("Why now? private example", selected=key)
            self.assertEqual(reply["status"], "denied")
            self.assertNotIn("private example", str(reply))
            self.assertNotIn("evidence", reply)
        for args in ({"selected": "sensor.example"}, {"revision": False}, {"layout": "unknown"},
                     {"selected": []}, {"question": 123}, {"question": "x"*241}):
            with self.assertRaises(ValueError):
                ask(**args)
