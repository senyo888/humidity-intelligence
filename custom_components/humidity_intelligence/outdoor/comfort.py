"""Compare incoming moisture with the active indoor humidity band."""

import math
from fractions import Fraction

from .physics import displayed_rh, finite, rh_at_temperature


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


def cold_outdoor_hold(indoor, outside, temp_band):
    """Withhold otherwise favourable advice unless the room is above its target."""
    return indoor - outside > 3 and (not temp_band or indoor <= Fraction(str(temp_band[1])))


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
        return effect + overshoot + " Outdoor air quality and opening conditions are unmonitored."
    if impact == "away":
        return {"low": "Outdoor air could dry this room further.",
                "high": "Outdoor air could raise humidity further."}.get(
                    need, "Humidity is in range. Keeping a window open could take it outside the target.")
    if impact == "steady":
        return "Humidity is on target. Venting this room can wait."
    return "The reported moisture levels are similar."


def _projection_effect(need, warmer, projected, rh_band):
    if projected >= 100:
        return "saturation"
    if (need == "high" and not warmer) or (need == "low" and warmer):
        return "worse"
    if rh_band[0] <= projected <= rh_band[1]:
        return "fit"
    if (need == "high" and projected >= rh_band[0]) or (need == "low" and projected <= rh_band[1]):
        return "closer"
    return "worse"


def room_options(room, rh_band, temp_band, airing, gate):
    """Estimate warming or cooling without adding or removing water vapour."""
    if gate:
        return dict.fromkeys(("airing", "warming", "cooling", "waiting"), gate), gate
    unknown = "The estimate needs a qualified indoor pair and both target bands."
    options = {"airing": airing, "warming": unknown, "cooling": unknown,
               "waiting": "A later qualified room reading can show whether conditions have changed."}
    if not room or not temp_band:
        return options, "Indoor temperature estimate unavailable."
    t, h = room.temperature, room.humidity
    need = band_position(h.value, rh_band)
    tl, th = temp_band
    in_comfort = tl <= t.value <= th
    if need == "in" and in_comfort:
        options["waiting"] = "Both readings are within target. The next room reading can show whether they stay there."
    rank = {"fit": 0, "closer": 1, "worse": 2, "saturation": 3}
    chosen = {}
    for tick in range(math.ceil(10 * tl), math.floor(10 * th) + 1):
        dest = tick / 10
        delta = dest - t.value
        if abs(delta) <= 1e-9:
            continue
        key = "warming" if delta > 0 else "cooling"
        projected = rh_at_temperature(room, dest)
        outcome = _projection_effect(need, delta > 0, projected, rh_band)
        shortfall = max(0, rh_band[0] - projected, projected - rh_band[1]) if outcome == "closer" else 0
        order = (rank[outcome], shortfall, abs(delta))
        if key not in chosen or order < chosen[key][0]:
            chosen[key] = order, dest, projected, outcome
    outcomes = {"fit": "The estimate fits both targets.", "closer": "Humidity moves closer to target.",
                "worse": "Humidity would move away from target."}
    for key, direction in (("warming", "warmer"), ("cooling", "cooler")):
        if key not in chosen:
            options[key] = f"No distinctly {direction} temperature fits within the comfort band."
            continue
        _, dest, projected, outcome = chosen[key]
        if outcome == "saturation":
            options[key] = f"At {dest:g} °C, condensation is possible."
            continue
        options[key] = f"At {dest:g} °C, about {displayed_rh(projected):.1f}% RH. " + outcomes[outcome]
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
    return options, summary


def valid_temperature_band(band):
    return (isinstance(band, (list, tuple)) and len(band) == 2
            and all(finite(value) for value in band) and 0 <= band[0] < band[1] <= 50)
