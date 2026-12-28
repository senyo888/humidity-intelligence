"""Disclosure-limited projections of published HI answers."""

from dataclasses import replace

from ..adaptive_output.model import SEMANTICS
from .conversation import HOLD_NOTICE, PANEL_FOCUS, collecting_progress, plain_hold
from .dashboard_topics import CONTROL, MOVEMENT
from .dashboard_topics import HUMIDIFICATION as HUMIDIFY
from .dashboard_topics import MONITORING as MONITOR
from .household_guidance import Reply, Summary
from .score_reading import duration

DASHBOARD = "hi_explain_dashboard"


def result(reason, parts, facts, status="answered"):
    return Summary(status, reason, " ".join(t for t in parts if t), facts)


def missing(topic):
    name = {
        CONTROL: "control decision",
        MOVEMENT: "score comparison",
        HUMIDIFY: "humidification result",
        MONITOR: "monitoring report",
    }[topic]
    return Reply("unavailable", "insufficient", f"HI has no verified {name} to share.")


HOLDS = {"global_gate", "disabled", "paused", "manual_override"}
_LEVELS = {"neutral", "active", "hold", "degraded", "critical", "unknown"}
_LIMIT = {
    "blocked": "blocked",
    "failed": "failed",
    "unmapped": "unmapped",
    "unavailable": "unavailable",
    "not_confirmed": "unconfirmed",
}
_ALERTS = {
    "humidity_danger": "humidity danger",
    "mould_danger": "mould danger",
    "mould_risk": "mould risk",
    "condensation_danger": "condensation danger",
    "condensation_risk": "condensation risk",
}
_CO = {
    "threshold_active": "The recorded threshold was reached.",
    "clearance_unavailable": "HI lacked evidence to check clearance.",
    "clearance_hold": "HI was waiting for the clearance period.",
    "clearance_threshold_not_met": "HI had not recorded the required clearance threshold.",
}


_CAUSES = {
    "humidity_delta": "humidity was above the house average by the configured margin",
    "condensation_risk": "the room temperature was close to the dew point",
    "mould_risk": "conditions reached the mould risk threshold",
    "voc_bad": "volatile organic compounds reached the configured threshold",
    "pm25_high": "fine particles reached the configured threshold",
    "co2_high": "carbon dioxide reached the configured threshold",
    "co_warning": "a carbon monoxide warning was recorded",
    "iaq_bad": "the indoor air quality index crossed its threshold",
}
_UNMAPPED = "HI could not match at least one alert to equipment for a boost."


def _join_names(names):
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]


