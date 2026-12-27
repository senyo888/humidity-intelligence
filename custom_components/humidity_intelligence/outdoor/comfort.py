"""Compare incoming moisture with the active indoor humidity band."""

import math
from fractions import Fraction

from .physics import displayed_rh, finite, rh_at_temperature

OUTDOOR_TEMPERATURE_GAP_C = {"cold": 3, "hot": 2}


def band_position(value, band):
    if value < band[0]:
        return "low"
    if value > band[1]:
        return "high"
    return "in"


def humidity_path(room, outdoor, band, change):
    """Estimate the direction and possible overshoot from the reported readings."""
    equivalent = rh_at_temperature(outdoor, room.temperature.value)
    need = band_position(room.humidity.value, band)
    destination = band_position(equivalent, band)
    if change == "overlap":
        impact = "steady" if need == "in" else "uncertain"
    elif need == "in" and change == "lower" and destination == "low":
        near_minimum = Fraction(str(room.humidity.value)) <= Fraction(str(band[0])) + 3
        impact = "away" if near_minimum and displayed_rh(equivalent) < band[0] else "steady"
    elif need == "in":
        impact = "steady" if destination == "in" else "away"
    elif change != ("higher" if need == "low" else "lower"):
        impact = "away"
    elif (need == "low" and destination == "high") or (need == "high" and destination == "low"):
        impact = "past"
    else:
        impact = "toward"
    return need, impact, equivalent


def incoming_estimate(room, equivalent):
    rh = f"about {displayed_rh(equivalent):.1f}% RH"
    if equivalent >= 100:
        rh = "at saturation, with condensation possible"
    elif displayed_rh(equivalent) == 100:
        rh = "just below saturation"
    return f"At {room.temperature.value:g} °C, incoming air would be {rh}"


def outdoor_temperature_risk(indoor, outside, temp_band):
    """Identify incoming air that could worsen temperature at either comfort limit."""
    difference = outside - indoor
    side = "cold" if difference < 0 else "hot"
    if abs(difference) <= OUTDOOR_TEMPERATURE_GAP_C[side]:
        return None
    if not temp_band:
        return side
    low, high = (Fraction(str(limit)) for limit in temp_band)
    if side == "cold" and indoor <= min(low + Fraction(1, 2), high):
        return side
    if side == "hot" and indoor >= max(high - Fraction(1, 2), low):
        return side
    return None


def temperature_hold_gap(side, humidity, upper_target, *, opening_in_use):
    """Allow a larger cold gap while an open room still needs substantial drying."""
    if side == "cold" and opening_in_use:
        return 8 if Fraction(str(humidity)) > Fraction(str(upper_target)) + Fraction(5, 2) else 4
    return OUTDOOR_TEMPERATURE_GAP_C[side]


def temperature_hold_text(side, band, gap, *, whole_house=False):
    direction = "colder" if side == "cold" else "warmer"
    difference = f"more than {gap:g} °C {direction}"
    if not band:
        return f"Outdoors is {difference}. HI needs the room’s temperature target before advising ventilation."
    location = "every room is" if whole_house else "this room is"
    edge = f"near or below its {band[0]:g} °C minimum" if side == "cold" else f"near or above its {band[1]:g} °C maximum"
    return f"Hold off on venting. Outdoors is {difference}, and {location} {edge}."


def airing_temperature_caution(room, outdoor, temp_band):
    """Warn when outdoor air could push an already marginal temperature further out."""
    if not room or not outdoor or not temp_band:
        return ""
    indoor, outside = room.temperature.value, outdoor.temperature.value
    low, high = temp_band
    if outside < indoor <= low:
        return "May cool this room." if indoor < low else f"May drop below {low:g} °C."
    if outside > indoor >= high:
        return "Could warm this room further." if indoor > high else "Could warm this room above target."
    return ""


def thermal_context(room, outdoor, temp_band):
    if not room or not temp_band:
        return "Temperature comparison needs a qualified indoor pair and a comfort band."
    temperature = room.temperature.value
    position = band_position(temperature, temp_band)
    context = {"low": "below", "high": "above", "in": "within"}[position]
    summary = f"The room is {context} its {temp_band[0]:g}–{temp_band[1]:g} °C comfort band."
    if not outdoor:
        return summary + " The temperature effect of outdoor air is unknown."
    if outdoor.temperature.value < temperature:
        if temperature == temp_band[0]:
            return f"{summary} Room temperature may drop below {temperature:g} °C."
        return summary + " Outdoor air may cool this room."
    if outdoor.temperature.value > temperature:
        return summary + (" Warmer outdoor air could warm this room further." if position == "high"
                          else " Outdoor air could warm this room.")
    return summary + " Indoor and outdoor temperatures are the same."


