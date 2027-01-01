# Rendered UI revision

**v2.3.1 (in preparation).** Mobile and Tablet retain revision 77.
Keep the complete revision 77 layouts when upgrading from RC.1. For
v2.3.0 at revision 74 or any layout through 76, refresh the mappings and
replace each affected layout in full. The standalone card, stamp schema 1
and generator contract 1 are unchanged. [Upgrade and rollback](releases/v2.3.1.md).

**v2.3.1-rc.1 (published 1 January 2027).** Mobile and Tablet advanced to revision 77.
Native Outputs shows `AUTO` only when the fan reports On with the Auto
preset, even if it also reports a percentage. A fan reporting Off shows
`OFF`. Restored and assumed states keep their `UNKNOWN (RESTORED)` and
`UNKNOWN (ASSUMED)` labels.

Stamp schema 1, generator contract 1 and the standalone card are unchanged.
For any layout through revision 76, refresh the mappings and replace the
full saved layout. [Upgrade and rollback](releases/v2.3.1-rc.1.md).

**v2.3.1-beta.1 (unpublished).** Mobile and Tablet advance from revision 74
to 76. Revision 75 added labels for assumed and restored values in Native
Outputs. Revision 76 uses the same high-resolution artwork from the new
icon path. Refresh the mappings and replace complete saved layouts through
revision 75.
Stamp schema 1, generator contract 1 and the standalone card are unchanged.
[Upgrade and rollback](releases/v2.3.1-beta.1.md).

**v2.3.0 (Stable).** Mobile and Tablet advance from RC.2 revision 71 to revision 74.
The cards retain verified CO emphasis, reflect the selected AQ response and
place score warnings once above the details. The generator rechecks alert
context ownership before advertising a revision. Stamp schema 1 and generator
contract 1 are unchanged. Refresh the mappings and replace both full layouts,
including RC.2 and revisions 72 and 73. Standalone is unchanged. [Upgrade and rollback](releases/v2.3.0.md).

**v2.3.0-rc.2 (unpublished).** UI unchanged and compatible with RC.1.
Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1.
Standalone is unchanged. [Upgrade and rollback](releases/v2.3.0-rc.2.md).

**v2.3.0-rc.1 (unpublished).** UI unchanged and compatible with Beta 23.
Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1.
Standalone is unchanged. [Upgrade and rollback](releases/v2.3.0-rc.1.md).

**v2.3.0-beta.23 (unpublished).** UI unchanged and compatible with Beta 22.
Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1.
Standalone is unchanged. [Upgrade and rollback](releases/v2.3.0-beta.23.md).

**v2.3.0-beta.22 (unpublished).** UI unchanged and compatible with Beta 21.
Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1.
Standalone is unchanged. [Upgrade and rollback](releases/v2.3.0-beta.22.md).

**v2.3.0-beta.21 (unpublished).** UI unchanged and compatible with Beta 20.
Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1.
The standalone ventilation card is unchanged. If you rename the Output Status
entity ID, replace saved cards that contain its former ID.
[Upgrade and rollback](releases/v2.3.0-beta.21.md).

**v2.3.0-beta.20 (unpublished).** UI revision advanced against Beta 19.
Mobile and Tablet revision 71 supersedes 68 and earlier candidate layouts 69 and 70. Stamp schema 1 and generator
contract 1 retain their existing meaning. Refresh and replace each complete
saved layout for direct lookups and separate warning chips in Current Air
Control. A removed, disabled or differently owned alert context at export
withholds the update target for both layouts. A registered, enabled source
with a temporarily unavailable reading still has a valid binding.
The standalone ventilation card is unchanged. [Upgrade and rollback](releases/v2.3.0-beta.20.md).

**v2.3.0-beta.19 (unpublished).** UI unchanged and compatible with Beta 18.
Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1.
Only answers and package version checks changed. The standalone card is unchanged.

**v2.3.0-beta.18 (unpublished).** UI unchanged and compatible with Beta 17.
Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1.
Published risk values can change near a threshold. Card templates are unchanged.

**v2.3.0-beta.17 (unpublished).** UI unchanged and compatible with Beta 16.
Mobile and Tablet remain at revision 68, stamp schema 1 and generator contract 1.
The standalone card and generated layouts are unchanged.

**v2.3.0-beta.16 (unpublished).** UI unchanged and compatible with Beta 15.
Mobile and Tablet remain at revision 68, stamp schema 1 and generator contract 1.
The standalone card and generated layouts are unchanged.

**v2.3.0-beta.15 (unpublished).** UI unchanged and compatible with Beta 14.
Mobile and Tablet remain at revision 68, stamp schema 1 and generator contract 1.
The standalone card and generated layouts are unchanged.