def control(d, *, fan_context=False):
    mode = d["response"]
    why = d["why"]
    attention = d["attention"]
    if attention not in _LEVELS:
        raise ValueError
    limits = sorted({(_LIMIT[x["status"]], x["scope"]) for x in d["limitations"]})
    # In a threshold decision, the unconfirmed safety fact is the input.
    # Output selection, isolation and missing mappings are independent.
    marked_co = (mode == "co_emergency" and why == "threshold_active"
                 and ("unconfirmed", "safety") in limits)
    # The control answer alone does not distinguish a schedule from a presence hold.
    if mode == "global_gate":
        family, reason = "hold", "automatic_hold"
        attention = "hold"
        line = "HI put automatic control on hold."
    elif mode == "co_emergency":
        family, reason = "co_emergency", why
        line = (
            "HI recorded a carbon monoxide emergency. Follow the CO alert. "
            + ("A restored or assumed CO value reached the threshold. HI couldn’t verify a current high reading."
               if marked_co else _CO[why])
            + " This is not a current alarm check."
        )
    elif mode == "alert":
        family, reason = "moisture_alert", why
        line = "HI gave priority to " + _ALERTS[why] + ". Check the recorded alert."
    elif mode in ("cooking", "bathroom", "zone"):
        family, reason = "zone", "zone_demand"
        zone = d.get("panel", {}).get("selected_zone")
        line = f"HI selected Zone {zone} for ventilation." if zone else "HI selected ventilation for a zone request."
    elif mode == "air_quality":
        family, reason = "air_quality", why
        line = (
            "HI selected ventilation for air quality."
            if why == "trigger_active"
            else "HI kept the air quality response active for its run period."
        )
    elif mode in HOLDS:
        family, reason = "hold", mode
        line = {
            "disabled": "HI recorded automatic control as disabled.",
            "paused": "HI recorded a pause in automatic control.",
            "manual_override": "HI left ordinary control to a person or another automation.",
        }[mode]
    elif mode == "telemetry_unavailable":
        family, reason = "unavailable", "missing_readings"
        line = "HI could not choose an ordinary response because required readings were missing."
    elif mode == "normal":
        family, reason = "monitoring", "monitoring"
        line = "HI was monitoring conditions." if not d["alerts_only"] else "HI was monitoring alerts only."
    else:
        raise ValueError
    if family == "monitoring" and not fan_context:
        line = "I can’t tell whether the fan is running or why. " + line
    parts = [line]
    panel = d.get("panel", {})
    if triggers := panel.get("triggers"):
        parts.append("HI responded because " + " and ".join(_CAUSES[k] for k in triggers) + ".")
        if "co_warning" in triggers:
            parts.append("HI cannot verify the current alarm or confirm clearance. Check the alarm directly.")
    others = [k for k in panel.get("moisture_alerts") or () if k != why]
    if others:
        parts.append("HI also recorded " + _join_names([_ALERTS[k] for k in others]) + ".")
    if panel.get("visual_request") == "requested":
        parts.append("HI requested a visual alert. Delivery is unconfirmed.")
    selected = d.get("emergency_response_selected", False)
    if selected:
        parts.append("HI selected emergency ventilation.")
    shared_notice = (
        family in {"zone", "air_quality"} and d["unmatched_alert"]
        and d["limitations"] == [{"scope": "safety", "status": "unmapped"}]
        and "co_warning" not in panel.get("triggers", ())
    )
    if d["unmatched_alert"]:
        parts.append(_UNMAPPED if shared_notice else "An alert could not be matched to a response.")
    if d["manual_alert_observed"]:
        parts.append("HI recorded an alert during manual control.")
    if d["manual_co_exception"]:
        parts.append("Carbon monoxide emergency protection can still act.")
    if mode == "global_gate":
        # A missing presence input would otherwise produce a distinctive system
        # limitation. Keep the generic hold and any actual actuation failures.
        limits = sorted(
            {("blocked", "system")} | {(k, v) for k, v in limits if v != "system" or k == "failed"}
        )
    names = {
        "system": "system",
        "safety": "safety",
        "ventilation": "ventilation",
        "humidifier": "humidification",
    }
    for limitation, scope in limits:
        if marked_co and (limitation, scope) == ("unconfirmed", "safety"):
            continue
        if shared_notice and (limitation, scope) == ("unmapped", "safety"):
            continue
        if limitation == "unavailable":
            if mode == "co_emergency" and scope == "safety" and why == "clearance_unavailable":
                continue  # clearance evidence is already described, independently of action
            parts.append(f"Some {names[scope]} information was unavailable.")
        elif limitation == "unmapped":
            parts.append(f"HI could not match a {names[scope]} response to equipment.")
        else:
            parts.append(f"A {names[scope]} response was {limitation}.")
    if family != "monitoring" and not fan_context:
        parts.append("This decision cannot confirm whether a fan ran or who started it.")
    return result(
        reason,
        parts,
        {
            "family": family,
            "attention": attention,
            **({"panel": panel} if panel else {}),
            "emergency_response_selected": selected,
            "unmatched_alert": d["unmatched_alert"],
            "alerts_only": d["alerts_only"],
            "manual_alert": d["manual_alert_observed"],
            "co_exception": d["manual_co_exception"],
            "limits": [{"scope": s, "category": k} for k, s in limits],
            "operation": "unconfirmed",
        },
    )


def brief_decision(reply):
    """Short decision for a room or equipment answer. The caller supplies the operation limit."""
    f = reply.facts
    panel = f.get("panel", {})
    alerts = panel.get("moisture_alerts")
    triggers = panel.get("triggers", ())
    if (any(f[k] for k in ("alerts_only", "manual_alert", "co_exception", "emergency_response_selected"))
            or "co_warning" in triggers or panel.get("visual_request") == "requested"
            or any(k.endswith("_danger") for k in alerts or ())):
        return None
    # Only one known degradation has an equivalent short warning. Use the
    # full control answer for every other fault, hold or priority condition.
    if f["unmatched_alert"]:
        if not alerts or f["limits"] != [{"scope": "safety", "category": "unmapped"}]:
            return None
    elif f["limits"]:
        return None
    if f["family"] == "monitoring" and f["attention"] == "neutral" and not alerts and not triggers:
        return "HI was monitoring conditions.", ""
    if f["attention"] != "active":
        return None
    if f["family"] == "zone" and panel.get("selected_zone"):
        lead = f"HI selected Zone {panel['selected_zone']}"
    elif f["family"] == "air_quality" and reply.reason == "trigger_active":
        lead = "HI selected air quality control"
    else:
        return None
    if triggers == ["humidity_delta"]:
        lead += " because humidity exceeded the house average by the set margin"
    elif triggers:
        lead += " because " + _join_names([_CAUSES[k] for k in triggers])
    notices = []
    if alerts:
        notices.append("HI recorded " + _join_names([_ALERTS[k] for k in dict.fromkeys(alerts)]) + ".")
    if f["unmatched_alert"]:
        notices.append("It couldn’t match at least one alert to boost equipment.")
    return lead + ".", " ".join(notices)


def air_quality_answer(reply, *, detail):
    """Explain the last checked cause. An aggregate index cannot identify a pollutant."""
    facts = getattr(reply, "facts", {})
    panel = facts.get("panel", {})
    if (reply.status != "answered" or facts.get("family") != "air_quality"
            or panel.get("air_quality") != "selected" or reply.reason != "trigger_active"):
        return reply
    triggers = panel["triggers"]
    text = reply.answer
    if (brief := brief_decision(reply)) and not brief[1]:
        lead = brief[0]
        if detail and triggers:
            cause = _join_names([_CAUSES[k] for k in triggers])
            lead = f"{cause[0].upper()}{cause[1:]}. That’s why HI selected ventilation."
        text = f"{lead} This decision can’t confirm whether a fan ran or who started it."
    if triggers == ["iaq_bad"]:
        notice = "The index alone doesn’t identify a particular pollutant."
        return replace(reply, answer=f"{text} {notice}", facts={**facts, "notice": notice})
    return replace(reply, answer=text)


