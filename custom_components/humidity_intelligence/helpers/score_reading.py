"""Recorded score explanations, built once with the underlying HI publication."""
from __future__ import annotations

from datetime import datetime
from math import isfinite

_SAMPLE_SHARE = "in at least 10% of expected samples over the 24-hour window"
DURATION_REASONS = {
    "co_warning_duration_24h": f"HI recorded a carbon monoxide warning {_SAMPLE_SHARE}",
    "mould_risk_duration_24h": f"HI recorded a Risk rating for mould {_SAMPLE_SHARE}",
    "condensation_risk_duration_24h": f"HI recorded a Risk rating for condensation {_SAMPLE_SHARE}",
}

_WARNINGS = {
    "current_co_emergency": "HI recorded a carbon monoxide emergency state at that update.",
    "recent_co_emergency_12h": "HI recorded a carbon monoxide emergency state within the 12 hours before that update.",
    "current_co_warning": "HI recorded a carbon monoxide warning threshold crossing at that update.",
    "recent_co_warning_12h": "HI recorded a carbon monoxide warning threshold crossing within the 12 hours before that update.",
    "co_warning_duration_24h": DURATION_REASONS["co_warning_duration_24h"] + ".",
    "current_mould_danger": "At the recorded update, the mould state was Danger.",
    "current_condensation_danger": "At the recorded update, the condensation state was Danger.",
    "recent_mould_danger_12h": "HI recorded mould Danger within the 12 hours before that update.",
    "recent_condensation_danger_12h": "HI recorded condensation Danger within the 12 hours before that update.",
    "mould_risk_duration_24h": DURATION_REASONS["mould_risk_duration_24h"] + ".",
    "condensation_risk_duration_24h": DURATION_REASONS["condensation_risk_duration_24h"] + ".",
    "air_quality_evidence_incomplete": "At the recorded update, air quality evidence was incomplete.",
}


def warning(caps: dict, historical_evidence: str | None = None) -> str:
    """Preserve simultaneous reasons, including a previous emergency and a new warning."""
    reasons = caps["classification_cap_reasons"]
    parts = [_WARNINGS[key] for key in _WARNINGS if key in reasons]
    if any("co_" in reason for reason in reasons):
        parts.append("This does not confirm the current alarm state.")
    if parts:
        parts.append("The ceiling lowered the displayed score." if caps["score_cap_applied"]
                     else "The ceiling did not lower the calculated score.")
    if historical_evidence == "partial":
        parts.append("Air quality evidence was partial across the recorded window.")
    return " ".join(parts)


def _unit(n: int, name: str) -> str:
    return f"{n} {name}" + ("" if n == 1 else "s")


def duration(seconds: float, *, approximate: bool) -> str:
    """Return a phrase for a positive span within the reference window."""
    if type(seconds) not in (int, float) or not 0 < seconds <= 3600 or not isfinite(seconds):
        raise ValueError("Invalid comparison interval")
    if approximate:
        tenths = int(round(seconds / 60, 1) * 10 + 0.5)
        if not tenths:
            return "within seconds"
        if tenths < 10:
            return f"in about {_unit((tenths * 6 + 2) // 5 * 5, 'second')}"
        halves = (tenths + 2) // 5
        if halves == 120:
            return "in about an hour"
        if halves in (2, 3):
            return "in about a minute" + (" and a half" if halves == 3 else "")
        return f"in about {halves / 2:g} minutes"
    if seconds < 1:
        return "in less than 1 second"
    if seconds == 3600:
        return "in 1 hour"
    minutes, remainder = divmod(int(seconds), 60)
    parts = [_unit(n, unit) for n, unit in ((minutes, "minute"), (remainder, "second")) if n]
    phrase = " and ".join(parts)
    if seconds != int(seconds):
        phrase += " plus a fraction of a second"
    return "in " + phrase


def _change(delta: int) -> str:
    if delta == 0:
        return "was unchanged"
    return ("rose " if delta > 0 else "fell ") + _unit(abs(delta), "point")


def comparison_valid(m: dict, at: str, score: int) -> bool:
    try:
        span = m["observed_span_seconds"]
        current = datetime.fromisoformat(at)
        reference = datetime.fromisoformat(m["reference_at"])
        return (
            type(span) in (int, float) and 0 < span <= 3600
            and current.utcoffset() is not None and reference.utcoffset() is not None
            and span == (current - reference).total_seconds()
            and m["current_bucket_start_utc"] == at
            and m["comparison_basis"] == "recent_recorded_display_score_v1"
            and m["current_display_score"] == score
            and type(m["reference_advanced"]) is bool
            and all(type(v) is int and 0 <= v <= 100 for v in (
                score, m["current_display_score"], m["previous_display_score"], m["reference_display_score"]))
            and type(m["delta_points"]) is int and type(m["recent_delta_points"]) is int
            and score - m["reference_display_score"] == m["recent_delta_points"]
            and score - m["previous_display_score"] == m["delta_points"]
        )
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def prepare_reading(payload: dict) -> dict | None:
    """Use only this observation, never a later sensor state or inferred alert."""
    m, caps = payload["movement"], payload.get("caps")
    if not caps or payload.get("availability") != "available":
        return None
    score = payload["score"]["display_score"]
    at = payload["published_at"]
    notice = warning(caps, payload.get("environmental_evidence"))
    result = {
        "schema": 1, "at": at, "score": score, "warning": notice,
        "reasons": list(caps["classification_cap_reasons"]),
        "evidence": payload.get("environmental_evidence"),
        "applied": caps["score_cap_applied"], "status": m["status"],
    }
    if m["status"] == "baseline":
        result.update(closed=m["detail_text"], opened=m["detail_text"])
        return result
    if not comparison_valid(m, at, score):
        result.update(status="unavailable", closed="Comparison unavailable.", opened="Comparison unavailable.")
        return result
    span = m["observed_span_seconds"]
    start = m["reference_display_score"]
    result.update(span=span, start=start, previous=m["previous_display_score"],
                  advanced=m["reference_advanced"], reference=m["reference_at"])
    context = "The recorded starting point moved forward. " if m["reference_advanced"] else ""
    changes = (
        f"the score {_change(m['recent_delta_points'])} overall, from {start} to {score}. "
        f"It {_change(m['delta_points'])} on the last update."
    )
    for key in ("closed", "opened"):
        timing = duration(span, approximate=key == "closed")
        result[key] = f"{context}{timing.capitalize()}, {changes}"
    return result
