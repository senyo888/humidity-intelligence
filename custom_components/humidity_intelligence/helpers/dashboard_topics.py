"""Public, telemetry-free meanings of the revision 68 through 77 HI cards.

Only versioned product facts belong here. No HA context, source names, service
calls, live readings or text supplied by a client are interpolated.
"""
from __future__ import annotations

from dataclasses import dataclass

GUIDE_REVISION = 77
COMPATIBLE_GUIDES = (68, 69, 70, 71, 72, 73, 74, 75, 76, GUIDE_REVISION)
LAYOUTS = ("v2_mobile", "v2_tablet", "standalone")
CONTROL = "hi_explain_control"
GUIDANCE = "hi_explain_ventilation_guidance"
MOVEMENT = "hi_explain_stability"
HUMIDIFICATION = "hi_get_humidification"
MONITORING = "hi_get_output_monitoring"


@dataclass(frozen=True)
class Topic:
    label: str
    meaning: str
    navigation: str = ""
    live: str | None = None
    standalone: bool = False


_RISK = (
    " OK is green, Watch yellow, Risk and Danger red. Read the level. Grey can mean missing evidence."
    " The highest level can be known even if the room is unknown."
)
_RISK_HISTORY = (
    "Tap for the level and source. View history separates the risk ribbon from the room timeline."
    " Room colours identify rooms, not severity. They can change at different times."
)
_CHIP = (
    "When guidance is enabled, tap for the snapshot and available history."
    " A hold can open Home Assistant details. A snapshot can outlast a change in readings."
)
_HOLD = (
    " Hold and release the logo to request a shared pause or resume."
    " This needs permission. Check for confirmation. A denied request is refused."
    " If unconfirmed, the outcome is unknown."
)
_FULL_LOGO = "Tap the logo for Whole house, then select a room for options or calculation evidence."
_MINI_LOGO = "Tap the standalone logo for the compact graph. Tap its readings or headline for full guidance."
_ZONE = (
    " Its badge stays visible when inactive. The highlight follows the controller."
    " An alert can emphasise several badges. A highlight alone cannot confirm operation."
)
_ZONE_HISTORY = (
    "Tap for an explanation. View history follows the resolved zone humidity source, possibly a fallback."
    " Check the source before calling it a zone average. Use Current Air Control history for past modes."
)


def logo_tap(layout: str | None) -> str:
    if layout == "standalone":
        return _MINI_LOGO
    if layout:
        return _FULL_LOGO
    return _FULL_LOGO + " " + _MINI_LOGO


def logo_gesture(layout: str | None) -> str:
    return logo_tap(layout) + _HOLD


def drift_colour(layout: str | None) -> str:
    mobile = "Mobile glows red from 5 pp. The value turns red from 6 pp and the border from 6.5 pp."
    tablet = "Tablet uses red for the glow, border and value from 6 pp."
    return " ".join(s for key, s in (("v2_mobile", mobile), ("v2_tablet", tablet))
                    if not layout or key == layout)