def _zone_summary(panel):
    checks = panel["zone_checks"]
    if "selected" in checks:
        return f"HI selected Zone {panel['selected_zone']}."
    if checks == ["not_assessed", "not_assessed"]:
        return "HI didn’t assess either zone at that check."
    if checks == ["not_selected", "not_selected"]:
        return "HI checked both zones and selected neither."
    if checks == ["not_assessed", "not_selected"]:
        return "HI didn’t assess Zone 1 and didn’t select Zone 2."
    return "HI didn’t select Zone 1 and didn’t assess Zone 2."


def _alert_category(panel, subject):
    category = subject.removesuffix("_alert")
    if any(code.startswith(category + "_") for code in panel["moisture_alerts"] or ()):
        return f"HI recorded a {category} alert."
    return f"HI’s last decision doesn’t confirm a {category} alert."


def _moisture_panel(reply, subject, *, brief=False):
    """Lead with the requested check, keeping every recorded alert together."""
    facts = reply.facts
    panel = facts["panel"]
    if (facts["family"] != "moisture_alert" or reply.reason not in _ALERTS
            or facts["attention"] != "critical" or not panel["moisture_alerts"]
            or reply.reason not in panel["moisture_alerts"] or panel["triggers"]
            or any(facts[k] for k in ("limits", "manual_alert", "unmatched_alert",
                                      "alerts_only", "co_exception", "emergency_response_selected"))):
        return None
    visual = panel["visual_request"]
    skipped = False
    if subject == "zones":
        lead = _zone_summary(panel)
    elif subject.endswith("_alert"):
        lead = _alert_category(panel, subject)
    elif subject in {"zone1", "zone2", "aq"}:
        lane = "air quality control" if subject == "aq" else f"Zone {subject[-1]}"
        check = panel["air_quality"] if subject == "aq" else panel["zone_checks"][int(subject[-1]) - 1]
        if check == "selected":
            return None
        skipped = check == "not_assessed"
        lead = f"HI didn’t check demand for {lane}." if skipped else f"HI did not select {lane}."
    elif subject == "notification":
        lead = {"not_requested": "HI didn’t request a visual alert.",
                "unknown": "The visual alert request is unknown.",
                "requested": ""}[visual]
        lead = (lead + " I cannot verify whether a notification is active or was delivered.").strip()
    elif subject == "ready":
        lead = "The last check showed an alert."
    elif subject == "alerts":
        lead = "There was a moisture alert at the last check."
    elif subject == "panel":
        lead = "Air Control was in alert mode."
    else:
        return None
    # Name all alerts on first mention and whenever another danger is present.
    priority = _ALERTS[reply.reason]
    notice = f"{priority} took priority." if brief and skipped else f"HI gave priority to {priority}."
    others = [k for k in dict.fromkeys(panel["moisture_alerts"]) if k != reply.reason]
    if others and (not brief or any(k.endswith("_danger") for k in others)):
        names = [_ALERTS[k] for k in others]
        extra = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
        notice += f" It also recorded {extra}."
    if visual == "requested":
        notice += " HI requested a visual alert. Delivery is unconfirmed."
    if brief and skipped:
        answer = f"{lead.removesuffix('.')} because {notice}"
    else:
        answer = f"{lead} {notice}" + ("" if brief else " Check the recorded alert.")
    return replace(reply, answer=answer,
                   facts={**facts, "focus": subject, "notice": notice, "follow_up": brief})


def brief_panel_followup(reply):
    """Rebuild from this turn only, after verifying the full warning is unchanged."""
    subject = reply.facts["focus"]
    if reply.facts["unmatched_alert"]:
        return _unmapped_panel(reply, subject, brief=True) or reply
    if subject in {"alerts", "panel"} or subject.endswith("_alert"):
        return reply
    return _moisture_panel(reply, subject, brief=True) or reply


def _risk_meaning(kind):
    """Explain an observed risk without claiming physical damage."""
    if kind == "humidity":
        return "Humidity reached the alert threshold for the active profile."
    if kind == "mould":
        return "Conditions favour mould growth. HI can’t confirm mould is present."
    return "The readings indicate conditions where moisture could form on cold surfaces."


