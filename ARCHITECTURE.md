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
snapshot, outside the button-card gesture handlers. Close, Escape and backdrop dismiss;
focus restores, and navigation or owner removal cleans up the single active dialog.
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

Output state-change events request coalesced evaluation and the configured engine
interval remains the periodic reconciliation safety net. Reconciliation is bounded:
one immediate dispatch, two delayed retries, then a visible fault latch until demand
changes or observed output truth recovers. Missing, unknown, unavailable, unsupported,
isolated, cross-family-owned, or active cross-entry-owned outputs suppress blind
turn-on behavior. A generic Home Assistant `on` state is only observed output truth;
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

CO activates from any valid source meeting its start threshold. Clearing a latched
emergency requires every configured CO source below the existing clear threshold
for a fresh continuous two-minute monotonic hold. Invalid/missing evidence resets
the hold even during coalesced evaluations. Waiting deadlines never own or cancel
a running evaluation. This corrects clearance behavior without changing thresholds,
priority, Manual exception, outputs or humidifier independence.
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
Home Assistant runtime payload. Custom-integration branding is packaged only as
`custom_components/humidity_intelligence/brand/icon.png` and `brand/logo.png` inside
that component. The repository-root `brand/` pair is the authoring source; the
component pair is its byte-identical release/install mirror, not a second authoring
location.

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
evidence on disconnect or rebinding. Window ventilation estimates use reported temperature and humidity directly.
Indoor and incoming RH that match to one decimal place at the room temperature give no directional benefit. The receiver owns no equipment output.

The observer can offer window advice alongside a current zone or air-quality
decision. A native alert takes priority. A paused, disabled or unverified
decision withholds routine advice. Global gates own the logo first. A confirmed open window or exterior door with adverse room advice then takes precedence. Otherwise the logo reflects a response shared by more than half the included guidance rooms. A dominant cold or heat hold can also surface a room-scoped in-band temperature projection from the same room options shown in the dialog. Each combined space counts once. Unqualified comparisons stay in the denominator. A qualified but inconclusive moisture comparison and a missing temperature target are distinct grey responses. The observer records which rooms actually met a cold or hot hold before the logo can name either cause. A minority opening opportunity stays visible on the second line. Whole-house coverage and the engine's output decision are evaluated independently of the logo.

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
