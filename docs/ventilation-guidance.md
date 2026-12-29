# Ventilation Guidance in v2.2

Ventilation guidance shows when opening a window or exterior door could bring room humidity closer to target. The cards call this venting. Enable it in **Settings → Sensors → Ventilation guidance**, or choose
the same optional item during first setup. Select temperature and relative
humidity from one co-located outdoor instrument. Confirm whole-house coverage
only if that exposure represents the incoming air for the whole house.

On the Sensors page, expand **Configured sensors** to see the current list. The settings actions are visible with the list closed.

HI includes existing and future rooms from your indoor mappings. Select any
exceptions under **Advanced settings → Rooms to exclude**. The form shows how many rooms inherit the outdoor readings. On an existing installation, choose
**Keep guidance settings**, then **Save changes** on the main Settings page.
During first setup, keeping guidance returns to Sensors. Add your first indoor
sensor if needed, then continue the setup wizard. If you open **Add sensor**
by mistake, **Back to Sensors without adding** keeps earlier edits in the
session. The guidance form's Back action discards that form's edits. To turn
guidance off, choose **Turn off ventilation guidance**, then **Save changes**.

## Why can I see window advice while Air Control is on hold?

**New in the unpublished v2.3.0-beta.13 candidate.**

Air Control shows what HI has decided for the equipment. The window logo
shows how airing could affect the rooms. If every configured presence
source reports away, HI can still compare current conditions after checking
for moisture risks. This requires alert handling to be enabled.
The equipment hold stays in place. A time restriction,
uncertain presence or a pause still blocks routine advice. Always check the
room and current outdoor conditions before opening a window.

## The logo at a glance

![Eight illustrated examples of the logo, from window ventilation advised to a named door closure, an alert and paused advice.](../assets/ui/v2.2/logo-guide.png)

