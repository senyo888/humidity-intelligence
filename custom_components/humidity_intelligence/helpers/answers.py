"""Bounded answer projections. Return only known codes, quantities and qualifications."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from ..adaptive_output.model import SEMANTICS
from .reason_presentation import validate_display_reason
from .score_reading import comparison_valid, warning
from .stability import MOVEMENT_MAX_PUBLICATION_GAP_SECONDS, SUPPRESSION_MESSAGES


@dataclass(frozen=True)
class Question:
    description: str
    sources: tuple[str, ...]
    answer: Callable


def _require(condition):
    if not condition:
        raise ValueError("Inconsistent or incomplete HI evidence")


def _count(value, limit=1000):
    _require(type(value) is int and 0 <= value <= limit)
    return value


def _code(value, allowed):
    _require(isinstance(value, str) and value in allowed)
    return value


def _score(rows, binding, now, runtime):
    p = rows[0].attributes["stability_score"]
    at = p["published_at"]
    age = (now - datetime.fromisoformat(at)).total_seconds()
    _require(p["schema"] == 3 and 0 <= age <= MOVEMENT_MAX_PUBLICATION_GAP_SECONDS)
    source = runtime["stability_published"]
    _require(all(source[k] == p[k] for k in ("published_at", "availability", "score", "movement", "caps", "window")))
    _require(source.get("reading") == p.get("reading")
             and source["presentation"] == p["presentation"]
             and source.get("environmental_evidence") == p.get("environmental_evidence"))
    m = p["movement"]
    result = dict(basis="recorded_display_score", status=_code(m["status"], {
        "available", "baseline", "unavailable"}), current_alarm="not_assessed")
    if p["score"]["display_score"] is None:
        reason = _code(p["score"]["suppression_reason"], SUPPRESSION_MESSAGES)
        _require(m["status"] == "unavailable")
        if reason == "coverage_below_threshold":
            _require(p["availability"] == "insufficient_coverage")
            valid = _count(p["window"]["valid_samples"], 432)
            required = _count(p["window"]["minimum_valid_samples"], 432)
            _require(valid < required)
            result.update(valid=valid, required=required)
        else:
            _require(p["availability"] == "suppressed")
        return dict(result, reason=reason)
    score = _count(p["score"]["display_score"], 100)
    reading, caps = p["reading"], p["caps"]
    _require(p["availability"] == "available" and reading["schema"] == 1
             and reading["at"] == at and reading["status"] == m["status"]
             and reading["score"] == score and m["current_display_score"] == score
             and reading["reasons"] == caps["classification_cap_reasons"]
             and type(caps["score_cap_applied"]) is bool
             and reading["applied"] is caps["score_cap_applied"])
    notice = warning(caps, p.get("environmental_evidence"))
    _require(reading["warning"] == notice)
    if notice:
        result["recorded_warning"] = notice
    if p["presentation"]["evidence_status"] == "partial":
        result["evidence"] = "incomplete"
    if m["status"] == "baseline":
        _require(m.get("recent_delta_points") is None and m.get("delta_points") is None)
        return result
    _require(m["status"] == "available" and comparison_valid(m, at, score))
    return dict(result, net_points=m["recent_delta_points"], last_update_points=m["delta_points"],
                recorded_seconds=m["observed_span_seconds"], reference_advanced=m["reference_advanced"])


# Never forward user-provided text, labels, source readings or presence evidence.
_MODES = {
    "co_emergency": ("co_emergency", {"threshold_active", "clearance_unavailable",
                                     "clearance_hold", "clearance_threshold_not_met"}),
    "manual_override": ("manual", {"manual_override"}),
    "disabled": ("disabled", {"control_disabled"}),
    "paused": ("pause", {"active"}),
    "global_gate": ("gate", {"time_outside_window", "presence_unavailable", "presence_away"}),
    "telemetry_unavailable": ("telemetry", {"required_unavailable"}),
    "alert": ("alert", {"humidity_danger", "mould_danger", "mould_risk",
                        "condensation_danger", "condensation_risk"}),
    "air_quality": ("air_quality", {"trigger_active", "run_window_active"}),
    "normal": ("normal", {"monitoring", "monitoring_with_degraded_alert", "alert_only_monitoring"}),
    **{key: ("zone", {"zone1", "zone2", "zone_1", "zone_2", "selected"})
       for key in ("zone", "cooking", "bathroom")},
}


def _control(rows, binding, now, runtime):
    attrs = rows[0].attributes
    reason = validate_display_reason(attrs["display_reason"])
    mode = _code(rows[1].state, _MODES)
    decision = runtime["completed_control"]
    family, variants = _MODES[mode]
    _require(decision["mode"] == runtime.get("runtime_mode")
             and (mode in {"disabled", "paused"} or mode == decision["mode"]))
    # The legacy state string may be shortened independently of hi.reason.v1.
    _require(reason["truncated"] is False
             and reason["family"] == family and reason["variant"] in variants)
    lines = reason["lines"]
    why = reason["variant"]
    codes = {line["code"] for line in lines}
    alerts_only = "normal.alert_only_monitoring" in codes
    if mode == "normal":
        _require(alerts_only != ("normal.no_higher_priority_lane" in codes))
        if why != "monitoring_with_degraded_alert":
            _require(alerts_only == (why == "alert_only_monitoring"))
        _require((why == "monitoring_with_degraded_alert") ==
                 ("alert.degraded_candidate_not_selected" in codes))
    if mode in ("co_emergency", "alert"):
        _require(reason["attention"] == "critical")
    if mode == "global_gate":
        why = "required_evidence_incomplete" if why == "presence_unavailable" else "automatic_control_on_hold"
    # A blocked or unmapped output can coexist with a selected response.
    limitations = sorted({(line["scope"], line["truth"]) for line in lines
                          if line["truth"] in {"blocked", "unmapped", "unavailable", "not_confirmed", "failed"}})
    zone = {"cooking": 1, "bathroom": 2}.get(mode)
    variant = {"zone1": 1, "zone_1": 1, "zone2": 2, "zone_2": 2}.get(why)
    _require(not zone or not variant or zone == variant)
    zone = zone or variant
    observed = decision.get("observed_alerts")
    _require(observed is None or (type(observed) is tuple and all(k in _MODES["alert"][1] for k in observed)))
    checked = decision.get("evaluated_zones", (False, False))
    if type(checked) is int:  # Earlier completed decisions stored a prefix count.
        _require(0 <= checked <= 2)
        checked = (checked >= 1, checked >= 2)
    _require(type(checked) is tuple and len(checked) == 2 and all(type(v) is bool for v in checked))
    allowed = {"zone": {"humidity_delta", "condensation_risk", "mould_risk", "iaq_bad"},
               "air_quality": {"pm25_high", "co2_high", "co_warning", "iaq_bad", "voc_bad"}}
    triggers = sorted({line["code"].partition(".")[2] for line in lines
                       if line["role"] == "why" and line["truth"] == "observed"
                       and line["code"].startswith(family + ".")
                       and line["code"].partition(".")[2] in allowed.get(family, ())})
    # Older decisions only carry display lines. A separate warning must
    # belong to this same completed, trigger-driven AQ decision.
    co_warning = decision.get("aq_co_warning", "co_warning" in triggers)
    _require(type(co_warning) is bool and (co_warning or "co_warning" not in triggers))
    if co_warning:
        _require(mode == "air_quality" and why == "trigger_active")
        if "co_warning" not in triggers:
            triggers = sorted([*triggers, "co_warning"])
    panel = {
        "triggers": triggers,
        "selected_zone": zone,
        "zone_checks": [
            "selected" if n == zone else "not_selected" if checked[n - 1] else "not_assessed" for n in (1, 2)
        ],
        "air_quality": "selected" if mode == "air_quality" else
                       "not_selected" if decision.get("evaluated_aq") is True else "not_assessed",
        "moisture_alerts": list(observed) if observed is not None else [why] if mode == "alert" else None,
        "visual_request": ("requested" if decision.get("visual_requested") is True else
                           "not_requested" if decision.get("visual_requested") is False else "unknown"),
        "notification_delivery": "unconfirmed",
    }
    result = dict(basis="completed_evaluation", response=mode, why=why, attention=reason["attention"], panel=panel,
                  unmatched_alert="alert.degraded_candidate_not_selected" in codes,
                  alerts_only=alerts_only,
                  manual_alert_observed="alert.manual_observation" in codes,
                  manual_co_exception="control.manual_authority" in codes,
                  limitations=[dict(scope=s, status=t) for s, t in limitations],
                  equipment_response="unconfirmed", current_alarm="not_assessed")
    if mode == "co_emergency":
        result["emergency_response_selected"] = any(
            line["role"] == "action" and line["scope"] == "safety"
            and line["code"] == "co.output_level_selected" and line["truth"] == "selected"
            for line in lines
        )
    return result


_RECONCILIATION = {"inactive", "matched_off", "output_on", "isolated", "requested", "manual_hold",
                   "unknown", "retrying", "stopping", "fault_latched", "degraded", "platform_idle"}
_OBSERVED = {"on", "off", "unknown", "missing", "unavailable", "other", "not_configured", "mixed"}


def _humidification(rows, binding, now, runtime):
    h = rows[0].attributes["humidifier_status"]
    cycle = runtime["completed_control"]
    published = cycle["outputs"]
    _require(type(h["schema"]) is int and h["schema"] == 1 and published["schema"] == 1)
    lanes = h["lanes"]
    _require(lanes and set(lanes) <= {"level1", "level2"})
    demand = {key: dict(demand=_code(item["demand"], {"requested", "inactive"}),
                        reconciliation=_code(item["reconciliation"], _RECONCILIATION | {"inactive_shared_output"}))
              for key, item in lanes.items()}
    for key, lane in demand.items():
        if lanes[key].get("failure_category") == "no_outputs":
            _require(lanes[key]["output_count"] == 0)
            lane["demand"] = "not_established"
        elif (cycle["reason"]["family"] in {"telemetry", "manual", "gate", "disabled", "pause", "co_emergency", "alert"}
                or lanes[key]["environmental_state"] == "unknown"):
            lane["demand"] = "not_established"
    outputs = []
    counts = Counter()
    identities = cycle["output_ids"]
    _require(len(set(identities)) == len(identities) == len(published["outputs"]))
    for index in range(1, len(identities) + 1):
        item = published["outputs"][f"output_{index}"]
        owners = item["configured_owners"]
        _require(owners and len(set(owners)) == len(owners) and set(owners) <= set(lanes))
        counts.update(owners)
        attempt = "unconfirmed"
        stamp = item.get("last_dispatch_utc")
        if (stamp and cycle["started"] <= datetime.fromisoformat(stamp).timestamp() <= cycle["finished"]
                and item["dispatch_result"] in ("exception", "dispatched_unconfirmed")):
            attempt = _code(item["last_command_intent"], {"turn_on", "turn_off"})
        outputs.append(dict(lanes=sorted(owners), command_attempt=attempt,
                            reconciliation=_code(item["reconciliation"], _RECONCILIATION),
                            ha_observation=_code(item["observed"], _OBSERVED),
                            dispatch_error=attempt != "unconfirmed" and item["dispatch_result"] == "exception"))
    _require(all(counts[key] == _count(item["output_count"], 128) for key, item in lanes.items()))
    return dict(basis="completed_evaluation", lanes=demand, distinct_outputs=outputs,
                physical_operation="unconfirmed", observation_after_command="unconfirmed")


_CONDITIONS = set(SEMANTICS) | {"safety_conflict", "missing", "unsupported", "unavailable",
                               "state_unknown", "monitoring_unknown", "mapping_invalid", "mapping_conflict"}


def _monitoring(rows, binding, now, runtime):
    attrs = rows[0].attributes
    p = attrs["payload"]
    _require(p["schema_version"] == 2 and not attrs.get("error") and p["synthetic"] is False
             and attrs["source"] == "home_assistant" and p["observation"]["basis"] == "home_assistant_state"
             and p["counts"] == attrs["counts"] and p["state"] == rows[0].state
             and p["limits"]["truncated"] is False)
    observer = runtime["output_observer"]
    _require(observer.active and observer.payload == p)
    counts, records = p["counts"], p["records"]
    totals = {key: _count(counts[key]) for key in ("configured", "mapped", "reporting", "conditions", "affected")}
    _require(totals["configured"] == len(records) == len({row["entity_id"] for row in records}))
    affected = {item["entity_id"] for item in p["attention"] if item["entity_id"]}
    _require(affected <= {item["entity_id"] for item in records}
             and totals["affected"] == len(affected) and totals["conditions"] == len(p["attention"]))
    mapped = reporting = pending = 0
    for row in records:
        linked = _count(row["mapping_count"])
        reported = _count(row["reporting_count"], linked)
        mapped += int(linked > 0)
        reporting += int(linked > 0 and reported == linked)
        _require(type(row.get("observation_pending", False)) is bool)
        pending += int(row.get("observation_pending", False))
    _require(mapped == totals["mapped"] and reporting == totals["reporting"])
    discovery = {key: _count(p["discovery"][key]) for key in
                 ("review_count", "setup_count", "lost_count", "retired_count")}
    coverage = _code(p["coverage"]["state"], {"complete", "incomplete", "unmonitored", "not_configured"})
    _require(coverage != "complete" or (reporting == len(records) > 0 and not any(discovery.values())))
    reports = Counter(_code(item["code"], _CONDITIONS) for item in p["attention"])
    return dict(basis="published_observer", coverage=coverage, **totals, **discovery,
                reports=dict(reports), awaiting_new_reports=pending,
                runtime_context_complete=p.get("runtime_context_complete") is True,
                physical_freshness="unconfirmed", component_failure="unconfirmed")


_GUIDANCE = {"conditional", "adverse", "steady", "uncertain", "mixed", "incomplete",
             "manual", "co", "alert", "priority", "user_paused"}


def _guidance(rows, binding, now, runtime):
    a = rows[0].attributes
    _require(type(a["schema"]) is int and a["schema"] == 1 and a["entry"] == binding
             and type(a["airing_advice_paused"]) is bool and type(a["whole_house_qualified"]) is bool)
    status = _code(a["status"], _GUIDANCE)
    _require(status == rows[0].state)
    paused = a["airing_advice_paused"]
    result = dict(basis="recorded_guidance", whole_house=status, paused=paused,
                  house_qualified=a["whole_house_qualified"])
    if status == "priority" and a["cause"] == "user_paused":
        _require(paused)
        return dict(result, whole_house="user_paused", why="advice_on_hold")
    if status == "co":
        _require(a["cause"] == "co")
        return dict(result, why="follow_co_alert", current_alarm="not_assessed")
    if status == "priority" and a["cause"] == "priority":
        return dict(result, why="control_takes_priority", current_alarm="not_assessed")
    if status in {"alert", "priority"}:
        _require(a["cause"] == "alert")
        result.update(why="check_moisture_alert", current_alarm="not_assessed")
        if paused:
            return result
        if corrective := a.get("alert_airing"):
            keys = [row["key"] for row in corrective["rooms"]]
            _require(keys and len(set(keys)) == len(keys) and set(keys) <= {room["key"] for room in a["rooms"]})
            result.update(qualified_exceptions=len(keys), room_advice="check_affected_rooms")
        result["room_evidence"] = dict(Counter(_code(room["status"], _GUIDANCE) for room in a["rooms"]))
        if corrective or "conditional" in result["room_evidence"]:
            result["before_venting"] = "check_outdoor_air_quality_and_rain_exposure"
        return result
    if status in {"user_paused", "manual"}:
        _require(status == "manual" or paused)
        return dict(result, why="advice_on_hold")
    _require(not paused and a.get("alert_airing") is None)
    if status == "incomplete":
        _require(not a["whole_house_qualified"])
        result["why"] = _code(a["cause"], {"metadata", "stale", "unavailable", "alignment",
                                           "invalid", "mapping", "identity", "coverage"})
        alignment = a.get("alignment_issue")
        if result["why"] == "alignment" and alignment in ("timing", "bridge", "future", "exposure"):
            # Older publications only carried the house issue. A newer
            # publication must agree with its first failed comparison.
            failed = next((r for r in a["rooms"] if r.get("status") == "incomplete"), {})
            code = a.get("reading_gap")
            if ("reading_gap" not in a and "reading_gap" not in failed or isinstance(code, dict)
                    and code == failed.get("reading_gap") and code.get("cause") == "alignment"
                    and code.get("issue") == alignment):
                result["alignment_issue"] = alignment
        if a.get("outdoor_coverage_unconfirmed") is True:
            result["outdoor_coverage_unconfirmed"] = True
    else:
        _require(a["whole_house_qualified"])
    rooms = Counter(_code(room["status"], _GUIDANCE | {"unknown"}) for room in a["rooms"])
    result["room_advice"] = "check_individual_rooms"
    result["room_evidence"] = dict(rooms)
    if "conditional" in rooms or status == "conditional":
        result["before_venting"] = "check_outdoor_air_quality_and_rain_exposure"
    return result


QUESTIONS = {
    "hi_explain_stability": Question("Explain recorded score movement and warnings only.",
                                     ("diagnostics",), _score),
    "hi_explain_control": Question("Explain the last completed control decision, holds and limitations.",
                                   ("air_control_reason", "air_control_mode"), _control),
    "hi_get_humidification": Question("Separate demand, command attempts and HA observations.",
                                      ("air_control_reason", "diagnostics"), _humidification),
    "hi_get_output_monitoring": Question("Summarise monitoring coverage, reports and pending checks.",
                                         ("output_status",), _monitoring),
    "hi_explain_ventilation_guidance": Question("Explain house guidance, exceptions and pauses.",
                                                ("ventilation_guidance",), _guidance),
}
