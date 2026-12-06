"""Reported moisture comparison over liquid water at approximately common pressure."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

MAX_AGE = 15 * 60
MAX_SPREAD = 10 * 60


@dataclass(frozen=True)
class Channel:
    value: float
    unit: str
    exposure: str
    sample_s: float | None
    bridge_s: float | None = None
    exact_celsius: Fraction | None = None

    contributors: tuple[Channel, ...] = ()

    @property
    def oldest_stamp(self):
        return self.bridge_s if self.bridge_s is not None else self.sample_s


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


def rh_at_temperature(pair, temperature):
    """Estimate the RH of the reported air at a different temperature."""
    if pair.temperature.value == temperature:
        return pair.humidity.value
    return 100 * vapour(pair.temperature.value, pair.humidity.value) / vapour(temperature, 100)


def displayed_rh(value):
    """Match the card's one-decimal Intl.NumberFormat for nonnegative RH."""
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def measured_channels(*pairs):
    return [part for pair in pairs for reading in (pair.temperature, pair.humidity)
            for part in (reading.contributors or (reading,))]


def timing_spread(readings, basis):
    times = [c.sample_s for c in readings]
    if max(times) - min(times) > MAX_SPREAD:
        return "misaligned"
    if basis == "ha_report":
        bridge = [c.bridge_s for c in readings]
        if max(bridge) - min(bridge) > MAX_SPREAD:
            return "delayed"
    return "aligned"


def compare(room, outdoor):
    readings = measured_channels(room, outdoor)
    if timing_spread(readings, "physical_sample") != "aligned":
        return None, f"The {'four ' if len(readings) == 4 else ''}physical sample times span more than {MAX_SPREAD // 60} minutes."
    # Compare at the RH precision shown in the guidance panel.
    incoming = displayed_rh(rh_at_temperature(outdoor, room.temperature.value))
    indoor = displayed_rh(room.humidity.value)
    if incoming < indoor:
        return "lower", None
    if incoming > indoor:
        return "higher", None
    return "overlap", None