TOPICS = {
    "overview": Topic(
        "HI dashboard",
        "Humidity Intelligence tracks humidity, condensation and mould risk. It explains ventilation"
        " decisions, when opening a window might help and whether more moisture is needed."
        " From the top, look for the four humidity and risk badges, Current Air Control, then"
        " Ready, Zone 1, Zone 2 and AQ. System, Stability Score and Manual sit above optional Outputs"
        " and the revision footer. Start with the logo for windows or the reason for equipment decisions.",
    ),
    "top": Topic(
        "Top row",
        "From left to right, Humidity is the house average, Condensation and Mould show the highest"
        " reported risks, and 7 Day Drift compares humidity with the past week."
        " A comfortable house average can coexist with a damp room. The two risk sources can differ.",
        "Tap a badge for its explanation before opening its history.",
    ),
    "humidity": Topic(
        "Humidity",
        "The first top badge is the available house average in % RH. Blue is below the active target,"
        " green within it, yellow above it and red the high-risk band. Targets follow the profile."
        " A missing bound limits the comparison. Outside 0–100% RH the value is unreliable.",
        "Tap for the average and available target bounds. View history opens the mapped house humidity.",
    ),
    "condensation": Topic(
        "Condensation",
        "The second top badge shows the highest reported risk as room temperature approaches dew point."
        " It cannot confirm water on a surface." + _RISK, _RISK_HISTORY,
    ),
    "mould": Topic(
        "Mould",
        "The third top badge combines humidity and proximity to dew point to estimate mould risk."
        " Watch does not mean mould was found." + _RISK, _RISK_HISTORY,
    ),
    "drift": Topic(
        "7 Day Drift",
        "Top right shows house humidity minus its seven-day mean in percentage points (pp)."
        " Positive means higher, negative lower and zero equal. The target tells you whether that helps."
        " Below 0.5 pp in either direction the border is neutral, then usually amber above or light blue below."
        " Red emphasis depends on magnitude in either direction. Check the signed pp and layout."
        " Baseline is history coverage, not humidity. Waiting for history means no usable progress yet."
        " Setup needed points to the statistics helper. Unavailable means unusable evidence.",
        "Tap for the comparison. View history shows recorded drift. Hold for entity details.",
    ),
    "logo": Topic(
        "Ventilation logo",
        "The logo compares indoor and outdoor temperature and humidity for window advice."
        " The headline gives advice, with a reason or exception below. Gold means airing could help,"
        " teal marks an opening in use, rust advises caution or closing, blue indicates on target or no need,"
        " and grey can mean mixed, uncertain or incomplete evidence. Pink-purple means a shared pause"
        " that survives restart. Red means an alert takes priority even during a pause."
        " Follow the CO alert if shown. Colour alone cannot identify the alert."
        " A pale keyboard focus glow is separate from the coloured status panel border.",
        live=GUIDANCE, standalone=True,
    ),
    "rooms": Topic(
        "Whole house and room advice",
        "Alerts and qualified closing advice take priority. Otherwise more than half the included rooms"
        " can determine the headline. Waiting rooms remain in the total and a combined space counts once."
        " Most rooms on target can coexist with one that would benefit from airing."
        " No need to vent needs agreement and qualifying coverage. Outdoor RH alone cannot decide this.",
        "Open full guidance, select the room and check its evidence and any exceptions.",
        GUIDANCE, True,
    ),
    "logo_and_aq": Topic(
        "Window advice and AQ",
        "The logo concerns windows. The AQ chip shows air-quality activity."
        " Another priority can own the equipment response. Check the control reason.",
    ),
    "contact": Topic(
        "Closed contact",
        "Closed beside a window or exterior door is its contact’s reported position."
        " A closed window and an open door are separate observations. Unknown is not closed.",
        standalone=True,
    ),
    "closing": Topic(
        "Consider closing",
        "This is advice for a reported open window or door with adverse guidance. It moves nothing."
        " Recheck humidity before closing asks for another look."
        " An opening in use alone does not prove improvement or a physical effect.",
        standalone=True,
    ),
    "close": Topic(
        "Close button",
        "Close or × dismisses the current details. A graph can return to the selected room."
        " It never changes a contact, equipment or the advice pause.", standalone=True,
    ),
    "graph": Topic(
        "Indoor target graph",
        "Humidity increases left to right and temperature bottom to top. The filled marker is indoors,"
        " the outlined marker outdoors. A lit centre ring means the indoor pair is in both bands."
        " Last reported can mean a value has not qualified. Four readings on a common timing basis"
        " must be within 15 minutes and span at most ten minutes. Refreshing cannot renew them.",
        "Read Calculation and sample evidence for the time basis. The 24-hour temperature and humidity"
        " graphs compare house and outdoor readings even when opened from a room.", standalone=True,
    ),
    "effort": Topic(
        "System effort",
        "Zone demand is a request. On is a Home Assistant observation."
        " Requested extraction minutes and observed fan-on minutes have separate coverage."
        " Other controls can start a shared fan. Overlap does not identify the cause or prove airflow.",
        "Check both histories and gaps in System effort.", standalone=True,
    ),
    "control": Topic(
        "Current Air Control",
        "READY means normal monitoring."
        " The panel is pale normally, blue for Zone 1, green for Zone 2, purple for AQ,"
        " amber for GATE or unavailable telemetry, yellow for pause and red for an alert."
        " A gate restricts control. TELEMETRY UNAVAILABLE means missing usable evidence."
        " UNKNOWN means the card cannot interpret the mode.",
        "Read the reason for the decision. Current Air Control history tracks modes and reasons, not fan state.",
        CONTROL,
    ),
    "reason": Topic(
        "Control reason",
        "Read the headline and lines for the condition, chosen or blocked response and limits."
        " CO emergency has highest priority. Moisture alerts precede ordinary zones and AQ."
        " A competing AQ flag or a separate humidifier request may coexist with one selected ventilation response."
        " A request cannot prove operation. The card tries the structured reason, full reason and usable"
        " state before Reason unavailable.",
        "Check Current Air Control history for recorded decisions and separate output history for equipment.",
        CONTROL,
    ),
    "humidifier": Topic(
        "Humidifier and isolation chips",
        "Requested is demand, On is a Home Assistant observation. Neither proves mist."
        " Idle, Retrying, Stopping, Isolated, Degraded, Fault and Unknown describe reconciliation."
        " Fan and humidifier isolation restrict their respective outputs independently.",
        _CHIP, HUMIDIFICATION,
    ),
    "readings": Topic(
        "Measurement strips",
        "The strips inside Current Air Control can show air quality, house and level humidity and optional"
        " temperatures or trends. Missing mappings can hide a row. A dash is no reading, not zero.",
        _CHIP,
    ),
    "humidity_strip": Topic(
        "Humidity strip",
        "Distinguish the house average, level and individual room readings in % RH."
        " Read a delta with its named room. An absent average cannot be replaced by another room."
        " The humidity profile sets the bands. An unknown target can leave a valid number neutral.", _CHIP,
    ),
    "temperature": Topic(
        "Temperature strip",
        "Optional temperature chips use the configured comfort band and displayed unit."
        " A slope shows a measured trend over time, not a forecast. A missing band can leave the number neutral."
        " A missing row may simply be disabled.", _CHIP,
    ),
    "pollution": Topic(
        "Air quality readings",
        "The air quality row in Current Air Control shows the available readings and their units."
        " IAQ is an indoor air quality index. IAQ and VOC indices are not concentrations."
        " PM2.5, VOC concentration and CO each need their own units. A pollutant chip can be lit"
        " while a higher priority controls ventilation. An average cannot rule out a CO alert.", _CHIP,
    ),
    "lower": Topic(
        "Lower status badges",
        "Below Current Air Control, Ready, Zone 1, Zone 2 and AQ remain visible when inactive."
        " They explain status. More than one can highlight during an alert. Read the reason to see which won.",
        "Tap for an explanation first. History needs a mapped source. Use the status panel for mode history.",
    ),
    "ready": Topic(
        "Ready",
        "First below the panel. Ready means normal monitoring. It cannot confirm all equipment or sensors are healthy.",
        "Tap for an explanation. View history opens house humidity. Use Current Air Control for mode history.",
        CONTROL,
    ),
    "zone1": Topic("Zone 1", "First moisture zone below the panel, internally cooking." + _ZONE, _ZONE_HISTORY, CONTROL),
    "zone2": Topic("Zone 2", "Second moisture zone below the panel, internally bathroom." + _ZONE, _ZONE_HISTORY, CONTROL),
    "aq": Topic(
        "AQ",
        "Air-quality context at the right below the panel. A metric reading, the selected AQ response"
        " and a CO emergency are different. Check the control reason for priority.",
        "Tap for an explanation. History separates available house IAQ, PM2.5, VOC and CO series."
        " Check units and gaps. Enhanced AQ, risk and control histories offer 24 hours or 7 days.", CONTROL,
    ),
    "system": Topic(
        "System",
        "Armed enables automatic control. A restriction can still block an action. Disabled turns off ordinary automation.",
        "On the left below the status row, tapping a known state toggles it. Unknown or unavailable cannot toggle."
        " Hold for entity details.",
    ),
    "stability": Topic(
        "Stability Score",
        "In the centre below the status badges, valid samples build a rolling 72-hour baseline."
        " Collection restarts on entry reload or restart. Progress counts valid samples."
        " Disabled hides the score for your account while collection continues."
        " The halo is white for Excellent, green for Good, amber for Unstable and red for Poor."
        " Partial qualifies the evidence. The latest change colour can differ from net movement."
        " A better score cannot clear an alert.",
        "Tap for details and calculations. Hold to change only your display preference. Sampling continues.",
        MOVEMENT,
    ),
    "manual": Topic(
        "Manual",
        "On the right below the status badges, Auto and Manual identify who owns ordinary outputs."
        " In Manual a person or another automation can own them. Read the reason for specific restrictions.",
        "Tap a known state to change ownership. Hold opens Home Assistant entity details.",
    ),
    "outputs": Topic(
        "Outputs",
        "Below the controls, native Outputs lists mapped devices and reported states."
        " On may include a fan percentage, even zero, or a preset. Missing, unknown, unavailable and off differ."
        " Starting with revision 75, the card labels restored and assumed states as unknown."
        " From revision 77, Auto takes precedence over a retained fan percentage."
        " Adaptive Outputs summarises notices, affected devices and coverage. No notices cannot prove health."
        " Hidden or alert-only details do not imply everything is off.",
        "Tap native Outputs to expand or collapse the view. Outputs & controls opens the adaptive list."
        " Controls inside can operate equipment. Reading this explanation changes nothing.", MONITORING,
    ),
    "adaptive": Topic(
        "Outputs & controls",
        "Adaptive monitoring can be unmonitored, incomplete or lose coverage."
        " Several reports can concern one device. A device reporting On may also need attention."
        " Zero notices is not proof of health.",
        "Open Outputs & controls for the list. Its device controls can operate equipment.", MONITORING,
    ),
    "footer": Topic(
        "Revision footer",
        "I can’t see your saved card. Check the bottom left. UI current means its revision matches"
        " installed HI. UI update means a newer compatible card is available. UI differs means the"
        " revisions differ without a confirmed upgrade path. Use the matching export from HI."
        " UI unverified means HI couldn’t check the revision. The separate indicator on the right"
        " is for Marketplace or HACS software updates.",
        "Tap for details. View update, when available, opens the provider’s details.",
    ),
}