**v2.3.0-beta.14 (unpublished).** UI unchanged and compatible with Beta 13.
Keep revision 68, stamp schema 1 and generator contract 1 on Mobile and Tablet.
The additional answers read existing badge sources. The standalone card is unchanged.

**v2.3.0-beta.13 (unpublished).** UI unchanged and compatible with Beta 12.
Mobile and Tablet retain revision **68**, stamp schema 1 and generator contract 1.
The existing logo and room table display the current backend comparison.

**v2.3.0-beta.12 (unpublished).** UI unchanged and compatible with Beta 11.
Keep revision **68** on Mobile and Tablet, stamp schema 1 and generator contract 1.
Standalone ventilation and generated cards are unchanged.

**v2.3.0-beta.11 (unpublished).** UI unchanged and compatible with Beta 10.
Keep revision **68** on Mobile and Tablet, stamp schema 1 and generator contract 1.
Standalone ventilation and generated cards are unchanged.

**v2.3.0-beta.10 (unpublished).** UI unchanged and compatible with Beta 9.
Keep Mobile and Tablet revision **68**, stamp schema 1 and generator contract 1.
The standalone ventilation card and generated exports remain unchanged.

**v2.3.0-beta.9 (unpublished).** UI unchanged and compatible with Beta 8.
Keep Mobile and Tablet revision **68**, stamp schema 1 and generator contract 1.
The standalone ventilation card and generated exports remain unchanged.

**v2.3.0-beta.8 (unpublished).** UI unchanged and compatible with Beta 7.
Mobile and Tablet retain revision **68**, stamp schema 1 and generator contract 1.
Assist follow-ups require no card replacement or standalone export.

**v2.3.0-beta.7 (unpublished).** UI unchanged and compatible with Beta 6.
Both layouts remain at revision **68**, stamp schema 1 and generator contract 1.
The additional room settings affect explanations only. No card replacement is needed.

**v2.3.0-beta.6 (unpublished).** UI unchanged and compatible with Beta 5.
Mobile and Tablet retain revision **68**, stamp schema 1 and generator contract 1.
The additional guidance field requires no replacement or migration of saved cards.

**v2.3.0-beta.5 (unpublished).** UI unchanged and compatible with Beta 4.
Mobile and Tablet retain revision **68**, stamp schema 1 and generator contract 1.
The Assist settings do not require replacing saved cards or the standalone export.

**v2.3.0-beta.4 (unpublished).** UI unchanged and compatible with Beta 3.
Both V2 layouts retain revision **68**, stamp schema 1 and generator contract 1.
Household question routing does not change any saved card or standalone export.

**v2.3.0-beta.3 (unpublished).** UI unchanged and compatible with Beta 2.
Both V2 layouts retain revision **68**, stamp schema 1 and generator contract 1.
Dashboard help describes the existing cards, including standalone gestures.

**v2.3.0-beta.2 (unpublished).** V2 Mobile and Tablet retain revision **68**,
stamp schema 1 and generator contract 1. Beta 1 exports remain compatible.
The additional MCP permission has no effect on generated cards.

**v2.3.0-beta.1 (unpublished).** V2 Mobile and Tablet advance to revision **68**,
superseding 1–67. This adds recorded timing and warning explanations to
both layouts. It also changes the Stability Score dialog, keyboard access and
focus recovery. The stamp schema and generator contract stay at 1. Standalone
cards are unchanged. Existing saved dashboards keep their previous layout until
the card YAML is replaced. For a local rollback, restore the matching saved
cards and package and verify dismissal, focus and page scrolling.

