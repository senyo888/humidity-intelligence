"""Conservative liquid-water comparison at approximately common pressure."""

import math
from dataclasses import dataclass

MAX_AGE = 15 * 60
MAX_SPREAD = 5 * 60


@dataclass(frozen=True)
class Channel:
    value: float
    unit: str
    exposure: str
    sample_s: float | None
    error: float | None


@dataclass(frozen=True)
class Pair:
    temperature: Channel
    humidity: Channel


def vapour(temperature, rh):
    """FAO-56 liquid-water equation at shared indoor/outdoor pressure, in kPa."""
    return 0.6108 * math.exp(17.27 * temperature / (temperature + 237.3)) * rh / 100


def finite(value):
    if type(value) not in (float, int):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def vapour_bounds(pair):
    """kPa interval for a qualified, co-located pair of measurements."""
    t, h = pair.temperature, pair.humidity
    return (
        vapour(t.value - t.error, max(0, h.value - h.error)),
        vapour(t.value + t.error, min(100, h.value + h.error)),
    )


def compare(room, outdoor, indoor_bounds, outdoor_bounds):
    times = [c.sample_s for pair in (room, outdoor) for c in (pair.temperature, pair.humidity)]
    if max(times) - min(times) > MAX_SPREAD:
        return None, f"The four physical sample times span more than {MAX_SPREAD // 60} minutes."
    if indoor_bounds[0] > outdoor_bounds[1]:
        return "lower", None
    if outdoor_bounds[0] > indoor_bounds[1]:
        return "higher", None
    return "overlap", None
