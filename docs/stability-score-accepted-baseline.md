# Accepted Stability Score baseline

For [v2.3.1 upgrades](releases/v2.3.1.md#upgrade-and-verification), Mobile and
Tablet use **revision 77**. Keep unchanged revision 77 layouts from the
published RC.1. Replace saved layouts at revision 76 or earlier.

The following historical baseline records the accepted functional and presentation contract in
[published Stable v2.1.1](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.1),
released on 24 October 2026. Both V2 layouts use revision 13, with Stability schema 3
and formula 4 retained. Publication does not establish installation; check the version
offered by HACS and loaded by Home Assistant. Historical validation records below
retain their original package identities.

Stability is integrated alongside the current control engine. Existing Manual handover,
CO precedence, independent humidifier authority and reason presentation remain intact.
Material changes to calculation, evidence, movement, layout or interaction require an
explicit maintainer decision; documentary corrections must follow source and tests.

## Protected architecture and source map

Stability is observational: no lane selection, gate changes, output service calls,
hidden automation, competing writer, or humidifier-control changes. Preserve CO-first
ventilation priority and independent humidifier authority. Optional frontend resources
must not block backend operation. Existing control entities and native states remain
unchanged; the readable Diagnostics attribute is additive.

Implementation anchors in this repository:

- `custom_components/humidity_intelligence/helpers/stability.py`: window, formulas,
  caps, availability, movement, presentation and input normalization.
- `custom_components/humidity_intelligence/helpers/air_quality.py`: configured AQ
  thresholds, units, condition coverage and level aggregation.
- `custom_components/humidity_intelligence/sensor.py`: scheduler lifecycle,
  Diagnostics telemetry and readable explanation.
- `custom_components/humidity_intelligence/services.py`: shared runtime Diagnostics
  payload and privacy-filtered support export; the sensor consumes this shared builder.
- `custom_components/humidity_intelligence/diagnostics.py`: native downloadable
  diagnostics, separately from the live sensor and service export.
- `custom_components/humidity_intelligence/ui/cards/v2_mobile.yaml` and
  `v2_tablet.yaml`: renderer, animation, compact labels and interactions.
- `ui-gallery/default-v2-mobile-aq/card.yaml` and
  `ui-gallery/default-v2-tablet-zone-1-cooking/card.yaml`: identical gauge contract.
- `scripts/stability_scenario.py`, `tools/stability-scenario/index.html`: independent
  controllable scenario using actual backend and shipped renderer.

## Calculation, inputs and history

The rolling window is 72 hours, with 432 fixed ten-minute UTC buckets. A score needs
303 valid samples (70%, rounded up). The sampler runs at UTC minutes
00/10/20/30/40/50, first strictly after setup. There is no immediate setup sample or
startup/offline/restart backfill. More than 60 seconds late means skip. Invalid samples
cannot populate an empty bucket or replace a complete sample; the last complete
scheduled observation is the bucket representative. Exceptions must not stop future
scheduling. Bounded sampling diagnostics report status, latest bucket and missed count.

History and movement are in memory only. Restart or entry reload resets both, including AQ recovery and score history; 303 new
valid samples are required. There is no Recorder recovery, durable ring persistence,
synthetic seeding or interpolation. With uninterrupted capture, eligibility takes
50h20m after the first sample, up to about 50h30m after setup. Preserve this limitation
explicitly rather than promising restart continuity. A future persistence change is a
material proposal, not an implied part of acceptance.

Inputs: HI house humidity and active seasonal/custom target bounds; worst condensation
and mould states; distinct mapped room/level humidity; seven-day humidity drift;
enabled per-level AQ conditions and saved thresholds; current runtime and CO truth.
Missing live required humidity/target/condensation/mould truth suppresses a historic
score immediately. Required values must be finite and valid. Unknown is never healthy.

Risk inputs use the [published bands](../ARCHITECTURE.md#published-room-risks)
calculated before display rounding. A corrected band can change a new sample,
the current or recent Danger limit, the 24-hour Risk condition and recovery time.
A missing required risk invalidates the sample. The weighting, limits and
collection rules stay the same. Previously recorded observations retain their
original meaning. A change after an upgrade alone cannot establish that a
room became wetter or drier.

| Component | Weight | Accepted calculation |
| --- | --- | --- |
| Target adherence | 30% | Fraction of valid samples inside inclusive bounds captured with each sample |
| Volatility | 15% | `1 - clamp(p95(abs(consecutive ten-minute RH change)) / 12)`; nearest-rank p95; at least 70% of `valid_count - 1` possible pairs |
| Balance | 15% | `1 - clamp(p95(spread) / 10)`; at least 70% of valid samples have balance evidence |
| Risk clearance | 15% | Equal average of condensation, mould and eligible drift clearance; OK=1, Watch=.75, Risk=.25, Danger=0; drift clear when absolute drift <=5 RH points |
| AQ clearance | 15% | Mean eligible sample clearance; conditions averaged within each level, then levels equally weighted |
| Recovery | 10% | `1 - clamp(median(excursion duration hours) / 12)`; full-envelope excursion closes at next stable observation; open excursion includes one final bucket and caps at 12h; elapsed timestamps include gaps |

Clamp component ratios to [0,1]. Balance deduplicates entity mappings, averages
readings within each distinct room, and takes maximum minus minimum average; use at
least two rooms, falling back to at least two levels. Duplicate mappings do not create
independent evidence. Full-envelope recovery uses the source's combined humidity,
condensation/mould, available drift and AQ conditions; preserve its exact missing
component treatment and timestamp behaviour through fixtures.

AQ scoring selects configured conditions separately for each enabled level. If any
CO2, PM2.5 or VOC conditions are enabled, use those individual measurements and
exclude the composite IAQ condition from scoring. Use configured IAQ only when no
individual condition is configured. Invalid mappings, thresholds, units or unavailable
individual readings remain incomplete evidence; they never activate IAQ fallback.
Coverage denominators count selected conditions only. Details identify the selected
basis and excluded IAQ without publishing private source identifiers.

This selection applies consistently to AQ clearance, combined recovery and the
short-term AQ adjustment. Existing per-type sensor averages and equal level weighting
remain. One individual measurement does not imply comprehensive pollutant coverage.
CO warnings and CO emergency protections remain independent. Engine AQ trigger
selection and ventilation decisions are unchanged: an IAQ-driven control action can
coexist with individual-measurement Stability scoring.

AQ is based on configured conditions, not merely visible sensor chips. IAQ crosses
at or below threshold; PM2.5/VOC/CO2/CO at or above. Version 2.1.2 normalizes supported source units before comparison: IAQ
unitless/index, PM2.5 µg/m³ or mg/m³ to µg/m³, VOC ppm/ppb to ppb, and CO2/CO
ppm/ppb to ppm. Unsupported units and invalid thresholds are missing evidence,
not clear air or a crossing. This extends accepted input units; score formula,
weights, history and control authority remain unchanged. See [unit rules](home-assistant-2026.11.md#air-quality-units-and-co-clearance).
Configured readings of a type are averaged within their level. No AQ hardware,
unmapped conditions, insufficient historical coverage and current unavailable evidence
must remain distinguishable in diagnostics.

## Missing evidence, penalties and caps

Below total coverage, insufficient consecutive-pair coverage, or insufficient balance
coverage: no score. With adequate overall coverage:

- Coverage penalty: `round((1 - coverage_ratio) * 10, 2)`; backend ratio is rounded
  to four decimal places.
- Drift coverage below 70%: omit drift from risk averaging and subtract 3 points.
- AQ condition coverage below 70%: omit AQ weight, renormalize other weights by .85,
  subtract 3 points and apply incomplete-AQ cap.
- Eligible partial AQ: include AQ component and subtract
  `min(3, round((1 - AQ coverage) * 10, 2))`.
- Round the weighted component total and short-term AQ adjustment to two decimal
  places before subtracting evidence deductions and the adjustment. Clamp to 0–100
  and retain a two-decimal `window_score`.
  Headline uses Python integer rounding, then the strictest remaining protective cap.

| Condition | Maximum headline |
| --- | --- |
| Current backend CO emergency | 0 / Poor |
| Current condensation/mould Danger or CO warning | 54 / Poor |
| Recorded CO emergency in prior 12 hours | 54 / Poor |
| Recorded condensation/mould Danger or CO warning in prior 12 hours | 69 / Unstable |
| Incomplete current AQ evidence, or unavailable historical AQ component | 91 / Good |
| Condensation Risk, mould Risk or CO warning in >=10% of fixed 144 expected buckets over 24h (at least 15 buckets) | 91 / Good |

Routine non-CO AQ crossings no longer impose the 54/69/91 ceilings. Instead, a
crossing applies one **additional** 12-point adjustment. It decreases linearly with
six hours of observed-clear selected AQ evidence:

`AQ adjustment = 12 × (1 − credited_clear_seconds / 21600)`

Clamp credited time to 0–21600 seconds. A new crossing resets the adjustment to 12;
repeated crossings never stack. Missing or invalid selected AQ pauses recovery.
The first clear observation establishes a baseline; only consecutive complete clear
observations at most 660 seconds apart earn time. Unsupported observation gaps earn
no credit; returning data cannot certify a preceding unknown interval. A missed
scheduled history point remains a graph gap, while intervening valid live observations
can still support the score and clear-time accounting.
Show remaining observed-clear time and an explicit paused status in details. This
is not six elapsed wall-clock hours when observations are missing.

The twelve points limit the additional adjustment, not all AQ influence. The
15-point historical AQ component and AQ's contribution to the 10-point combined
recovery component remain separately visible. Formula-3 aggregates cannot be
reinterpreted as raw-first evidence. A fresh formula-4 baseline is required. Changes
to AQ configuration or AQ telemetry mappings conservatively reset the scoring,
recovery and history state, including changes to excluded IAQ settings. This prevents
incompatible evidence from mixing; normal options reload also resets the baseline.

Classification: 92–100 Excellent, 70–91 Good, 55–69 Unstable, 0–54 Poor.
Retain raw score, uncapped window score, penalties, all cap reasons and highest-priority
headline reason. No separate direct humidity-danger cap exists in this baseline.
The score is not an alarm, clean-air guarantee, physical health assessment or control
command. Certified alarms retain their authority.

## Presentation and interaction contract

Backend schema 3/formula 4 owns availability, displayed integer/classification,
labels, explanatory text, cap and evidence states, movement endpoints and colour token.
Frontend only renders presentation and visual geometry; it does not recalculate or
repair backend truth. Escape every dynamic text surface.

The receiving renderer validates displayed scores as numeric integers in 0–100 without
coercion. Malformed values, an available payload without a score, or an explicitly
unavailable payload carrying a stale score fail closed to a dash, neutral halo and
`NO SCORE`; stale presentation and movement are discarded. This maintainer-approved
correction preserves valid backend payloads, including a genuine numeric zero.

| Backend state | Visible presentation |
| --- | --- |
| Collecting | Valid count centred in circle; `Collecting baseline`; `OF 303` below label; clockwise LED fill from backend collection progress |
| Available complete | Displayed integer; `Stability Score`; backend classification label |
| Partial without stronger condition headline | Numeric score; `PARTIAL`; incomplete-evidence treatment |
| Insufficient consecutive evidence | Dash; `Evidence gaps`; `GAPS` |
| Insufficient balance | Dash; `Balance evidence`; `BALANCE` |
| Live required data absent | Dash; `Live data unavailable`; `LIVE DATA` |
| Missing/malformed/unavailable payload | Safe no-score presentation, never zero-as-a-score or invented healthy state |

Halo classification hierarchy: Excellent white, Good green, Unstable amber/yellow,
Poor red. Numeric Partial with known classification gently pulses between evidence
magenta and displayed-classification colour over six seconds. `PARTIAL` is shown when historical AQ coverage status is not `complete` and the
selected headline cap reason is absent or `air_quality_evidence_incomplete`. Other
selected headline reasons retain classification wording/colour, with partial evidence
still exposed in details. Historical AQ coverage of at least 70% but below 100%, with
complete current AQ evidence, can produce an Excellent Partial score: historical
partial coverage alone does not force the 91 cap. Missing score/unknown classification gets no Partial pulse.
Reduced-motion: static score-colour halo plus magenta marker by Partial; final LED
endpoint immediately; no motion. Preserve Excellent breathing and its reduced-motion
fallback. Do not couple independent LED colour back to halo colour.

Preserve accepted footprint: 82px gauge, centred numeric content (26px, 23px for three
digits), label below, compact status below label at 8px. No extra inner grey circle,
no visible dormant LED bank. Scored movement uses fine 0.8-degree marks spaced at
three-degree intervals on the outer edge, with a small top origin. Do not move or enlarge the badge during
integration. Exact CSS at baseline remains the visual reference.

During collection, the LED ring fills clockwise from the top with one illuminated
mark per valid sample, using backend counts and `presentation.progress_ratio`.
The required count must be an integer in [1,432], and the valid count must be a
non-negative integer no greater than 432. Accept only finite numeric ratios in [0,1] consistent with
the backend's rounded count/required ratio, without coercion; malformed or conflicting
progress stays unlit. Divide the circle into the required number of slots (currently
303), centre each tick in its slot, and hide the fixed origin after the first tick.
Incomplete progress cannot appear as a full ring. Collection uses the blue
collection colour and represents valid-sample progress, not elapsed time or score
movement. A ratio of 1 renders a full ring only while the backend still reports
collection. Transition immediately to backend-reported score or incomplete evidence;
do not hold completion, delay a score, or hide unmet evidence requirements.

Non-scored collection/evidence states also show a separate thin red failure-history
track inside the blue progress ring. It consumes backend
`sampling.failure_history` status, count, angles and description; the renderer does
not reconstruct failed buckets. Red marks represent known unsuccessful or missed
scheduled collections, not score decline, elapsed collection progress or samples
that count toward 303. The 82px badge footprint and readable central count remain.

Failure history contains at most 432 unique fixed ten-minute UTC slots in the rolling
72-hour window. Each bucket keeps a fixed modulo-432 angular position until it
expires; repeated reports deduplicate, and a later successful capture for the same
bucket removes its failure. Record only actual incomplete captures and known missed
scheduled buckets, never inferred offline or pre-setup gaps. Dense marks may overlap:
the popup's exact backend count is authoritative, not visual counting. Explain the
72-hour window in details. This history is retained only in memory and resets on
restart/reload alongside baseline samples. Available-score movement remains separate
from this failure track.

Once a score is available, the LED arc shows **recent net score change** against the
oldest actual reference within the last 60 minutes. The backend keeps the first valid
publication in each ten-minute UTC slot at its exact observation time: at most seven
references, separate from sampled graph history. The latest published score is the
endpoint. Details show the reference time, reference score and actual comparison
span; a shorter interval never claims a full hour. There is no interpolation,
backfill or additional sampler.

The backend converts net displayed points once to signed
`ceil(abs(net_delta) * 3.6)` degrees within [-360,+360]. A higher score is clockwise,
a lower score counter-clockwise. Previous geometry supplies only the animation's
start; it does not accumulate rounding or clipping history. A +5 then −2 score
sequence remains +3 relative to the same reference. This example concerns score
points, not a promised response to a particular humidity change.

LED colour remains independent: gentle rise soft green `#86bfa0`, strong rise bright
green `#4ade80`, gentle fall orange `#fb923c`, strong fall red `#ef4444`. Strong means
at least five displayed points **since the previous update**; one to four is gentle.
Thus a positive recent arc can show orange for the latest decline. Unchanged scores
use neutral LEDs. The halo and headline retain the 72-hour composite classification,
including caps and Partial evidence. A rising score can coexist with poor current
humidity; the humidity and reason panels carry current-condition truth.

References expire on the next owned backend publication. When expiry changes the
arc but the latest score is unchanged, the LEDs stay neutral, with explicit
reference-advanced wording and no score-change pulse. Time passing or a repeated read
cannot manufacture a fresh observation. Transitions finish within 300 ms; colour
changes immediately. A nonzero latest change at saturation triggers one brief pulse
per publication, suppressed for reduced motion.

The backend publishes score, reference, net comparison, latest-update comparison,
movement and observation time atomically, including between ten-minute samples.
Unavailable scores clear movement references. A publication gap longer than eleven
minutes (the ten-minute cadence plus existing 60-second grace) establishes a fresh
movement baseline; it does not change score eligibility. A missed graph sample alone
does not break genuine intervening live publications. A first or fresh baseline has
no delta, rather than a zero-change comparison. Restart/reload and AQ source-policy
resets clear references alongside existing in-memory history.

Details lead with the backend's displayed score. The contribution table retains
individual component shortfalls, evidence deductions and the recent AQ adjustment,
then shows **Total deductions** and one **100 − total deductions = calculated score**
equation. The calculated result comes from backend `pre_cap_score`; the frontend
only adds the already-rounded deduction terms for presentation. For totals over
100, the equation explicitly includes the zero floor: `max(0, 100 − total) = 0`.
Exact zero does not imply that a floor reduced the result. Missing or inconsistent
breakdown data is labelled unavailable while a valid displayed score remains visible.

Rounding and any safety ceiling are explained separately: the backend rounds the
calculated score to a whole point, then applies the ceiling. For example, calculated
64.91 can display as 65 with a ceiling of 91; that ceiling is an upper limit, not an
additional deduction. The renderer never substitutes JavaScript rounding for the
backend's Python ties-to-even result. Effective weights and missing-AQ renormalization must
reconcile, including the component-table rounding residual; the frontend never
calculates a competing score. Recent trend states the
change and local time, with colour mechanics secondary. Coverage means usable
observations, not healthy time. Technical UTC storage does not dictate display time.

The Score history entry opens a graph of actual published ten-minute samples, at
most 432 slots across 72 hours, with unavailable periods left as gaps. It does not
reconstruct old scores, interpolate missing evidence or claim every intra-slot
change was recorded. History is in memory and resets on restart/reload; there is
no new numeric entity, Recorder backfill or optional chart-card requirement.
The existing expander groups the latest recorded score, recorded range and scored
sample count above a fixed 0–100 chart. Counts describe only the shown interval;
they do not imply complete 72-hour coverage or healthy air. Null and omitted slots
break the line. A single score is a point, including a score of zero. Empty history,
retained samples without scores, malformed/unavailable history and history with gaps
have distinct messages. The latest current update stays separate from scheduled
samples and never adds a graph point. Both layouts and gallery mirrors share this
presentation, including narrow-screen wrapping and accessible graph descriptions.
The full live Stability payload uses a dedicated unrecorded Diagnostics attribute;
the existing compact summary retains its prior fields without duplicating graph
history into Recorder on each update. Updated cards prefer the dedicated attribute
and retain legacy payload fallback.

Only changed marks fade sequentially; retained marks remain. Each fade lasts 138 ms,
with a proportional stagger bounded at 162 ms, so movement finishes within 300 ms.
Each winding contains at most 120 marks.
Crossing origin can render both windings temporarily. Invalid endpoints fail closed.

Tap/click/keyboard activation of the whole badge opens a native modal dialog through
the supported button-card action. An inert template in the owning card supplies an
explicitly labelled snapshot, mounted outside the card's gesture-handling ancestry.
There is no nested native opener. Details contain the backend
explanation and, while collecting, **Baseline progress: N of 303 valid samples**, using backend
`window.valid_samples` and `window.minimum_valid_samples`, never a hardcoded
denominator. During collection, details explain the clockwise sample-progress ring
and that score eligibility still depends on backend evidence requirements. Once
scored, **Recent score movement** explains the bounded comparison, recorded reference
and latest-update colour using backend detail. Outside collection, the tally is
explicitly labelled
**Rolling-window coverage: N of 432 valid samples**, using backend expected samples.
The current V2 templates keep the title and one 44 px Close button above the
scrolling details. After score and supporting text, show movement and LED help
before the calculation, evidence and history. Keep collection progress separate.
Valid calculations retain the caption, row names and signed values under
Contribution and Points. The visible calculation heading also identifies a
missing breakdown outside collection. No new score facts or timing are inferred.
Close, Escape, intentional backdrop activation and idle dismissal return focus
to the invoking control on the same active view. Only one Stability dialog is
open at a time. Navigation, replacement, disconnection or losing the owner
discards the old return target. A telemetry refresh alone must not replace an
open snapshot or detach its Close control. Reopen to see updated evidence.
The existing badge remains keyboard-focusable. Enter and a short Space press perform
the normal tap; pressing and holding Space performs the same hold action. If native `showModal` is unavailable, tap falls
back to Home Assistant's Diagnostics more-info. The readable Diagnostics
attribute exposes score, baseline progress, failure history and movement; native
Activity is not a substitute telemetry panel.

Hold toggles only the badge presentation. Disabled keeps the existing footprint,
**Disabled** text, a static violet/indigo aurora and segmented LEDs; another hold
restores the normal display. Tap details/history remain available even when Disabled
or backend score data is unavailable. There is no added switch, button, checkbox or
icon. Backend collection, calculation, history and runtime control continue unchanged.

The preference is a boolean in Home Assistant's authenticated frontend user data,
scoped to the signed-in user and opaque HI entry identity. It survives refresh and
applies to that user's Mobile, Tablet and browser sessions for the same entry.
Other users and entries are unaffected. The existing status label reports loading,
saving, **Display preference unavailable** and **Save unconfirmed** states; failed
reads or writes never establish success or healthy environmental evidence. There is
no localStorage fallback or frontend score calculation. Only confirmed Disabled
hides the backend-rendered badge. Loading or unavailable preferences retain its
score, collection or no-score display alongside the preference status label.
This preference is separate from the in-memory score/history lifecycle and adds
no config option or control entity.

`count/303` is progress toward the minimum sample requirement; it does not guarantee
score eligibility on its own. The 432 buckets remain the 72-hour rolling-window
capacity in backend telemetry and the separately labelled coverage tally, not the popup's baseline
target. This presentation change does not alter the sampling window or evidence gates.

## Scenario and acceptance coverage

The synthetic scenario uses actual backend calculation and the identical shipped
renderer. Play/pause, speed, timeline scrubbing, stage jumps and four LED-colour
moments are regression/demo controls. The scenario cannot connect to Home Assistant,
seed live history or operate outputs. Synthetic playback is separate from live evidence.
See [Stability testing](stability-testing.md) for the receiving validation matrix.

All four shipped card surfaces must preserve this contract: generated Mobile and
Tablet, and both default gallery cards. Repository `ui-gallery/` remains canonical;
the Wiki is an explanatory index. A passing static or synthetic check does not prove
animation or compatibility on an untested client.

## Review corrections

Recovery treats incomplete routine AQ as blocking only when routine AQ conditions
are configured. No-AQ and CO-only installations retain their existing missing-AQ
limits and independent CO protections without a fictitious continuous excursion.
Diagnostics polling publishes on Home Assistant’s event loop, sharing ownership with
scheduled updates. Preference reads that fail show **Display preference unavailable**;
**Save unconfirmed** is reserved for a write that was attempted.

Historical v2.1.0 evidence: these RC.1 corrections changed component and UI bytes. The corrected revision-9
package completed Stable and Lab installation validation; earlier acceptance remains
bound to each original package. Final v2.1.0 retains those runtime and UI bytes, with
its own manifest and package identity. RC.1 validation is not final-package registration.

## Installation, compatibility and rollback

For v2.3.1, follow the [upgrade](releases/v2.3.1.md#upgrade-and-verification)
or [rollback](releases/v2.3.1.md#rollback) instructions for both layouts.

### Historical v2.1.1 instructions

V2.1.1 uses V2 UI revision **13** for both layouts, superseding revisions 1–12,
with stamp schema/generator 1 and Stability schema 3/formula 4 retained.
No configuration, entity-registry or stored-data migration is required. Existing
entity IDs and native states are unchanged. Install the complete package and perform
a full Home Assistant restart. Restart and entry reload discard in-memory history
and movement and restart baseline collection.

From v2.1.0 or older V2 layouts, run `humidity_intelligence.refresh_ui`, then obtain
fresh supported `dump_cards` or `view_cards` exports. Replace the complete pasted
Manual-card YAML and refresh the browser/app frontend; clear its cache if it retains
an older renderer. Existing v2.1.1-beta.4 and v2.1.1-rc.1 revision-13 cards remain
compatible with final v2.1.1 and need no extra export solely for that version bump.
V1 Mobile has no revision indicator; older copies missing the v2.1.0 RC Drift fix
still need replacement YAML. Pasted cards do not update themselves. Validate Mobile,
Tablet and the cards actually in use; see [v2.1.1 upgrade guidance](releases/v2.1.1.md#updating-and-rollback).

Verify dialog open/dismiss/reopen on the actual phone and tablet clients, including
after telemetry refresh. Clients without native modal support must open Diagnostics
more-info rather than silently losing the interaction. Desktop screenshots and
structural renderer tests do not establish touch-client correctness.

Rollback has two parts: restore the preserved integration package and restart, and
separately restore saved dashboard/Manual-card YAML. Keep package backups outside
`custom_components`. Package rollback alone does not restore pasted cards. Restart
resets Stability history. Lab observation is advisory and is never a mandatory
promotion or release gate.

### Unreleased recorded explanations

The optional `reading` field originates with the score publication. Its
timestamp, score, warning reasons, applied ceiling, reference and two changes
must agree with the recorded facts. The closed badge gives approximate timing.
Both the detailed score payload and the human-readable Stability Score attribute
are live only for new publications. Recorder keeps the compact Diagnostics
summary and existing history. Opened details and readable Diagnostics use
minutes and seconds, omitting zero units and preserving fractional uncertainty.
At exactly 3,600 seconds the interval reads “in 1 hour”. A shifted reference is labelled.
The sign of the latest change can differ from the overall movement. No new
comparison is inferred during collection, at a baseline or after evidence loss.
The warning appears once with the headline before the movement and calculation.
Both headings reference that qualification with `aria-details`, including when
the calculation is unavailable. The closed badge retains its own accessible warning. Carbon monoxide
history cannot establish the current alarm state. See [read-only answers](mcp-answers.md)
for the separate, optional movement query.