def _unmapped_panel(reply, subject, *, brief=False):
    """Keep the selected response distinct from an alert without a matching boost."""
    facts = reply.facts
    panel = facts["panel"]
    alerts = panel["moisture_alerts"]
    triggers = panel["triggers"]
    # Never abbreviate CO, a second fault, an unknown decision or other protected modes.
    if (not facts["unmatched_alert"] or not alerts
            or facts["limits"] != [{"scope": "safety", "category": "unmapped"}]
            or facts["attention"] != "active" or "co_warning" in triggers
            or any(facts[k] for k in ("alerts_only", "co_exception", "manual_alert",
                                      "emergency_response_selected"))):
        return None
    if facts["family"] == "air_quality":
        if reply.reason == "run_window_active":
            selected = ("The air quality run period was still in effect." if subject == "aq"
                        else "HI kept the air quality response selected for its run period.")
        else:
            selected = ("Air quality control was selected." if subject == "aq"
                        else "HI selected ventilation for air quality.")
    elif facts["family"] == "zone" and panel["selected_zone"]:
        zone = panel["selected_zone"]
        selected = (f"Zone {zone} was selected." if subject == f"zone{zone}"
                    else f"HI selected Zone {zone} for ventilation.")
    else:
        return None
    if triggers and (not brief or subject in {"panel", "aq"}):
        selected = selected[:-1] + " because " + " and ".join(_CAUSES[k] for k in triggers) + "."

    names = list(dict.fromkeys(_ALERTS[k] for k in alerts))
    notice = "HI recorded " + _join_names(names) + "."
    visual = panel["visual_request"]
    requested = "HI requested a visual alert. Delivery is unconfirmed." if visual == "requested" else ""
    if subject == "panel":
        lead, selected = selected, ""
    elif subject == "ready":
        lead, selected = "HI wasn’t just monitoring. " + selected, ""
    elif subject == "alerts":
        lead, notice = notice, ""
    elif subject.endswith("_alert"):
        kind = subject.removesuffix("_alert")
        matches = [name for name in names if name.startswith(kind + " ")]
        if matches:
            lead = "HI recorded " + _join_names(matches) + ". " + _risk_meaning(kind)
            others = [name for name in names if name not in matches]
            notice = "It also recorded " + _join_names(others) + "." if others else ""
        else:
            lead = _alert_category(panel, subject)
    elif subject == "zones":
        lead = _zone_summary(panel)
        if zone := panel["selected_zone"]:
            other = 3 - zone
            check = panel["zone_checks"][other - 1]
            lead += (f" HI didn’t assess Zone {other}." if check == "not_assessed"
                     else f" HI checked Zone {other} but didn’t select it.")
            selected = ""
    elif subject in {"zone1", "zone2", "aq"}:
        aq = subject == "aq"
        lane = "air quality control" if aq else "Zone " + subject[-1]
        check = panel["air_quality"] if aq else panel["zone_checks"][int(subject[-1]) - 1]
        if check == "selected":
            lead, selected = selected, ""
        elif check == "not_assessed":
            lead = f"HI didn’t assess demand for {lane}."
        else:
            lead = f"HI checked {lane} but didn’t select it."
    elif subject == "notification":
        lead = {"requested": "HI requested a visual alert.",
                "not_requested": "HI didn’t request a visual alert.",
                "unknown": "The visual alert request is unknown."}[visual]
        lead += " Notification activity and delivery are unconfirmed."
        requested = ""
    else:
        return None
    # Consecutive turns can omit background, never a danger or the mapping gap.
    if brief and (subject in {"zone1", "zone2", "zones", "notification"} or subject.endswith("_alert")):
        selected = ""
    warning = "At least one alert lacked matching equipment for a boost." if brief else _UNMAPPED
    parts = [lead, notice, warning, selected, requested]
    if not brief or subject in {"panel", "aq", "zones", "zone1", "zone2"}:
        parts.append("Fan operation is unconfirmed.")
    return replace(reply, answer=" ".join(p for p in parts if p),
                   facts={**facts, "focus": subject, "follow_up": brief})


def _held_panel(reply, subject):
    """Explain what the hold prevented HI from assessing, without inferring its cause."""
    facts = {**reply.facts, "focus": subject}
    if subject in {"zone1", "zone2", "aq"}:
        lane = "air quality control" if subject == "aq" else f"Zone {subject[-1]}"
        text = f"HI didn’t assess demand for {lane}. {HOLD_NOTICE}"
        facts["notice"] = HOLD_NOTICE
    elif subject == "panel":
        text = f"{HOLD_NOTICE} HI didn’t assess either zone or air quality demand at that check."
    elif subject in {"ready", "ready_alerts"}:
        text = "HI wasn’t in Ready mode at its last check. Automatic control was on hold."
        if subject == "ready_alerts":
            text += " HI couldn’t verify whether there was a moisture alert."
    elif subject == "notification":
        text = "HI can’t confirm whether a notification was requested, sent, delivered or is active. " + HOLD_NOTICE
    elif subject == "alerts":
        text = "HI couldn’t verify whether there was a moisture alert at its last check. " + HOLD_NOTICE
    elif subject == "zones":
        text = _zone_summary(facts["panel"]) + " " + HOLD_NOTICE
    elif subject.endswith("_alert"):
        text = _alert_category(facts["panel"], subject) + " " + HOLD_NOTICE
    else:
        return reply
    return replace(reply, answer=text, facts=facts)