The first line gives the verdict. The next tells you where it applies or why. The active target sits below both so you can read the advice against your season or custom profile. The equipment status and reason still have their own space beneath the logo. [Colour meanings and priorities](#reading-the-dashboard)

## Open-plan rooms

Choose **Combine rooms for guidance → Add a combined room** when two or more HI rooms share one air space. Give it a name and select the indoor temperature and humidity averages. In Home Assistant’s **Settings → Devices & services → Helpers**, choose **Mean** when creating a numerical sensor group. The group calculates its mean directly. If you use **Combine the state of several sensors** instead, select **Mean** and set its rounding precision to at least two decimal places. For custom and YAML-defined averages, list the exact contributing entities in the average’s `source_entities` attribute, one source per member for each measurement. HI uses the reported mean when all members are present and the value agrees with the underlying readings to two decimal places.

If only one member qualifies, its own temperature and humidity can guide the shared windows and doors. For example, the dining area can provide advice while the kitchen sensor is waiting to report. The room detail names the source. HI needs both measurements from that member and both outdoor readings. All four must be at most 15 minutes old and no more than ten minutes apart. A temperature from one member and humidity from another cannot form a pair.

When several members qualify together, HI uses their average. In a larger space, a partial average uses just the qualifying members. If the readings use different clocks or span more than ten minutes, HI starts with the most recent complete comparison and includes members that fit its clock and time window. A change in the contributing members starts a fresh 30-minute window observation. If no member qualifies, the last reported average can still be displayed.

The guidance panel counts the space once. Its windows and exterior doors retain individual names and positions. Excluding any member excludes the whole combined room from advice. Native house averages, equipment zones and alert origins keep their individual mappings. To split a space again, edit the combined room and choose **Use the individual rooms again**, then keep and save the settings.

## Room openings and contacts

In **Ventilation guidance**, choose **Set up windows and exterior doors**, then **Add an opening**. Pick the room, name the opening and choose **Window** or **Exterior door**. Each opening can have its own registered binary contact. Choose **No sensor** if you only want to show the name. Return to ventilation guidance and choose **Keep guidance settings**. In Settings, finish with **Save changes**.

In the guidance panel, choose a room and open **Compare room options**. HI uses the current position reported by Home Assistant, including after a restart or reconnection. If the window is open and the door is closed, only the window can show **Consider closing**, and only when the room’s qualified temperature and humidity readings indicate that venting would move it away from target.

When venting could help, a reported open window or exterior door starts an observation for that room. HI shows **Exterior door open** when only a door is open. A fresh 30-minute interval starts after the opening arrangement changes or the evidence is interrupted. If the readings still favour venting and show too little progress towards the humidity target, HI can suggest a closed window. With only a door open, the advice reads **Consider opening a window**. With a window already open, it reads **Consider another window**. If several windows qualify, choose one from the named alternatives.

HI looks for at least four independent indoor humidity observations covering at least 20 minutes of the latest half hour, with a recent reading near the end. It compares earlier and later progress towards the nearest humidity target edge. Consistent progress that could reach target within the next 30 minutes keeps further suggestions on hold. Gaps, reversals, a potential overshoot and unconfirmed openings also withhold escalation. The 15-minute freshness and ten-minute alignment limits still apply at each comparison. With value-change timing, an unchanged sensor or a dashboard refresh supplies no new humidity observation. HI follows room conditions while equipment continues its own response. Starting HI again begins a new observation interval.

An unknown, unavailable, restored or assumed position withholds the suggestion. Contact positions have no time limit. A window can stay open for hours. If a provider keeps reporting its last position, HI sees that position too. Existing mappings work automatically. If you replace a sensor, select its new registration in Settings. If the provider reused the same registration, keep the opening with **No sensor**, then select the replacement. HI waits for a report attributable to the selected sensor before using its position. Room humidity guidance also works without contacts.

## Reading the dashboard

Use a fresh V2 Mobile or Tablet Manual-card export to see the centred logo,
ventilation advice and the **Target humidity** line, such as **Target humidity · Winter · 49–60%**. The second line shows the action first. For example, **Advice · Open Studio window briefly** changes to **Studio window open · Recheck humidity before closing it** when the contact reports open. A mapped exterior door can also be named. If no opening is known to be open and a position is unconfirmed, HI asks you to check the openings. The reason field shows the humidity reading. Swipe sideways for longer advice or another affected room. This line stays still until you scroll it. Tap the logo for
**Whole house**, then choose a room. On narrow screens, the guidance headline
stays above the round graph. Tap it to read the explanation. Below **Calculation
and sample evidence**, expand **Compare room options** or **System effort** to
see its details. Wider screens keep the Whole house readings behind the same expander and show room options and system effort in full. The graph shows humidity horizontally and
temperature vertically. The filled indoor and outlined outdoor marks have
numeric equivalents. Each marker requires a usable pair. When a room pair lacks
sample evidence, the dialog can still label its values as last reported. The
centre ring lights up when the plotted indoor reading is within both active target bands, including their edges. The ranges appear beneath the graph. House
readings come from HI's native house averages. The room selector retains eligible
rooms if a different room loses its readings.

The Mobile and Tablet panels use the slate-blue HI dashboard palette. The target graph uses a solid blue indoor marker and a grey or amber outdoor ring. The compact **HI Ventilation Guidance** card and its dialogs use the teal palette.

An active HI alert keeps the logo red. When ordinary guidance is available, a confirmed open window or exterior door with adverse room advice takes precedence. The headline names the open contact, such as **Consider closing the garden door**. The second line explains why, such as **Outdoor air is too cold** or **Venting could raise humidity further**. Swipe a long headline or reason to read it in full. When several rooms are affected, the reason identifies each room. Revision 63 cards can shorten the headline. Re-export and replace the saved card to get the swipeable headline and current light-theme colours.

Otherwise, the logo shows the response shared by more than half the included guidance rooms. A combined space counts once. A room waiting for fresh or aligned readings remains in the total. For example, if eight of nine rooms are too cool to vent and their humidity is high, the logo can show **Cold limits venting** and **8 of 9 rooms above target**. If the remaining room can benefit from opening a window, the second line shows its window advice.

| Logo colour | What the headline means |
| --- | --- |
| Rust | **Cold limits venting** or **Heat limits venting** means most rooms meet that temperature hold. When the detail reports high humidity, it also gives the number affected by the temperature limit if those counts differ. **Hold off on venting** covers an adverse majority with no common cause shared by most rooms. **Consider closing** applies to openings that HA currently reports open. |
| Gold | **Window ventilation advised** means outdoor air could move room humidity towards target. Check outdoor conditions before opening a window. |
| Teal with a small window badge | **Window open**, **Exterior door open** or **Openings in use** acknowledges the reported positions. **Humidity improving** means the measured room trend is on course to reach target. |
| Blue | Most included rooms are on target. **No need to vent** applies when the whole-house comparison qualifies and all rooms agree. |
| Frosted grey | **No clear venting benefit** means comparable moisture readings give most rooms no clear benefit. **Check temperature target** identifies a missing temperature band that prevents advice in most rooms. **Advice varies by room** means the rooms have no majority response. **Limited room coverage** means unresolved readings prevent a majority. When every comparison is unavailable, HI shows the measurement or setup detail it needs. |
| Red | **HI alert active** takes priority. A moisture alert can still show brief venting advice for the affected room. **CO emergency active** shows **Follow the CO alert**. |
| Pink-purple | **Ventilation advice paused** appears when window advice is paused and there is no active alert. **Hold logo to resume** restores advice across the cards. |

When **Cold limits venting** leads, the logo can suggest warming a humid room within 0.4 °C of its lower temperature target. When **Heat limits venting** leads, it can suggest cooling a dry room within 0.3 °C of its upper temperature target. Both distances include the endpoint on either side of the target. For a 20–22 °C band, those windows are 19.6–20.4 °C for warming and 21.7–22.3 °C for cooling.

The extra line counts only rooms with that hold and a useful estimate inside the comfort band. It distinguishes reaching the humidity range from moving closer. The logo shows the estimate on one line. Swipe sideways to read a long estimate at your own pace. It stays where you leave it until the advice changes. You can also read the full sentence in the Whole house explanation. The estimate assumes the amount of water vapour stays the same. Select a room to see its projected temperature and humidity even outside the logo windows. The logo leaves the space free when there is no qualifying alternative or a closing prompt, pause or alert takes priority.

![Expanded Whole house view with eight of nine rooms ready, the indoor target graph and system effort.](../assets/ui/v2.2/whole-house.png)

The Whole house panel keeps its own coverage assessment. Its room table shows temperature, relative humidity and the effect of opening a window. A **Last reported** label identifies readings still awaiting qualification. Select a room for its **Calculation and sample evidence** and warming or cooling estimates within the comfort band. A favourable room keeps its opening reminder even when the logo shows a different majority response. The whole-house opening reminder requires qualified, favourable advice throughout the house. Replace the saved Mobile, Tablet and mini cards with the current exports to see the selected room’s opening reminder under any logo colour.

Press and hold the logo on Mobile, Tablet or the mini-card, then release to
pause ventilation advice for this HI installation. Repeat to resume. The same action is available as a
button in the full panel. The pause is shared across dashboards and survives
a restart. Readings and history remain available. A paused logo is pink-purple.
If you pause during an alert, the card explains that the logo stays red until
the alert clears.

### Indoor target graph and standalone card

![Indoor target graph with a filled indoor marker and an outlined amber outdoor marker.](../assets/ui/v2.2/indoor-target.png)

Read the graph from left to right for relative humidity and from bottom to top for temperature. The middle ring marks the edges of your indoor comfort bands. The numbers below give the actual readings. Two markers close together on this view tell you about temperature and relative humidity. The moisture comparison further down explains what incoming air could do as it reaches the room’s temperature.

<img src="../assets/ui/v2.2/on-target.png" width="360" alt="The filled indoor dot lies inside the lit target ring. Above it, Whole house reports House coverage incomplete.">

**An average can be on target while house coverage is incomplete.** In this example, the indoor dot sits inside the lit ring. The measured house average is 20.4 °C and 56.2% humidity, within both active ranges. HI still needs confirmation that the outdoor sensor represents incoming air across the house before it can give a whole-house recommendation. You can still check individual rooms.

![HI Ventilation Guidance card showing most rooms on target and two rooms where HI advises holding off.](../assets/ui/v2.2/standalone.png)

Tap the round graph to open the indoor target and its key on their own. Closing
this view returns to the same room on the full page. On the compact **HI Ventilation Guidance** card,
tap the logo for the compact whole-house graph or tap the rest of the card for
full guidance. A solid grey outdoor ring and the **Last reported** label show the
latest available outdoor temperature and humidity while the pair is waiting to qualify.
A qualified pair turns the ring amber. With only one outdoor reading, the
key shows that value and the graph waits for the other coordinate.

At the bottom of either full page, open **Graphs** and choose **Temperature** or
**Humidity**. Each chart compares the native house average and the configured
outdoor sensor for the last 24 hours, including when a room is selected.
Each trace starts at its first usable record in the period. Gaps mark unavailable
states. A sensor with no recorded updates in the period has no trace.
A source registry change can shorten its visible history so earlier readings from
a different sensor cannot appear under the same name.
The eligibility window for ventilation advice applies to the live comparison.

The moisture comparison uses reported temperature and humidity to estimate vapour pressure at approximately
common pressure. A humid room may benefit from cold outdoor air even when
outdoor relative humidity is high. A dry room may benefit from air containing
more moisture. The dialog compares venting, warming, cooling and waiting against the active bands.
Open **Outdoor moisture** for the expected RH of incoming air at room temperature.
Indoor PM2.5 uses the room's mapped particle readings, or the available complete
set of mapped sensors for the house. Outdoor particles and rain exposure are unmonitored. Opening position is available for mapped contacts.
An incomplete pair, similar indoor and outdoor moisture levels, mixed room needs, or a missing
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
needs no Manual switch. Automated air control can run configured humidifiers, dehumidifiers, extractor fans and air purifiers.
During a moisture alert, the panel can suggest briefly opening a window in the
affected room when its fresh measurements show that drying would bring high humidity towards target. The logo stays red. The room table labels the affected room **Moisture alert**. Other rooms keep their own window advice, including temperature limits and opening contacts. An alert in one room can therefore appear alongside **Already in target** or **Outdoor air is too cold** in another. If HI cannot identify the alert source, it withholds opening prompts. An affected room already within its humidity target gets no drying recommendation based on drier outdoor air alone.
Open **Compare room options** for the room’s venting assessment. When a reading
is missing or old, the room names it. If readings are inconclusive, open
**Calculation and sample evidence** to check their timing. Check outdoor air
quality and opening conditions first. During a CO emergency, follow the CO
alert. Stale readings withhold the affected comparison. Status and measurement chips still open
the native HI snapshot, recorded reason and history. Holding a chip opens Home
Assistant more-info. System, Manual and Outputs retain their existing actions.
V1 retains its native layout and reports indoor humidity relative to target.

<details>
<summary>See the outdoor marker while HI waits for fresh readings</summary>

<img src="../assets/ui/v2.2/last-reported.png" width="370" alt="The dim outdoor ring and Last reported label keep the previous reading visible while the comparison waits for fresh samples.">

</details>

## What qualifies a measurement

Each source must be a registered, enabled sensor of the corresponding device
class. Numeric temperature in °C or °F and relative humidity in % are supported.
The liquid-water model accepts temperatures from 0 to 50 °C. For each room, HI first checks for physical observation times on all four channels.
With all four present, each must be at most 15 minutes old and their span must be
at most ten minutes. A stale, future or misaligned physical quartet withholds advice. Sensors can report more often. These are eligibility limits for this
comparison.

| Provider attribute | Meaning |
| --- | --- |
| `sampled_at` | Physical observation time as Unix seconds or a timezone-aware ISO timestamp |
| `sample_exposure` | A nonempty exposure identity shared by the temperature and RH channels of the same pair |

### Automatic timing for each room

When any physical timestamp in a room’s quartet is missing, HI checks for verified
measurement reports received by Home Assistant for all four channels. Each report must be at most 15 minutes old and
the earliest and latest must be at most ten minutes apart. HI also checks the
bridge receipts against those limits so a delayed delivery cannot renew an old
reading or make a delayed batch look aligned. Choose a room and
open **Calculation and sample evidence** to see whether those checks pass.
Receiving four timely reports establishes their arrival times. The physical
measurement times can still be unknown.

If the four verified reports are also incomplete, HI can use **Based on value changes**.
There is no timing switch or bridge extension to install for this path. HI times a
numeric change on each of the selected room and outdoor temperature and humidity
sensors. All four must have changed within the last 15 minutes and within ten
minutes of each other. This describes when Home Assistant saw those values change.
A sensor that repeatedly reports the same number can age out.

The first valid value after startup, an observed disconnection, or a sensor replacement
sets a baseline. For example, an outdoor temperature of 8.0 °C followed by
8.1 °C establishes one change. Another 8.0 °C after the initial 8.0 °C would
leave the clock waiting. Outdoor humidity and both indoor channels each need their
own change. Attribute edits and changes in display units do not renew evidence.
HI always uses one timing source for all four readings. A complete set of physical
times or verified reports keeps priority even when its readings are stale or too far apart.
Choose a room and open **Calculation and sample evidence** to see what it is waiting for.

#### Optional verified reports for Zigbee2MQTT

The optional [climate report listener](../tools/zigbee2mqtt/hi-climate-reports.mjs)
can supply verified report times, including when a device measures the same value again.
The monitored temperature and humidity entities remain the ones selected in HI.
The listener accepts individual endpoint 1 Zigbee temperature and relative
humidity measurement reports. A repeated reading counts when the device reports
it again. Cached values accompanying motion or battery messages, retained
messages and values restored at startup cannot renew a reading. The evidence
expires independently for each channel. A device using another reporting format can still qualify through its physical times or observed numeric changes.

For reports with a transaction number, the listener filters retries for
30 seconds from the first accepted report. It remembers up to 256 recent
transaction and value pairs per device and measurement. Another report
between two copies does not renew the first one. A new transaction number
or a different value can supply a new report. Home Assistant still checks
the mapped source, value and timing. This optional file is installed
separately in Zigbee2MQTT. An HI upgrade leaves the installed copy unchanged.

1. In Zigbee2MQTT, find the IEEE address for each device you want to include.
   In a local terminal generate its token with
   `python3 -c "import hashlib; print(hashlib.sha256(input('IEEE address: ').strip().lower().encode()).hexdigest())"`.
   Include the `0x` prefix in your input.
2. In your local copy of the listener, put those tokens as quoted strings inside
   the `DEVICES` array. An empty list publishes nothing. Install the file using
   Zigbee2MQTT's [external extensions](https://www.zigbee2mqtt.io/advanced/more/external_extensions.html)
   screen. Home Assistant and the bridge need synchronized clocks and access to
   the same MQTT broker. Restrict publishing on the report topics to the trusted
   bridge using the broker's access controls. The bridge publishes only the selected measurement
   reports on `hi/airing-reports/v1/<device token>/<role>` with QoS 0 and no retain.
3. With ventilation guidance enabled, HI matches each report to the
   registered device, measurement role and current numeric sensor value.
   An offset or rounding difference between the bridge value and HA reading
   will withhold that channel’s report timing evidence. Remove the extension to
   stop bridge publication. A previous timing preference is ignored. No resave is required.

Each room shows its own timing basis in **Calculation and sample evidence**. **At the last check** identifies a stale reading and its age, or how far apart the available times were. A bridge receipt is identified separately from arrival at Home Assistant. Numeric changes describe when Home Assistant observed a change in value.
Whole house can include rooms using different clocks when each room qualifies
independently. A partial set of physical times and a partial set of reports cannot
be combined to qualify a room.

Ventilation advice uses the reported measurements directly. Choose sensors you trust.

When venting could help humidity, HI checks the measured room temperature against its comfort band before giving ordinary window advice.

| Room warning | Outdoor compared with the room | Measured room temperature |
| --- | --- | --- |
| **Outdoor air is too hot** | More than 2 °C warmer | Within the top 0.5 °C of the band or already above it |
| **Outdoor air is too cold** | More than 3 °C colder | Within the bottom 0.5 °C of the band or already below it |

If a window or exterior door is already open and outdoor air can bring humidity closer to target, **Consider closing** takes the room’s humidity into account. With a 60% upper humidity target, outdoors must be more than 4 °C colder when room humidity is at or below 62.5%. Above 62.5%, it must be more than 8 °C colder. At exactly 8 °C in that higher-humidity case, HI keeps watching the current opening and holds off on suggesting another. Both thresholds use the same lower temperature limit in the table.

For a 20–21 °C band with outdoors at 23 °C, HI shows the hot warning at 20.5 °C indoors. At 20.4 °C, humidity can guide the advice. A room already above target still needs the outdoor difference to exceed 2 °C. At exactly 2 °C warmer or 3 °C colder, the temperature check alone allows venting advice.

During a confirmed moisture alert, HI can still suggest brief venting in the affected room when fresh, aligned readings support drying. The logo stays red. HI asks you to recheck humidity afterward. When the room and outdoor temperatures meet either warning condition above, it asks you to recheck temperature as well.

HI estimates the outdoor relative humidity at the room’s temperature and compares
it with the reported indoor humidity. If they match at the displayed precision
of 0.1 percentage point, there is no clear drying or moistening benefit.
For a room already in range, **Could get too dry** applies only within three
percentage points of the lower humidity target and when the incoming-air estimate
at room temperature is below that target after rounding to 0.1 percentage point.
With a 49–60% target and incoming air
equivalent to 40%, a room at 52% gets the warning. At 55%, the room shows **Humidity on target**.
The incoming-air estimate remains visible in both cases. A room already below
target can still get drier, and a room above target can benefit from brief venting.
The device registry can identify two measurements from the same device as a pair.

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
