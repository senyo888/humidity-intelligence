# Humidity Intelligence Architecture Contract

This is the public architecture contract for Humidity Intelligence. It records the
durable runtime and documentation rules that contributors, reviewers, and release
checks can rely on from tracked repository files.

Maintainers may keep deeper planning notes in ignored local files such as
`DESIGN_BRIEF.md`, `PROJECT_SUMMARY.md`, `ROADMAP.md`, or `PROPOSALS.md`. Those
files are not required for public contributor correctness and must not become release
authority unless their sanitized value is promoted into tracked documentation.

## Runtime Authority

Humidity Intelligence is a deterministic Home Assistant environmental control engine.
It resolves one selected ventilation lane per evaluation cycle and exposes the reason
through Home Assistant entities, diagnostics, and exported Manual-card YAML.

Runtime behavior is owned by tracked integration code, tracked tests, tracked service
schemas, tracked generated-card templates, and release documentation. Ignored local
planning notes may inform maintainer review, but they do not override tracked runtime
truth.

## Calculated temperature trends

Calculated slopes retain the latest actual reading per minute within one hour,
with at most 61 retained points per configured source. Updates refresh that source
immediately; the five-minute periodic sampler and startup baseline remain. Actual
timestamps are preserved and missing minutes are not filled. Frequent readings no
longer receive event-rate weighting, so slope values and slope-dependent decisions
can change. Provided slopes, units, entity identity and lane priority remain intact.
See [source validation and limits](docs/runtime-simulation-validation.md#calculated-temperature-trends).

## Observational Stability Score

The [accepted Stability contract](docs/stability-score-accepted-baseline.md) defines
backend schema 3/formula 4, six weighted components, evidence states, safety caps,
classification and presentation. Formula 4 selects individual AQ conditions per level,
with configured IAQ fallback only when no individual conditions are configured.
Routine AQ uses an additional 12-point adjustment recovering over six observed-clear
hours; missing evidence pauses recovery. CO protections and engine trigger evaluation
remain independent. This contract applies to [published Stable v2.1.1](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.1),
released on 24 October 2026. Deployment to an instance does not
change published release identity. Stability cannot select
lanes, change gates or
write outputs. Existing control entities/native states remain unchanged; Diagnostics
adds structured Stability telemetry and a readable summary.

Sampling uses 432 ten-minute UTC buckets over 72 hours, with 303 valid samples needed
for eligibility plus consecutive-pair and balance coverage. History and retained
movement are in memory only: restart/reload resets both, with no startup backfill.
Required live evidence suppresses stale scores when unavailable. Configured missing AQ
is incomplete evidence, never clean air. Excellent/Good/Unstable/Poor boundaries are
92/70/55/0; caps and explanatory text belong to the backend.

The four generated/gallery renderers preserve the accepted 82px badge and independent
LED palette. Signed ±360 endpoints show net displayed-score change against the oldest
actual reference within 60 minutes. The backend retains the first publication per
ten-minute slot, at most seven references, with exact timestamps and actual coverage.
It converts net points to an angle once; LED colour/intensity still describes the
latest update, independently of arc side. Score, reference and movement publish
atomically, including between samples. Unavailable scores or publication gaps over
eleven minutes reset the movement baseline. Old references expire on the next owned
update; expiry alone is neutral and never a new measured rise or fall. Pure reads
cannot advance movement. Bounded ten-minute graph history remains separate, preserves
gaps and resets on restart. The halo classifies the 72-hour composite score; current
humidity retains its own backend-derived display. Improvement is not proof of healthy
current conditions. While collecting, the blue LEDs instead fill clockwise from backend
valid-sample progress toward 303; collection details use the same minimum target.
Each valid sample illuminates one centred collection slot; the fixed origin hides
after the first tick. Counts and target are bounded to 432, with a positive target,
and must agree with the backend progress ratio. Invalid evidence remains unlit;
incomplete collection cannot appear as a full ring.
Scored details retain rolling-window coverage out of 432. Backend evidence gates
remain authoritative; reaching the sample target never forces a score.

A separate inner red track displays observed failed or missed scheduled collection
buckets during collection or unscored incomplete/live-data states. Backend history
contains unique buckets in the current 72-hour window, bounded to 432; valid stored
buckets cannot also be failed. No offline, pre-setup or future failures are inferred.
Positions are fixed UTC sampling slots, not a timeline beginning at the top. Missing
history is unavailable, not proof of zero failures. The history resets on restart or
reload and never advances baseline progress or changes scoring or control.

Whole-badge tap/keyboard opens detached native dialog details as an explicitly labelled
snapshot, outside the button-card gesture handlers. V2 Mobile and Tablet keep
the title and Close fixed above independently scrolling details. A modal-only
vertical scroll rule lives with that dialog. Normal dismissal returns to the
same badge when safe. Navigation and ownership loss dispose of the old snapshot
before native close can restore stale focus. The dashboard owns the next
destination. See [Stability keyboard and scroll behaviour](docs/ui-interactions.md#stability-score-details).
The existing badge is keyboard-focusable: Enter and a short Space press retain
normal tap behavior; pressing and holding Space performs the same hold action.
Clients without native dialog support fall back to Diagnostics more-info. Partial
and reduced-motion treatments remain explicit. Optional frontend resources cannot
block runtime operation. See [validation and client limitations](docs/stability-testing.md).

Hold changes only the badge presentation. Disabled retains the same footprint,
**Disabled** text, a static violet/indigo aurora and segmented LEDs; holding again
restores the normal display. Tap details and history remain available in either
state. No switch, button, checkbox or icon is added. Collection, scoring, history,
control decisions and output ownership continue unchanged.

Home Assistant's authenticated frontend user-data API persists one boolean for the
signed-in user and opaque HI entry. It applies across that user's Mobile, Tablet
and browser sessions, survives refresh and does not affect other accounts or entries.
Read/save failures appear in the existing status label; they cannot establish a
saved choice or environmental health. There is no localStorage fallback, config
option or control entity. This preference does not persist score history.

Score details retain the backend headline and individual deductions. Presentation
may total the backend's rounded deduction terms, but calculated, rounded and capped
results remain backend-owned and separately explained. Invalid breakdown data never
overrides a valid headline. The history expander summarizes only retained samples,
preserves null/omitted gaps and distinguishes the current update from scheduled
points. A partial displayed interval is neither complete 72-hour coverage nor a
claim about environmental health.

## Deterministic Lane Order

Ventilation lane priority is fixed:

1. CO emergency
2. Humidity danger
3. Mould danger
4. Mould risk
5. Condensation danger
6. Condensation risk
7. Zone 1
8. Zone 2
9. Air quality
10. Normal

CO emergency is always highest priority. Humidity, mould, and condensation alert lanes
must resolve source, room, and zone before applying zone-bound control. If an alert
candidate cannot be mapped safely, Humidity Intelligence must skip blind output writes,
surface degraded context, and continue explainably.

Humidifier lanes remain independent from ventilation lane resolution.

Manual override is a complete handover of ordinary output ownership. While Manual is
active, HI cancels or neutralizes pending non-CO alert, AQ, and humidifier work, clears
its active-lane helper/timer truth, and sends no ordinary fan, switch, humidifier, or
visual-alert command. Existing physical output states remain untouched and are
reported only as Home Assistant-observed truth; HI must not describe them as selected
or commanded. Humidifier reconciliation uses the explicit additive `manual_hold`
state rather than desired-off, stopping, or isolated truth. CO emergency remains the
sole exception and may force only its configured ventilation outputs to 100%. Turning
Manual off requests a fresh evaluation so normal deterministic AUTO ownership can
resume immediately.

Configured ventilation outputs can wake the existing engine when a provider
returns, including a callable `unknown` state, or when a reliable report
returns after a gap. They add no guidance inputs. During CO a recovery wake
rechecks only the affected outputs, including a provider that briefly reports
On or full speed before reporting Off or a lower speed after reload.
For a fan that remains On, a missing or invalid percentage between full and
partial speed preserves the pending check. The gap alone does not prove
a speed drop. A fresh full-speed report resolves the check.
A 30-second per-output window admits the
return, its first reliable mismatch and a second interruption after a confirmed
match. Further unresolved CO feedback in that window schedules one recheck at
its end. Normal input and interval CO evaluations remain unrestricted. Fan
isolation still suppresses commands.

An unchanged ordinary ventilation request gets one attempt per target plus
two retries on existing evaluations, at least 30 then 120 seconds apart.
A changed intent, fresh provider evidence or a new handover can reopen it.
A reported On to Off transition also reopens the budget for that fan during
fixed-speed demand, even if it never reported the requested speed. The event
sends no command. The next ordinary evaluation checks demand and gates again.
Repeated Off reports, assumed states and restored states cannot establish
that transition. While a fixed speed is requested, a conflicting humidifier
mapping cannot trigger an immediate ventilation retry. HI checks the
conflict on normal evaluations. Provider recovery still has its own checks.
An unresolved Auto or switch Off release can retry on the periodic check at
least five minutes after the last attempt. Confirmed release ends AQ-only
ownership, including during isolation. Manual relinquishes ordinary ownership.

During humidity danger, an already running fan that reported the selected
speed and then reports a lower positive percentage can get one extra check
per continuous speed target. Each affected fan must remain below target for
at least five seconds. A shared task waits for the last admitted drop and
the evaluation lock. One transient recovery can precede a second drop.
Further changes cannot keep moving the deadline or renew a spent check.
An Auto preset, assumed or restored state, missing speed or Off report
cannot establish a drop for this check.

The check confirms the active humidity decision and reuses the ordinary
fan writer and retry budget. Manual, isolation, pause and the global gates
still apply. A pending evaluation stops further corrections, and CO keeps
its normal priority. The check alone neither runs unrelated outputs nor
replaces or refreshes the completed control and humidifier evidence.
A reported speed can reflect a provider update. It cannot prove motor speed.

Within the AQ lane, each level keeps its own run window. The newest trigger
owns each shared output even at lower speed. Simultaneous starts prefer
level 2. Renewing continuous demand preserves this order. Expiry immediately
re-evaluates surviving owners. A no-action gate retires expired timers and
helpers without renewing windows or writing outputs.

Humidifier control has separate truth layers:

- effective lane demand after runtime gates and before humidifier-output isolation
- command intent and dispatch result
- Home Assistant-observed output state
- optional platform action when the entity domain exposes it
- isolated, retrying, degraded, unknown, or fault-latched reconciliation state

The existing humidifier-active helper entities represent effective demand only.
They do not prove command completion, an `on` output, or physical moisture
production. Configured humidifier outputs are observed directly and are aggregated
before writes; when both humidifier lanes share an output, demand is OR-owned and the
engine emits at most one non-conflicting command for that output per evaluation.

Humidifier state-change events request coalesced evaluation and the configured engine
interval remains the periodic reconciliation safety net. Reconciliation is bounded:
one immediate dispatch, two delayed retries, then a visible fault latch until demand
changes or observed output truth recovers. Missing, unknown, unavailable, unsupported,
isolated, cross-family-owned, or active cross-entry-owned outputs suppress blind
turn-on behavior. Restored and assumed output states also suppress turn-on.
The [output observation contract](docs/output-observation.md) describes the
evidence and best-effort Off policy. A generic Home Assistant `on` state is only observed output truth;
even an optional humidifier action attribute is platform-reported evidence, not proof
of physical moisture production.

## Season-Aware Targets

Humidity danger and comfort interpretation are profile-relative. Runtime thresholds
must be derived from the active seasonal or custom target profile, not from stale static
alert values. The built-in seasonal profiles share an inclusive humidity-danger threshold of
68% RH. Each has its own target band, including 49–60% RH in winter and
50–60% RH in autumn. Custom profiles derive danger from their chosen band.
A custom band of 50–60% gives a high-risk threshold of 67.5%. The target band
also determines humidifier start and recovery. Mould assessment uses humidity
above the upper bound and the dew-point spread. Reaching the high-risk humidity
threshold sets a minimum mould classification of Risk when both inputs are present.
Generated humidity context requires an authoritative high-risk bound and degrades neutrally when it is
missing or invalid.

Temperature comfort display follows the same principle: UI colors and chips should use
backend comfort truth instead of card-only assumptions.

### Published room risks

The room sensors and the controller use one unrounded Magnus dew point in
Celsius. Classify the spread before rounding for display. The same verified
pair and resolved profile must yield the same band. The badge retains the first
room at the highest band. Alert selection still uses the controller’s own
ranking, eligibility and active hold. Neither room label proves equipment use.

For published condensation and mould risk, require a finite numeric pair,
explicit Celsius or Fahrenheit and humidity above zero through 100% RH.
Reject conflicting device classes, restored or assumed states and unsupported
units. See [risk input compatibility](docs/support.md#checking-condensation-and-mould-readings).
This publication policy does not change control input parsing, the standalone
humidity or drift calculations, or outdoor guidance. The controller retains
its legacy unit fallback. Its recorded decision can differ from a verified
current reading. Undefined dew-point arithmetic yields no spread.

A room with only one configured channel is outside the paired calculation.
A duplicate channel or a room label shared across levels cannot supply a
verified pair. Never resolve that ambiguity by choosing the last reading.
When a configured pair loses evidence, retain any verified Watch, Risk or Danger
from other rooms. Withhold a household OK and its source until coverage returns.
Danger binary sensors are on for a verified Danger, unknown during incomplete
pair coverage otherwise, and off for a complete non-Danger result. No usable
pair means unknown. An authorised named answer can still use its own verified
pair when a different pair suppresses the aggregate. Keep the incomplete flag
on summaries and recheck the same inputs and access at delivery.

The sensor and binary sensor platforms share one set of computed entities per
loaded entry. Source changes and engine updates refresh those same objects.
Only enabled, attached entities publish state. Home Assistant writes the first
state after each registration using current inputs.

## UI Truth Contract

Generated dashboards are presentation surfaces, not decision engines.

V2 humidity and temperature level-chip inventories follow effective configured
telemetry with Options precedence, matching core entity creation. Unconfigured levels
contribute no humidity/temperature chip or reference. Configured averages remain visible when readings are unavailable;
missing required registry mappings still prevent successful revision advertisement.

They may render:

- selected runtime lane
- gate, pause, override, and disabled states
- active alert context
- degraded or unmapped alert context
- configured telemetry and output availability
- diagnostics and generated-card validation results

They must not invent entities, infer lane decisions independently, hide degraded
inputs, or imply output control that the backend did not select.

Current Air Control chips are display surfaces only. They must not create, reorder, or
alter lane decisions. Red control-row styling is reserved for selected alert or CO
runtime truth; environmental risk readings may still show risk colors in telemetry
chips without implying a selected command lane.

From revision 70, the leading chip and border use the published mode and
preserve the CO emergency indication. A configured alert switch can be on
before HI decides whether a boost is possible. Its separate amber Warning
chip may include source context only for a matching configured alert,
trigger, index and degraded source summary. Suppress a leftover switch on
stand-down or during a CO emergency. AQ level flags are secondary
indicators as well. None of those switches selects the leading response.
The reason panel retains the backend explanation for a skipped candidate.
The ventilation logo retains its independent guidance priority.

Revision 71 recognises explicit runtime modes, including the legacy bath
and danger aliases. Before an automatic decision the mode may be unknown.
A restored AQ flag alone cannot establish that AQ is in control. Independent
CO evidence remains visible. A selected alert can name a source only when
its context matches a non-degraded first telemetry row. In normal monitoring,
zone or AQ mode an active configured alert switch without matching evidence
can show a generic warning. Missing mode or stand-down suppresses that warning.
HI retains the published reason even when no warning chip can be shown.

The live Diagnostics attribute `current_air_sources` lists this entry’s
configured alert switches, alert context and room humidity differences.
Revision 71 includes the CO switch. Registry events refresh these identifiers.
A new platform instance rebuilds the configured set. The export contains
fallback identifiers for loss of Diagnostics. Reads of these four source
types check the `hi_air_source` entry and role. Recorder excludes both
attributes. They confer no new permissions. The mapping stores no readings.
A missing, disabled or differently owned required alert context at export
prevents both V2 revision advertisements. A missing reading on a valid
binding does not.

The humidity and temperature strips check Diagnostics ownership before
using room configuration. Ordinary telemetry, mode, reason, output bindings
and the alert context in ventilation guidance still depend on saved IDs.
Refresh and replace affected exports after those mappings change.

The existing Current Air Control Reason entity may expose the additive
`display_reason` attribute using the exact `hi.reason.v1` schema. That object is the
backend-owned V2 reason-presentation authority and is built only after authoritative
lane, gate, timer, helper, reconciliation, and output-selection work. Its presenter is
pure, bounded to 4 KiB, and failure-isolated: invalid or failed presentation is
omitted while the existing technical state, `full_reason`, truncation behavior, and
`humidifier_status` remain available as the compatibility fallback.

The exact top-level object contains only required fields `schema`, `locale`, `family`,
`variant`, `attention`, `truncated`, `headline`, and `lines`. `schema` is
`hi.reason.v1`; `locale` is `en`; attention is `neutral`, `active`, `hold`,
`degraded`, `critical`, or `unknown`. Each ordered line contains required `role`,
`scope`, `code`, `truth`, and `text`, plus optional `args`. Roles are `why`, `action`,
`next`, and `notice`; scopes are `system`, `safety`, `ventilation`, and `humidifier`;
truth values are `selected`, `blocked`, `requested`, `observed`, `unavailable`,
`unmapped`, `not_confirmed`, and `failed`.

The contract targets six lines and permits no more than eight. Headline text is
bounded to 120 characters and each line to 200; family, variant, and argument-key
tokens are at most 64 characters, dotted line codes are at most 96, each line permits
six JSON-scalar arguments, and string argument values are at most 64 characters. The
serialized object is limited to 4 KiB. Normalized text rejects control characters,
the markup delimiters `<`, `>`, and backtick, and raw entity IDs. One line represents
one role and one truth; cause and
action remain separate, and every retained line must be semantically complete if
bounded compaction removes its neighbours.

Schema-1 cards render final backend-authored headline and line text. They may validate
schema support, escape text, and fall back atomically, but must not reconstruct prose
from codes/arguments or add independent Stage, risk, timer, isolation, or Engine
explanations. Ventilation output wording must remain selection truth unless dispatch
and observation are separately proven. Humidifier wording may use its stronger
reconciliation evidence while preserving the physical-moisture caveat.

The title-case card chip `Requested` means effective backend humidification demand;
it does not prove a service call, output state, or physical moisture. It must not be
conflated with line truth `requested`, which means the backend recorded handoff to
Home Assistant without an immediate exception. Neither namespace proves physical
moisture production.

Unavailable-only presence evidence is presented as degraded
`presence_unavailable`, not confirmed absence. The v2.0.10 contract preserves the
existing fail-closed gate effect and CO bypass; changing presence unknown-policy is a
separate runtime decision.

## Safe Degradation

Unknown, unavailable, incomplete, or unmapped inputs must degrade safely and
explainably. Missing outputs or failed optional service calls must be logged, skipped,
and exposed without crashing the control loop.

Optional frontend cards and UI dependencies must never block backend functionality.

## External Service Authority

External Home Assistant calls to `pause_control`, `resume_control`,
`create_dashboard`, `purge_files`, `dump_diagnostics`, `self_check`,
`v205_release_check`, `dump_cards`, `view_cards`, `flash_lights`, and
`create_local_backup` require an admin user context whether they target one config
entry or all entries. The read-only `list_saved_versions` service is also admin-gated
because it exposes package-local snapshot inventory through a persistent
notification. An `entry_id` narrows a target only; it is not an authorization bypass.

Local backup creation reserves a private staging directory for each attempt. Cleanup
checks the identity and age of incomplete backups inside the temporary directory.
Finalized backups have a separate storage directory and retention policy. Both
storage directories must be real directories. Listing opens each directory relative
to its verified parent. Cleanup moves its selection into private storage and
confirms its identity before removal. Once HI publishes a backup, creation returns
its ID and reports any retention problem separately. An unverified new copy cannot
displace an older verified backup.

Contextless background automation/script calls are intentionally rejected. The
administrative actions above require an authenticated admin UI or API session.
The resident-facing `set_airing_advice_paused` action accepts a signed-in user
with control permission for the specified guidance sensor. It verifies the
sensor's registry identity and entry binding before changing that entry's ventilation advice
preference. Any future automated trusted route requires separate design approval.

`create_dashboard` is retained as an admin-gated compatibility service but is a
guidance-only fail-safe: after authorization it raises deterministic `refresh_ui`,
`view_cards`, and Manual-card instructions before mapping, rendering, filesystem
access, or Lovelace imports. First-run card export, option-triggered regeneration, and
release-check test exports use the trusted internal card exporter so admin-gating the
public `dump_cards` and `view_cards` handlers does not break integration-owned
continuity. Startup refresh remains cache-only and does not claim a filesystem export.
New setup does not offer dashboard creation. Legacy `create_dashboard` selections and
`ui_dashboard_id` values are inert compatibility data and require no migration.

Runtime-owned visual alerts call a separate trusted internal flashing helper after
the deterministic engine has selected an alert lane. The public `flash_lights`
service is admin-gated and is not the engine's control path; it cannot create,
reorder, or override a lane decision.

Visual flashing captures the configured lights only after acquiring their shared
locks. Normal completion, alert cancellation and unload attempt to restore that
snapshot before releasing the locks. Restoration skips unknown, unavailable and
missing original states. An on-state snapshot restores one color descriptor from
its captured mode, using Kelvin for temperature or `white` with captured brightness
for white mode, plus saved brightness and a non-null effect. A null effect is
omitted so native service validation cannot reject the whole restoration request.
Retiring visual workers remain owned by the
engine without blocking control evaluation, including CO emergency ventilation.
Unload drains active and retiring workers. Accepted flash and restoration service
calls remain owned through HI-managed caller cancellation because executor-backed device work cannot
be recalled. The ten-second restoration deadline stops further submissions; draining
an accepted call can extend cleanup beyond that deadline. Service failures
or timeout leave physical restoration unconfirmed and are logged. Engine-owned flash,
power and restoration calls check Manual at service admission and stop remaining writes
once Manual is observed. A worker's handover revocation is permanent: observing
Manual ON invalidates existing workers even if Manual turns OFF before they drain.
Revoked workers retire immediately, freeing their active slots without waiting for
the repeat interval or accepted-call drainage. Fresh workers created after Manual
turns OFF receive new ownership and still wait for shared light locks before writing.
Commands already accepted by a device integration cannot
be revoked, and external manual commands do not use HI's locks. The public service schema and optional power-entity policy
remain unchanged; cleanup does not restore the power entity.

Public admin `flash_lights` calls have domain-level task ownership across loaded
entries. Authorization precedes an atomic admission/registration step. Setup
reservations count as owners; last-owner closure rejects new calls, cancels and
drains accepted public workers before successful unload. Unloading one entry
preserves services and public calls owned by the remaining entries.
Replacement setup waits for ongoing closes to succeed; failed custody still
rejects setup. Failed or cancelled setup retains public forwarding inside bounded
cleanup; an observed failure starts rollback without waiting for stalled siblings.
Each forwarding failure logs its original traceback when it settles. Rollback
removes only this attempt's initialized platforms. Platforms belonging
to other entries or reset objects from earlier attempts are excluded.
If a forwarding operation itself is cancelled, runtime/public cleanup still runs,
but failed custody is retained without platform teardown: HA can leave a shielded
setup body running, so forwarding cancellation does not prove setup completion.

Integration unload allows 30 seconds for runtime drainage before platform teardown.
It reports failure on timeout without cancelling the retained cleanup task, releasing
light locks or deleting entry data. Failed or interrupted unload closes new public
flash admission and blocks new setup; unrelated loaded engines continue. Late cleanup
cannot reopen the failed entry or perform deferred teardown. Resolve the service
fault and restart Home Assistant; normal reload cannot recover `FAILED_UNLOAD`.
Platform teardown has its own HA lifecycle and is outside this runtime-drain bound.
See [unload behavior and recovery](docs/runtime-unload.md).
Stopped engines retain Manual observation until owned cleanup finishes, so an
ON/OFF handover cannot be missed while platforms remain loaded after a timeout.
The observer cannot restart evaluation or periodic control.

This ownership guarantee does not extend to direct cancellation of a protected
service task or Home Assistant's global shutdown. Accepted work may continue after
a failed unload; cleanup can attempt restoration when it finishes. No timeout,
cancellation or restart proves physical completion or recalls a device command.

Generated-artifact purge must validate its full fixed file target set before mutation,
show the exact existing files in a completed blocking notification before deletion,
reject paths outside the direct owned basename set and non-regular filesystem objects,
and report partial failures truthfully. Home Assistant dashboards are user-managed and
must never be inferred as HI-owned, previewed, or deleted from legacy stored IDs.

Caller-selectable diagnostics and release-check report basenames must match
`humidity_intelligence_*.json` and are written only inside the owned
`<config>/humidity_intelligence/exports/` directory. Directory verification,
creation, temporary writes, atomic replacement, cleanup, and report purge stay
descriptor-relative, reject symlink/non-regular targets, and fail closed without a
config-root fallback. In-process writes are serialized; concurrent same-name calls
produce complete JSON and the last atomic replacement wins without promising caller
invocation order. The fixed self-check report uses the same writer and exact
`<config>/humidity_intelligence/exports/humidity_intelligence_self_check.json`
destination. Entry-scoped purge owns no export report. Only an unscoped all-entry
purge may remove the exact default diagnostics and fixed self-check exports;
release-check, custom, and legacy config-root reports remain retained.

Generated Manual-card YAML fragments are written only inside
`<config>/humidity_intelligence/ui/`. Directory verification, creation, temporary
writes, atomic replacement, and cleanup are descriptor-relative and no-follow,
reject symlink and non-regular targets, revalidate directory/file identity, and fail
closed without a config-root fallback. Same-name writes are serialized. Multi-entry
installations use entry-qualified filenames; single-entry installations retain the
unqualified default names. Exact default/per-entry card and release-check test-card
exports are purge-owned. Custom card names and legacy root YAML are retained.
Adding a second entry re-exports every loaded entry with qualified names; removing
back to one entry re-exports the remaining entry with unqualified names. Superseded
owned-UI names are retained non-destructively, are no longer refreshed by HI, and
remain externally readable until an exact purge. Config-entry removal owns only the
removed entry's exact default/release-test UI exports; it does not own Home Assistant
dashboards, reports, custom card exports, or legacy root files. When removal returns
a multi-entry installation to one entry, the remaining entry's qualified files stay
retained while fresh unqualified exports are written. Card exports are not complete
dashboard documents and must not be written to `<config>/dashboards/`; dashboard
creation, registration, editing, and deletion stay within Home Assistant's UI.

Dynamic state or attribute text rendered through generated-card HTML must be escaped
at the HTML sink. The V1 Mobile presentation remains available but deprecated;
any removal requires a separately approved migration contract.

V2 generated cards carry an entry- and layout-scoped rendered UI revision, separate
from the integration manifest. Additive Diagnostics metadata advertises compatible
targets only for successful generation. The small footer compares declared revisions;
it does not establish installed dashboard bytes, configuration freshness, arbitrary
customization or cache state. Missing/unsupported
or disconnected evidence is unverified; an explicitly superseded revision is an
update, while a rollback mismatch is a difference. Export success never proves card
replacement. This observation adds no writer, lane input or frontend runtime
dependency. See [the rendered UI revision contract](docs/ui-revision-status.md).

The same footer presents an independent, optional Marketplace/HACS update observation. The
backend resolves the official HI repository through Home Assistant's entity
registry and reads its update entity during existing Diagnostics publication.
Missing, disabled, ambiguous or malformed evidence stays unverified. Provider
states are reported without HI version ordering, release-channel selection, remote
polling or installation actions. A provider-reported downloaded version is not loaded-runtime
proof, and entity availability is not a fresh Internet check. UI revision status,
Diagnostics' primary state, Stability and deterministic control remain independent.
The footer keeps UI revision status at the left and software cues at the right.
A positive provider report is labelled **Update available**; its details retain
the provider's source and freshness limits. The routine no-update cue is visually hidden,
while its evidence remains in the shared details/accessibility text. Skipped,
in-progress and unverified states stay visible; absence is not a software-current
claim. The shared details button adds no new action.
The additive `update_observation` payload has its own schema 1; native/support
exports omit the locally resolved update entity ID. See [UI and software version
details](docs/ui-revision-status.md#software-update-observation).

In 2.1.2, schema-1 provider identity is `hacs`, `marketplace`, or null
when unresolved. Both V2 layouts use revision 16, superseding revisions 1–15.
Revision 14 introduced Marketplace observation; revision 16 removes unconfigured
optional-source literals from generated JavaScript before applying configured
entity mappings. Mapped missing/unknown/unavailable sources remain visible to
validation. Re-export and replace older saved cards, including beta.1 revision 14.
Old revision-13 cards conservatively reject Marketplace evidence; schema/generator 1
remains supported.

## Canonical AQ Inputs And Complete CO Clearance

The shared AQ parser normalizes VOC to ppb, CO/CO₂ to ppm and PM2.5 to µg/m³ before
runtime comparison, aggregation and Stability evaluation. It accepts only explicit,
dimensionally compatible concentration units and finite nonnegative numbers;
unitless IAQ remains supported. Unsupported units are incomplete evidence, never
zero or an inferred healthy result. Native, live and support-export `aq_inputs`
contains bounded per-type counts, without source IDs or readings. This is an
additive diagnostics-output contract; service names, call schemas and permissions
are unchanged.

Any valid CO value at or above the start threshold triggers protection, including
a stale, assumed or restored high. A high event remains latched if a low replaces
it while evaluation is busy. Only the existing controller writes outputs.
A retained percentage in Auto or another non-manual preset cannot confirm
a fixed target. A confirmed full-speed fan returning to Auto with a retained
speed uses the existing bounded recovery path.

HI stores an active CO marker per config entry in private Home Assistant
storage. The writable switch cannot establish or clear that marker. On
reload or startup, the same entry resumes verified active protection before
ordinary control. No readings, deadlines or clearance credit are restored.
The engine checks the full hold again after removing the marker and restores
it if the evidence changed. A failed save retains protection across a same-process
reload. A missing or unreadable marker cannot establish continuity after
process loss. See [CO storage limits](docs/home-assistant-2026.11.md#co-protection-after-restart).

To clear, every configured CO source must stay strictly below the clear threshold
with continuous evidence for two monotonic minutes. HI tracks changes in normalized
concentration observed in Home Assistant. A source's first valid value at startup,
after reload or after missing, invalid, assumed or restored evidence establishes
a baseline. A different valid value with an advancing HA change timestamp can
qualify for less than four minutes from that change. Both wall time and monotonic
elapsed time bound its lifetime. A forced write, an attribute update or equivalent
ppm and ppb values cannot extend it. Missing, future or regressing times invalidate
the evidence. The earliest expiry or hold deadline requests a new evaluation.
Expiry wins a tie. A gap resets the hold even when a fresh low arrives before the
waiting evaluation runs. Waiting tasks cannot cancel a running evaluation.

This time limit allows one hold period for the sources to change at different
times and one for the hold itself. It bounds HA evidence and cannot establish
physical sample age. A steady low can keep an emergency active indefinitely.
Diagnostics count available numeric inputs separately from clearance evidence.
The start and clear thresholds, priority, Manual exception, outputs and
humidifier independence are unchanged.

The engine separately owns the active evaluation. Successful stop closes admission,
discards queued follow-ups and cancels/drains evaluation and background tasks before
unload removes entry data. Runtime drainage precedes platform teardown; a failed
platform unload retains stopped runtime custody and requires restart recovery.
CO explanations distinguish current above-start readings, incomplete clearance
evidence, the continuous hold and readings that have not met the clear threshold.
Building those explanations does not start or reset the clearance timer.

Provided-slope associations are captured by entity ID only on explicit setup/Options
save. Saved pairs survive display-name changes; legacy ambiguous name matches and
multi-source positional guesses remain unmapped. Calculated-slope identities and
sampling are unchanged. See [compatibility and rollback](docs/home-assistant-2026.11.md).
The sole-source/slope convenience applies only to the complete configuration;
removing saved pairs must not turn an unmatched remainder into an inferred pair.

## Home Assistant And HACS Boundaries

Config flow, options flow, entity registry behavior, services, translations,
diagnostics, and generated files must remain compatible with supported Home Assistant
versions.

Selecting presence entities for the first time or changing their set requires an explicit present/away
mapping review in setup and Options. Unchanged selections retain their mapping;
observed states are choices, not inferred presence. Options remain staged until
the existing final save. A failed Options reload reports that saved settings are
not confirmed active; it neither exports cards nor announces an update success.

Avoid blocking filesystem, network, or slow I/O work in async Home Assistant paths.
Keep service schemas explicit and error messages actionable. Keep `hacs.json` limited
to HACS-supported keys and keep integration metadata in
`custom_components/humidity_intelligence/manifest.json`.

The installable integration package is tracked under
`custom_components/humidity_intelligence/`, which is the conventional HACS integration
layout. HACS must install that package only; repository documentation, tests, scripts,
site files, legacy material, and `ui-gallery/` remain repository surfaces rather than
Home Assistant runtime payload. The repository-root `brand/` directory holds the 256 × 256 `icon.png`
and 512 × 512 `icon@2x.png`. The component carries byte-identical copies in
its own `brand/` directory. Home Assistant uses the square icon for logo requests.
The ventilation cards embed the high-resolution file directly.

The branch-bound controller package workflow is an external validation-artifact lane,
not a second HI installation or release path. It may reproduce the exact tracked
component from `senyo888-patch-1` with a strict manifest and short retention, but it
cannot publish a GitHub Release, change HACS availability, install or deploy HI, define
rollback, or transfer HI runtime and release authority to the external controller.
The public repository, manifest, tag, GitHub Release, HACS package, and explicit
maintainer gates retain their existing roles.

The v2.1.2 package delivers a named component-only release ZIP through
the supported `zip_release`/`filename` metadata. Its manifest sits at the ZIP root;
the source repository retains its conventional component directory and full source
archives. The default-branch download choice is explicitly hidden because branches
do not supply release assets; complete-component manual installation remains
available. Every release asset must match its exact commit and version and be
verified before publication. The read-only release-check workflow builds review
artifacts only. See [packaging, historical-version limits and rollback](docs/release-packaging.md).

## Documentation And Release Boundaries

When architecture, runtime behavior, security posture, release flow, contributor
expectations, documentation expectations, generated UI truth, or entity semantics
change, update the relevant tracked public docs in the same work.

Release truth must remain in tracked repository files, release notes, and Home
Assistant metadata. Private maintenance evidence and ignored local planning surfaces
may support review, while release approval, runtime behavior, and tracked validation
stay with the canonical repository surfaces.

HA Lab evidence is optional advisory operational evidence. Its presence, absence,
failure, blocked status, incomplete scenario coverage, or soak state may be recorded
as risk context, but none of those states is a promotion or release veto. Promotion,
tagging, GitHub Release publication, HACS publication, and Stable approval are decided
only by the canonical tracked validation, review, version-governance, CI, and explicit
maintainer gates documented for the release scope.

## Optional output observation

The opt-in `adaptive_output` subsystem observes configured outputs and diagnostic
sources without feeding the control engine or writing outputs. Its status sensor
and optional frontend are failure-isolated from core setup. Exact identity-bound
source rules and backend-authored coverage determine presentation; observed On is
not command success or physical-device proof. Registry invalidations remain
quarantined across orderly reload until later relevant state evidence arrives.
Custody persistence is best effort, not crash durability.

Home Assistant changes the Output Status entity ID in place. Its single
subscription follows the sensor object across ID changes, including while
evidence is unavailable. Disabling or removing a running sensor stops its
current observer. HI's monitoring option controls setup on later loads. This applies to the status sensor itself. Source identity and
quarantine checks still apply to monitored devices.

Structured options stage explicit confirmations and per-association context-only
retirement before the existing options save. Native presentation remains available
without the custom frontend. Export transforms preserve surrounding card content
and resolve the registered sensor; dashboards and Lovelace resources remain
user-managed. Observation does not change lane priority, humidifier independence,
Manual ownership, entity semantics of existing entities, or Stability calculations.
Reusable custom monitoring meanings are entry-scoped library definitions with stable
references. Backend classification owns severity, icon and standard guidance; names
and optional plain-text instructions are additive presentation. Each source retains
its own identity-bound detection rule. Missing definitions produce explicit monitoring
gaps. Rename, reclassification and guarded deletion use the existing staged options
transaction; they introduce no control authority. See
[custom monitoring meanings](docs/custom-monitoring-meanings.md).
See [output observation](docs/output-observation.md) for lifecycle, limits,
prototype migration, and rollback boundaries.

## Display-only VOC indices

Explicit VOC index bindings live in an entry-local collection outside control telemetry. A dedicated read-only sensor counts available providers and exposes each index separately. Its listener updates only that sensor. The [original VOC contract](docs/releases/v2.1.3-beta.1.md) defines provider mapping, units and removal. Feed schema 2 carries the entry’s opaque binding. Cards from revision 19 onward compare that binding before showing live rows. Recorder excludes both the binding and the readings. Support diagnostics expose counts. See [card/feed compatibility and rollback](docs/releases/v2.1.3-rc.1.md).

## Outdoor moisture guidance

HI withholds otherwise favourable routine window advice when outdoors is more than 3 °C colder and the room is below its temperature target or within 0.5 °C of the lower limit inside the band. The equivalent upper-limit check holds advice when outdoors is more than 2 °C warmer and the room is within 0.5 °C of its maximum or already above target. An in-range drying warning needs a room within three percentage points of the humidity floor and incoming RH below that floor at the displayed precision. The qualified moisture comparison remains available. During a confirmed moisture alert, an affected room can receive brief venting advice whenever the qualified comparison supports drying, regardless of the temperature difference.

Named windows and exterior doors are optional room observations. A contact binds to a registered provider and an explicitly assigned HI room. The observer reads the contact’s current explicit Home Assistant position at startup and after each update, including reconnection. Unknown, unavailable, restored or assumed positions withhold advice. Only an adverse, qualified room comparison can add a named closing suggestion. Contacts have no output or lane authority.

Near or below the lower temperature limit, cold alone can prompt closing a confirmed opening when outdoors is more than 4 °C colder. If room humidity is more than 2.5 percentage points above its upper target, the closing threshold rises to more than 8 °C colder. Between the ordinary opening threshold and this closing threshold, HI watches the current opening and suspends suggestions to open another window.

The guidance observer holds bounded, in-memory room response observations for the current set of openings, targets and measurement clock. It measures progress from qualified indoor humidity samples. Combined spaces prefer the verified configured means when every member qualifies together. A single qualified member or a mean of the qualifying subset can supply advice for the same openings. Each contributing member supplies a complete pair on the selected clock, aligned with outdoors. Corrective venting still needs evidence from the alert origin. A change of contributors restarts the trend. A contact change or evidence gap begins a new interval. Names and positions remain scoped to their configured guidance room. This observation has no equipment output.

An optional sensor observes one entry's registered outdoor temperature and relative
humidity pair alongside its configured indoor room roles. Outdoor sources live in
the separate `ventilation_guidance` settings section. The observer owns its state
subscriptions and physical-sample expiry timer and removes them on unload. The
control engine, zone averages, humidifiers and Stability consume their existing
indoor inputs. Only the observer computes house and room advisory status. Each
comparison accepts physical samples up to 15 minutes old whose earliest and
latest timestamps are at most ten minutes apart. When any timestamp in a room’s quartet is missing, that room uses HA
receipt times for all four channels from live, role-specific measurement reports.
The same limits apply. A complete stronger clock takes precedence even when stale or misaligned.
When both stronger sets are incomplete, the observer can time all four numeric
changes on pinned room and outdoor sensors. It holds only in-memory evidence.
Equal numeric values and attribute-only updates retain the previous change time.
The first usable value after a binding change, restart, or observed disconnect
establishes a baseline. Changes are timed at the HA event, separately from
physical and verified-report times. All clocks use the same age and spread limits.
An optional Zigbee2MQTT extension publishes only allowlisted raw measurement
reports. HI subscribes to the mapped channels and drops its in-memory timing
evidence on disconnect or rebinding. The extension retains at most 256 recent
transaction and raw value pairs per allowlisted device and role. For 30 seconds
an intervening transaction cannot refresh a duplicate still in that set.
Window ventilation estimates use reported temperature and humidity directly.
Indoor and incoming RH that match to one decimal place at the room temperature give no directional benefit. The receiver owns no equipment output.

The observer can offer window advice alongside a current zone or air-quality
decision. A native alert takes priority. A paused, disabled or unverified
decision withholds routine advice. A time hold or uncertain presence also
blocks routine comparisons. When all configured sources explicitly report
away, the equipment gate still selects its usual output response. The
engine separately checks required telemetry and observes configured and
built-in moisture risks without selecting another lane. Only a matching,
unexpired completed decision with no such risk can allow the observer to
compare rooms during that hold. Readers recheck the decision and current
inputs. Disabled alert handling prevents this exception. The comparison
expires no later than the end of an enabled time window. A comparison
that would span a UTC offset change in that window is withheld. The internal
deadline and presence details stay out of
resident answers. Combining the answers can distinguish the type of
hold. The logo reflects any remaining priority first. A confirmed open window or exterior door with adverse room advice then takes precedence. Otherwise the logo reflects a response shared by more than half the included guidance rooms. A dominant cold or heat hold can also surface a room-scoped in-band temperature projection from the same room options shown in the dialog. Each combined space counts once. Unqualified comparisons stay in the denominator. A qualified but inconclusive moisture comparison and a missing temperature target are distinct grey responses. The observer records which rooms actually met a cold or hot hold before the logo can name either cause. A minority opening opportunity stays visible on the second line. Whole-house coverage and the engine's output decision are evaluated independently of the logo.

Both full guidance views can request 24 hours of recorded temperature or humidity.
They use Home Assistant's permission-filtered Recorder API and the current registry
bindings for this entry's house average and selected outdoor sensor. The local
feed excludes those bindings from Recorder. Recorded states serve only the graphs.

The observer also counts an hour of explicitly selected humidity extraction and
mapped fan on-time independently. It uses state changes and a 60-second heartbeat
while loaded. Each measure reports its own observation coverage. Gaps over 75
seconds and time before startup remain missing. Mapped indoor PM2.5 provides
reported context alongside the comparison.

The V2 logo reads the entry-bound observation. Native Current Air Control retains
the selected control reason, chip actions and history. Enabled window advice remains available in Manual and
Alert-only when the native mode and reason agree. During Manual, the reason
reports configured and built-in environmental alerts through the existing alert
matchers without selecting a lane or writing outputs. During an environmental
alert, a separate room-specific suggestion requires a resolved moisture alert
origin and a qualified drying opportunity there. The public control state stays
at priority. The logo stays red during an alert. A resident can pause window
advice across all three cards through the entry-bound
`set_airing_advice_paused` action. It requires entity control permission and
persists only the window advice preference. Unqualified samples withhold the affected
advice. An independent native CO emergency witness takes
precedence even if the station or the other control witness is missing. Counts
and advisory status are the support-diagnostics surface. Source IDs, exposures
and individual room readings stay out of those exports.

[Configuration and measurement requirements](docs/ventilation-guidance.md)

## Optional read-only explanations

The [five live MCP answers](docs/mcp-answers.md) use an opt-in Home Assistant LLM
API for the built-in MCP Server. The API owns no transport, controller or
publication schedule. The default opt-in requires a dedicated read-only HI
selection. A second opt-in permits HI’s read-only tools when the
server exposes all APIs, selects HI alongside others or permits actions.
Home Assistant owns discovery, merging, namespacing and the global tool filter.
HI never reconfigures the server, calls other tools or relaxes their access
requirements. At discovery and invocation it checks selection, the server's
administrator restriction, the active user, entry and source read permissions.
An HI discovery error withdraws HI tools so Core can still list other APIs.
Only the completed evaluation can associate a reason with fresh humidifier
observations. A pending decision withdraws that association. Guidance expires
by the earlier of the observation deadline and the next heartbeat. Output
monitoring requires the active observer's matching payload. No tool calls a
service or recalculates Stability. Disabling or unloading HI invalidates its
old tool instances.

The additional [dashboard guide](docs/mcp-answers.md#explain-the-hi-dashboard)
separates public, versioned definitions from household evidence. The **Humidity Intelligence**
API in a conversation exposes only this guide and can explain controls without
an individual user. Its resolver accepts a question and display hints. It
has no state or service access. An authenticated MCP invocation can separately
resolve a current question using the applicable live source checks and the
same publication as the corresponding answer. The display hints never grant
access. No tool reads arbitrary entities, replays a gesture or retrieves
history. Recheck definitions, navigation and colour thresholds when the V2
revision or standalone renderer changes.

### Environmental and control evidence

The existing dashboard question can also resolve current top badges and
Current Air Control. The sensor retains its evaluated room metrics and input
state references in memory. The reader checks publication identity, freshness,
units and coverage before reporting the house average, target band, risk levels
or signed difference from the seven-day mean. Named risk requires the current
channel’s approved room, matching guidance identity and pinned indoor pair.
Signed-in reads check the required publications and, for a named room, the
individual pair. Recheck at delivery. Shared access uses its own grant.
No input state references or individual raw measurements leave this reader.

A completed evaluation records observed alerts, zone and air quality checks
and a visual request separately. A skipped check cannot prove absence of
demand. The answer never equates selection with equipment operation, notification
delivery or alarm clearance. These observations cannot select another lane.

### Room comparisons and equipment explanations

The room comparison extends the existing dashboard question. A room list
uses the evaluated, approved pairs for each requested condition. Filter
permissions and channel grants before grouping by severity. Match the active
profile, source identities and states across the requested badges. The inputs
must be fresh and span at most ten minutes. Withhold disputed names. Keep
Watch separate from Risk and Danger. A low result covers only the shared
readings checked. No room comparison proves clearance or changes an alert.

A combined question reads the last completed control decision separately.
Keep holds, limitations and higher warnings. Do not attach a room of origin
to a decision from a risk list. Preserve the CO response on its own. A
private selection retains registry references for one evaluation. Only an
entirely verified, readable selection can support a function. The initial
adapter recognises filtration through a loaded VeSync provider's purifier
inventory, matching entity, device and configuration entry. Ordinary fans,
mixed or changed identities and missing provider evidence give a generic
answer. A function cannot establish room coverage, command success, physical
operation or drying. None of these references is a public state attribute.

The first spoken reply groups adjacent risk bands only when the approved
rooms match. A short decision comes from the current structured evidence.
Keep every alert and any missing equipment mapping. Holds, faults beyond
that single mapping gap, critical control alerts, requested visual warnings
and timed runs retain the full control explanation first. The equipment
question can defer routine selection details to a fresh request for detail.
An uncomplicated automatic hold can use a short hold notice before a device
explanation. Keep the same evidence and permission checks at both lengths.
Never truncate the room list or cut a safety notice to meet a word limit.

Use the original score, airing, humidification and monitoring contracts for
those questions. A fan selection cannot explain a score change, establish
airing suitability, prove humidifier operation or identify an output in an
aggregate report. Recheck evidence on follow-ups and at household handoff.
The extension adds no tool, action, writable setting, output or alert route.

### Stability publication

The Stability publication can include an additive schema-1 `reading` under
schema 3. Scoring and control rules are unchanged. This supplies the recorded
warning, approximate closed timing and the precise comparison for accessible
details. Existing consumers can continue to read the legacy movement fields.

## Fan reports and Output Status reader continuity

The dashboard question distinguishes the completed control decision from
a current Home Assistant fan report. Only an authenticated personal read
can add an aggregate for enabled, registered zone and air quality fan outputs.
All source permissions, identities and freshness checks must pass. A trusted
shared route exposes only the existing decision. No inference of physical
operation or exclusive control follows from either source.

Signed-in Assist can additionally compare individual reports against the
private, identity-bound targets in one completed cycle. HI records resolved
fan selections and explicit Auto releases independently of dispatch, retries
and confirmation. A skipped output has no inferred target. All fans enabled
in zone or air quality mappings require read permission and explicit Assist
exposure. A denied comparison clears its follow-up context. Only constrained
labels can be spoken, with room names subject to Assist sharing. A mismatch
can trigger one delayed read per turn. This does not run evaluation or call
an equipment service. The issuing tool rechecks access, evidence and
priority before buffered delivery. Other channels retain the aggregate or
decision-only boundary. See [fan reports](docs/assist-answers.md#fan-reports).

An in-place edit to Output Status can be followed only by a reader bound
to the same live sensor, observer and registry identity. Home Assistant can
restore registry IDs after deletion. Registry IDs alone are insufficient.
A changed row invalidates pending answers. New reads check the current ID.

## Signed-in Assist explanations

The [Assist provider](docs/assist-answers.md) is an independent, default-off
Home Assistant LLM API. HI binds grants to the conversation registry row and
its owning entry and subentry. The agent must also select the API. Discovery
and every invocation check the current authenticated WebSocket and active chat.
Cached tools are bound to the original user, normal login, agent registry row
and grant lifetime. An inherited connection context alone cannot prove that
the socket is open. Recheck the authentication subscription on Core upgrades.
When both APIs are selected, the signed-in provider handles dashboard help for
that turn. The older API retains its general guide outside that route.

Without display hints the shared question resolver accepts whole topic choices,
including bounded spelling corrections. A general HI check-in routes to the
latest control decision. It cannot assert whole-system health. A neutral
monitoring check or a simple automatic hold can include the independently
authorised badge summary. A denied summary contributes no readings. For an
automatic hold with only the generic system block, no evaluated demand and
no other warning, focus on the requested panel item. Only the unassessed
zone or air quality lead can be rephrased with a mandatory hold notice.
Unknown alerts remain unknown. Additional limitations retain the full reply. Signed-in Assist
can also give the current displayed score for a status request, only after the
Diagnostics permission and publication checks. Household and external MCP score
projections remain comparison-only. Verified collecting counts can be rephrased
while the score remains unavailable.

The six signed-in tools retain their empty calls for dashboard questions
and legacy routing. They also accept a bounded topic, purpose and scope.
`helpers/evidence_request.py` checks the proposal against the authenticated
turn and its routing context. It accepts no replacement question, model
facts, IDs or room text from Assist. A structured read can proceed without
a sentence match in the dashboard guide. The guide can still refine an
explicit panel or combined room query. A client interprets indirect language
and decides when to seek clarification. These checks reject recognised
conflicts and unsupported scopes but cannot establish semantic correctness
of an arbitrary interpretation.

Each requested topic gets a separate current read with the same source
permissions and bounded publication checks as the personal household
reader. An identical structured follow-up in the same turn can reuse the
preceding turn’s unambiguous selector until its original expiry. Each call
checks permissions and reads current evidence again. A new subject in the
current turn cannot create its own previous reference.
The next turn cannot implicitly choose the last of several requested
subjects, even when one read failed. A continued room observation preserves
its condition, equipment selector and control dependency. Approved room
references are rechecked and can never supply cached facts. An alert question
uses the completed control panel. Missing alert evidence cannot establish an
empty list, alarm clearance or notification delivery.

Signed-in air quality enquiries use the last completed control panel. Only
an explicit trigger can identify the cause. An indoor air quality index
alone cannot identify a pollutant. The dashboard measurement guide keeps
its separate definition and units. For airing questions, resolve the
product reference and humidity goal separately from the room scope.
Opening questions can select independently qualified benefits. Closing
questions can explain where HI advises against airing. Neither projection
uses contact names or positions, infers an inverse effect, or issues a
command. A house coverage gap and the priority gates still apply.

A signed-in question about the current Reason field selects a fresh
house control decision even after a narrower panel question. The answer
summarises the authorised decision without quoting private card text.
When a compatible client calls the delivery hook, the issuing tool checks
the requested decision or explanation against current permissions and
priority. An overview follow-up retains its focus through that check and
uses only the newly authorised readings and warnings. A Reason answer never
acquires a general overview’s optional house readings. Missing calls cannot
authorise a draft. An explicit definition stays with dashboard help. During
a moisture alert both opening and closing questions retain the published
hold and coverage limits. Each explains the limit for the requested action.

The guidance evaluator can publish the first failed check as an optional
`reading_gap` on a room and on the house. The code identifies the cause,
indoor or outdoor pair or joint comparison, timing basis and any known
channel. A joint timing failure identifies no single reading. Timing, bridge
receipt, future timestamps and exposure mismatches remain distinct. Readers
never parse displayed reasons, estimate timestamps or select a clock.
An ordinary, independently qualified room can still supply its comparison
and precautions when the house is incomplete. The reader rechecks the
guidance publication, priority and destination-specific room grant before
projecting a name or that room's result. A named read omits other rooms.
An older or inconsistent publication cannot support a more specific diagnosis.

An Assist question about opening any windows can identify independently
qualified rooms where airing could help while retaining the whole-house
limitation and precautions. A room mentioned in the explanation of a gap
does not select that room for the next question.

Signed-in Assist can filter a fresh house comparison by the published
humidity position. This selection can span several airing decisions. It
retains the matching precautions, partial coverage and counts of unnamed
rooms. Numeric references still require the original group binding.
An explicit HI temperature enquiry can start at house scope. The next
turn can supply a room with the same current sharing checks. An in-range
list after that house estimate uses the fresh indoor classification.
When the house comparison is incomplete, the same qualified indoor
classification can supply an in-range list with checked and configured
counts. The airing decision stays unavailable. Partial areas cannot
establish a whole-area indoor result.

A house enquiry about both condensation and mould risk events reads
the last completed alert assessment and the two risk badges through their
own checked readers. Assist preserves the combined reply. A room follow-up
rechecks control priority and the shared room risk readings. An invalidated
control decision stops the reply before any risk assessment is appended.
A structured explanation on the originating control tool retains the
same room reader and alert check as an explanation on the dashboard tool.
No event history or new source is implied. These routing choices are local
to signed-in Assist.

The same evaluator publishes a categorical `temperature_effect` from its
existing indoor comfort projections. This requires a qualified indoor pair
and both target bands. An outdoor or cross-pair timing gap can prevent
airing advice while leaving this indoor estimate available. The projection
distinguishes humidity already in range, improvements, possible overshoot
and no improvement. A missing estimate or partial combined room contributes
no verdict. The reader uses the same publication expiry, priority checks
and room grants. It never derives a new target, reads display text or
requests heating or cooling.

Authenticated MCP uses the same topic catalogue and a stateless projection.
The client supplies each requested room explicitly. The MCP channel checks
its own room grants. Existing direct calls with `{}` and dashboard questions
retain their separate response formats. The public guide and local household
adapter do not accept these topic arguments.

Signed-in Assist uses no shared grant, external transport, raw state,
user-supplied evidence or control. The provider can receive a status, reason, fallback and typed
facts. An ordinary answer can be explained conversationally. Protected
answers require exact delivery. Each Assist result states its delivery mode,
including denials and replies without facts. The conversation client owns
final speech and display. A compatible client can call `async_render_answer`
before emitting text to bypass generation for protected replies. Ordinary
drafts must retain mandatory precautions and notices once. For an explicit
output count, a complete set of linked readings can support a short answer
despite separate setup or maintenance notices. Each notice remains mandatory.
Pending checks, missing reports and safety or fault notices retain full
protection. With Output Status read permission, signed-in Assist can also
report published maintenance categories and counts, affected output totals
and the separate diagnostic review count. Follow-ups can include HI’s fixed
maintenance guidance. These come from the same checked publication. Device
labels, source identifiers and raw text stay private. The local household
interface retains its broad categories. The optional writer checks count digits against the fallback. The helper cannot verify every
factual claim. HI does not intercept a provider’s stream or modify its chat
log. Verify final transcripts separately from tool results.
Focused panel questions distinguish selected, not selected and not assessed.
A notification request cannot establish delivery. For a verified moisture
decision without other control limitations, Assist may separate the short
required notice from a conversational answer. CO, faults, holds and general
critical control explanations retain their full wording. Two calls in one
turn cannot establish a previous answer. Only a digest of the full notice
and the routing selection can carry this context to the next turn. A matching
fresh publication allows a shorter follow-up which retains the priority,
all danger alerts and any visual request limitation. A named alert enquiry
always uses the full list. Neither the digest nor a past reply grants access.

A short-lived subject is local to the chat API, agent and login. It retains
routing metadata for the immediately following turn, with a two-minute limit.
A temporary reading gap can retain the topic and a recognised room
selector. No reading or permission carries over. Denial clears the topic.
Each request rechecks permissions and reads the current publication.

A counted group must be unique in both results. Local, order-independent
digests bind each room to its identity, label, name-sharing status, decision
and cautions. HI can follow the same group across fresh readings even when
the publication timestamp changes. A reassigned room, a new hold or a changed
precaution invalidates the reference. A current priority alert takes precedence.
The digests never leave the chat provider or supply answer content.

When two different advice groups each contain one room and no other
subgroup shares that count, Assist can ask which reason the resident
means. It binds these choices to the complete authorised comparison.
Only a digest and a routing selection survive the turn. Each selection
or comparison requires a new read. A changed comparison, stale result,
withdrawn permission, intervening topic or expired chat invalidates the
choice. Priority results supersede it. A conditions question while the
choice is open explains both possibilities separately. Room labels still
require explicit sharing. This dialogue state is exclusive to Assist.

The common publication reader validates bindings, priority, current readings
and the publication deadline. Room comparisons use approved evaluator codes,
never sensor prose or a model calculation. The three optional room lists bind
a recognised name to the room key and destination. They default to empty and existing selections survive an upgrade.
A route can name only its own approved rooms. A selected room receives only
its own comparison and precautions after house-wide priority checks.
The agent receives only the permitted projection for that question.
It may send that information to a cloud model or retain it. Withdrawal invalidates
cached handles and leaves an empty provider for existing selections while HI is
loaded. Existing answers can remain in a conversation. Remove the selection
before uninstalling HI. A conversation client controls tool choice and delivery.

### Room and quantity resolution

A complete room question resolves to the ventilation publication. The
resolver normalises common spelling slips against a fixed vocabulary.
The approved room set comes only from the current channel and publication.
Room numbers are retained. An anonymous or unmatched room cannot widen
a request to other rooms. Short quantity follow-ups in Assist bind to the
preceding topic before reading fresh evidence. External clients supply
the topic in the current request. This adds no data source or control path.

HI builds combined names from complete, recognised room categories. It
retains directions and numbers, consumes the whole label and uses a slash
between parts in answers. The grant still binds the original display name,
room key and destination. Duplicate spoken forms cannot be selected. An
exact standalone name takes precedence. A short part can refer to a shared
combined area only when it is unique across the complete current roster,
including unshared rooms. An authorised match carries the full name into
follow-ups, with fresh checks on each read.

A shared name creates no new sensor mapping. Conditions that require
one pinned indoor pair still require that pair. Partial combined readings
cannot supply a temperature estimate for the entire area.

An airing shortlist with no matches returns the full comparison and keeps
ordinary ventilation context. A single named match retains room scope.
An ambiguous request for a group after one room needs clarification, even
across a temporary hold. A complete house question can start a new comparison.
Aggregate replies retain partial coverage with its advice group. Shared
names and reading coverage are independent. Preserve answers with partial
readings and lists with unnamed rooms so the limitations survive delivery.
For a filtered list, Assist retains only a route for a newly named room
on the next turn. It cannot infer a group or a pair from that list.
Each read checks current permissions, sharing, priority and freshness.
A gesture on a selected logo uses the versioned guide before room matching.

A moisture alert without matching equipment can coexist with a selected
zone or air quality response. The panel explanation uses the completed
decision for both facts and keeps the mapping warning protected. A digest
of the preceding turn can shorten repeated background only. Each turn
rechecks access and reads the current publication. No previous answer,
equipment operation or notification delivery is inferred from that digest.

## Optional local household answers

[Household interface v1](docs/household-answers.md) is an independent, default-off
in-process API. A trusted local adapter supplies a direct, current resident
session or a dedicated mutually authenticated connection selected through HA
options. The shared grant belongs to a specific live connection and both entry
lifetimes. A saved selection cannot authenticate a replacement. Disabling,
revoking or unloading invalidates pending delivery. No new network listener,
service, control evaluation or public entity attribute is involved.

The optional [household adapter](tools/household_adapter/README.md) lives outside
HI's package. Its own config entry manages a local mutual TLS listener and checks
the provisioned certificate list. Only HI can approve the current connection,
authorise the answer or extend display access up to its original expiry. A shared
endpoint cannot act as a personal fallback. Removing the adapter closes its
connections independently of HI control, score collection and authenticated MCP.

The household route and dashboard guide share a bounded English question
matcher. The matcher selects one subject and has no telemetry access. Selected
items, layout and revision constraints still apply. A current question needs
its own authorised publication. The optional client may finish and discard a
cancelled display read under its original deadline before releasing the turn.
It cannot carry a selection across connections.

The five live answers and dashboard follow-ups use the same publication checks
as MCP with a narrower household projection. A private overshoot flag comes
from the evaluator’s existing response samples and expires with that exact
guidance publication. No frontend or client recomputes the decision.
An incomplete window publication can carry an optional
`outdoor_coverage_unconfirmed` flag alongside its primary cause. The read-only
answers use the flag from that same publication, never a display string,
a separate settings lookup or a count of qualified rooms. A
definition needs no live evidence. The adapter owns identity verification,
local presentation and clearing the display. The host checks access, freshness
and publication identity again at handoff. Ordinary explanations confer no
permission to operate equipment or configure the integration.