The final v2.2.0 Mobile, Tablet and standalone cards match the final RC1 exports. Keep those saved cards when updating the integration. [Upgrading from earlier versions](releases/v2.2.0.md#updating-and-rollback)

The v2.2.0-rc.1 candidate advanced both V2 layouts to revision **66**, superseding 1–65. This revision dismisses idle or disconnected guidance dialogs, shows pause errors inside the panel and withdraws obsolete corrective advice when an alert changes. A saved fallback with missing guidance keeps an unverified revision even after successful regeneration. Revision 65 keeps text readable against the dark dashboard surface in light and dark Home Assistant themes. Revision 64 names the opening in the closing headline and explains why beneath it. Revision 63 added a swipeable second line with named opening advice during a moisture alert. Revision 62 identifies rooms with a moisture alert and keeps ordinary guidance visible in the other rooms. Revision 61 lets you swipe long estimates at your own pace. Revision 60 introduced automatic scrolling for long warming and cooling estimates on a single line. Revision 59 adds a room-scoped warming or cooling estimate and lets the supporting text wrap. Revision 58 shows the majority room response and keeps the opening reminder with the selected room. Revision 57 labels the source of a partial combined-room comparison and explains the timing of the contributing readings. Revision 56 acknowledges openings and shows the next room action. Revision 55 shows named windows and exterior doors in room details. Revision 54 gives the ventilation headline more space on narrow phones.
Stamp schema and generator contract remain **1**. The new export can include the
optional [ventilation guidance header](ventilation-guidance.md). Re-export and
replace saved YAML to pick up the compact target view and recorded temperature and
humidity graphs. Revision 34 fitted the three logo lines to narrow cards. Revision
35 shows the highest-priority room or house advice on the logo and keeps graph
markers inside the rim. Revision 36 adds the shared airing pause and room-specific
window advice during qualified environmental alerts. Revision 37 shortens the pause message during an alert. Revision 38 shows
a dimmed **Last reported** outdoor marker when both values are available and the
outdoor pair is still awaiting qualification. Revision 39 shows the timing source
for the selected room and identifies whole-house comparisons that use different clocks by room. Revision 40 describes estimates from the reported values. Revision 41 identifies value-change timing on the room and house panels. Revision 42 keeps the dialog header and close controls inside the phone’s safe area. Revision 43 hides the second logo line when an alert has no further guidance. Revision 44 carries the HI dashboard palette and shaded target graph into Mobile and Tablet. Revision 45 shows a solid grey ring for a last-reported outdoor pair. Revision 46 lights the inner ring when the indoor bubble is in range. Revision 47 fits the mini-card’s expanded title bar to its panel edges. Revision 48 matches the logo to the main ALERT chip’s red across all three cards. Revision 49 names the affected rooms below the logo and presents Whole house readings by room. Revision 50 links each room to its evidence and shows timing, temperature cautions and the room comparison conclusion. Revision 51 uses venting for advice about opening windows or exterior doors and labels the target range **Target humidity**. Revision 52 shows the room’s venting assessment during a moisture alert. Revision 53 distinguishes window advice, equipment decisions and unavailable control status. System effort visibility follows the guidance settings.

The published v2.1.3 layouts use revision **27**, stamp schema **1** and generator
contract **1**. Replace saved cards at revision 26 or earlier, including the final RC. The final beta.1
and the first RC.1 build exported revision 18.
See [Card compatibility and upgrade](releases/v2.1.3.md).

The v2.1.1 Stable release uses revision **13** in both V2 layouts, with stamp schema
**1** and generator contract **1**. Revisions 1–12 require fresh exports and full
saved-card replacement; existing v2.1.1-beta.4 and v2.1.1-rc.1 revision-13 cards
remain compatible.

The 2.1.2-beta.1 prerelease advances both layouts to **14**, superseding
1–13, for Marketplace/HACS observation. Stamp schema/generator remain 1. Replace
saved cards for the new footer; revision-13 cards safely report Marketplace updates
as unverified. Stable `2.1.2` advances both layouts to **16**, superseding 1–15,
for the optional-source generator correction. Schema/generator remain 1. Existing
beta.1 revision-14 cards also need fresh exports and complete saved-card replacement.
See [2026.11 compatibility](home-assistant-2026.11.md).

The V2 mobile and tablet cards include a small bottom-left UI indicator. Open it
for UI and software version details and the next step. The UI label reports the revision declared by this
rendered card, compared with the compatible target advertised by its HI backend.
It is independent of environmental alerts, Stability and control health. Revision 17 removes the footer top margin and uses 7px of lower wrapper padding. A single button occupies at least
44px of real layout height and wraps visible labels on narrow screens; the UI LED
retains its size and revision meaning.

| Indicator | Meaning |
|---|---|
| UI current | This card's revision matches the backend target for this layout. |
| UI update | The backend explicitly identifies this revision as superseded by its compatible target. Export and replace the card. |
| UI differs | The revisions differ without an established upgrade relationship, including a card retained after backend rollback. Use the matching backend export. |
| UI unverified | Revision evidence is missing, unsupported, disconnected or cannot be associated with this card. No current-status claim is made. |

If cards disappear after reconnecting, try the
[dashboard recovery steps](support.md#missing-cards-after-reconnecting)
before replacing any saved YAML.

## Updating a card

1. Use HI's existing `refresh_ui` and `view_cards` workflow to obtain fresh exports.
2. Open the exact file named by the notification for the intended entry and layout.
3. Replace the complete YAML in that saved Manual card, then save the dashboard.
4. Refresh the browser or Companion app if it still displays the old card.

Exporting or downloading a file does not replace a saved dashboard. The indicator
cannot determine whether old rendered YAML comes from an unchanged saved card or
a browser cache. Refreshing alone cannot install new YAML. Each saved mobile,
tablet or duplicate dashboard card needs its own replacement. Older cards need an
initial replacement to gain the indicator.

“UI current” is a revision comparison, not verification of saved dashboard bytes,
local YAML edits, entity mappings, options, frontend dependencies, other clients,
or an available integration release. Continue to regenerate and replace cards
after UI-affecting configuration changes even if their UI revision is unchanged.
An integration update that changes no UI need not change the UI revision.
The separate software label below never changes the UI LED's colour or meaning.

Every package version update includes the [canonical release revision check](release-governance.md#rendered-ui-revision-check-for-every-version-update). The LED is maintained with HI; its revision is not a copy of the package version.

## Software update observation

Introduced in v2.1.1-beta.3, the optional software observation uses the package provider's reported update
state for HI. Since v2.1.1-beta.4, the footer keeps the UI revision status on the
left and right-aligns any visible software cue. The package provider remains optional: manual
installations and unavailable update sources retain the UI revision comparison.

| Software state | Footer presentation and meaning |
|---|---|
| Update available | **↑ Update available** on the right means the provider reports an update; it is separate from a card replacement. |
| No update reported | No visible software cue or separator. Details retain the provider's no-update report; this does not prove globally latest or loaded code. |
| Update skipped | Muted **Update skipped** on the right; HI preserves the deliberate skip. |
| HI update in progress | Visible on the right. The provider reports progress, not proof that new code is running. |
| Updates unverified | Subdued but visible on the right. Evidence is absent, disabled, ambiguous, unavailable, malformed, unsupported or disconnected. |

Only the routine no-update cue is hidden. The UI revision LED and label remain
visible in every software state: **UI current** with **Update available** means the
card matches its backend while the provider reports a software update; **UI update** with
**Update available** preserves both separate next steps. Neither cue overrides the
other. Loss of provider evidence reveals **Updates unverified** rather than retaining
a quiet no-update state.

Both ends remain part of one accessible button and open the same details panel.
The accessible name includes the classified software state even when its visible
no-update cue is hidden. Text accompanies the update arrow; no color-only or
hover-only meaning is required. Narrow layouts wrap the right cue into real space
without covering Outputs or the UI revision warning.

Open the footer for **UI and software versions**. The software section identifies
Marketplace or HACS and labels its downloaded, available and skipped versions. **View update**
opens the exact existing HA update entity's native details only while its current
state and versions still match the observed source. Changed or missing evidence
requires reopening the details. The footer does not call an install action,
download anything, restart HA or replace dashboard YAML.

The provider owns update discovery, release-channel preference and refresh timing. HI
introduces no GitHub checker or beta selector. HA's `off` can include a skipped
release or a downloaded version ahead of the offered version; `on` can include
incomparable version identifiers. These are provider reports, not HI's independent
version comparison. The provider's downloaded version may differ from manually installed
or loaded code. Cached provider information and HA entity timestamps do not prove
a recent successful Internet check. See [HA update states](https://www.home-assistant.io/integrations/update/),
[HACS updates](https://www.hacs.xyz/docs/use/entities/update/) and
[HACS prerelease selection](https://www.hacs.xyz/docs/use/entities/switch/).

The backend matches the official HI repository's stable repository ID on the `hacs` or `marketplace` platform in HA's
entity registry, rather than its editable entity ID or display name. It re-resolves
that identity during existing Diagnostics refreshes, including after renames or
late provider startup. `update_observation` is a separate schema-1 attribute and compact
Diagnostics summary. It contains fixed status/reason values and bounded version
text; no provider HTML, release URLs, credentials or claimed check timestamps.
Native/support exports omit the locally resolved source entity ID. No new listener,
scheduler, control input or Stability publication path is added.

In the 2.1.2 candidate, `provider` is `hacs` or `marketplace` only after an exact
unique registry match; unresolved/ambiguous providers use null. Duplicate matches
remain ambiguous even if one entry is disabled. Update-observation schema 1 remains
independent of UI stamp schema 1. No package-manager directory is required by the
optional frontend dependency check.

### Single-level installations

V2.1.0 can leave both layout targets empty when only one level is configured,
even after a complete fresh export. V2.1.1 retains the beta.2 fix
by excluding unconfigured-level humidity and temperature chips and references
during generation.
Adding a dummy level or clearing the browser cache does not repair that generator defect.

Level presence follows effective configured telemetry, including Options. Any
configured telemetry type establishes a level; its humidity and temperature
averages remain visible even when readings are unavailable. A required configured
entity that cannot be mapped still blocks target publication. Raw unresolved
placeholder counts include optional features; the per-card list identifies the
references that prevented an export from advertising its revision.

## Contributor contract

`ui/revision.py` owns the metadata schema, generator contract and separate mobile
and tablet revisions. The generator embeds a stamp after mapping, pruning and
optional presentation transforms, and advertises only successfully stamped layouts.
The HI Diagnostics entity exposes the additive `ui_revision` attribute. Its
existing primary state and all control entity IDs and service schemas are unchanged.

Schema 1 identifies an opaque entry association and a layout. Each target includes
an integer revision, generator contract and explicit `supersedes` list. The rendered
stamp includes the same association, layout, schema, revision and generator contract.
The association prevents accidental cross-entry comparisons; it is not a secret or
an authentication credential. This contract intentionally excludes configuration
fingerprints and arbitrary customization verification.

Change the appropriate layout revision when its canonical presentation or embedded
renderer changes. Add previously released compatible revisions to `supersedes` only
when their upgrade relationship is established. Keep the generator contract explicit
when generation semantics change. Do not derive any of these values from the
integration manifest, export timestamp or file download. Unknown schema/generator
contracts remain unverified. A valid newer card against an older backend remains a
revision difference, never a fabricated update or healthy match.

Revision details use the [two-minute inactivity policy](ui-inactivity.md), while
Close, Escape and backdrop dismissal remain available.

The self-contained footer uses the existing button-card dependency and its live HA
connection. Disconnection invalidates current status even if old entities remain
cached; reconnect requires fresh evidence. It creates no output commands, automatic
download, dashboard writes, network polling or reloads. Maintain the canonical
renderer and regenerate its four embeds with `scripts/sync_ui_revision.py`.

## Validation and activation

Check both generated layouts and gallery mirrors with renamed entities, separate
entries, missing or malformed metadata, match/update/rollback, unavailable
Diagnostics, disconnect/reconnect and duplicate cards. Export without replacement
must leave an old card old. Check native button activation, dialog Close/Escape,
focus restoration and removal/navigation cleanup. Verify narrow phones, tablet
orientation and expanded Outputs without covering any existing action. Validate
both native and adaptive output generation: trailing footer comments must remain
outside the rewritten output rows, and configured observation summaries and
controls must survive the full export path.

The associated display fixes preserve controls: System and Manual explicitly show
unknown input, humidity uses finite numeric evidence, comfort describes position
relative to the seasonal band, and Outputs names come from the mapped entities.
The seasonal description never prescribes an action in competition with the backend
reason. Outputs expansion remains shared per entry and retains its existing timer.
The revision indicator itself leaves Stability and lane selection unchanged.
V2.1.1 Stable retains beta.4/RC.1 revision 13 in both layouts,
superseding revisions 1–12. Existing beta.4 and RC.1 revision-13 cards stay compatible;
older revisions require fresh exports and full saved-card replacement.
Beta.3 remains the earlier revision-12 candidate and beta.2 the revision-11 candidate;
earlier deployment and Lab evidence apply only to their exact packages. The update-observation contract is independent of the stamp.
Historical v2.1.0 used revision 9 and stayed compatible with its own RC.1 revision-9 cards;
that exception does not apply when upgrading those cards to v2.1.1.
Stamp schema and generator contract remain 1. See
[the release compatibility record](release-governance.md#rendered-ui-revision-check-for-every-version-update).

Installing the Python metadata changes requires the normal complete-package update
and Home Assistant restart. A restart resets in-memory Stability collection; it is
not required merely to paste replacement YAML. No configuration migration is
required. Rollback uses the previous complete package and its saved card YAML; a
new card against a backend without revision support safely shows unverified.
Source tests and browser fixtures do not replace validation in an actual supported
Home Assistant client.

Run the focused regression checks from the repository root with pytest and PyYAML
installed in a development environment:

```sh
python -m pytest -q "tests 2/test_single_level_ui.py" "tests 2/test_adaptive_cards.py" "tests 2/test_ui_revision_contract.py" "tests 2/test_badge_summary_export.py" "tests 2/test_runtime_card_sanity.py"
python -m pytest -q "tests 2/test_update_observation.py" "tests 2/test_diagnostics.py"
node --test "tests 2/test_ui_revision_status.mjs" "tests 2/test_v2_display_truth.mjs"
python scripts/sync_ui_revision.py --check
python scripts/sync_badge_history.py --check
```

For the full Python suite, preserve the [separate real-HA test processes](output-observation.md#validation)
so the lightweight test scaffolds cannot replace the native selector environment.