def airing_effect(need, impact):
    if impact in ("toward", "past"):
        effect = ("Outdoor air could add moisture to this dry room." if need == "low"
                  else "Outdoor air could help this humid room dry.")
        overshoot = " Keeping a window open could take humidity past the target." if impact == "past" else ""
        return effect + overshoot + " Outdoor air quality and rain exposure are unmonitored."
    if impact == "away":
        return {"low": "Outdoor air could dry this room further.",
                "high": "Outdoor air could raise humidity further."}.get(
                    need, "Humidity is in range. Keeping a window open could take it outside the target.")
    if impact == "steady":
        return "This room’s humidity is within the target range. There’s no need to open a window for humidity control."
    return "The reported moisture levels are similar."


def _projection_effect(current, projected, rh_band):
    if projected >= 100:
        return "saturation"
    low, high = rh_band
    if low <= projected <= high:
        return "fit"
    # Compare at the precision shown to the resident, including overshoots.
    before = max(low - displayed_rh(current), displayed_rh(current) - high, 0)
    after = max(low - displayed_rh(projected), displayed_rh(projected) - high, 0)
    if math.isclose(before, after):
        return "unchanged" if displayed_rh(projected) == displayed_rh(current) else "same_distance"
    return "closer" if after < before else "worse"


def room_options(room, rh_band, temp_band, airing, gate):
    """Estimate warming or cooling without adding or removing water vapour."""
    if gate:
        return dict.fromkeys(("airing", "warming", "cooling", "waiting"), gate), gate, {}, None
    unknown = "The estimate needs a qualified indoor pair and both target bands."
    options = {"airing": airing, "warming": unknown, "cooling": unknown,
               "waiting": "A later qualified room reading can show whether conditions have changed."}
    if not room or not temp_band:
        return options, "Indoor temperature estimate unavailable.", {}, None
    t, h = room.temperature, room.humidity
    need = band_position(h.value, rh_band)
    tl, th = temp_band
    in_comfort = tl <= t.value <= th
    if need == "in" and in_comfort:
        options["waiting"] = "Both readings are within target. The next room reading can show whether they stay there."
    rank = {"fit": 0, "closer": 1, "unchanged": 2, "same_distance": 2, "worse": 3, "saturation": 4}
    chosen = {}
    for tick in range(math.ceil(10 * tl), math.floor(10 * th) + 1):
        dest = tick / 10
        delta = dest - t.value
        if abs(delta) <= 1e-9:
            continue
        key = "warming" if delta > 0 else "cooling"
        projected = rh_at_temperature(room, dest)
        outcome = _projection_effect(h.value, projected, rh_band)
        shortfall = max(0, rh_band[0] - projected, projected - rh_band[1]) if outcome == "closer" else 0
        order = (rank[outcome], shortfall, abs(delta))
        if key not in chosen or order < chosen[key][0]:
            chosen[key] = order, dest, projected, outcome
    outcomes = {"fit": "The estimate fits both targets.", "closer": "Humidity moves closer to target.",
                "unchanged": "Humidity shows no change at this precision.",
                "same_distance": "Humidity would cross the target range and finish just as far outside it.",
                "worse": "Humidity would move away from target."}
    # A comfortable destination can still be a poor answer to "would RH
    # improve?" when humidity is already in range. Keep this distinction
    # with the unrounded projections, independent of the window verdict.
    effect = "in_range" if need == "in" else "no_improvement"
    for key, direction in (("warming", "warmer"), ("cooling", "cooler")):
        if key not in chosen:
            options[key] = f"No distinctly {direction} temperature fits within the comfort band."
            continue
        _, dest, projected, outcome = chosen[key]
        if outcome == "saturation":
            options[key] = f"At {dest:g} °C, condensation is possible."
            continue
        note = outcomes[outcome]
        if need != "in" and outcome in ("fit", "closer"):
            effect = f"{key}_{outcome}"
        if outcome == "same_distance" and need == "in":
            note = "The estimate sits just outside the target range."
        elif outcome == "closer" and band_position(projected, rh_band) != need:
            effect = f"{key}_crossing"
            edge = "above" if projected > rh_band[1] else "below"
            note = f"Humidity moves closer but could cross {edge} the target range."
        options[key] = f"At {dest:g} °C, about {displayed_rh(projected):.1f}% RH. " + note
    summary = "No clear temperature adjustment within the comfort band."
    if need == "in" and in_comfort:
        summary = "Both readings are within target."
    else:
        for outcome, wording in (("fit", "could meet both targets"), ("closer", "could bring humidity closer to target")):
            matches = [key.capitalize() for key in ("warming", "cooling")
                       if key in chosen and chosen[key][-1] == outcome]
            if matches:
                summary = " or ".join(matches) + " " + wording + "."
                break
    return options, summary, {key: choice[-1] for key, choice in chosen.items()}, effect


def valid_temperature_band(band):
    return (isinstance(band, (list, tuple)) and len(band) == 2
            and all(finite(value) for value in band) and 0 <= band[0] < band[1] <= 50)