def panel_answer(reply, subject, *, brief=False):
    """Distinguish the selected lane from demands that were never evaluated."""
    facts = getattr(reply, "facts", {})
    panel = facts.get("panel")
    if not panel or reply.status != "answered":
        return reply
    if subject in PANEL_FOCUS and plain_hold(reply):
        return _held_panel(reply, subject)
    if subject == "ready_alerts":
        subject = "ready"
    if subject in PANEL_FOCUS and (
        focused := _unmapped_panel(reply, subject) or _moisture_panel(reply, subject)
    ):
        return focused
    ordinary = (facts["family"] == "monitoring" and facts["attention"] == "neutral"
                and not panel["moisture_alerts"] and panel["visual_request"] != "requested"
                and not any(facts[k] for k in ("alerts_only", "unmatched_alert", "manual_alert", "limits")))
    lead = ""
    if subject == "co_status" and facts["family"] != "co_emergency":
        warning = "HI recorded a carbon monoxide warning. " if "co_warning" in panel["triggers"] else ""
        return Reply("unavailable", "alarm_unverified",
                     warning + "HI’s last decision cannot verify the current carbon monoxide alarm "
                     "or confirm clearance. Check the alarm directly.")
    if subject == "notification":
        action = {"requested": "", "not_requested": "HI did not request a visual alert at its last check. ",
                  "unknown": "The visual alert status is unknown. "}[panel["visual_request"]]
        lead = action + "HI cannot verify whether a notification is active, was sent or was delivered."
        if ordinary:
            return replace(reply, answer=lead)
    elif subject == "zones":
        if not panel["selected_zone"]:
            lead = _zone_summary(panel)
    elif subject.endswith("_alert"):
        lead = _alert_category(panel, subject)
    elif subject in {"zone1", "zone2"}:
        n = int(subject[-1])
        check = panel["zone_checks"][n - 1]
        if check != "selected":
            lead = (f"HI did not select Zone {n}." if check == "not_selected" else
                    f"HI did not establish demand for Zone {n} at that check.")
    elif subject == "aq" and panel["air_quality"] != "selected":
        lead = ("HI did not select air quality control." if panel["air_quality"] == "not_selected"
                else "HI did not establish air quality demand at that check.")
    elif subject in {"alerts", "ready"} and facts["family"] not in {"co_emergency", "moisture_alert"}:
        if panel["moisture_alerts"] == [] and subject == "alerts":
            lead = "HI recorded no moisture alert at its last check."
        elif panel["moisture_alerts"] is None and not facts["manual_alert"]:
            lead = "HI did not verify every moisture alert in that decision."
    if ordinary and subject in {"ready", "panel", "alerts", "zone1", "zone2", "zones", "aq"}:
        text = lead if brief and lead else (lead + " HI was ready and monitoring conditions at its last check.").strip()
        return replace(reply, answer=text,
                       facts={**facts, "focus": subject} if panel["moisture_alerts"] == [] else facts)
    if not lead:
        return reply
    # A critical alert always leads. Delivery cannot be inferred from selection.
    text = (reply.answer + " " + lead if facts["attention"] == "critical" else lead + " " + reply.answer)
    return replace(reply, answer=text)


def sample_progress(reply, *, collected=False):
    """Project a verified count without making a collecting score available."""
    facts = getattr(reply, "facts", {})
    if not collecting_progress(reply.status, reply.reason, facts):
        return reply
    valid, needed = facts["valid_samples"], facts["required_samples"]
    left = needed - valid
    noun = "sample" if left == 1 else "samples"
    if collected:
        answer = (f"HI has collected {valid} of {needed} valid samples. "
                  f"It needs {left} more before it can show a Stability Score.")
    else:
        answer = (f"HI needs {left} more valid {noun} to reach the minimum. "
                  f"It has {valid} of {needed} so far, so there’s no current Stability Score.")
    return replace(reply, facts={**facts, "remaining_samples": left}, answer=answer)


def movement(d):
    status = d["status"]
    if status == "unavailable":
        reason, text = {
            "coverage_below_threshold": (
                "collecting",
                "HI is still collecting enough valid samples to show a score change.",
            ),
            "current_telemetry_unavailable": (
                "missing_readings",
                "HI cannot show score movement while required readings are unavailable.",
            ),
            "insufficient_consecutive_samples": (
                "gaps",
                "There are gaps in the recorded samples. HI cannot show a score comparison.",
            ),
            "insufficient_balance_sources": (
                "incomplete",
                "HI has insufficient evidence for a score comparison.",
            ),
        }[d["reason"]]
        info = {"comparison": "unavailable"}
        if reason == "collecting" and "valid" in d:
            info.update(valid_samples=d["valid"], required_samples=d["required"])
            text += f" HI has collected {d['valid']} of {d['required']} required samples."
        return result(reason, [text], info, "unavailable")
    # This text is generated by HI's fixed warning catalogue and validated by _published.
    warning = d.get("recorded_warning")
    partial = d.get("evidence") == "incomplete"
    facts = {"comparison": status, "incomplete": partial, "recorded_warning": warning}
    parts = [warning]
    if partial and "partial" not in (warning or "").lower():
        parts.append("Some evidence was incomplete.")
    if "display_score" in d:
        facts["display_score"] = d["display_score"]
        parts.append(f"The Stability Score is {d['display_score']} out of 100.")
    if status == "baseline":
        return result(
            "baseline", parts + ["HI has a new baseline. It needs another score to compare."], facts
        )

    def change(delta):
        if not delta:
            return "unchanged"
        return (
            ("up " if delta > 0 else "down ")
            + str(abs(delta))
            + (" point" if abs(delta) == 1 else " points")
        )

    net, latest = d["net_points"], d["last_update_points"]
    span = duration(d["recorded_seconds"], approximate=False)
    facts.update(
        net_points=net, latest_points=latest, duration=span, reference_advanced=d["reference_advanced"],
        cause="not_established", latest_included_in_net=True
    )
    parts.extend(
        [f"The score was {change(net)} overall {span}.", f"The latest change was {change(latest)}."]
    )
    if d["reference_advanced"]:
        parts.append("The comparison now starts from a later reading.")
    if net * latest < 0:
        parts.append("The latest change is included in the overall figure.")
    return result("movement", parts, facts)


