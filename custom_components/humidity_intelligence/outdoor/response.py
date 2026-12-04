"""Observe a room's response to its reported openings. No equipment actions."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .physics import MAX_AGE, measured_channels

REVIEW_SECONDS = 30 * 60
MINUTE = 60
# A routine control evaluation may revisit the same HA event a few callbacks later.
CONTROL_RECHECK_SECONDS = 5


@dataclass(frozen=True)
class Evidence:
    humidity_times: tuple[float, ...]
    valid_until: float
    overshoot: bool
    members: tuple[str, ...] = ()

    @classmethod
    def from_pairs(cls, indoor, outdoor, overshoot, members=()):
        humidity = indoor.humidity.contributors or (indoor.humidity,)
        return cls(tuple(c.oldest_stamp for c in humidity),
                   min(c.oldest_stamp for c in measured_channels(indoor, outdoor)) + MAX_AGE, overshoot, members)

    def stage_signature(self, row, result):
        openings = tuple((o["name"], o["kind"], o["position"]) for o in row["openings"])
        return (openings, tuple(result["target_band"]), tuple(result.get("temperature_band") or ()),
                row["timing_basis"], row["direction"], self.overshoot, self.members)


@dataclass
class Stage:
    signature: tuple
    start: float
    valid_until: float
    last_seen: float
    previous: tuple = ()
    points: deque = field(default_factory=lambda: deque(maxlen=42))

    def matches(self, signature, evidence, now):
        return (self.signature == signature and self.last_seen <= now <= self.valid_until
                and len(self.previous) in (0, len(evidence.humidity_times)))

    def observe(self, now, evidence, distance):
        self.last_seen = now
        self.valid_until = evidence.valid_until
        times = evidence.humidity_times
        stamp = min(times)
        # An aggregate needs a new observation of each constituent. A heartbeat,
        # a new outdoor reading or a reread of the same helper adds no evidence.
        if stamp < self.start or (self.previous and
                not all(new > old for new, old in zip(times, self.previous, strict=True))):
            return
        self.previous = times
        if self.points and stamp - self.points[-1][0] < MINUTE:
            return
        self.points.append((stamp, distance))

    def trend(self, now):
        if now - self.start < REVIEW_SECONDS:
            return "watching"
        recent = [(t, d) for t, d in self.points if now - REVIEW_SECONDS - MINUTE <= t <= now]
        if len(recent) < 4:
            return "watching"
        start, end = recent[0], recent[-1]
        span = end[0] - start[0]
        if span < 20 * MINUTE or end[0] < now - 5 * MINUTE:
            return "watching"
        middle = min(recent[1:-1], key=lambda p: abs(p[0] - (start[0] + end[0]) / 2))
        if min(middle[0] - start[0], end[0] - middle[0]) < 5 * MINUTE:
            return "watching"
        values = [d for _, d in recent]
        # Use the displayed RH precision only as a noise floor. A reversal in a
        # moving series makes a straight-line projection unsuitable.
        if end[1] <= 0.1:
            return "watching"
        spread = max(values) - min(values)
        if spread <= 0.100001:
            return "open_another"
        low = high = values[0]
        rising = falling = False
        for d in values[1:]:
            rising |= d > low + 0.100001
            falling |= d < high - 0.100001
            if rising and falling:
                return "watching"
            low, high = min(low, d), max(high, d)
        progress = [(a[1] - b[1]) * REVIEW_SECONDS / (b[0] - a[0])
                    for a, b in ((start, middle), (middle, end))]
        if min(progress) > 0 and min(progress) + 1e-6 >= end[1]:
            return "improving"
        return "open_another" if max(progress) + 0.1 < end[1] else "watching"


def next_window(names, additional):
    if len(names) == 1:
        return f"Consider opening {names[0]}."
    prefix = "Open one more window" if additional else "Open one window"
    return f"{prefix}. Choose from {', '.join(names)}."


def opening_headline(opened):
    kinds = {opening["kind"] for opening in opened}
    if kinds == {"door"}:
        return "Exterior door open" if len(opened) == 1 else "Exterior doors open"
    if kinds == {"window"}:
        return "Window open" if len(opened) == 1 else "Windows open"
    return "Openings in use"


def shared_opening_headline(rooms):
    if len(rooms) > 1 and all(room["window_action"] == "watching" for room in rooms):
        return opening_headline([opening for room in rooms for opening in room["openings"]
                                 if opening["position"] == "open_confirmed"])
    headlines = {room["window_headline"] for room in rooms}
    if len(headlines) == 1:
        return headlines.pop()
    if all(room["window_action"] == "open_another" for room in rooms):
        return "Consider opening a window"
    return "Openings in use"


class WindowResponse:
    def __init__(self):
        self.stages = {}

    def update(self, result, samples, now, *, decision_pending=False):
        active = {}
        for row in result["rooms"]:
            openings = row.get("openings") or []
            if not openings:
                continue
            opened = [o for o in openings if o["position"] == "open_confirmed"]
            candidates = sorted(o["name"] for o in openings if o["position"] == "closed" and o["kind"] == "window")
            key = row["key"]
            evidence = samples.get(key)
            signature = evidence.stage_signature(row, result) if evidence else None
            stage = self.stages.get(key)
            continuous = evidence and stage and stage.matches(signature, evidence, now)
            if decision_pending:
                # Keep an already qualified interval silent during the native handoff.
                # Repeated callbacks cannot extend the deadline or add observations.
                if continuous:
                    stage.valid_until = min(stage.valid_until, evidence.valid_until, now + CONTROL_RECHECK_SECONDS)
                    stage.last_seen = now
                    active[key] = stage
                continue
            if row["status"] == "adverse" and opened and row["direction"]:
                row.update(window_action="consider_closing",
                           window_message="Consider closing " + ", ".join(o["name"] for o in opened) + ".")
                continue
            if row["status"] != "conditional" or not row["direction"]:
                continue
            unknown = [o["name"] for o in openings if o["position"] not in ("closed", "open_confirmed")]
            if not opened:
                if unknown:
                    row.update(window_action="check_positions", window_message="Check the position of " + ", ".join(unknown) + ".")
                elif candidates:
                    row.update(window_action="open_first", window_message=next_window(candidates, False))
                continue
            headline = opening_headline(opened)
            scope = ", ".join(o["name"] for o in opened)
            position = f"{scope} {'is' if len(opened) == 1 else 'are'} open."
            action = "watching"
            message = f"{position} Watching humidity."
            if unknown:
                message = f"{position} Window advice needs the position of {', '.join(unknown)}."
            if evidence and not unknown:
                band = result["target_band"]
                rh = row["indoor"][1]
                distance = max(band[0] - rh, rh - band[1], 0)
                if not continuous:
                    stage = Stage(signature, now, evidence.valid_until, now)
                active[key] = stage
                stage.observe(now, evidence, distance)
                trend = stage.trend(now)
                if trend == "improving":
                    action, headline = trend, "Humidity improving"
                    message = f"{position} Humidity is moving towards target."
                elif trend == "open_another" and candidates and not evidence.overshoot:
                    has_open_window = any(o["kind"] == "window" for o in opened)
                    action = trend
                    headline = "Consider another window" if has_open_window else "Consider opening a window"
                    message = next_window(candidates, has_open_window)
            row.update(window_action=action, window_headline=headline, window_message=message)
        self.stages = active
        responses = [r for r in result["rooms"] if r.get("window_headline")]
        if responses and result.get("cause") != "alert" and result["whole_house_qualified"] and len(responses) == len(result["rooms"]):
            result["house_caption"] = shared_opening_headline(responses)
            result["house_note"] = ("Each room has an opening in use. "
                                    "Check each room for its current window advice.")
