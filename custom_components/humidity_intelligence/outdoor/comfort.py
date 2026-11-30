"""Compare incoming moisture with the active indoor humidity band."""

import math

from .physics import finite, vapour


def band_position(bounds, band):
    low, high = bounds
    if high < band[0]:
        return "low"
    if low > band[1]:
        return "high"
    if band[0] <= low and high <= band[1]:
        return "in"
    return "edge"


def effect(need, offered, band, change):
    """Classify direction and possible overshoot without predicting the final room."""
    destination = band_position(offered, band)
    if need == "edge":
        return "uncertain"
    if need == "in":
        return {"in": "steady", "edge": "uncertain"}.get(destination, "away")
    if change == "overlap":
        return "uncertain"
    wanted = "higher" if need == "low" else "lower"
    if change != wanted:
        return "away"
    if (need == "low" and offered[1] > band[1]) or (
        need == "high" and offered[0] < band[0]
    ):
        return "past"
    return "toward"


def humidity_path(room, outside_range, band, change):
    t, rh = room.temperature, room.humidity
    equivalent = (
        100 * outside_range[0] / vapour(t.value + t.error, 100),
        100 * outside_range[1] / vapour(t.value - t.error, 100),
    )
    need = band_position((rh.value - rh.error, rh.value + rh.error), band)
    return need, effect(need, equivalent, band, change), equivalent


def _rh_range(low, high):
    """Round outwards so the displayed interval never overstates precision."""
    if low >= 100:
        return "at saturation, with condensation possible"
    low = math.floor(low * 10) / 10
    if high >= 100:
        return f"{low:g}% RH to possible saturation"
    upper = math.ceil(high * 10) / 10
    upper_text = "just below 100" if upper == 100 else f"{upper:g}"
    return f"{low:g}–{upper_text}% RH"


def incoming_estimate(room, equivalent):
    return f"At {room.temperature.value:g} °C, incoming air would be {_rh_range(*equivalent)}"


def thermal_context(room, outdoor, temp_band):
    """State the temperature tradeoff using disjoint uncertainty intervals."""
    if not room or not temp_band:
        return "Temperature comparison needs a qualified indoor pair and a comfort band."
    t = room.temperature
    position = band_position((t.value - t.error, t.value + t.error), temp_band)
    context = {"low": "below", "high": "above", "in": "within", "edge": "near an edge of"}[position]
    summary = f"The room is {context} its {temp_band[0]:g}–{temp_band[1]:g} °C comfort band."
    if not outdoor:
        return summary + " The temperature effect of outdoor air is unknown."
    station = outdoor.temperature
    if station.value + station.error < t.value - t.error:
        return summary + (" Cooler outdoor air could cool this room further." if position == "low"
                          else " Outdoor air could cool this room.")
    if station.value - station.error > t.value + t.error:
        return summary + (" Warmer outdoor air could warm this room further." if position == "high"
                          else " Outdoor air could warm this room.")
    return summary + " Indoor and outdoor temperature ranges overlap."


def airing_effect(need, impact):
    if impact in ("toward", "past"):
        effect = ("Outdoor air could add moisture to this dry room." if need == "low"
                  else "Outdoor air could help this humid room dry.")
        overshoot = " Continued airing could take humidity past the target." if impact == "past" else ""
        return effect + overshoot + " Outdoor air quality and opening conditions are unmonitored."
    if impact == "away":
        return {"low": "Outdoor air would dry this room further.",
                "high": "Outdoor air would add moisture to this humid room."}.get(
                    need, "Humidity is in range. Continued airing could take it outside the target.")
    if impact == "steady":
        return "Humidity is in range. There is no humidity reason to air this room."
    return "The measurement ranges give no clear humidity benefit."


def _projection_effect(need, warmer, low, high, rh_band):
    if high >= 100:
        return "saturation"
    if (need == "high" and not warmer) or (need == "low" and warmer):
        return "worse"
    if rh_band[0] <= low and high <= rh_band[1]:
        return "fit"
    if ((need == "high" and warmer and low >= rh_band[0])
            or (need == "low" and not warmer and high <= rh_band[1])):
        return "closer"
    if need == "in" and (high < rh_band[0] or low > rh_band[1]):
        return "worse"
    return "uncertain"


def room_options(room, bounds, rh_band, temp_band, airing, gate):
    """Estimate warming or cooling without adding or removing water vapour."""
    if gate:
        return dict.fromkeys(("airing", "warming", "cooling", "waiting"), gate), gate
    unknown = "The estimate needs a qualified indoor pair and both target bands."
    options = {"airing": airing, "warming": unknown, "cooling": unknown,
               "waiting": "A later qualified room reading can show whether conditions have changed."}
    if not room or not bounds or not temp_band:
        return options, "Indoor temperature estimate unavailable."
    t, h = room.temperature, room.humidity
    need = band_position((max(0, h.value - h.error), min(100, h.value + h.error)), rh_band)
    tl, th = temp_band
    in_comfort = tl <= t.value - t.error and t.value + t.error <= th
    if need == "in" and in_comfort:
        options["waiting"] = "Both readings are within target. The next room reading can show whether they stay there."
    # A meaningful change must exceed both temperature errors and still fit the comfort band.
    rank = {"fit": 0, "closer": 1, "uncertain": 2, "worse": 3, "saturation": 4}
    chosen = {}
    for tick in range(math.ceil(10 * (tl + t.error)), math.floor(10 * (th - t.error)) + 1):
        dest = tick / 10
        delta = dest - t.value
        if abs(delta) <= 2 * t.error + 1e-9:
            continue
        key = "warming" if delta > 0 else "cooling"
        low = 100 * bounds[0] / vapour(dest + t.error, 100)
        high = 100 * bounds[1] / vapour(dest - t.error, 100)
        outcome = _projection_effect(need, delta > 0, low, high, rh_band)
        shortfall = max(0, rh_band[0] - low, high - rh_band[1]) if outcome == "closer" else 0
        order = (rank[outcome], shortfall, abs(delta))
        if key not in chosen or order < chosen[key][0]:
            chosen[key] = order, dest, low, high, outcome
    outcomes = {"fit": "The estimate fits both targets.", "closer": "Humidity moves closer to target.",
                "worse": "Humidity would move away from target.",
                "uncertain": "The humidity range could fall outside target."}
    for key, direction in (("warming", "warmer"), ("cooling", "cooler")):
        if key not in chosen:
            options[key] = f"No distinctly {direction} temperature fits within the comfort band."
            continue
        _, dest, low, high, outcome = chosen[key]
        if outcome == "saturation":
            options[key] = f"At {dest:g} °C, condensation is possible."
            continue
        central = 100 * vapour(t.value, h.value) / vapour(dest, 100)
        options[key] = (f"At {dest:g} °C, about {central:.1f}% RH (estimated range {_rh_range(low, high)}). "
                        + outcomes[outcome])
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