def humidification(d, *, detail=False):
    lanes = list(d["lanes"].values())
    outputs = d["distinct_outputs"]  # One validated observation per physical output mapping.
    requests = {l["demand"] for l in lanes}
    known = requests - {"not_established"}
    partial = "not_established" in requests
    if len(known) > 1:
        demand, line = "mixed", "HI recorded a request in part of the home and no request elsewhere."
    elif "requested" in known:
        demand, line = "present", "HI recorded a request for more humidity."
    elif partial:
        demand, line = "unknown", "HI cannot establish overall humidification demand."
    else:
        demand, line = "absent", "HI recorded no demand for humidification."
    if detail:
        line = {
            "mixed": (
                "HI wanted more moisture in only part of the home. "
                "That request alone doesn’t show that a humidifier ran."
            ),
            "present": "HI wanted more moisture. A request alone doesn’t show that a humidifier ran.",
            "absent": "HI saw no need for more moisture. That alone cannot confirm a humidifier was off.",
            "unknown": "HI lacks the evidence to tell whether the home needed more moisture.",
        }[demand]
    parts = [line]
    if partial:
        parts.append("Some demand evidence is missing.")
    actions = {o["command_attempt"] for o in outputs}
    known_actions = actions - {"unconfirmed"}
    attempt = "mixed" if len(known_actions) > 1 else next(iter(known_actions), "unconfirmed")
    if not outputs:
        parts.append("There is no matched output observation.")
    else:
        parts.append(
            {
                "turn_on": "HI tried to switch on.",
                "turn_off": "HI tried to switch off.",
                "mixed": "HI recorded both on and off attempts.",
                "unconfirmed": "No command attempt was confirmed for this decision.",
            }[attempt]
        )
    action_gap = bool(known_actions and "unconfirmed" in actions)
    if action_gap:
        parts.append("Some command attempts are unconfirmed.")
    failed = any(o["dispatch_error"] for o in outputs)
    if failed:
        parts.append("A command attempt reported an error.")
    obs = {o["ha_observation"] for o in outputs}
    unknown = bool(obs - {"on", "off", "mixed"}) or not outputs
    visible = obs & {"on", "off", "mixed"}
    reported = "mixed" if len(visible) > 1 else next(iter(visible), "unknown")
    if visible:
        parts.append(
            "Home Assistant reported "
            + {"on": "on.", "off": "off.", "mixed": "differing states."}[reported]
        )
    if unknown and outputs:
        parts.append("Some output observations are unavailable.")
    issues = {l["reconciliation"] for l in lanes} | {o["reconciliation"] for o in outputs}
    limits = []
    if any(l.get("no_mapping") for l in lanes):
        parts.append("An output mapping is missing.")
        limits.append("missing_mapping")
    for key, text in (
        ("platform_idle", "Home Assistant reported the humidifier action as idle."),
        ("isolated", "Output isolation was reported."),
        ("manual_hold", "Manual control restricted an output."),
        ("retrying", "HI reported a retry."),
        ("stopping", "HI reported a stop in progress."),
        ("fault_latched", "HI recorded a fault."),
        ("degraded", "HI reported degraded operation."),
        ("unknown", "The output response is uncertain."),
    ):
        if key in issues:
            limits.append(key)
            parts.append(text)
    parts.append("An observation can predate a command. It cannot confirm mist or physical operation.")
    return result(
        "humidification",
        parts,
        {
            "demand": demand,
            "partial": partial or unknown or action_gap,
            "attempt": attempt,
            "attempt_incomplete": action_gap,
            "attempt_error": failed,
            "observation": reported,
            "observation_incomplete": unknown,
            "limitations": limits,
            "operation": "unconfirmed",
            **({"focus": "demand_and_observation"} if detail else {}),
        },
    )


_MAINTENANCE = ("replace_filter", "refill", "clean", "battery_low")
_SETUP_NOTICES = {"mapping_invalid", "mapping_conflict", "unsupported"}


def _diagnostic_review(count, *, setup=False):
    source = "One diagnostic source needs" if count == 1 else f"{count} diagnostic sources need"
    return source + (" a monitoring setup review." if setup else " review.")


