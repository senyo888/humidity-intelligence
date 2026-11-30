# Ventilation guidance

Ventilation guidance compares the moisture in outdoor air with the needs of your
HI rooms. Enable it in **Settings → Sensors → Ventilation guidance**, or choose
the same optional item during first setup. Select temperature and relative
humidity from one co-located outdoor instrument. Confirm whole-house coverage
only if that exposure represents the incoming air for the whole house.

HI includes existing and future rooms from your indoor mappings. Select any
exceptions under **Rooms to exclude**. On an existing installation, choose
**Keep guidance settings**, then **Save changes** on the main Settings page.
During first setup, keeping guidance returns to Sensors. Add your first indoor
sensor if needed, then continue the setup wizard. If you open **Add sensor**
by mistake, **Back to Sensors without adding** keeps earlier edits in the
session. The guidance form's Back action discards that form's edits. To turn
guidance off, choose **Turn off ventilation guidance**, then **Save changes**.

## Reading the dashboard

Use a fresh V2 Mobile or Tablet Manual-card export to see the centred logo,
airing advice, a short explanation and the current humidity target. Tap the logo for
**Whole house**, then choose a room. On narrow screens, the guidance headline
stays above the round graph. Tap it to read the explanation. Below **Calculation
and sample evidence**, expand **Compare room options** or **System effort** to
see its details. Wider screens show these sections in full. The graph shows humidity horizontally and
temperature vertically. The filled indoor and outlined outdoor marks have
numeric equivalents. Each marker requires a usable pair. When a room pair lacks
sample evidence, the dialog can still label its values as last reported. The
comfort circle represents the active temperature and humidity target bands. House
readings come from HI's native house averages. The room selector retains eligible
rooms if a different room loses its readings.

An active HI alert turns the logo red. Otherwise, the first applicable colour
in the table wins. When the advice applies to only some rooms, the logo names
how many. Open **Whole house** for the coverage and choose a room for its verdict.

| Colour | What the qualified readings say |
| --- | --- |
| Gold | Opening windows may help move humidity towards target. Check outdoor conditions. |
| Blue | Humidity is on target and airing can wait. |
| Rust | Opening windows could move humidity away from target. |
| Frosted grey | HI is waiting for a clear comparison or a current control decision. |

Press and hold the logo on Mobile, Tablet or the mini-card, then release to
pause airing advice for this HI installation. Repeat to resume. The same action is available as a
button in the full panel. The pause is shared across dashboards and survives
a restart. Readings and history remain available. A paused logo is pink-purple.
If you pause during an alert, the card explains that the logo stays red until
the alert clears, then turns pink-purple.

Tap the round graph to open the indoor target and its key on their own. Closing
this view returns to the same room on the full page. On the ventilation mini-card,
tap the logo for the compact whole-house graph or tap the rest of the card for
full guidance.

At the bottom of either full page, open **Graphs** and choose **Temperature** or
**Humidity**. Each chart compares the native house average and the configured
outdoor sensor for the last 24 hours, including when a room is selected.
Each trace starts at its first usable record in the period. Gaps mark unavailable
states. A sensor with no recorded updates in the period has no trace.
A source registry change can shorten its visible history so earlier readings from
a different sensor cannot appear under the same name.
The eligibility window for airing advice applies to the live comparison.

The moisture comparison uses unrounded vapour-pressure ranges at approximately
common pressure. A humid room may benefit from cold outdoor air even when
outdoor relative humidity is high. A dry room may benefit from air containing
more moisture. The dialog compares airing, warming, cooling and waiting against the active bands.
Open **Outdoor moisture** for the expected RH of incoming air at room temperature.
Indoor PM2.5 uses the room's mapped particle readings, or the available complete
set of mapped sensors for the house. Outdoor particles, rain and opening position
are unmonitored.
An incomplete pair, overlapping uncertainty, mixed room needs, or a missing
house average has its own explanation.

Under **Show system effort on**, select the full Mobile and Tablet cards, the
ventilation mini-card, both, or neither. Full cards are selected by default.
The selection changes the display. The last-hour numbers and gauges distinguish humidity extraction requested by HI
from on-time reported by the mapped extract fan. Each shows how many minutes
were observed and how many are missing. Coverage builds as guidance runs and
starts again after a restart or entry reload.

A missing role directs you to guidance setup. A mapped provider with missing
sample details, stale readings or unavailable values identifies the affected
measurement and rooms. Open the detail to see what needs attention.

Once enabled, window advice stays available during normal zone extraction,
an air-quality response, Manual and Alert-only. You decide
whether to open a window. Manual keeps its usual equipment controls. Alert-only
needs no Manual switch. HI continues to control its equipment from its own
readings. During a moisture alert, the panel can offer a short airing for the
affected room when its fresh measurements support drying. Check outdoor air
quality and opening conditions first. During a CO emergency, follow the CO
alert. Stale readings withhold the affected comparison. Status and measurement chips still open
the native HI snapshot, recorded reason and history. Holding a chip opens Home
Assistant more-info. System, Manual and Outputs retain their existing actions.
V1 retains its native layout and reports indoor humidity relative to target.

## What qualifies a measurement

Each source must be a registered, enabled sensor of the corresponding device
class. Numeric temperature in °C or °F and relative humidity in % are supported.
The first slice uses a conservative liquid-water model within 0–50 °C, including
temperature uncertainty. All four physical samples must be at most 15 minutes
old and within five minutes of each other. HI checks the physical observation time each sensor reports. Sensors can report more often. These are eligibility limits for this
comparison. They do not establish a physical sensor's accuracy.

| Provider attribute | Meaning |
| --- | --- |
| `sampled_at` | Physical observation time as Unix seconds or a timezone-aware ISO timestamp |
| `sample_exposure` | A nonempty exposure identity shared by the temperature and RH channels of the same pair |
| `sample_uncertainty` | Documented nonnegative measurement error in °C for temperature, or percentage points for RH |

An HA update timestamp alone cannot qualify a physical sample. A provider
without the required metadata can be selected and its comparison will show
what is missing. Sources with an ambiguous mapping, conflicting exposure,
restored state, unsupported units, expired samples or missing evidence withhold
the affected comparison. Whole-house advice requires every configured room
to be included and qualify, with representative outdoor coverage and available
native house averages.

Outdoor selections follow registry identities through renames. A reused entity
ID needs explicit selection. Indoor roles follow the HI sensor configuration.
If a previously mapped indoor provider is replaced or was initially unregistered,
review **Accept replacement indoor sensors for guidance** before using its evidence.
Downloads of HI diagnostics include aggregate coverage and advisory status.

## Existing dashboards

The feature defaults off. Saved YAML is static. Replace a saved card with a fresh
export after enabling or disabling guidance. If its optional sensor is missing,
the installed guidance face reports unavailable and the native chip actions
remain available. Save a copy of earlier Manual-card YAML to restore the
previous layout.
