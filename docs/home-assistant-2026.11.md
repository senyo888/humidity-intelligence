# Home Assistant 2026.11 compatibility

This guide records the historical v2.1.2 compatibility baseline. For the
unreleased source, use Core **2026.12.2** or newer and the current validation
workflow. See [optional MCP answers](mcp-answers.md).

The v2.1.2 compatibility update preserved beta.1 Marketplace support, canonical
air-quality units, complete-evidence CO clearance and bounded setup improvements.
[V2.1.2 was published on 8 November 2026](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.2).
Source tests, publication, installed files and loaded runtime behavior are separate evidence.

## Installation and update observations

For v2.1.2, Home Assistant 2026.11 introduced **Settings → Marketplace**.
Earlier installations used HACS. That release declared a minimum of 2026.5.1. The named component ZIP
and older-release recovery limits are documented in [release packaging](release-packaging.md).
Select the version shown in the [latest Stable release](https://github.com/senyo888/humidity-intelligence/releases/latest) when your package manager offers it.
The earlier v2.1.1 source archive exceeds Marketplace's limit; use
[exact-tag manual recovery](release-packaging.md#earlier-versions-and-current-evidence-limits)
if you need that older release.
Marketplace can open a fresh installation's setup flow directly; updates and manual
package replacement require a full Home Assistant restart. A restart discards HI's
in-memory Stability sampling history.

The optional `update_observation` schema remains 1. Its `provider` is `hacs` or
`marketplace` when exactly one supported registry entry matches the official HI
repository ID; it is null when no unique provider can be established. Two matching
entries are ambiguous, including when one is disabled. Disabled, missing and
unavailable sources remain unverified. Renamed update entity IDs are resolved from
the registry. HI neither polls the provider nor installs updates.

The reported installed/downloaded version is provider evidence, not proof of the
code loaded by Home Assistant. Provider choice does not establish frontend-card
availability. Setup inspects optional card resources independently; both the new
`/local/community/` and retained `/hacsfiles/` routes are recognized.

In v2.1.2, both V2 layouts advanced to **revision 16**, superseding revisions 1–15. Stamp schema
and generator contract remain 1. The final v2.1.2 source corrects optional entity
references in generated JavaScript: unconfigured sources remain absent even when
unrelated legacy entities have matching names. Configured missing/unavailable
sources retain their validation and degraded-state meaning.

After the full package update and restart, refresh/export and replace the complete
saved Manual-card YAML, **including beta.1 revision-14 cards**. Revision-13 cards
remain a replacement cue and treat Marketplace evidence as unverified; revision-14
cards introduced Marketplace/HACS support but do not contain this generator fix.
Against an older backend, revision-16 cards show **UI differs** rather than implying
a newer installed release. Restore the previous complete package and matching
saved cards together when rolling back.

## Air-quality units and CO clearance

Runtime comparisons, aggregate sensors and Stability evidence share one parser:

| Measurement | Comparison/output unit | Accepted source units |
|---|---|---|
| VOC concentration | ppb | ppb, ppm |
| CO and CO₂ | ppm | ppm, ppb |
| PM2.5 | µg/m³ | µg/m³, mg/m³, including equivalent ASCII spellings |
| Existing IAQ index | index | index, IAQ, or the existing unitless form |

Conversion happens before averaging or threshold comparison. Display rounding does
not change a threshold decision. Concentrations require explicit units; missing
units, incompatible dimensions, negative/nonfinite values, booleans, embedded-number
text and conversion overflow are excluded. VOC indices and mass concentrations
cannot be inferred as ppb. No molecular-weight assumptions are made.

For example, 600 ppb VOC and 0.6 ppm VOC now have the same meaning. Matter's
2026.11 correction can change the numeric state of an existing sensor while its ID
stays the same. Verify the source's actual unit and retain thresholds in the HI
units above. HI does not rewrite thresholds, source entities or historical records.
Existing aggregate history is not retroactively normalized.

A configured CO source with a missing or unsupported unit now raises a Home
Assistant Repairs warning, including after upgrade. Correct the actual source unit
to ppm or ppb in its integration or template; do not guess or relabel a different
measurement. The warning clears when the units are supported. Missing or invalid
readings still remain unavailable, and the warning never changes control outputs.

<a id="co-clearance-in-the-v231-beta1-candidate"></a>

### CO clearance in the v2.3.1 candidates

Any valid configured CO source at or above the existing start threshold can still
activate the highest-priority emergency, including when another source is invalid.
A high value can trigger protection even if it is old, assumed or restored.
HI distinguishes these cases from a confirmed recent high in the explanation.

An active emergency clears only when **every configured CO source** has a valid
reading strictly below the clear threshold for two continuous minutes. For each
source, both the reported number and the concentration converted to ppm
must change, and the Home Assistant change time must advance. A unit
change alone cannot qualify. The first valid reading after startup, reload or a
reading gap sets a baseline. An identical value, a change in formatting and a
repeated report with updated attributes cannot renew that evidence.

**Each change counts for less than four minutes.** This allows time for different
sources to change and for the two-minute hold. The limit applies to the change
seen in Home Assistant. It cannot establish when a device sampled the air.
A sensor that keeps reporting the same low value, even zero, can therefore
keep the emergency active indefinitely. A source can count as available in
Diagnostics while its reading no longer qualifies for clearance.

A missing, invalid, assumed or restored reading, an invalid timestamp, expiry
or a value at or above the clear threshold resets the hold. If expiry and
clearance fall together, expiry wins. HI checks for gaps even during a busy
evaluation and starts a full two minutes once all sources qualify again.
Thresholds, lane priority, Manual exception, output ownership and humidifier
independence remain unchanged.

### CO protection after restart

From v2.3.1-rc.1, HI saves an active emergency for the affected configuration
entry. After a restart or reload, HI resumes that response from its saved
record. Each source must establish a new baseline and then change. The
two-minute hold starts over. Time offline never counts towards clearance.
Turning the dashboard switch on or off does not establish or dismiss an
emergency. Removing the entry removes its saved record.

HI stores no readings in this record. If a write fails, the running system
retains protection in memory across an entry reload. HI logs storage errors.
Check storage before restarting. A missing, damaged or unwritten record
cannot prove earlier protection after process loss. This also applies on
the first upgrade from a version without this record. A high reading can
still trigger protection. Avoid an upgrade during an active response.

### Diagnostics and slope handling in v2.1.2

Native Diagnostics, compact live Diagnostics and the support export include bounded
`aq_inputs` counts by measurement type: configured, available, unsupported unit,
invalid value and missing source. These counts contain no entity IDs or readings.
An empty configuration is not complete evidence. Incomplete configured inputs also produce a
warning. An emergency retained because clearance is unproved is not a claim that
a new high reading was observed.
The CO reason now distinguishes current high readings, missing clearance evidence,
the continuous hold and the clear threshold not yet being met.

The review follow-up restores calculated kitchen-slope lookup when its configured
source differs from the kitchen telemetry sensor. It requires one unambiguous
source and excludes sources explicitly assigned to another room. Supplied slopes
continue to use their saved source identity. This correction and the Repairs
warning leave V2 layout revision 16/schema 1/generator 1 compatible and unchanged.

## Forms, naming and reloads

On compatible 2026.11 forms, time bounds/outside action appear only when the time
gate is enabled; presence entities appear only when the presence gate is enabled.
Omitted hidden values preserve saved settings. Explicitly clearing an entity list
still clears it. Older supported HA versions retain visible fields and the same
save behavior. Options remain staged until the existing final save.
Returning to the setup gates form also retains the staged controls and values.
Selecting new or different presence entities requires an explicit state mapping before the gate is
enabled. The old mapping is not transferred to different entities, including when
the selection was changed while disabled. Unchanged or reordered selections keep
their saved mapping; observed sensor states are not guessed to mean present.

If an Options reload fails, HI reports that the saved settings are not confirmed
active and skips the requested card refresh without reporting UI success. Resolve the logged
fault and restart Home Assistant; regenerate cards after HI loads successfully
if the changed settings affect their presentation.

Provided temperature-slope pairs are saved by source and slope entity ID during
explicit setup/Options save. Existing saved pairs survive display-name changes and
unavailable readings. Deleted sources are pruned. Legacy configurations without
saved pairs use only globally unambiguous name matches or a sole source/slope pair;
multi-source list order no longer guesses an association. Ambiguous pairs remain
unmapped with Diagnostics guidance. Review slope Options using matching room names
before saving. No startup migration or source renaming occurs; calculated-slope
identity and sampling are unchanged.
An unmatched source/slope remainder in a multi-source setup does not qualify as a
sole-source pair. Replacing a telemetry entity is not an automatic slope-binding
migration: explicitly review its slope sources and bindings in Options.

If Home Assistant cannot unload HI's entity platforms, HI returns failure and
retains its remaining runtime/service custody instead of reporting successful
cleanup. Successful unload now waits for active evaluations and owned background
tasks to stop, discarding queued follow-ups before entry data is removed.

## Validation and rollback

For the current candidate, see the [validation workflow](../.github/workflows/validate.yml)
and the [v2.3.1-rc.1 upgrade and rollback guide](releases/v2.3.1-rc.1.md).

### Historical v2.1.2 checks and rollback

Run stub tests separately from native HA tests. The historical suite uses this command.

```sh
python 'tests 2/test_ha202611_native.py'
```

The v2.1.2 matrix calls for HA 2026.5.1 and 2026.11.0 in separate environments
alongside 2026.10/HACS coverage. The suite uses disposable local registries
and schemas. Cover unit equivalence, unsupported units, precise thresholds,
partial/full CO outages, continuous holds, timer cancellation, provider ambiguity,
schema serialization, hidden settings and saved slope identities. Validate both
generated layouts and old/new backend-card combinations. Lab evidence is optional.

Each change can be reverted independently before publication. After an authorized
installation, package and saved-card rollback are separate operations. Keep complete
package backups outside `custom_components`. Older packages have the demonstrated
unit-handling defect: check mapped source units before relying on their thresholds.
Older code ignores saved slope bindings and can revert to name/order matching.
No automatic threshold, history, source or dashboard rollback is performed.

## Upstream contracts

- [Marketplace migration](https://www.home-assistant.io/integrations/marketplace/#coming-from-hacs)
- [Matter concentration correction](https://github.com/home-assistant/core/pull/167177)
- [Naming changes](https://www.home-assistant.io/blog/2026/11/03/naming-things-in-home-assistant/)
- [Conditional forms](https://contributors.home-assistant.io/core/integrations/flow-steps/#fields-that-show-based-on-another-field)

Native monitoring sections, section strategies, energy observations and AI support
remain separate future work; v2.1.2 does not implement those features.