def _output_notices(d, attention, detail):
    """Only fixed meanings from verified Output Status. Never repeat device or source labels."""
    maintenance = {k: d["reports"][k] for k in _MAINTENANCE if k in d["reports"]}
    facts = {k: d[k] for k in ("conditions", "affected", "review_count")}
    facts["maintenance"] = maintenance
    lines = []
    if maintenance:
        if d["affected"]:
            outputs = "one output" if d["affected"] == 1 else f"{d['affected']} outputs"
            notices = "one notice" if d["conditions"] == 1 else f"{d['conditions']} notices"
            if sum(maintenance.values()) == d["conditions"]:
                notices = notices.replace("notice", "maintenance notice")
            lines.append(f"HI has {notices} affecting {outputs}.")
        for key in maintenance:
            title, guidance = SEMANTICS[key][:2]
            lines.append(title + ".")
            if detail:
                lines.append(guidance)
    elif not d["conditions"] and not d["awaiting_new_reports"] and (
        d["coverage"] == "complete" or (
            d["coverage"] == "incomplete" and attention == {"setup"} and d["review_count"]
            and not d["retired_count"] and d["configured"] == d["reporting"] > 0
        )
    ):
        # Absence of a published notice is narrower than an all-clear.
        lines.append("HI has no maintenance notices in this report.")
    if count := d["review_count"]:
        facts["review_is_setup"] = count == d["setup_count"]
        lines.append(_diagnostic_review(count, setup=facts["review_is_setup"]))
    return lines, facts


def monitoring(d, *, detail=False, notices=False):
    state = d["coverage"]
    parts = [
        {
            "complete": "All configured monitoring sources are reporting.",
            "incomplete": "Monitoring coverage is incomplete.",
            "not_configured": "Output monitoring is not configured.",
            "unmonitored": "HI has no monitoring coverage.",
        }[state]
    ]
    pending = d["awaiting_new_reports"] > 0
    # Reporting and overall coverage answer different questions. Include
    # the current count even when other setup or maintenance limits remain.
    overview = not detail
    detail = d["mapped"] > 0 and (detail or state == "incomplete")
    if detail:
        mapped, reporting, awaiting = d["mapped"], d["reporting"], d["awaiting_new_reports"]
        if state == "complete":
            parts.clear()
        # Only outputs with every linked reading count as reporting. The
        # pending count covers all configured outputs, including unmapped ones.
        if mapped == 1:
            parts.append(
                "All linked readings are available for the mapped output."
                if reporting
                else "At least one linked reading is missing for the mapped output."
            )
        else:
            parts.append(f"All linked readings are available for {reporting} of {mapped} mapped outputs.")
        if awaiting:
            parts.append(
                "One configured output needs a fresh report."
                if awaiting == 1
                else f"{awaiting} configured outputs need fresh reports."
            )
        else:
            parts.append("HI isn’t waiting for any fresh reports.")
    elif pending:
        if state == "complete":
            parts[0] = "The linked monitoring readings are available."
        parts.append("HI is waiting for new equipment reports.")
    attention = set()
    for key in d["reports"]:
        if key in {"fault", "problem", "obstruction", "safety_conflict"}:
            attention.add("safety" if key == "safety_conflict" else "problem")
        elif key in _MAINTENANCE:
            attention.add("maintenance")
        elif key in _SETUP_NOTICES:
            attention.add("setup")
        elif key == "generic_attention":
            attention.add("attention")
        else:
            attention.add("reporting")
    if d["setup_count"] or d["review_count"] or d["retired_count"]:
        attention.add("setup")
    if d["lost_count"]:
        attention.add("reporting")
    labels = {
        "problem": "a reported problem",
        "safety": "a safety conflict",
        "maintenance": "maintenance",
        "setup": "setup or review",
        "attention": "another notice",
        "reporting": "a reporting gap",
    }
    visible = attention.copy()
    if notices:
        if d["affected"] and attention <= {"maintenance", "setup"}:
            visible.discard("maintenance")
        if (d["review_count"] and d["setup_count"] in (0, d["review_count"])
                and not d["retired_count"] and _SETUP_NOTICES.isdisjoint(d["reports"])):
            visible.discard("setup")
    notice = "HI flagged " + " and ".join(labels[k] for k in sorted(visible)) + "." if visible else ""
    if notice:
        parts.append(notice)
    if (state == "incomplete" and detail and not pending and d["reporting"] == d["mapped"]
            and attention and attention <= {"maintenance", "setup"} and d["runtime_context_complete"]):
        # No missing reading to explain. Keep setup distinct from reporting.
        parts = [
            f"All {mapped} mapped outputs are reporting." if mapped > 1 else "The mapped output is reporting.",
            "Monitoring coverage is incomplete.", notice,
        ]
        if not overview:
            parts[0] = (
                "Each mapped output has all its linked readings. "
                "HI checks the notices separately."
            )
    if not d["runtime_context_complete"]:
        parts.append("Control context is incomplete.")
    extra = {}
    if notices:
        lines, extra = _output_notices(d, attention, not overview)
        if attention & {"safety", "problem"}:
            parts.extend(lines)
        else:
            parts[:0] = lines
    parts.append("Reports alone can’t confirm that equipment is working." if notices else
                 "Coverage alone cannot confirm equipment health, failure or current operation.")
    return result(
        "monitoring",
        parts,
        {
            "coverage": state,
            "report_counts": {"mapped": d["mapped"], "reporting": d["reporting"],
                              "awaiting": d["awaiting_new_reports"]},
            "pending": pending,
            "attention": sorted(attention),
            "context_incomplete": not d["runtime_context_complete"],
            "health": "unconfirmed",
            **extra,
            **({"focus": "reports_and_coverage"} if detail else {}),
        },
    )


