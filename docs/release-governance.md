# Release Governance

Humidity Intelligence uses semantic versioning with explicit prerelease markers for
testing and validation branches.

## Preserve presentation and maintainer ownership

Release emphasis does not authorize redesign. Preserve the canonical README
`assets/header.png`, the established website header/hero and its controls, and the
Wiki `assets/hi-wiki-banner.png` unless the maintainer explicitly approves replacing
that surface. Compare the original and proposed structure during review. Keep release
write-ups below established content; README release artwork belongs in `Release Notes`.
Do not change test baselines merely to make an unapproved redesign pass. The approved website
placement retains the HI logo/name hero over `assets/first-interaction-welcome.png`,
the same image used by the issue welcome message.

Keep **Get started** and **Read the support manual** in the product hero.
Follow the [site guide](../site/README.md) for the homepage layout. Put
**About Humidity Intelligence** first below the hero, followed immediately by
**How steady has your home been?** Link each section to its guide. Explain
everyday control before introducing releases.

Show the HI MCP artwork, signed-in Assist example and Stable guide version
together. Link to the latest published Stable release. Keep the [HI MCP community discussion](https://github.com/senyo888/humidity-intelligence/discussions/181)
visible beside the example without expanding the setup instructions. Place
**Ventilation Guidance** and its v2.2 artwork after the Stable upgrade guidance.
Keep the v2.1 artwork, LEDs and pause control in the
[Stability Score guide](../site/guides/stability-score/index.html).

Use `.github/pull_request_template.md` when preparing or updating a PR. Preserve its
`Maintainer notes` section and any existing human-authored content verbatim. That
reserved section is distinct from the agent's `Maintainer summary` and maintenance
companion evidence. The maintainer's personal release notes belong in the established
`A note from Senyo` section at the bottom of the release notes. Preserve that section
when preparing each release; a PR field or technical report is not a substitute.
Keep it reserved for the maintainer's text; prepare personal copy only when requested,
and do not invent approval or overwrite Senyo's own text. Record each surface in the release handoff, including a deliberately
blank reserved section. Run `scripts/check_release_presentation.py` with the prepared
PR body and, when present, the explicit Wiki checkout before publication preparation.
For an existing PR update, also pass the freshly retrieved prior body with
`--previous-pr-body`; the new draft alone cannot prove preservation of manual notes.

A defect explicitly designated by the maintainer as a release blocker must be fixed
and validated. Disclosure, prior existence or optional Lab status does not waive it.
House review must assess these authority boundaries as well as internal consistency.

## Canonical Version Model

- `2.3.1` (Stable). **UI unchanged and compatible** against the published `2.3.1-rc.1`. Mobile and Tablet retain revision 77, stamp schema 1 and generator contract 1. The standalone card and generated layouts are unchanged. Keep both complete revision 77 layouts. For revision 76 or earlier, including v2.3.0 at 74, refresh mappings and replace both complete layouts. The controller builder and admin release check accept the exact Stable version. [Upgrade and rollback](releases/v2.3.1.md).

- [`2.3.1-rc.1`](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.3.1-rc.1) was published as a prerelease on 1 January 2027. **UI revision advanced** from 76 in `2.3.1-beta.1` and 74 in `2.3.0` to 77. Both Native Outputs layouts show Auto ahead of a retained percentage. Stamp schema 1, generator contract 1 and the standalone card are unchanged. Refresh mappings and replace complete Mobile and Tablet layouts through revision 76. Both packages still require `helpers/evidence_request.py`. [Upgrade and rollback](releases/v2.3.1-rc.1.md).

- `2.3.1-beta.1` is an unpublished candidate. **UI revision advanced** against `2.3.0`. Mobile and Tablet advance from 74 to 76. Revision 75 added assumed and restored output labels. Revision 76 updates the shared renderer to embed the same artwork from `brand/icon@2x.png`. Refresh the mappings and replace both full layouts through revision 75. The stamp format and its interpretation are unchanged, so schema 1 and generator contract 1 still apply. The standalone card is unchanged. The controller package now requires `helpers/evidence_request.py`. [Candidate changes and rollback](releases/v2.3.1-beta.1.md).

- `2.3.0` was published on 20 December 2026. **UI revision advanced** against `2.3.0-rc.2`. Mobile and Tablet advance from 71 to 74, superseding the unpublished revisions 72 and 73. The Stability dialog rechecks its return target when a dashboard moves the card. Refresh the mappings and replace both full layouts. Stamp schema 1 and generator contract 1 remain compatible because the stamp format and interpretation are unchanged. The standalone card is unchanged. [Upgrade and rollback](releases/v2.3.0.md).

### Previous UI decisions

The first entry below records the superseded revision 72 build. Revision 73 added return-target checks on the original card path. Use revision 74 for new v2.3.0 exports.

- `2.3.0` superseded draft (revision 72). **UI revision advanced** against `2.3.0-rc.2`. Mobile and Tablet advance from 71 to 72. Refresh the mappings and replace both full layouts. Stamp schema 1 and generator contract 1 are unchanged because the stamp format and interpretation are unchanged. Standalone unchanged. [Upgrade and rollback](releases/v2.3.0.md).
- `2.3.0-rc.2` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-rc.1`. Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1. Standalone unchanged. [Upgrade and rollback](releases/v2.3.0-rc.2.md).
- `2.3.0-rc.1` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.23`. Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1. Standalone unchanged. [Upgrade and rollback](releases/v2.3.0-rc.1.md).
- `2.3.0-beta.23` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.22`. Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1. Standalone unchanged. [Upgrade and rollback](releases/v2.3.0-beta.23.md).
- `2.3.0-beta.22` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.21`. Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1. Standalone unchanged. [Upgrade and rollback](releases/v2.3.0-beta.22.md).
- `2.3.0-beta.21` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.20`. Mobile and Tablet retain revision 71, stamp schema 1 and generator contract 1. The standalone card is unchanged. The Output Status sensor now handles registry ID changes in place. Replace saved cards that still reference a renamed entity ID.
- `2.3.0-beta.20` is an earlier unpublished candidate. **UI revision advanced** against `2.3.0-beta.19`. Mobile and Tablet advance from 68 to 71. Revisions 69 and 70 introduced direct lookups and a separate amber warning. Revision 71 verifies the final context binding, CO helper and displayed mode. Stamp schema 1 and generator contract 1 remain unchanged because stamp interpretation and compatibility rules are unchanged. Refresh and replace both complete layouts where used. The standalone card and package file set are unchanged. [Current Air Control and rollback](releases/v2.3.0-beta.20.md).
- `2.3.0-beta.19` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.18`. Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. The standalone card and package inventory are unchanged. [Automatic holds](releases/v2.3.0-beta.19.md).
- `2.3.0-beta.18` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.17`. Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. The standalone card is unchanged. The package adds the room and equipment helpers. [Room and equipment answers](releases/v2.3.0-beta.18.md).
- `2.3.0-beta.17` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.16`. Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. The standalone card and package inventory are unchanged. [Alerts alongside ventilation](releases/v2.3.0-beta.17.md).
- `2.3.0-beta.16` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.15`. Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. The standalone card and package inventory are unchanged. [Focused control answers](releases/v2.3.0-beta.16.md).
- `2.3.0-beta.15` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.14`. Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. The standalone card and package inventory are unchanged. [Conversation corrections](releases/v2.3.0-beta.15.md).
- `2.3.0-beta.14` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.13`. Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. The standalone card is unchanged. Package validation requires the environmental reader. [Environmental and control answers](releases/v2.3.0-beta.14.md).
- `2.3.0-beta.13` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.12`. Both layouts retain revision 68, stamp schema 1 and generator contract 1. The standalone card and package file set are unchanged. The admin release check accepts this exact additional version. [Window advice during an equipment hold](releases/v2.3.0-beta.13.md).
- `2.3.0-beta.12` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.11`. Both layouts retain revision 68, stamp schema 1 and generator contract 1. The standalone card and package file set are unchanged. The admin release check accepts this exact additional version. [Monitoring counts and missing evidence](releases/v2.3.0-beta.12.md).
- `2.3.0-beta.11` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.10`. Both layouts retain revision 68, stamp schema 1 and generator contract 1. The standalone card and package file set are unchanged. The admin release check accepts this exact additional version. [Read-only room and count changes](releases/v2.3.0-beta.11.md).
- `2.3.0-beta.10` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.9`. Both layouts retain revision 68, stamp schema 1 and generator contract 1. The standalone card, generator and package file set are unchanged. [Assist delivery and rollback](releases/v2.3.0-beta.10.md).
- `2.3.0-beta.9` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.8`. Both layouts retain revision 68, stamp schema 1 and generator contract 1. The standalone card, generator and package file set are unchanged. [Room choices and rollback](releases/v2.3.0-beta.9.md).
- `2.3.0-beta.8` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.7`. Both layouts retain revision 68, stamp schema 1 and generator contract 1. Standalone exports and the package file set are unchanged. The admin release check accepts this exact additional version. [Conversation changes and rollback](releases/v2.3.0-beta.8.md).
- `2.3.0-beta.7` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.6`. Mobile and Tablet remain at revision 68, stamp schema 1 and generator contract 1. The standalone export remains compatible. The package requires the conversation helper. The admin release check recognises the additional exact version with unchanged permissions and schema. [Access, compatibility and rollback](releases/v2.3.0-beta.7.md).
- `2.3.0-beta.6` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.5`. Mobile and Tablet remain at revision 68, stamp schema 1 and generator contract 1. Standalone exports are unchanged. The admin-only `v205_release_check` accepts this additional exact version with unchanged permissions, actions, schema and report destination. The controller package still requires both Assist modules. [Guidance changes and rollback](releases/v2.3.0-beta.6.md).
- `2.3.0-beta.5` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.4`. Mobile and Tablet remain at revision 68, stamp schema 1 and generator contract 1. Standalone exports are unchanged. The admin-only `v205_release_check` accepts this exact additional version with unchanged permissions, actions, schema and report destination. The controller package requires both signed-in Assist modules. [Setup and rollback](releases/v2.3.0-beta.5.md).
- `2.3.0-beta.4` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.3`. Mobile and Tablet remain at revision 68, stamp schema 1 and generator contract 1. Standalone exports are unchanged. The admin-only `v205_release_check` accepts one additional exact version. Its permissions, schema, actions and report destination are unchanged. [Questions, client compatibility and rollback](releases/v2.3.0-beta.4.md).
- `2.3.0-beta.3` is an earlier unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.2`. V2 Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. Standalone exports are unchanged. The existing admin-only `v205_release_check` accepts this additional exact version. Its inputs, permissions, report destination and actions are unchanged. [Household access and rollback](releases/v2.3.0-beta.3.md).
- `2.3.0-beta.2` is an unpublished candidate. **UI unchanged and compatible** against `2.3.0-beta.1`. V2 Mobile and Tablet retain revision 68, stamp schema 1 and generator contract 1. Standalone exports are unchanged. The upgrade from v2.2.0 still advances both V2 layouts from 66 to 68. [Shared MCP setup and rollback](releases/v2.3.0-beta.2.md).

- `2.3.0-beta.1` is an unpublished candidate. **UI revision advanced** against `1a738b3` (v2.2.0). V2 Mobile and Tablet advance from 66 to 68, superseding revisions 1–67. Stamp schema and generator contract remain 1. Standalone exports are unchanged. [Read-only answers, upgrade and rollback](releases/v2.3.0-beta.1.md).

- `2.2.0` was published on 6 December 2026. **UI unchanged and compatible** against merged RC1 (`1918ecf`). Mobile and Tablet retain revision 66, stamp schema 1 and generator contract 1. The matching compact export remains compatible. The controller package and admin release check admit the exact final version. [Upgrade and rollback](releases/v2.2.0.md#updating-and-rollback)

- `2.2.0-rc.1` is the preceding source candidate. **UI revision advanced** to 66 against final Beta 6 (`f665217`) and the initial RC1 export. Stamp schema and generator contract remain 1. Refresh and replace saved Mobile, Tablet and compact cards to pick up the guidance fixes. The package builder and admin release check accept the exact RC1 version. [RC1 compatibility and rollback](releases/v2.2.0-rc.1.md#updating-and-rollback)

- `2.2.0-beta.6` is an earlier unpublished candidate. **UI revision advanced** to 65 on Mobile and Tablet for readable text on the slate card surface in light and dark themes. Revision 64 added the named closing headline and room reason. Revision 63 added the swipeable advice line and named alert openings. Revision 62 added room-specific guidance during moisture alerts. Revision 61 added manual scrolling of the temperature estimate. Revision 60 introduced the single line. Revision 59 added the secondary temperature estimate. Revision 58 added majority room guidance and room-specific opening reminders. Revision 57 added combined-room reading labels. Both layouts supersede 1–64. Stamp schema and generator contract remain 1. Re-export the mini-card if it dates from revision 63 or earlier.
- `2.2.0-beta.5` is an earlier source candidate. **UI revision advanced** to 55 on Mobile and Tablet for per-opening room details. Both layouts supersede 1–54. Stamp schema and generator contract remain 1. Re-export the mini-card for the shared panel. [Beta 5 compatibility and upgrade](releases/v2.2.0-beta.5.md)
- `2.2.0-beta.4` is an earlier source candidate. **UI revision advanced** from Beta 3 revision 48. Revision 49 introduced room readings and names. Revision 50 adds temperature cautions, direct room evidence, timing details and an option summary. Revision 51 updates the window ventilation wording. Revision 52 shows room venting guidance during moisture alerts. Revision 53 clarifies window advice and equipment reasons. Revision 54 gives narrow-phone headlines more space. Both layouts supersede 1–53. Stamp schema and generator contract remain 1. [Beta 4 compatibility and upgrade](releases/v2.2.0-beta.4.md)

- `2.2.0-beta.3` is an earlier unpublished candidate. **UI revision advanced** from the Beta 2 trial’s revision 43 to revision 44 for the Mobile and Tablet guidance panels. Revision 45 uses a solid grey last-reported outdoor marker. Revision 46 lights the centre ring when the indoor reading is in range. Revision 47 aligns the mini-card’s expanded title bar with the rounded panel edges. Revision 48 matches the guidance logo to the main ALERT chip’s red. Both layouts supersede 1–47. Stamp schema and generator contract remain 1. The package and admin release check accept the exact Beta 3 version. [Beta 3 compatibility and upgrade](releases/v2.2.0-beta.3.md)

- `2.2.0-beta.2` is an earlier unpublished candidate. **UI revision advanced** from
  the Beta 1 trial's revision 34 to revision 36 for shared airing pause and
  alert-specific guidance. Revision 37 shortens the pause message. Revision 38 shows the
  last-reported outdoor pair on all guidance graphs. Revision 39 shows the clock selected for each room. Revision 40 explains estimates using reported values. Revision 41 labels comparisons based on value changes. Revision 42 fits both guidance dialogs within the phone’s safe area. Revision 43 collapses the second logo line when its guidance would be redundant and
  supersedes revisions 1–42 on both layouts. Stamp schema and generator contract remain 1. The controller
  package builder and admin release check accept both exact beta versions.
  [Beta 2 compatibility and upgrade](releases/v2.2.0-beta.2.md)

- `2.1.3`: **UI revision advanced** against revision-26 Stable staging source `5dd67edfa00cc6c6040f83e8988518e59679d5bc`. Mobile and Tablet advance to revision 27 for AQ outage display, history recovery and accessible VOC preference recovery. Both supersede revisions 1–26, with stamp schema 1 and generator contract 1. Stable also corrects zone and AQ activation and legacy Options editing. The package builder and admin release check admit the exact Stable version. The Stable release was published on 24 November 2026. [Stable source and upgrade guidance](releases/v2.1.3.md).

- `2.1.3-rc.1`: **UI revision advanced** against the revision-20 RC source `e5828cacfcd54ad5075cfda782df642f0269718b`. Both layouts advanced to revision 21 for the AQ and operating-mode refinements. Revision 22 added the per-user VOC chip preference. Revision 23 advances both layouts from `4ac813d` for preference recovery and AQ availability, and supersedes revisions 1–22. Revision 24 advances both layouts from `a34b4be` for VOC write recovery and supersedes 1–23. Revision 25 advances both layouts from `4a1d896` for filter continuity and request feedback, superseding 1–24. Revision 26 advances both layouts from `4e8da66` for Diagnostics recovery and independent preference read and resend actions, superseding 1–25. Stamp schema and generator contract remain 1. The separate VOC index feed advances to schema 2 to identify its owning entry. [RC card compatibility and rollback](releases/v2.1.3-rc.1.md).
- `2.1.3-beta.1`: the original candidate at `3d0e583` exported revision 17. The AQ colour follow-up is **UI revision advanced** against that source. Both V2 layouts advance to 18, superseding 1–17. Stamp schema and generator contract remain 1. [Card replacement, AQ display bands, additive VOC schema and downgrade](releases/v2.1.3-beta.1.md).
- `2.1.2`: previous published Stable, released 8 November 2026 as Home Assistant 2026.11 Harmonization. Retains beta.1 control behavior and adds the required optional-reference generator correction. Both V2 layouts advance to revision 16, superseding 1–15; stamp schema/generator remain 1. Regenerate and replace beta.1 revision-14 cards as well as earlier cards. This is no longer a metadata-only stable transition: earlier package evidence remains historical. The earlier `0d99f598` component passed fresh minimal-instance checks and Stable acceptance, with 13 passes, 3 explained warnings and no failures. The earlier CO-unit Repairs, calculated-slope and setup-guidance package `cc709769` passed its own Stable acceptance: 79 files matched, 13 passes, 3 explained warnings and no failures; both saved V2 cards now show revision 16 in browser checks. Setup/options and snapshot guidance now names Marketplace while retaining legacy HACS instructions. These copy changes are included in the verified package identity; rendered-card UI is unchanged and compatible against `5c56b278`: both layouts retain revision 16/schema 1/generator 1. The four PR #147 corrections now change component bytes beyond `cc709769`: drain evaluation on unload, truthful CO clearance reasons, staged setup defaults and identity-safe residual slope pairing. Earlier Stable acceptance is historical. The corrected `d6174038` package completed isolated native Lab setup, then its own Stable acceptance on 8 November 2026: all 79 files matched; Stable recorded 13 passes, 3 explained warnings and no failures. Both existing revision-16 cards were verified in the browser without dashboard writes. Heating controls were unchanged and heating health was excluded from the HI acceptance criteria. This does not establish published Marketplace delivery. The subsequent PR #148 flash-restoration correction changes component bytes again; its cancellation/Manual-handover regressions do not transfer earlier live acceptance to the newer package. Against `b101ef49`, card templates, generation, reason schema and rendered stamps remain compatible at revision 16/schema 1/generator 1. Existing maintainer README, website and personal-note approvals remain recorded. Required human GitHub review and promotion stay separate from tag/asset verification and publication. The final `9f52a22` component completed its own Stable acceptance: all 80 files matched, 13 passes, 3 explained warnings and no failures; both saved revision-16 layouts were verified. Tag `v2.1.2` points to main `7b578f5` with the same component bytes. The named asset was verified before and after publication; final Marketplace installer delivery remains separate. See [stable package and upgrade record](releases/v2.1.2.md).

- `2.1.2-beta.1`: HA 2026.11 compatibility prerelease from `senyo888-patch-1`. Includes the #145 ZIP, exact dual-provider observation, canonical AQ units, complete-evidence CO clearance, conditional gates and saved slope identities. Both V2 layouts advance to revision 14, superseding 1–13; stamp schema/generator remain 1. Update-observation schema 1 adds Marketplace/null provider values. At the beta publication checkpoint, Stable was v2.1.1. See [release notes](releases/v2.1.2-beta.1.md), [compatibility and rollback](home-assistant-2026.11.md), and [packaging](release-packaging.md).
- `2.1.1`: previous Stable, dated 2026-10-24 and merged to main in PR #134. Runtime and generated-card bytes are unchanged from reviewed RC.1; manifest and packaged guidance establish a new package identity. Both layouts remain revision 13, schema/generator 1. See the [Stable compatibility record](#v211-stable-source-preparation).
- `2.1.1-rc.1`: earlier unpublished release candidate, retaining the complete beta.1–beta.4 changes and correcting self-check telemetry counts after Options changes. Both layouts retain beta.4 revision 13 and schema/generator 1; update-observation schema remains 1. Existing revision-13 cards stay compatible. See the [RC package record](#v211-rc1-package-verification).
- `2.1.1-beta.4`: earlier unpublished candidate with a quiet no-update footer and right-aligned **Update available** cue. Both layouts advanced to revision 13, superseding 1–12; stamp schema/generator and update-observation schema remained 1. Existing skipped/progress/unverified states stayed visible. Its source preparation did not change the then-running advisory Lab observation.
- `2.1.1-beta.3`: earlier unpublished candidate adding optional HACS-reported update status beside the independent UI revision LED. Both layouts advance to revision 12, with stamp schema/generator 1 and a separate update-observation schema 1. Install the complete package, restart, regenerate and replace saved V2 cards; no configuration migration. This source update does not publish a beta, establish HACS availability, or change the beta.2 Lab soak.
- `2.1.1-beta.2`: earlier unpublished candidate correcting single-level V2 exports (#129), with follow-up device-text, calculated-trend and issue-summary hardening. Both layouts use revision 11 with schema/generator 1. [Optional Lab verification](issue-129-verification.md) records four passing single-level cases on the exact beta.2 package and remains non-blocking. That evidence does not validate the changed beta.3 bytes.
- `2.1.1-beta.1`: earlier unpublished revision-10 candidate. Its single-level Lab results and stopped, incomplete soak remain historical optional evidence for `f6e64c7`, not beta.2.
- `2.1.0`: published on 2026-10-12 from reviewed RC.1 revision 9. The final version and documentation preserve runtime and generated-card behavior. Both V2 layouts stay revision 9 with schema/generator 1; installed RC.1 cards remain compatible. Publication and final-package registration are separate evidence.
- `2.1.0-rc.1`: earlier unpublished release candidate, including the approved public content, adaptive Outputs release-check correction and review fixes for AQ recovery, event-loop Diagnostics publication, monitoring discovery and UI handling. Its exact revision-9 package completed Stable and Lab installation validation; advisory observation remains bound to that package.
- `2.1.0-beta.12`: earlier unpublished source candidate with autumn targets of 50–60% (high risk 64%) and bounded recent score movement. Both V2 layouts advance from revision 6 to 7; stamp schema/generator 1 and Stability schema 3/formula 4 remain. No configuration migration; an authorized update requires the complete package, restart and replacement card exports. See [Stability contract](stability-score-accepted-baseline.md).
- `2.1.0-beta.11`: earlier unpublished candidate polishing score details/history and hold-to-toggle presentation. Both V2 layouts advance from revision 5 to 6; metadata schema/generator 1 and formula 4 remain. Install the complete package, restart, export and replace both saved cards; rollback restores package and cards separately. See [Stability contract](stability-score-accepted-baseline.md).
- `2.1.0-beta.10`: earlier unpublished candidate introducing formula 4, individual-first AQ evidence, observed-clear recovery and synchronized score/LED feedback. Earlier formulas require a fresh baseline.
- `2.1.0-beta.9`: earlier unpublished candidate repairing native HI button touch routing inside button-card; both V2 layouts advance to revision 4. See [interaction contract and validation limits](ui-interactions.md).
- `2.1.0-beta.8`: earlier unpublished candidate with reusable entry-local monitoring meanings and optional plain-text guidance alongside the existing classification advice. Source rules and control ownership remain unchanged; see [lifecycle and rollback](custom-monitoring-meanings.md).
- `2.1.0-beta.7`: earlier unpublished candidate with restrained V2 styling, a truthful UI revision indicator, preserved native/adaptive Outputs and two-minute inactivity dismissal for custom HI details (manual closing retained; see [scope and exceptions](ui-inactivity.md)).
- `2.1.0-beta.6`: earlier unpublished candidate with clearer Outputs/settings wording and bounded cancel-return correction.
- `2.1.0-beta.5`: earlier unpublished candidate with compact Outputs summaries and on-demand controls.
- `2.1.0-beta.4`: earlier unpublished candidate with optional output observation and adaptive Outputs.
- `2.1.0-beta.3`: earlier unpublished candidate with V2 summaries, recorded histories and source-room colours.
- `2.1.0-beta.2`: earlier unpublished candidate, introduced at `76285b0`, with seven-day drift progress/details.
- `2.1.0-beta.1`: earlier committed/pushed, unpublished Stability candidate.
- `2.0.12`: earlier published Stable, released on 2026-09-09.
- `2.0.11`: earlier published Stable, released on 2026-08-11.

The historical v2.0.12 beta.1–beta.4 and rc.1 sequence below retains its original
scope and evidence. It does not describe the current candidate or reopen that release.

The integration version in
`custom_components/humidity_intelligence/manifest.json` is the source of truth for the
installed Home Assistant package and integration metadata checks. When GitHub Releases
are used, HACS derives published version state from the GitHub Release/tag; that state
must remain aligned with the
`custom_components/humidity_intelligence/manifest.json` version contained in the
published GitHub Release/tag.

See [GitHub Releases](https://github.com/senyo888/humidity-intelligence/releases/latest) for the latest published Stable version. [v2.3.1 upgrade and rollback](releases/v2.3.1.md) cover revision 77.

**[v2.3.0](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.3.0)**, published on 20 December 2026. See [upgrade and verification](releases/v2.3.0.md#upgrade-and-verification) and [rollback](releases/v2.3.0.md#rollback).

**[v2.2.0](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.2.0)**, published on 6 December 2026. See the [card upgrade and rollback instructions](releases/v2.2.0.md#updating-and-rollback).

Earlier Stable **[v2.1.3](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.3)**, published on 24 November 2026. See the [card upgrade and rollback instructions](releases/v2.1.3.md#updating-and-rollback).

The earlier Stable release was **[v2.1.2](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.2)**,
published on 8 November 2026 at 21:52:07 UTC. Its tag resolves to
`7b578f5e1c862a798f9f7d90a0ea9b1c86c06c05`. The verified 80-file asset has SHA-256
`e0460d79d673e0e21e5d0490044abbfaf133e68e819d5e1a8583bbc18155b407`.
See the [release and compatibility record](releases/v2.1.2.md).
The [v2.1.1 record](#v211-stable-source-preparation) retains its historical publication facts.

Historical release: [v2.1.0](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.0)
was released on 2026-10-12 as a non-prerelease GitHub Release. Tag `v2.1.0` identifies
reviewed `main` commit `6da820967173d3d29910c909a3a2a688965aa3ac`.
HACS refresh state and final-package installation remain separate from publication;
verify the offered and loaded versions rather than assuming either from a source merge.

### Historical beta.1–beta.3 preparation checkpoint

The earlier `2.1.0-beta.1` source was committed and pushed through `144570b` on
`senyo888-patch-1`; beta.2 began at `76285b0`, and beta.3 collected the subsequent UI
work through `4f86e66`. At that checkpoint there was no v2.1 tag, GitHub Release or
HACS offering.
Source status does not certify an installation or authorize further runtime mutation.
Release readiness still requires scope-appropriate validation, reviews and explicit
maintainer approval. Local operational evidence does not replace tracked correctness.

Beta.3 adds V2 summaries, compact status badges, richer history panels, friendly
wording, transparent navigation and distinct source-room colours. Its change from
beta.2 preserves backend Python and entity semantics. Refresh exports and saved
Manual cards to activate the UI; the next full restart loads the beta.3 manifest
identity and resets the in-memory Stability collection. Earlier-baseline installs
retain the cumulative Python restart requirement. Lab UI evidence through `4f86e66`
precedes the beta.3 version bump and identifies that exact tested source.

The earlier beta.2 candidate adds backend-derived seven-day drift baseline progress and
explanatory details with native history access, without changing drift calculations
or entity semantics. It also contains accepted observational Stability, the corrected shared
Diagnostics connection, fail-closed score rendering, one collection LED per valid
sample, bounded failed-sample history, and detached native details with Diagnostics
fallback, plus scenario/controller fixes. Control semantics remain unchanged. The existing
`v205_release_check` accepts v2.0.5–v2.0.12 plus v2.1.0 beta/rc/stable identities without
changing its schema, admin gate or runtime/device-read-only purpose. On installation,
changed Python requires a full restart; restart/reload resets history and needs 303
new valid observations. Regenerate exports, replace pasted cards and refresh cache.
No configuration/entity migration is required. Restore package and dashboard separately
on rollback. See [the Stability contract](stability-score-accepted-baseline.md).

The short-lived deterministic package produced by
`.github/workflows/controller-package.yml` is a separately bounded external-validation
artifact. Its presence, digest, or attestation does not create a tag, GitHub Release,
HACS publication, install, deployment, rollback, Stable state, or release approval.
See [Deterministic controller package artifact](controller-package-artifact.md) for
its exact source, retention, content, provenance, and rollback boundaries.

## Candidate Registration Evidence

Historical v2.0.12 preparation evidence follows. The final published package registered
after one completed restart in the observed beta.4-to-Stable update. These observations
do not transfer to the new v2.1 candidate or guarantee every installation path.

Beta.4 validation used two complete Home Assistant restarts, waiting for startup to
finish and recording loaded identity and entity/service registration after each.
The second restart was part of the approved candidate-validation procedure even
though beta.4 registered after the first. A duplicate-domain rollback directory was
moved intact outside `custom_components` before activation. This evidence does not
establish that two restarts are inherently necessary for beta or Stable packages.

Keep package-on-disk evidence, each restart's loaded identity, final registration,
and subsequent runtime validation separate. In native diagnostics, use Home
Assistant's `custom_components.humidity_intelligence.version` and
`integration_manifest.version` as loader identity fields. HI's
`data.integration.integration_version` rereads the loaded module's on-disk manifest;
it is a disk-backed cross-check, not independent proof of loaded identity.
Confirm the config entry is loaded and runtime entities/services are registered.
The beta.4 component has 53 source files; a Lab controller may add its own provenance file. That deployment metadata
is not part of the Stable/HACS payload. Do not manufacture Lab provenance on Stable.

The beta.4-to-RC change is limited to manifest version, documentation, and tests;
runtime Python, services, translations, entities, and generated-card bytes remain
unchanged. The RC has a new package digest. Beta.4 Stable-instance validation and
any advisory Lab observation remain historical evidence for the exact beta.4 bytes,
not proof that RC or final Stable bytes were installed. This metadata-only promotion
does not require another Stable deployment for RC source promotion. Final-package
registration verification below remains separate. Broader runtime/UI changes require
fresh scope-appropriate evidence and separate deployment authority.

The RC-to-Stable preparation also changes only manifest identity, documentation,
and matching tests. Its package digest is distinct; the final-package registration evidence below
comes from a separate authorised installation, not from the metadata promotion.

The exact final v2.0.12 component package
`fcfa2c49f3d0e3282771aab575ab60e35aa31717b2565a77e792737ed557c278`
was installed over verified beta.4 and registered after one completed Home Assistant
restart. Both loader fields reported 2.0.12; the entry loaded, 95 mapped entities
were available, 13 services registered, diagnostics reported ok, and all 16 release
checks passed. The installed 53-file inventory remained exact after startup.
A second restart was not needed. This establishes the observed beta.4-to-Stable
update result, not a guarantee for every starting version or installation method.

Keep the two-restart beta procedure labelled as candidate validation. For Stable,
restart after installation, then verify loaded identity and registration. If setup
is incomplete, inspect errors and duplicate-domain discovery before deciding on
another restart. Keep recoverable predecessors outside `custom_components`; do not
infer an extra restart requirement from the on-disk version or restart in a loop.

## v2.0.11 Publication And v2.0.12 Maintenance Path

Historical record: both versions are now published. The candidate descriptions below
preserve the scope and prepublication requirements recorded during their preparation.

The v2.0.11 **Poetic Justice** tag and non-prerelease GitHub Release were published on
2026-08-11 from exact commit `0dd3e68ab9f35608641dc64efc4b2c4bfacb06ce`.
Post-release fixes must use a new version and must not rewrite, retag, or silently
replace that immutable release. HACS default-repository inclusion completed later and
does not alter the release tag or package bytes.

The v2.0.12 maintenance candidate is bounded to HACS/release-documentation coherence,
Home Assistant-local time-gate evaluation, lifecycle-safe timer countdown publication,
Home Assistant 2026.9 child-device Area inheritance in setup assistance, and the
existing `v205_release_check` service's accepted manifest range, plus the Manual
override output-handover repair and bounded runtime-control diagnostics. It changes
timer `remaining` publication cadence, the release-check compatibility claim, reviewed
setup-assist defaults, and Manual ownership/reconciliation/diagnostic truth. It
preserves entity IDs, primary `active`/`idle` states, service and configuration
schemas, deterministic lane order, configured output mappings, normal non-Manual AUTO
semantics, stored data, native diagnostics schema, and generated-card bytes. A full
Home Assistant restart is required after package installation. No Manual-card
re-export or stored-data/config/entity/dashboard migration is required. Before tag or
publication, the exact package still requires the hard gates below plus the v2.0.12
checklist.

The former v2.0.8 candidate moved through `senyo888-patch-1`, `develop`, and `main`
before publication. Stable metadata on a staging or review branch was not release
authority; the published tag and GitHub Release now provide the public release fact.
Senyo has maintainer-confirmed stable-instance testing for v2.0.8; that evidence is
recorded as maintainer confirmation unless independently verified in the same
validation packet. Stable-instance access or mutation requires explicit approval for
this lane.

For future promotion candidates, release readiness is established independently of
HA Lab. Each release-readiness record must state whether the scope-appropriate tracked
validation, generated-card evidence, Bella review, Aetherwing runtime/security review,
AetherCore governance review, Aetherbite release-language/visual review, maintainer
stable-instance confirmation where required, and maintainer promotion approval are
complete. HA Lab deploy, restart, playback, and soak evidence may be attached as
advisory context, but no HA Lab status is a required release field or gate.

## v2.0.8 Release Path Record

The v2.0.8 develop-review merge made `develop` the release-review source only. The
later `main` promotion, tag, and GitHub Release completed the publication path on
2026-07-06. The `develop` merge by itself did not publish or authorize the release.

The recorded develop-to-main promotion checklist was:

1. Confirm the develop-review PR merged to `develop` and GitHub CI is green.
2. Confirm CodeRabbit or human review comments have either been fixed or explicitly
   marked not applicable with a short reason.
3. Record sanitized HA Lab evidence in the PR body or a PR comment. Stage A package
   deploy evidence may prove full-package transport, backup creation, and source/remote
   hash agreement. Read-only Stage B evidence may prove current HA Lab reachability,
   runtime readiness, diagnostics/card counts, and scenario baseline. Without a
   separately approved Home Assistant restart or reload, Stage B does not prove that
   the just-copied package has been activated by Home Assistant.
4. Keep the generated-dashboard checkbox honest: if `refresh_ui`, dashboard paste,
   or browser refresh was not performed, leave that item unchecked and explain that
   users should re-export or refresh generated cards after install.
5. Preserve the hard release gates below as separate `main`, tag, and GitHub Release
   approval requirements.

That v2.0.8 checklist is retained as history. Its request to record HA Lab evidence
does not define a current or future promotion requirement.

For future releases, a `develop` merge must not be treated as tag, GitHub Release, or
`main` authority. Final promotion still requires maintainer approval, Bella coherence
review, Aetherwing runtime/release validation, AetherCore governance consistency
review, README/release approval, and the normal release sanity checks for the exact
branch being promoted.

For v2.0.9, the promotion PR must move from draft to ready only after the local,
house-agent, and explicit maintainer gates are complete. CodeRabbit must then finish
an exact-head review; actionable feedback must be fixed through a prerequisite PR or
explicitly recorded as not applicable before promotion can continue.

For the broadened v2.0.10 humidifier reconciliation, reason-presentation, and HACS
package-layout release, beta.7 established the final runtime candidate identity before
the stable `2.0.10` metadata bridge. Stable release-source metadata does not authorize
HA Lab/Stable-instance mutation, tag, GitHub Release, HACS publication, or deployment.
Beta.7 started a new exact-identity campaign with zero inherited credit. Beta evidence
must cover restored demand,
long-demand device stops, output
availability recovery, all supported output domains, isolation/gate interactions,
shared-output aggregation, bounded retry/fault behavior, generated V2 truth,
diagnostics redaction, the complete `hi.reason.v1` runtime-family matrix,
presenter-failure invariance, mixed-version fallback, line/size bounds, raw-ID and HTML
privacy checks, 52-file count/content parity with the approved brand-path relocation,
the required component-local `brand/icon.png` and `brand/logo.png` paths, direct
Hassfest/HACS validation, and unchanged deterministic ventilation ordering. Beta.1
through beta.6 evidence remain historical evidence for their exact commits and
cannot approve beta.7. The incomplete beta.2 soak is superseded rather than failed;
the separately deployed beta.3 soak is bound to beta.3, and beta.4 deployment and
soak evidence remain beta.4-only; beta.6 is invalidated for cadence failure. None
transfers sample numbering or acceptance to beta.7. HA Lab evidence is advisory;
whether it passes, fails, is blocked, is incomplete, or is not run cannot block
promotion or release. Stable-instance authority and release promotion remain separate
maintainer gates.

The durable beta.7 campaign `P22C-20260808T073919Z-9162eca3` completed with all 9/9
scheduled slots accepted, identity verified, and no failed or missed slots. That is
advisory exact-beta evidence. Stable-instance forward validation then identified a
diagnostics privacy gap: entity-ID-shaped mapping keys could survive value redaction.
The stable release source replaces mapped runtime entity rows with aggregate status
counts, removes mapping keys from the sanitized diagnostics export, and updates the
browser-local Inspector contract. This narrow support-surface change means the stable
package is intentionally not byte-identical to the soaked beta.7 package. Exact stable
HEAD therefore requires its own canonical privacy, diagnostics, Inspector, package,
version-governance, and full-suite validation; no beta soak credit is transferred to
the changed bytes. Control decisions, configuration, entity identity/state, generated
card YAML, and deterministic lane ordering remain unchanged. Attached Stable-instance
diagnostics remain private beta.7 evidence and must be summarized, not copied into
public repositories or PRs.

For v2.0.9 owned-artifact namespace validation, the release packet must separately
record:

- exact diagnostics, self-check, release-check, and generated-card paths, plus proof
  that card fragments are not treated as registered dashboard documents;
- admin rejection before work for external `dump_diagnostics`, `self_check`,
  `v205_release_check`, `dump_cards`, `view_cards`, `flash_lights`,
  `create_local_backup`, `list_saved_versions`, `pause_control`, `resume_control`,
  `create_dashboard`, and `purge_files`; deterministic guidance-only failure for
  `create_dashboard`; continuity of trusted
  setup/options/release-test exports and engine-owned visual alerts; and truthful
  cache-only startup refresh;
- single-entry and entry-qualified multi-entry filenames, exact file-only purge
  preview/removal ownership, dashboard retention, and retention of custom and legacy
  root artifacts;
- descriptor-relative no-follow atomic writer tests, including concurrent writes,
  directory creation/permissions, symlink, non-regular target, and directory
  substitution rejection;
- consumer migration and rollback evidence that does not treat stale root JSON/YAML
  as current output;
- a full Home Assistant restart after package installation before HA Lab runtime
  evidence. A config-entry reload may validate already-loaded options/regeneration
  behavior, but does not prove that newly installed Python or service schemas loaded.

## Branch Responsibilities

- `senyo888-patch-1`: staging lane for all manifest labels. It may carry beta, rc,
  or stable version metadata while work is being prepared and reviewed.
- `develop`: release-candidate or stable version metadata only. Beta labels stay on
  `senyo888-patch-1`.
- `main`: stable production version metadata only. No prerelease suffix is allowed.
- `vMAJOR.MINOR.PATCH`: release-verification branch for the exact matching stable
  manifest version only. For example, `v2.0.7` may carry `2.0.7`, but not
  `2.0.7-rc.1` or `2.0.8`.
- `dependabot/*`: automated dependency-maintenance branches may inherit the
  current stable manifest version from their base branch. Treat them as maintenance
  lanes only; release approval, tagging, and publication stay with the normal release
  gates.
- Short-lived development branches, including `Bella/*`, `codex/*`, `feature/*`,
  `fix/*`, `patch/*`, and `test/*`, must not carry stable manifest versions.

## Promotion Rules

1. Beta, rc, and stable labels may be staged on `senyo888-patch-1`.
2. Promotion to `develop` uses `MAJOR.MINOR.PATCH-rc.N` or stable
   `MAJOR.MINOR.PATCH` version metadata only.
3. Promotion to `main` uses stable `MAJOR.MINOR.PATCH` version metadata only.
4. Exact `vMAJOR.MINOR.PATCH` branches may be used for stable release-verification CI,
   but they do not replace the `main` release/tag gate.
5. Stable GitHub releases are created only from stable versions on `main`.
   The explicitly maintainer-approved `v2.1.2-beta.1` prerelease may be tagged and
   published from its exact reviewed `senyo888-patch-1` commit, with prerelease
   status enabled and `make_latest: false`. It must not be merged to `main` or
   replace Current Stable. This approval does not authorize automatic future
   beta publication; the hard release gates still apply.

## README Release-Note Structure

The README keeps the Stable summary for this source version expanded, alongside
a current candidate when one exists. The [published Stable release](https://github.com/senyo888/humidity-intelligence/releases/latest)
can differ from the version in the guide. Preceding Stable releases and earlier candidates belong
in the collapsible
`Previous Releases` container, with their historical publication facts and links
preserved. Move a displaced current summary into that container when a newer release
takes its place.

`CHANGELOG.md` owns the complete detailed release and legacy-migration history. The
README container may keep concise displaced summaries and must retain a direct link to
that tracked history.

After a Stable release is published, check the rendered root README and the deployed
homepage against its GitHub Release. Verify the release links, the Mobile and Tablet
revisions, and which saved cards need full replacement. Check the installation
instructions and download badges as well as the release summaries.

## Hard Release Gates

For the v2.1.2 ZIP-delivery candidate and later ZIP releases, follow the
[exact-commit package and draft-release asset checks](release-packaging.md#publication-and-rollback).
The named asset must be attached, downloaded and verified before publishing the
draft. Review artifacts and the external controller package are not release assets.

No Humidity Intelligence version release, GitHub release, or release tag may be created
until all of these gates are satisfied:

- Bella verification has confirmed source-of-truth alignment, UI truth consistency,
  deterministic release boundaries, and README/release-note coherence.
- AetherCore verification has confirmed governance coherence, role-boundary integrity,
  proposal/release-process consistency, and local/public boundary safety. AetherCore's
  role here is governance verification; runtime authority and release approval stay
  with the established maintainers and gates.
- Release sanity validation has passed for the change scope, including version
  governance, HACS/package metadata checks, and the relevant Home Assistant runtime,
  direct sanity, service, or generated-card checks.
- The `humidity-intelligence-maintenance` companion has been updated with advisory
  release-gate evidence, blocker notes, or an explicit no-op maintenance status for
  the staging promotion. This records maintenance evidence; promotion approval and
  canonical HI truth stay in the canonical repo.
- Wiki update status is recorded as `updated`, `no-op`, or `blocked` for any release
  that changes support flow, diagnostics, generated dashboards, HACS/update guidance,
  configuration behavior, services, entity semantics, or release documentation. The
  Wiki remains a public support manual; runtime and release truth stay in the
  repository source and release documentation.
- The README has maintainer approval before release tagging.

HA Lab is deliberately absent from the hard-gate list. When HA Lab evidence exists,
its status may be recorded as optional operational context. A pass, failure, blocked
run, incomplete playback/soak, or `not run` status is not a missing gate and cannot
block promotion, tagging, GitHub Release or HACS publication, or Stable approval.

If any gate is missing for the version being prepared, the release state is `not ready`,
even when the manifest version already carries a stable number on `senyo888-patch-1`,
`develop`, or `main`.

## v2.1 Candidate Validation

This records the validation scope used during v2.1 preparation; publication is recorded
above. Apply the same evidence boundaries to later candidates.

For the exact new candidate, record commit/tree/package identity; run the complete
tracked suite, compile, version governance, deterministic package checks and the
[Stability acceptance matrix](stability-testing.md). Verify accepted valid-score parity,
malformed-score rejection, the real shared Diagnostics pipeline, scheduler lifecycle,
control invariants and all four generated/gallery surfaces. Client checks cover
native modal interactions, compatibility fallback and reduced motion. Existing
v2.0.12 or sandbox evidence does not establish candidate installation or release
readiness. Lab evidence stays optional.

## v2.0.12 Release Checklist

Historical checklist retained for the completed v2.0.12 release; unchecked marks are
not a claim that this already published release is blocked. Use the current candidate
validation scope above for new work.

Use this checklist for the exact v2.0.12 candidate. Keep local validation, Home
Assistant activation, promotion, tag, GitHub Release, HACS availability observation,
and post-release observation as separate evidence states.

- [ ] Exact branch, commit, tree, manifest version, component file count, and package
  hash are recorded.
- [ ] `v205_release_check` accepts v2.0.12 beta/rc/stable and still rejects v2.0.13;
  the generated report for the installed candidate is reviewed.
- [ ] Native diagnostics report the expected installed version and schema `1`, and
  redaction plus aggregate mapped-entity privacy tests pass.
- [ ] Home Assistant local time differs deliberately from the host/container clock;
  same-day, inclusive boundary, overnight, spring-forward, and both autumn-fold cases
  pass.
- [ ] Timer start, replacement, cancel, exact expiry, removal, platform unload,
  config-entry/options reload, restart-to-idle, generation invalidation, maximum
  60-second publication cadence, and no-late-write behavior pass.
- [ ] Pause-timer `active` to `active` countdown events cause no full engine evaluation;
  `active` to `idle` still evaluates immediately.
- [ ] CO emergency precedence, canonical lane order, humidifier independence, output
  ownership, unavailable/degraded handling, and privacy boundaries pass.
- [ ] Generated-card, gallery-card, and Stability source bytes match the protected
  baseline exactly; Manual-card re-export status is `not required`.
- [ ] Full tracked tests, compile/import checks, HACS Action, Hassfest, package layout,
  branding, version governance, docs/link checks, and public secret/privacy scans pass.
- [ ] README, CHANGELOG, Pages source, service descriptions, support diagnostics
  guidance, issue forms, and Wiki status are aligned; Content Harmony completed from
  a clean trusted plugin source.
- [ ] Runtime impact, entity/service contract changes, no-migration result, full-restart
  requirement, rollback package, and observation plan are explicit.
- [ ] Bella, Aetherwing, AetherCore, release-sanity, and final maintainer README/release
  approval gates are complete for the exact final head.

## Rendered UI revision check for every version update

<a id="v211-stable-source-preparation"></a>

### v2.1.1 Stable compatibility and release record

The final `2.1.1` source is **UI unchanged and compatible** against reviewed RC.1
merged into develop at `76b1ac4c246e06ae8971e03ae7907a9c0d31e5cc`, tree
`e2895dcacd3df606682cc4c00f16a6d9c203791c`. Both layouts retain revision 13,
supersedes 1–12, stamp schema 1 and generator contract 1. Update-observation schema 1
and Stability schema 3/formula 4 remain. Runtime Python, service schemas,
translations, renderer/generator and card/gallery YAML are unchanged from RC.1.
Only the manifest version and packaged UI guidance change within the component.

The complete update from published v2.1.0 still includes single-level exports,
Outputs hardening, minute-bounded calculated trends, issue-summary filtering,
optional HACS evidence and the RC self-check correction. Calculated-trend weighting
can affect slope-dependent decisions. Calling the RC-to-Stable step a metadata and
documentation change must not conceal those cumulative behavior changes.

Run `python scripts/check_ui_revision_governance.py --base 76b1ac4c246e06ae8971e03ae7907a9c0d31e5cc`
and the comparison with `--base v2.1.0`; validate version policy for patch, develop
and main. Verify generated stamps/Diagnostics targets, renderer parity, coherent
Inspector version stamps and the exact 77-file package delta. Build the final package
from its committed source and record its own hashes. Earlier RC tests remain tied
to their original source; source equality permits reuse of unchanged-path evidence,
not a claim that the final package was installed.

Install the complete package and fully restart Home Assistant when authorized.
Beta.4 and RC.1 revision-13 cards remain compatible without an extra export solely
for this version bump. From v2.1.0 or older layouts, refresh/export and replace the
complete saved YAML. No configuration/entity migration is required. Restart/reload
resets in-memory Stability history; rollback retains the prior complete package and
compatible saved cards separately. See [complete notes](releases/v2.1.1.md).

PR #134 was merged by the maintainer on 2026-10-24 as main
`e9003f3a30c6424a7daf0442e8b6891e2c12a972`, tree
`e52c8a67f52c3a630d05bce7b87728f4a5cf3455`, matching the reviewed source.
All 77 package files retain hash
`a5acce20723031e843add774f6e6a1268e9fc988225cac1d5bc1bbd91490c815`.
Final publication documentation did not alter the component package. The maintainer
published [v2.1.1](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.1)
on 24 October 2026 at 11:47:06 UTC as a non-prerelease GitHub Release. The immutable
tag resolves to `f544d4bda82f71bb03ea5405472093f826d6351a`, retaining the same 77-file
component package. Publication does not establish HACS availability or a loaded installation.

### v2.1.1-rc.1 package verification

RC.1 is **UI unchanged and compatible** against exact beta.4 source
`e3c169e1756e7cfd71aeda6eed388ad0d536e147`. Both V2 layouts retain revision 13,
supersedes 1–12, stamp schema 1 and generator contract 1. The separate software
update-observation payload remains schema 1. Templates, renderer, generator and
gallery YAML are unchanged; an RC label alone must not make saved cards stale.

The package retains #129's configuration-aware level inventories, native Outputs
plain-text/finite-number hardening, calculated-trend bounds and minute weighting,
issue-summary privacy filtering and the optional quiet HACS footer. Calculated
trend weighting can change slope-dependent decisions relative to v2.1.0. RC.1 also
corrects `self_check` telemetry counts to use effective Options, so its service
bytes differ from beta.4; it is not a metadata-only package. The fix changes no
service schema, control input, lane priority, entity identity or output ownership.

Run `python scripts/check_ui_revision_governance.py --base e3c169e1756e7cfd71aeda6eed388ad0d536e147`
and the Stable comparison with `--base v2.1.0`. Validate generated stamps and
Diagnostics targets, all four canonical/gallery copies, the full source suites,
native HA compatibility and Options replacement/removal in self-check reports.
Earlier beta CI and installed-package reports remain bound to their own bytes.
Record exact source/package identity and the scopes actually tested; distinguish
disk manifest, loader diagnostics, published release, HACS evidence and saved-card
revision. A beta installed on the maintainer's Stable instance is not published Stable.

An approved installation requires the complete package and a full HA restart to
load the fix and version; no configuration/entity migration is required. From
v2.1.0 or earlier candidates, regenerate and fully replace saved V2 cards. Existing
beta.4 revision-13 cards stay compatible with RC.1. Refresh frontend clients if
they retain old resources. Restart/reload resets in-memory Stability history.
Preserve the prior complete package and saved card YAML independently for rollback.
Restoring an older backend requires its own restart and compatible saved cards;
revision-13 cards against older targets can report **UI differs**. Package rollback
does not recover in-memory history.

Local RC preparation precedes explicit maintainer README/package approval. Later
source promotion is `senyo888-patch-1` to `develop` with RC or stable metadata;
`main` accepts stable metadata only. Re-prove ancestry, merge results and package
equality before authorized promotion. Review completion, merges, tags, GitHub
publication, HACS observation and deployment are separate states and permissions.

### v2.1.1-beta.4 quiet software-update footer

The unpublished `2.1.1-beta.4` candidate is **UI revision advanced** against exact
beta.3 source `5eda094d20dc68a838d03a83c99b75a95c55fe5c`. Both V2 layouts advance
from revision 12 to **13**, with compatible revisions 1–12 in `supersedes`.
Stamp schema 1, generator contract 1 and the separate update-observation schema 1
remain compatible: entry binding, layout/revision comparison and backend provider
classification have not changed.

The footer hides only its routine no-update cue and separator, right-aligns the
remaining software cues, and labels a positive provider report **Update available**.
The UI revision LED stays on the left. All states retain their evidence in the
existing shared details/accessibility text; skipped, progress and unknown evidence
remain visible. There is one 44px wrapping details button, with the same guarded
native View update action. No network polling, version ordering, channel policy,
control behavior or installation action is introduced.

Run `python scripts/check_ui_revision_governance.py --base 5eda094d20dc68a838d03a83c99b75a95c55fe5c`.
Check generated stamps/Diagnostics targets and all four canonical/gallery copies.
Browser validation must check computed visibility and right alignment, rather than
markup strings alone, across UI/provider states and live transitions; include
narrow/large-text wrapping, native/adaptive Outputs, keyboard/touch/focus, cleanup
and unchanged exact-source native handoff. Source/browser fixtures are not live
Home Assistant or physical-device evidence.

An authorized activation requires the complete package and full HA restart to load
version/revision metadata, then fresh exports and complete saved-card replacement.
Restart/reload resets in-memory Stability history. No configuration/entity migration
is required. Rollback restores package and saved cards separately; a revision-13
card against beta.3's revision-12 backend reports **UI differs**. Earlier operational
and soak evidence remains tied to its own package and non-blocking. This source
work leaves the existing Lab soak running; it does not establish beta.4 deployment,
release publication or completed observation.

### v2.1.1-beta.3 UI and software version footer

The unpublished `2.1.1-beta.3` candidate is **UI revision advanced** against
beta.2 source `4c9f84ba8335857e952c19dac07932fbe0dba404`. Both V2 layouts use
revision 12, with compatible revisions 1–11 in `supersedes`. Stamp schema 1 and
generator contract 1 remain compatible: entry binding, layout identity and revision
comparison are unchanged. The separate optional `update_observation` payload uses
schema 1 and does not change the UI stamp's interpretation.

The backend reads the exact HI HACS update entity during existing Diagnostics
refreshes. It reports HACS evidence without adding network polling, version-ordering
or channel policy, installation actions, control inputs or Stability behavior.
Missing HACS does not block HI or exports. The footer preserves both status labels,
wraps within a real 44px button, and opens UI/software details plus the existing HA
update details. Downloaded code, running code and fresh release discovery remain
distinct claims. See [the full state contract](ui-revision-status.md#software-update-observation).

Run `python scripts/check_ui_revision_governance.py --base 4c9f84ba8335857e952c19dac07932fbe0dba404`.
Validate generated stamps/Diagnostics targets and all four template/gallery embeds;
cross UI states with provider states, missing/renamed/disabled sources, skipped and
in-progress updates, manual beta/branch versions, source changes, reconnects, narrow
layouts, single-level configurations and native/adaptive Outputs. Preserve explicit
text escaping, keyboard/touch activation, focus, inactivity and removal cleanup.

An authorized installation requires the complete package and a full HA restart,
then regeneration and complete replacement of saved V2 cards. Restart clears
in-memory Stability history; there is no configuration or entity migration.
Rollback restores the prior complete package and saved cards independently. A
revision-12 card against revision-11 metadata reports **UI differs**; unsupported
update-observation metadata stays unverified. Beta.2 Lab/soak evidence remains
bound to beta.2 and non-blocking; no beta.3 Lab deployment is implied.

### v2.1.1-beta.2 single-level exports and follow-up hardening

The unpublished `2.1.1-beta.2` candidate is **UI revision advanced** against
published `v2.1.0` and the initial revision-10 candidate at `88fe1c3`. Both layouts
now use revision 11, with compatible revisions 1–10 listed in `supersedes`.
The shared generator derives humidity and temperature level-chip inventories from
effective telemetry before mapping and required-placeholder validation. Configured
missing mappings still prevent advertisement; mapped unavailable readings stay visible.

Native Outputs now escapes the complete device-text label and accepts only finite
numeric percentages, falling back to preset/on/off text for malformed percentages.
Both canonical templates and gallery mirrors carry this change. Stamp schema 1 and
generator contract 1 remain compatible: entry association, layout identity, target
shape and comparison semantics are unchanged. Revision-9/10 cards receive an update
indication; revision-11 cards against revision-9/10 metadata report a difference.

Calculated temperature slopes retain at most 61 observations in one hour, replacing
each minute's point with its latest actual reading and refreshing only that source.
This changes burst weighting and may change slope-dependent decisions, while lane
priority, CO protection, provided slopes and entity IDs remain intact. It is a source
behavior change, not a metadata-only update. Issue-summary redaction also avoids
ambiguous repeated Markdown decorators without changing its privacy contract.

Run the revision check with `--base 88fe1c3` (and `--base v2.1.0` for the Stable
comparison). Validate generated stamps, Diagnostics targets, YAML and embedded
JavaScript for one, two and zero levels, missing mappings, unavailable readings and
configuration transitions, plus native-label and bounded-trend regressions.
The [optional Lab record](issue-129-verification.md) separates the historical
`f6e64c7`/revision-10 evidence from four passing live single-level cases on
`32e54ba`/revision 11. It records restoration, soak status and coverage limits.
Neither the live matrix nor a soak provides exhaustive follow-up-hardening coverage
or release approval; Lab evidence remains non-blocking.
An authorized installation needs the complete package and a full restart, followed
by regeneration and full replacement of saved V2 cards. Restart clears in-memory
Stability history. No configuration/entity migration is required. Publication,
installation, live validation and rollback execution remain separate actions.

### Published v2.1.0 compatibility record

Published `2.1.0` is **UI unchanged** against the reviewed and installed
RC.1 revision-9 source `f2282d93b6fd3b61d992d149d0fe56ef62738c57` and its merged
`develop` tree at `02525c1f143f84736045a11bed66daed5e28c19a`. Runtime Python,
services, translations, renderer JavaScript, generated cards, gallery YAML and
`ui/revision.py` remain unchanged. Both V2 layouts retain revision 9, schema 1,
generator contract 1 and supersedes 1–8. Existing revision-9 saved cards stay current;
a package version change alone must not request a new export. The manifest and
packaged UI guidance change, so the final package has a new identity. Record that
identity separately from RC.1 installation and the continuing advisory Lab campaign.
A final-package installation requires its own loaded-identity confirmation after a
full restart; release publication does not perform that installation.

### Historical RC.1 revision-9 transition

RC.1 follow-up remediation was **UI revision advanced** against reviewed source
`083959567d8ace94ba3618ccab715edeacc5dc38`. Both layouts advance from 8 to 9,
explicitly superseding revisions 1–8. Stamp schema/generator 1 and Stability
schema 3/formula 4 remain. Only confirmed Disabled now hides the Stability badge;
loading or unavailable preferences retain the backend-rendered display with explicit
status feedback. Earlier review fixes changed adaptive Outputs and preference handling; the
V1 Mobile Drift snapshot fix also requires replacement YAML without a revision stamp.
Export and replace complete saved cards, then refresh clients as needed.

Control-engine logic and existing entity IDs are unchanged. Recovery scoring and
Diagnostics publication corrections change component bytes, so prior Stable
acceptance is historical evidence only for its original package. The corrected
revision-9 RC.1 package subsequently completed Stable and Lab installation validation,
coordinated with Stable maintenance. Final-package registration remains separate.
An authorized package update requires a full restart, clearing in-memory Stability
history. Source checks do not authorize installation, merge, tagging or publication.

The two-PR review compared each corrected source with its own previous head and
base and checked generated stamps/Diagnostics targets. Both implementation PRs are
merged into `develop`; `senyo888-patch-1` remains the final-source preparation branch.
The foundation is retained as a partial historical review snapshot.

### Historical beta.12 UI transition

The beta.12 refinement is **UI revision advanced** against beta.11 source
`49856cbbd160c29efda90f8bfeb98514cd3d9be2`: Mobile and Tablet move from 6 to 7,
with earlier revisions 1–6 listed as superseded. Stamp schema and generator contract
remain 1; entry association, mapping, stamping and Diagnostics advertisement
semantics are unchanged. Stability schema 3/formula 4, score weights, rounding,
caps and eligibility remain. The additive movement comparison identifies its basis
as `recent_recorded_display_score_v1`; updated cards retain explicit legacy handling
and show unavailable movement for an unknown comparison basis.

The backend arc now compares actual displayed scores over at most 60 minutes,
retaining exact reference timestamps separately from sampled graph history. Latest
change colour remains independent. Missing scores and publication gaps over eleven
minutes start a fresh movement baseline; expiry happens on an owned update and is
neutral when the latest score is unchanged. Hold-to-disable, keyboard/touch details,
history and collection behavior remain. The autumn default change affects target-
relative mould and humidifier behavior; readings above 60% are above target and
humidity danger stays at 64%. No separate danger override is added. Other seasons
and custom derivation stay unchanged (custom 50–60% gives 67.5% high risk).
Lane ordering and entity IDs/native state contracts
remain intact; readings and responses may change under the revised autumn band.

The candidate manifest advances from beta.11 to beta.12. Validation must cover the
exact changed source, generated stamps and Diagnostics targets; earlier candidate
checks or soak observations do not establish beta.12 behavior. A patch-branch commit
or push is source publication, not a release tag, GitHub Release or HACS update.
Loading changed Python requires a complete-package update and restart; saved cards
separately need regeneration and full replacement. No configuration migration is
required. Restart clears in-memory Stability history. Activation and rollback remain
separate authorized actions; this candidate record claims neither was performed.

The V2 LED is a canonical integration contract, maintained with every candidate
and release. Record one explicit outcome: **UI unchanged and compatible**, or
**UI revision advanced**. A manifest-only version bump must not mark unchanged
compatible cards stale.

Before each version update or release:

- Compare the candidate with the preceding candidate/release source. If either
  rendered layout changes, advance its revision in `ui/revision.py`. Shared
  renderer or card-generator changes require both layout revisions to advance.
- Review the schema and generator contract explicitly. Advance the relevant
  contract when stamp interpretation or compatibility changes; do not bump it
  merely for a bug fix that preserves that contract.
- List older revisions in `supersedes` only when compatibility establishes a real
  update relationship. Preserve a truthful differing/unverified result otherwise.
- Synchronise canonical templates and gallery mirrors. Validate both native and
  adaptive Outputs, generated entry-scoped stamps, Diagnostics targets and LED
  match/update/difference/unverified behaviour.
- State whether saved cards require full regeneration/replacement and whether
  backend metadata requires restart. Preserve the separate activation authority.

Run `python scripts/check_ui_revision_governance.py --base <previous-source>`
against the previous reviewed candidate/release, then the checks in
[the revision contract](ui-revision-status.md#validation-and-activation). CI runs
this policy on every push and pull request: push events use the previous head,
pull requests use the base SHA, and new branches use their merge-base with the
repository's default branch. Local/manual runs default to `HEAD^`; always supply
`--base` for the preceding candidate/release comparison. CI also runs renderer
synchronisation, generated-card contract tests and LED lifecycle tests.
The source-change guard is deliberately conservative; it cannot infer semantic
compatibility, so the explicit release review remains required.

## Enforcement

`scripts/check_version_governance.py` validates the branch/version contract locally and
in CI. It rejects:

- prerelease versions on `main`
- beta versions on `develop`
- stable versions on short-lived testing branches
- prerelease or mismatched stable versions on `vMAJOR.MINOR.PATCH` branches
- stable versions on unapproved branches outside `senyo888-patch-1`, `develop`, and
  `main`, exact matching `vMAJOR.MINOR.PATCH` release-verification branches, and
  automated `dependabot/*` dependency-maintenance branches

This guard protects the release boundary. Runtime logic, entity semantics, generated
dashboards, and Home Assistant services stay governed by the integration source.

## HACS Integration Preflight

HACS Integration Preflight is an optional but recommended local/VS Code release-perimeter
check before promotion. Run it from the release-source checkout or a worktree after
implementation sanity and before the final release readiness review.

Use it for:

- HACS/install metadata validation
- release packaging sanity
- `custom_components/humidity_intelligence/manifest.json`, `hacs.json`, branding,
  workflow, and repository hygiene support

Do not treat it as a replacement for pytest, direct runtime/card sanity, Home Assistant
runtime validation, Bella coherence review, Aetherwing validation, or version governance.
Preflight findings are packaging/readiness findings only; they must not imply runtime
behavior, service, diagnostics, UI generation, or configuration-flow changes unless a
separate implementation patch is explicitly approved.

### Checking local branding

[Home Assistant](https://contributors.home-assistant.io/blog/2026/02/24/brands-proxy-api/) prefers the integration’s own `brand/` files. The [HACS validator](https://github.com/hacs/integration/blob/main/custom_components/hacs/validate/brands.py) checks the tracked component icon before using its external fallback. An external-only probe can report “No branding found” even with valid local images.

Keep the raw result. Verify both `icon.png` and `icon@2x.png` against the repository PNGs, run the native local-image test in the [pinned HA environment](config-flow-testing.md), and [verify the exact ZIP](release-packaging.md). If those pass and the only branding finding is an external icon miss, record that specific finding as an external lookup limitation. Investigate missing, mismatched or unservable images and any separate HACS failure.

```sh
python -X faulthandler -m pytest "tests 2/test_ha202611_native.py" -k local_brand_images
python "tests 2/test_workflows.py"
```

## HA Lab Operational Beta Validation

HA Lab is admitted into the normal beta-validation workflow as Operational Beta
Validation Infrastructure. Use it after beta deploys to collect practical runtime
evidence from an isolated Home Assistant lab instance while preserving repository and
review authority.

Optional HA Lab evidence for beta-readiness review may include:

- package deploy identity: source branch/worktree, commit, manifest version, target
  classification, and clean/dirty source state;
- Stage A full-package deploy result, including source/remote comparison and rollback
  backup evidence;
- runtime activation or restart approval evidence, clearly separated from Stage A
  deploy authority;
- read-only soak, diagnostics, service-domain, startup/log, and runtime entity checks;
- Stage 3 six-sensor runtime-readiness status where the beta touches air-quality or
  aggregate telemetry truth;
- generated-card and entity-map sanity findings when UI truth or card exports are in
  scope;
- rollback boundary and whether any HA Lab mutation occurred.

HA Lab evidence remains non-binding. It is not release authority, runtime authority,
stable Home Assistant authority, or a substitute for Bella coherence review,
Aetherwing runtime/risk validation, AetherCore governance consistency review,
release-candidate validation, or maintainer approval.

HA Lab is therefore never a promotion or release blocker. A failed, blocked,
incomplete, unavailable, or omitted HA Lab run may be reported as advisory risk
context, but it cannot turn an otherwise satisfied canonical release decision into
`not ready`.
