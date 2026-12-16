"""Turn a permitted, validated HI answer into a dashboard explanation."""
from __future__ import annotations

from .conversation import PANEL_FOCUS
from .dashboard_topics import (
    CONTROL,
    GUIDANCE,
    HUMIDIFICATION,
    MONITORING,
    MOVEMENT,
    TOPICS,
)
from .household_answers import control, movement, panel_answer, sample_progress
from .household_guidance import gated_conditions, guidance
from .score_reading import duration


def _control(data):
    why = data["why"].replace("_", " ")
    mode = {"cooking": "Zone 1", "bathroom": "Zone 2", "co_emergency": "CO emergency"}.get(
        data["response"], data["response"].replace("_", " "))
    text = f"HI’s last completed decision was {mode} ({why})."
    if data["response"] == "co_emergency":
        text += " Follow the CO alert. This does not assess the current alarm."
    if data["unmatched_alert"]:
        text += " An alert could not be matched to a response."
    if data["alerts_only"]:
        text += " HI was monitoring alerts only."
    if data["manual_alert_observed"]:
        text += " HI observed an alert under manual control."
    if data["manual_co_exception"]:
        text += " Manual leaves ordinary control to you or another automation. CO emergency protection can still act."
    for limit in data["limitations"]:
        text += f" {limit['scope'].capitalize()} was {limit['status'].replace('_', ' ')}."
    return text + " This does not confirm equipment operation."


def _movement(data):
    warning = data.get("recorded_warning", "")
    if data.get("evidence") == "incomplete":
        warning += " Evidence is incomplete."
    if data["status"] == "unavailable":
        text = "HI cannot yet show a score change."
        if "valid" in data:
            text += f" {data['valid']} of {data['required']} required valid samples are available."
        return "unavailable", text
    if data["status"] == "baseline":
        return "answered", (warning + " HI has a new baseline. There is no movement comparison yet.").strip()
    span = duration(data["recorded_seconds"], approximate=False)
    text = (f" Recorded change {data['net_points']:+} points {span}."
            f" The latest update was {data['last_update_points']:+} points.")
    if data["reference_advanced"]:
        text += " The comparison reference moved."
    return "answered", (warning + text).strip()


def _humidification(data):
    lines = []
    for lane, item in data["lanes"].items():
        if item.get("no_mapping"):
            lines.append(f"Level {lane[-1]} has no mapped output. Its demand is unknown.")
            continue
        state = item["reconciliation"].replace("_", " ")
        demand = item["demand"].replace("_", " ")
        lines.append(f"Level {lane[-1]} demand was {demand} ({state}).")
    for i, output in enumerate(data["distinct_outputs"], 1):
        owners = " and ".join("level " + key[-1] for key in output["lanes"])
        attempt = output["command_attempt"].replace("_", " ")
        observation = output["ha_observation"].replace("_", " ")
        lines.append(f"Output {i} for {owners} had command attempt {attempt}."
                     f" Home Assistant reported {observation}.")
        if output["dispatch_error"]:
            lines.append("That command attempt reported an error.")
    lines.append("An observation need not follow a command and cannot prove mist or physical operation.")
    return " ".join(lines)


def _monitoring(data):
    coverage = data["coverage"].replace("_", " ")
    text = (f"Monitoring coverage is {coverage}. {data['reporting']} of {data['mapped']} mapped"
            f" outputs reporting. {data['awaiting_new_reports']} awaiting new reports.")
    if data["reports"]:
        text += " Notices include " + ", ".join(
            f"{count} {name.replace('_', ' ')}" for name, count in sorted(data["reports"].items())
        ) + f" across {data['affected']} affected outputs."
    if data["lost_count"] or data["setup_count"] or data["review_count"]:
        text += " Monitoring needs setup or review."
    if not data["runtime_context_complete"]:
        text += " Controller context is incomplete."
    return text + " Coverage cannot establish whether a device is running, who started it or its physical health."


def describe_publication(request, data, first, *, overshoot=None, conditions=False):
    """Only pass the validated tool projection on to the client, never the HA row."""
    subject = request["subject"]
    topic = TOPICS[subject]
    status = "answered"
    if topic.live == GUIDANCE:
        reply = guidance(data, first.attributes, overshoot or {})
        if conditions:
            reply = gated_conditions(reply)
        status = "stale" if reply.reason == "stale_input" else reply.status
        text = reply.answer
        groups = data.get("window_details", {}).get("comparisons", ())
        if subject == "rooms" and not any(g.get("rooms") for g in groups):
            text += " This summary cannot identify a specific room’s result."
    elif topic.live == CONTROL:
        text = _control(data)
        focus = request.get("control_focus", subject)
        if focus in PANEL_FOCUS or focus == "co_status":
            answer = panel_answer(control(data), focus)
            text, status = answer.answer, answer.status
    elif topic.live == MOVEMENT:
        status, text = _movement(data)
        if request.get("sample_count") and "valid" in data:
            text = sample_progress(movement(data), collected=request["sample_count"] == "collected").answer
    elif topic.live == HUMIDIFICATION:
        # This guide can qualify an unmapped lane without changing the
        # historical five-tool MCP contract.
        for name, lane in first.attributes["humidifier_status"]["lanes"].items():
            if lane.get("failure_category") == "no_outputs":
                if lane["output_count"] != 0:
                    raise ValueError
                data["lanes"][name]["demand"] = "not_established"
                data["lanes"][name]["no_mapping"] = True
        text = _humidification(data)
    elif topic.live == MONITORING:
        text = _monitoring(data)
    else:
        raise ValueError("No permitted live answer")
    if request.get("control_focus") == "co_status":
        return {"subject": subject, "label": topic.label, "status": status, "basis": data["basis"],
                "answer": text, **({"evidence": data} if status == "answered" else {})}
    if colour := request.get("reported_colour"):
        # A selected item and colour are routing hints, never a live snapshot.
        explains_red = (subject == "logo" and colour == "red" and
                        data.get("why") in {"follow_co_alert", "check_moisture_alert"})
        if subject == "logo" and colour == "red":
            if not explains_red and status == "answered":
                text = "Red on the logo indicates an HI alert. Check the alert before airing."
            else:
                text += " Red on the logo indicates an HI alert."
        elif subject == "stability":
            text += " The score halo shows classification. Movement colour can follow the latest change."
        elif topic.live == CONTROL:
            text += " Several badges can be highlighted. Only one ventilation response is selected."
        if not explains_red:
            text += " This publication cannot explain the reported screen colour."
            if status == "answered":
                status = "unavailable"
        text += " A displayed snapshot may differ from the latest publication."
    result = {"subject": subject, "label": topic.label, "status": status, "definition": topic.meaning,
              "basis": data["basis"], "answer": text}
    if not (colour == "red" and subject == "logo" and not explains_red):
        result["evidence"] = data
    return result