PROJECT = {CONTROL: control, MOVEMENT: movement, HUMIDIFY: humidification, MONITOR: monitoring}


def missing_reports(reply):
    """Keep negative counts distinct from reporting and from pending reports."""
    facts = getattr(reply, "facts", {})
    if reply.status != "answered" or reply.reason != "monitoring" or not facts:
        return reply
    counts = facts["report_counts"]
    if not counts["mapped"]:
        return reply
    missing = counts["mapped"] - counts["reporting"]
    line = (
        "No mapped output has a missing reading." if not missing else
        "1 mapped output has a missing reading." if missing == 1 else
        f"{missing} mapped outputs have missing readings."
    )
    return replace(reply, answer=f"{line} {reply.answer}", facts={**facts, "focus": "missing_reports"})


def reporting_count(reply):
    """Focus a quantity question on linked readings, retaining any routine notice."""
    facts = getattr(reply, "facts", {})
    if reply.status != "answered" or reply.reason != "monitoring" or not facts:
        return reply
    counts = facts["report_counts"]
    total = counts["mapped"]
    notices = set(facts["attention"])
    if (
        not total or counts["reporting"] != total or counts["awaiting"]
        or facts["context_incomplete"] or notices - {"maintenance", "setup"}
        or facts["coverage"] not in {"complete", "incomplete"}
        or (facts["coverage"] == "incomplete" and not notices)
    ):
        return reply
    number = f"{total} of {total} mapped outputs are reporting." if total > 1 else "1 mapped output is reporting."
    caveat = []
    if facts["coverage"] == "incomplete":
        caveat.append("Coverage is incomplete.")
    if notices:
        labels = " and ".join("setup or review" if k == "setup" else k for k in sorted(notices))
        caveat.append(f"HI flagged {labels}.")
    # Preserve specific, already authorised maintenance meanings. Household
    # clients with only broad categories do not acquire additional detail.
    for key in _MAINTENANCE:
        if key in facts.get("maintenance", {}):
            caveat.append(SEMANTICS[key][0] + ".")
    if count := facts.get("review_count"):
        caveat.append(_diagnostic_review(count, setup=facts.get("review_is_setup") is True))
    notice = " ".join(caveat)
    return replace(
        reply, answer=" ".join(filter(None, (number, notice))),
        facts={**facts, "focus": "report_count", "notice": notice},
    )


def explain_detail(topic, reply, *, conditions=False):
    """Deepen a follow-up using only this turn's permitted result."""
    facts = getattr(reply, "facts", {})
    if reply.status == "unavailable":
        if topic == MOVEMENT and reply.reason == "collecting":
            count = facts.get("valid_samples")
            needed = facts.get("required_samples")
            if type(count) is int and type(needed) is int and 0 <= count < needed:
                return replace(
                    reply,
                    answer=(
                        f"HI has {count} of the {needed} valid samples needed for a score. "
                        "The first score sets a baseline. A later score can show a change."
                    ),
                )
        return reply
    if reply.status != "answered" or not facts:
        return reply
    if topic == CONTROL and facts.get("family") == "moisture_alert" and reply.reason in _ALERTS:
        if conditions:
            detail = (
                "HI needs to check the alert again. Even if it clears, another reason "
                "could still call for ventilation."
            )
        else:
            detail = _risk_meaning(reply.reason.split("_")[0])
        return replace(
            reply,
            answer=f"{reply.answer} {detail}",
            facts={**facts, "focus": "conditions" if conditions else "alert_reason"},
        )
    if topic == CONTROL and facts.get("family") in {"zone", "air_quality"}:
        if conditions:
            step = ("HI needs a fresh check after the trigger clears. A timed run can continue, "
                    "and a higher-priority alert can take over.")
        elif facts["family"] == "zone":
            step = "An alert takes priority over either zone. HI checks Zone 1 before Zone 2 and air quality."
        else:
            step = "HI checks air quality after alerts and zone demand. A timed run can continue after the trigger clears."
        return replace(reply, answer=reply.answer + " " + step,
                       facts={**facts, "focus": "conditions" if conditions else "priority"})
    if topic == CONTROL and facts.get("family") == "monitoring":
        # Keep every limitation in the protected answer. The normal lane
        # cannot establish fan output, including when HI monitors alerts only.
        detail = (
            "HI was watching for alerts only."
            if facts["alerts_only"]
            else "HI was monitoring conditions at its last check."
        )
        if any(facts[k] for k in ("limits", "manual_alert", "unmatched_alert",
                                  "co_exception", "emergency_response_selected")):
            detail = reply.answer
        return replace(
            reply,
            answer=detail + " That decision can’t tell us whether the fan ran or who started it. "
            "A separate live fan reading could tell you if it’s running now.",
            facts={**facts, "focus": "decision_and_operation"},
        )
    return reply
