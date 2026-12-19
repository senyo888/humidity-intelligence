<!-- Logo and Banner -->

![Humidity Intelligence banner](assets/header.png)

# Humidity Intelligence

## Domestic Environmental Stabilisation Engine for Home Assistant

[![Latest Release](https://img.shields.io/github/v/release/senyo888/Humidity-Intelligence?display_name=tag&sort=semver)](https://github.com/senyo888/Humidity-Intelligence/releases)
[![Project Site](https://img.shields.io/badge/Project%20Site-GitHub%20Pages-5aa8d6)](https://senyo888.github.io/humidity-intelligence/)
[![Available in Marketplace](https://img.shields.io/badge/Available%20in-Marketplace-41BDF5?logo=home-assistant&logoColor=white)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=senyo888&repository=humidity-intelligence&category=integration)
[![Manifest Version](https://img.shields.io/badge/dynamic/json?label=Manifest%20Version&query=%24.version&url=https%3A%2F%2Fraw.githubusercontent.com%2Fsenyo888%2FHumidity-Intelligence%2Fmain%2Fcustom_components%2Fhumidity_intelligence%2Fmanifest.json&color=blue)](https://github.com/senyo888/Humidity-Intelligence/blob/main/custom_components/humidity_intelligence/manifest.json)
[![License](https://img.shields.io/github/license/senyo888/Humidity-Intelligence)](LICENSE)
[![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/senyo888)
[![Star Humidity Intelligence](https://img.shields.io/badge/Star%20%2F%20Support-Humidity%20Intelligence-2ea44f?logo=github&logoColor=white)](https://github.com/senyo888/humidity-intelligence)

**v2.2 · Ventilation Guidance.** Would opening a window help a humid room, or just make it colder? HI compares the air on both sides and explains what could help. [v2.2.0 is the current Stable release](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.2.0). [What changes on the dashboard](#ventilation-guidance)

## Contents

- [TL;DR](#tldr)
- [Ventilation Guidance](#ventilation-guidance)
- [Standalone HI Ventilation Guidance card](#standalone-hi-ventilation-guidance-card)
- [Stability Score](#stability-score)
- [Project Site and Search Discovery](#project-site-and-search-discovery)
- [Wiki and Support Manual](#wiki-and-support-manual)
- [What Is Humidity Intelligence](#what-is-humidity-intelligence)
- [V2 UI Example](#v2-ui-example)
- [Support Humidity Intelligence](#support-humidity-intelligence)
- [Why Environmental Stability Matters](#why-environmental-stability-matters)
- [Air Quality and Environmental Stability](#air-quality-and-environmental-stability)
- [Season-Aware Environmental Control](#season-aware-environmental-control)
- [Design Philosophy](#design-philosophy)
- [Architecture Overview](#architecture-overview)
- [Public Architecture Contract](#public-architecture-contract)
- [Current Release Highlights](#current-release-highlights)
- [Installation](#installation)
- [Dashboard add-ons](#dashboard-add-ons)
- [Migration Guide - v1 to v2](#migration-guide---v1-to-v2)
- [Full Configuration Flow](#full-configuration-flow)
- [UI Gallery](#ui-gallery)
- [Post-Configuration Workflow](#post-configuration-workflow)
- [How to Use Services](#how-to-use-services)
- [Support, Diagnostics, and Issue Triage](#support-diagnostics-and-issue-triage)
- [Runtime Simulation Validation](#runtime-simulation-validation)
- [Release Notes](#release-notes)

---

## TL;DR

Humidity Intelligence coordinates humidity and air quality control in Home Assistant. It also helps you decide whether to open a window. With an outside temperature and humidity sensor, HI compares the incoming air with each room and shows where venting could help, where to wait and when to consider closing a reported opening.

Each cycle, HI selects **one ventilation response** using indoor readings, moisture risks, carbon monoxide (CO), presence, time, pauses and overrides. It evaluates humidifier demand separately.

It gives you:

- seasonal humidity targets
- deterministic lane priority
- safe degraded behavior when inputs are missing
- exported Lovelace Manual-card YAML backed by runtime truth
- native Home Assistant diagnostics for support and triage
- services for dashboard export, self-check, diagnostics, pause/resume, and release validation

For v2.2.0, back up your package, settings and saved cards. Install the complete update and restart Home Assistant. Refresh the HI mappings, then re-export each older layout you use. Mobile and Tablet use **revision 66**. At **revision 65 or earlier**, replace the entire Manual-card YAML with the new export. Replace older standalone cards too. You can keep all three final RC1 exports. [Updating and rollback](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.2.0#updating-and-rollback)

Check [GitHub Releases](https://github.com/senyo888/humidity-intelligence/releases/latest)
for publication status and confirm the version offered by Marketplace or HACS
separately from the loaded package. Optional Lab evidence is advisory; canonical
tests, review, CI, version governance and maintainer decisions govern release.

---

## Ventilation Guidance

**On the HI Mobile or Tablet dashboard, tap the centred HI logo to open the Ventilation Guidance panel.** It opens at **Whole house**. Choose a room for its window advice. **Press and hold the logo**, then release to pause window advice across the HI cards. Hold and release again to resume.

After a shower, the extractor may already be running. Would opening a window help too? Even on a damp winter day, cold outside air can carry less moisture than warm bathroom air. HI estimates the incoming air’s relative humidity at room temperature and checks the room’s comfort limits. The reason panel explains the equipment response. **Window and exterior-door contact sensors are optional.** Indoor and outdoor readings are enough for room advice when they meet the measurement requirements. A contact makes the advice more specific. When it reports a window or exterior door open, HI can follow how the room responds and suggest closing that opening if venting would move the room away from target.

When guidance is enabled, the logo takes the place of the **Current Air Control** icon and heading. Read its headline for the advice, the line beneath for the room, opening or reason, and **Target humidity** for the active profile. Longer advice scrolls with your finger. When local conditions support it, an extra line explains how warming or cooling could help.

<p align="center"><a href="assets/ui/v2.2/logo-guide.png"><img src="assets/ui/v2.2/logo-guide.png" width="620" alt="Eight examples of the HI logo, including opening a window, watching an open contact, holding off, closing an exterior door, reaching target, uncertainty, an alert and paused advice."></a></p>

Gold suggests venting. The small window badge on the teal logo marks an opening in use. Rust suggests waiting or closing a named opening. Blue means all or most included rooms are on target. Grey can mean the moisture levels are too similar, rooms disagree or readings are missing. Red gives an alert priority. Paused advice appears pink-purple once any alert clears. [How HI chooses the headline](docs/ventilation-guidance.md#reading-the-dashboard)

## Standalone HI Ventilation Guidance card

<p align="center"><img src="assets/ui/v2.2/standalone.png" width="460" alt="The standalone card shows a blue logo, the house verdict, a room that could benefit from venting, and indoor and outdoor readings."></p>

Add this compact card where you usually check the weather or room temperatures. Tap its **logo** for the indoor target graph and readings. Tap the **rest of the card** for the whole-house panel, room comparison and 24-hour graphs. [Setup, gestures and sensor requirements](docs/ventilation-guidance.md)

<a id="v21--stability-score"></a>

## Stability Score

Ventilation Guidance helps you decide what to do now. Stability Score shows how consistently the home has stayed near its targets over 72 hours, including room balance, moisture risk and recovery. Tap the badge to see what contributed, where evidence is missing and how the score has changed. A restart starts baseline collection again. [Stability guide](https://github.com/senyo888/humidity-intelligence/wiki/Stability-Score) · [The original v2.1 dashboard examples](legacy/assets/ui/v2.1/README.md)

---

## Project Site and Search Discovery

The [project site](https://senyo888.github.io/humidity-intelligence/) introduces HI
for search and discovery. Installation, configuration, release notes, diagnostics
and runtime guidance remain in this repository and the Wiki; reviewed examples live
in `ui-gallery/`.

---

## Wiki and Support Manual

The Wiki is the practical support manual for setup, services, diagnostics, generated
dashboards, and user-safe release checks. It exists early here so users do not have to
dig through the README before finding the longer guides.

Useful Wiki pages:

- [v2.2 Ventilation Guidance and logo guide](https://github.com/senyo888/humidity-intelligence/wiki/Ventilation-Guidance)

- [Home](https://github.com/senyo888/humidity-intelligence/wiki)
- [Configuration Walkthrough](https://github.com/senyo888/humidity-intelligence/wiki/Configuration-Walkthrough)
- [Services Reference](https://github.com/senyo888/humidity-intelligence/wiki/Services-Reference)
- [Generated Dashboards](https://github.com/senyo888/humidity-intelligence/wiki/Generated-Dashboards)
- [UI Gallery](https://github.com/senyo888/humidity-intelligence/wiki/UI-Gallery)
- [Diagnostics and Support Bundle](https://github.com/senyo888/humidity-intelligence/wiki/Diagnostics-and-Support-Bundle)
- [HACS and Updates](https://github.com/senyo888/humidity-intelligence/wiki/HACS-and-Updates)
- [Migration Guide - v1 to v2](https://github.com/senyo888/humidity-intelligence/blob/v2.0.12/README.md#migration-guide---v1-to-v2)
- [Air Quality and CO Safety](https://github.com/senyo888/humidity-intelligence/wiki/Air-Quality-and-CO-Safety)
- [Troubleshooting Generated UI](https://github.com/senyo888/humidity-intelligence/wiki/Troubleshooting-Generated-UI)
- [Release Validation for Users](https://github.com/senyo888/humidity-intelligence/wiki/Release-Validation-for-Users)
- [Understanding Control Decisions](https://github.com/senyo888/humidity-intelligence/wiki/Understanding-Control-Decisions)
- [Getting Help](https://github.com/senyo888/humidity-intelligence/wiki/Getting-Help)

The Wiki is support guidance. Runtime behavior, entity semantics, service schemas,
generated dashboard logic, migration requirements, and release state stay owned by the
repository source, release notes, GitHub releases, and
`custom_components/humidity_intelligence/manifest.json`.

---

## What Is Humidity Intelligence

Humidity Intelligence uses room sensors and seasonal targets to coordinate your home’s fans, purifiers and humidity equipment. It tracks temperature drift, air quality, condensation and mould risk, then shows which condition took priority and why.

Optional Ventilation Guidance adds the decision you make yourself. Using temperature and relative humidity from the same outside instrument, HI shows whether opening a window or exterior door could move a particular room closer to target. A mapped contact lets it follow the room while the opening is in use.

With configured sensors, Humidity Intelligence can control devices such as:

- air purifiers
- dehumidifiers
- extractor fans
- humidifiers
- ventilation systems
- smart lighting alerts

Common situations include the following.

- rising bathroom humidity can trigger extractor and ventilation behaviour before condensation settles
- poor air quality from cooking or occupancy can activate configured purification or ventilation zones
- unstable overnight humidity can be corrected gradually to improve comfort and reduce moisture stress
- dangerous conditions such as mould-risk humidity or carbon monoxide escalation can trigger higher-priority safety responses

The dashboard shows the active zone, seasonal targets, alerts and reason for the equipment response.

## V2 UI Example

The main cards keep window advice, the equipment response and Stability Score together. These Mobile and Tablet screenshots show how to read them in context. Select either picture to see it at full size.

| Mobile · Everyday monitoring | Tablet · Window and equipment advice |
| --- | --- |
| <a href="assets/ui/v2.2/mobile-dashboard.jpg"><img src="assets/ui/v2.2/mobile-dashboard.jpg" width="350" alt="Mobile dashboard with round badges, a blue guidance logo and the equipment reason."></a> | <a href="assets/ui/v2.2/tablet-dashboard.png"><img src="assets/ui/v2.2/tablet-dashboard.png" width="300" alt="Tablet dashboard with rust window advice and a purple air-quality response."></a> |

### Inside Ventilation Guidance

<p align="center"><a href="assets/ui/v2.2/whole-house.png"><img src="assets/ui/v2.2/whole-house.png" width="680" alt="Expanded Ventilation Guidance panel showing whole-house coverage, the indoor target graph and system effort."></a></p>

Here, eight of nine rooms have usable comparisons. Expand **Whole house** for the room table or select a room for its readings. The **indoor target graph** shows temperature vertically and relative humidity horizontally. The centre ring lights up when the indoor reading meets both targets. The outdoor ring shows the measured pair. **Last reported** marks readings HI can display but cannot use for this comparison. Stale readings need fresh samples. For other gaps, select the room and open **Calculation and sample evidence** to see what HI needs. [See an on-target house average with incomplete house coverage.](assets/ui/v2.2/on-target.png)

### Conditions and response

An active alert owns the logo. A named window or exterior door can still appear underneath if brief venting could help the affected room recover. Tap the status chip for the equipment response and its history. [Browse the UI Gallery](ui-gallery/README.md)

---

## Support Humidity Intelligence

### Enjoying Humidity Intelligence?

If you're finding Humidity Intelligence useful, insightful, or just interesting to explore, consider giving the repository a star.

It helps others discover the project, supports ongoing development, and shows that this kind of deterministic, explainable approach to Home Assistant has community value.

[⭐ Star Humidity Intelligence on GitHub](https://github.com/senyo888/Humidity-Intelligence)

Optional sponsorship is also available through GitHub Sponsors:

[Support the project on GitHub Sponsors](https://github.com/sponsors/senyo888)

Sponsorship is optional and separate from support SLAs, private support obligations,
feature guarantees, release commitments, and Home Assistant / HACS behavior.

---

## Why Environmental Stability Matters

Homes rarely become damp, dry, stale, or uncomfortable because of one isolated reading. Problems usually build as patterns: a bathroom that stays wet too long, a bedroom that drifts away from the rest of the house, a winter profile that needs a lower humidity target, or an air-quality spike that lingers after cooking.

Humidity Intelligence is built for those patterns. It treats environmental stability as the goal rather than a single perfect number.

The important signal goes beyond "humidity is high" or "humidity is low." It is the shape of the problem:

- drift
- imbalance
- duration
- recurring spread patterns

That is where environmental control becomes more personal. A house can look fine in the daytime, then become uncomfortable in the evening when real life happens: dinner is cooked, showers run, baths are taken, laundry dries, doors close, bedrooms cool, and every person in the home keeps adding moisture simply by breathing. By the time everyone is trying to sleep, the air can feel heavier, bedding can feel clammy, windows can start to mist, and the room can feel unstable even if the dashboard is only showing a number.

High humidity can make sleep feel broken and heavy. It can also help condensation settle on cold surfaces, support mould and dust-mite conditions, damage finishes, and stress timber or other moisture-sensitive materials over repeated cycles.

Low humidity is quieter, but it can still be uncomfortable. Dry winter air can mean irritated airways, dry throat, coughing, itchy skin, gritty eyes, and natural materials that shrink, creak, or crack as they repeatedly dry out.

Humidity Intelligence is designed for that domestic rhythm. It can see rooms rising or falling away from the active seasonal target, explain the condition, and use configured ventilation, dehumidification, or humidification before short-lived discomfort becomes repeated instability.

For the fuller explanation, including property impact, health comfort, sleep, night-time humidity sources, dry-air effects, plant health, and research context, see the Wiki guide: [Why Environmental Stability Matters](https://github.com/senyo888/humidity-intelligence/wiki/Why-Environmental-Stability-Matters).

---

## Air Quality and Environmental Stability

Humidity Intelligence is broader than humidity alone. It contributes to environmental stability by surfacing indoor air-quality signals from configured Home Assistant entities and, where users have configured suitable outputs, using available devices such as air purifiers or ventilation fans to respond to poor air-quality conditions.

Air-quality support is telemetry-driven. Humidity Intelligence reflects configured sensors, entities, thresholds, and output devices; the UI and reason panel stay aligned with backend/entity truth.

In v2.1.1, **Stability Score** puts those conditions in context over 72 hours. It
helps you spot persistent imbalance, repeated moisture risk and slow recovery that
one current reading can miss. Configured air-quality evidence contributes alongside
humidity and moisture-risk evidence; the detail view shows deductions and coverage
so you can see what deserves attention. A high score still leaves individual alerts,
missing evidence and output-monitoring gaps visible. See the
[Stability guide](https://github.com/senyo888/humidity-intelligence/wiki/Stability-Score).

The wider air-quality (AQ) telemetry family in the current configuration flow includes indoor air quality (IAQ), fine particulate matter (PM2.5), volatile organic compounds (VOCs), carbon dioxide (CO2), and carbon monoxide (CO), depending on what the user configures.

Where an AQ lane is configured, it remains below safety and moisture-risk alert lanes in the deterministic priority order. Carbon monoxide emergency handling remains the highest-priority runtime lane, while normal AQ responses are deferred when higher-priority alert or zone lanes are active.

Carbon-monoxide safety deserves primary, certified protection. Humidity Intelligence can reflect configured CO telemetry as an additional Home Assistant awareness layer, while certified carbon-monoxide alarms remain the primary detection and alerting system.

Detailed AQ and CO guidance lives in the support manual:

- [Air Quality and CO Safety](https://github.com/senyo888/humidity-intelligence/wiki/Air-Quality-and-CO-Safety)
- [Understanding Control Decisions](https://github.com/senyo888/humidity-intelligence/wiki/Understanding-Control-Decisions)

---

## Season-Aware Environmental Control

`56%` can mean different things.

The same humidity reading can mean different things in January and July. A home that feels stable in summer may be too damp for a cold winter envelope, while an aggressive winter target may be unnecessarily dry in warmer months.

Humidity Intelligence evaluates humidity **relative to the active target profile**:

| Season | Target humidity | Humidity danger starts at |
| --- | --- | --- |
| Winter | 49–60% RH | 68% RH |
| Spring | 47–58% RH | 68% RH |
| Summer | 51–60% RH | 68% RH |
| Autumn | 50–60% RH | 68% RH |

Interpretation now follows target-relative states:

- `below_target` -> dry for the active profile
- `in_target` -> stable band for the active profile
- `above_target` -> elevated for the active profile
- `high_risk` -> at or above the active profile's danger threshold

Both ends of each target band are included. For example, 67.9% RH is above target in every season, and 68% RH meets the humidity-danger threshold. A Custom profile derives danger from its own band. A custom 50–60% band gives a threshold of 67.5% RH. [Profile settings](#post-configuration-workflow)

Temperature comfort uses the same source-of-truth approach for display, so dashboard colours and chips follow backend comfort sensors rather than card-only assumptions:

- Automatic mode resolves the active seasonal comfort band and warm boundary
- Custom mode allows a fixed lower/upper comfort band and derives the warm boundary as custom high + `1.0°C`
- Temperature chips use HI comfort sensors, not card-only thresholds

Default temperature comfort bands:

- Winter: blue below `20°C`, green `20-21°C`, yellow `21-21.5°C`, red above `21.5°C`
- Spring: blue below `20.5°C`, green `20.5-22°C`, yellow `22-23.5°C`, red above `23.5°C`
- Summer: blue below `21°C`, green `21-24°C`, yellow `24-26.5°C`, red above `26.5°C`
- Autumn: blue below `20°C`, green `20-21.5°C`, yellow `21.5-23°C`, red above `23°C`

---

## Design Philosophy

Humidity Intelligence is built around a simple premise: a home works better with one visible environmental controller than with a loose pile of automations competing for control. That controller should read configured telemetry, apply a stable priority hierarchy, and resolve one explainable outcome per evaluation cycle.

The engine is deterministic by design. It avoids guesses and hidden preferences. It evaluates season-aware humidity targets, safety gates, alert conditions, zone demand, air quality state, and humidifier needs through explicit rules so runtime behavior can be inspected, predicted, and explained.

The UI is a truth surface. Current Air Control, chips, diagnostics, and exported cards reflect backend telemetry, entity mappings, runtime mode, and degraded-state reasons. If an input is missing or an output is unavailable, Humidity Intelligence shows that condition and falls back safely without pretending the home is stable.

Stability Score applies the same explainability to environmental patterns. Its
backend-owned score, deductions and evidence coverage help you judge consistency
and recovery over time. It remains observational: lane selection and output control
follow their existing rules, and incomplete evidence is shown explicitly.

The architectural preference is calm regulation over automation chaos:

- one selected ventilation lane per evaluation cycle
- CO emergency and alert hierarchy before comfort correction
- humidifier lanes kept independent from ventilation resolution
- global gates and overrides visible when they suppress control
- exported Manual-card YAML aligned with backend truth only
- safe degraded behavior before blind output writes

The result should feel steady in a domestic environment: readable, conservative, and accountable when conditions change.

---

## Architecture Overview

HI interprets sensor readings, selects one ventilation lane and shows the equipment response alongside any window advice.

### 1) Intelligence Layer - Environmental Physics

This layer turns raw telemetry into structured environmental signals:

- dynamic house average humidity
- 7-day mean and drift tracking, using the canonical `sensor.house_humidity_mean_7d` statistics dependency
- Magnus dew point calculation
- condensation spread (`temperature - dew_point`)
- mould risk normalization
- worst-room detection
- binary danger states
- optional room-by-room comparison of indoor moisture with outside air at room temperature
- observational Stability Score, combining valid backend samples over 72 hours
  with explained deductions, evidence coverage and safety ceilings

New V2 installs also need the
[House Humidity Mean 7d Statistics helper](https://github.com/senyo888/humidity-intelligence/wiki/Configuration-Walkthrough#house-humidity-drift-7d)
for drift; an existing helper can be retained. Until real history is ready, drift
remains not ready or unavailable.

The [Ventilation Guidance observer](ARCHITECTURE.md#outdoor-moisture-guidance) supplies window advice when the readings qualify. Stability Score records how well the home stays on target. The priority engine alone selects the equipment’s ventilation lane.

### 2) Control Layer - Deterministic Priority Engine

This layer decides which single lane gets control authority during the current evaluation cycle.

Canonical runtime order:

1. CO Emergency: highest-priority safety lane
2. Humidity Danger
3. Mould Danger
4. Mould Risk
5. Condensation Danger
6. Condensation Risk
7. Zone 1
8. Zone 2
9. Air Quality
10. Normal

Alert lanes resolve the originating sensor to a configured room/zone, then use that zone's boost fan level as the single deterministic control path. Once an actionable alert is selected, HI holds that boost path until the originating alert clears unless a higher-priority alert appears.

If an alert candidate cannot be mapped to a safe zone output, HI skips blind boosts. The reason panel reports the unmapped/degraded alert and automation continues to the next eligible priority.

Built-in humidity, mould, and condensation risk states are treated as alert candidates when they can be traced back to telemetry. This keeps zone boost behavior and the companion alert chip aligned even if a matching explicit alert row has not been added.

Humidity Danger alerts follow the active target profile's high-risk threshold at runtime. Legacy saved humidity threshold values are ignored for that alert type, so seasonal/custom profile changes immediately affect alert evaluation.

Custom trigger entities and custom binary sensors are not part of the alert flow. Optional alert configuration is for enabling HI alert handling and adding visual indicator rules only; the alert source remains HI's deterministic intelligence layer.

Boost settings should normally be higher than the standard zone fan level. Zone control handles normal correction; boost is reserved for danger escalation such as condensation, mould risk, or humidity danger.

Humidifier lanes operate independently where safe.

Manual override hands ordinary output ownership to the user or external automation.
HI cancels pending non-CO control work and leaves existing fan, switch, humidifier,
and visual-alert output states unchanged. Its mode and reason surfaces report that
handover directly, while humidifier diagnostics retain observed state as
`manual_hold` without claiming HI selected it. CO emergency remains the only
exception and can still force its configured ventilation outputs to 100%. Turning
Manual off triggers a fresh deterministic evaluation and restores normal AUTO
ownership. This does not add temporary manual operation while AUTO remains enabled.

Humidifier demand and output truth are intentionally separate. The existing
downstairs/upstairs humidifier-active helpers mean HI is requesting humidification
after global, pause, presence/time, telemetry, manual-override, and alert gates have
been applied. Humidifier-output isolation is evaluated after demand, so testing can
show truthful requested demand while suppressing service calls.

For each configured `humidifier`, `fan`, or `switch` output, HI compares aggregated
lane demand with the Home Assistant-observed state. An off output during active
demand receives one immediate turn-on request and at most two delayed retries; an
output still mismatched after the final confirmation window is fault-latched instead
of being hammered. Output state events request coalesced reevaluation, and the normal
engine interval is the periodic safety net. Shared outputs use OR ownership, so one
lane recovering cannot turn off an output still demanded by another lane.

Using a blocking Home Assistant service call would only wait for the service handler;
it would not confirm device actuation or moisture output. HI therefore keeps dispatch
non-blocking and establishes truth from later observed state with bounded retries.

`NORMAL` remains a valid ventilation mode while humidifier demand is active: it means
no ventilation lane won the deterministic ventilation hierarchy. V2 chips report
humidifier Requested, On, Idle, Isolated, Retrying, Stopping, Unknown, Degraded, or
Fault truth; reason text and diagnostics retain the full backend reconciliation
detail. Chip label `On` is the concise presentation of backend `output_on`. A generic
output `on` state—and any optional vendor/platform action attribute—is Home Assistant
evidence only and does not prove physical moisture production.

Each evaluation cycle:

1. global gates evaluated
2. lanes resolved top-down
3. first valid lane wins
4. lower lanes remain blocked

Only one comfort/control lane drives outputs at a time.

This keeps control ownership explicit and prevents lower-priority comfort responses from fighting safety or risk responses.

### 3) Presentation Layer - Clear, Truthful Status

This layer explains what HI is doing:

- the recommended window action in v2.2, alongside the selected automated equipment response
- any gate, pause, or override limiting control
- the reason for the decision
- humidifier demand and the output state Home Assistant can observe
- Stability Score, its evidence and deductions, recent movement and recorded history

You choose whether to open or close a window. The equipment reason explains the response HI selected.

The Air Control Reason entity supplies the final wording shown by V2 cards. The cards
display that backend-authored text instead of rebuilding control logic in the
dashboard. When the text is missing or the card uses an older format, it falls back to
the existing reason and ultimately shows `Reason unavailable.` Older cards and
existing integrations can continue using the original reason state and supporting
details. The technical format and fallback rules are documented in
[ARCHITECTURE.md](ARCHITECTURE.md#ui-truth-contract).

The selected ventilation response, humidifier demand, and output seen by Home
Assistant are reported separately. A humidifier chip labelled `Requested` confirms
demand only. HI reports separately whether it sent a command and whether Home
Assistant sees the output as on. Entity state alone leaves physical moisture
unverified. If information is missing or unmatched in the setup, the UI shows
`Unknown`, `Unavailable`, or `Degraded` instead of an all-clear.

Red control-row styling is reserved for a selected alert or CO response. Other
environmental warnings remain visible in the reason text without being presented as
the active control response.


## Public Architecture Contract

The tracked public architecture contract lives in [ARCHITECTURE.md](ARCHITECTURE.md).
It records the durable runtime, UI-truth, Home Assistant compatibility, and release
authority rules used for public review.

Maintainer-only planning notes may exist locally, but public contributor correctness
must be reviewable from tracked repository files.

---

## Current Release Highlights

**V2.2.0** adds optional window and exterior-door advice. Tap the HI logo to see which rooms could benefit from outdoor air. When a mapped opening is already open, HI follows the room’s response and can explain when to close it. [Ventilation guidance](docs/ventilation-guidance.md)

V2.2.0 uses **revision 66** for Mobile and Tablet, superseding 1–65. For older layouts, run `refresh_ui`, export each one you use with `view_cards` or `dump_cards`, and replace the complete saved card. The final RC1 exports, including its compact HI Ventilation Guidance card, remain compatible. [Card compatibility and rollback](docs/releases/v2.2.0.md#updating-and-rollback)

---

## Installation

For v2.2.0, see the [upgrade steps for your saved cards](docs/releases/v2.2.0.md#updating-and-rollback), including Mobile, Tablet and the standalone Ventilation Guidance card.

**v2.3.0-rc.1 (unpublished)** requires Home Assistant **2026.12.2** or newer for every
installation method. Upgrade Core first. After a package update restart Home
Assistant. Beta 23's [revision 71](docs/releases/v2.3.0-rc.1.md) remains compatible.
Refresh and replace older layouts and any saved card using a former entity ID.
[Read-only MCP answers](docs/mcp-answers.md) and shared access default to off.

[Household explanations](docs/household-answers.md) require separate setup.
The optional [local adapter](tools/household_adapter/README.md) connects dedicated
household devices through individual certificates and explicit HI approval.
The [dashboard guide](docs/mcp-answers.md#explain-the-hi-dashboard) can also
explain labels, gestures and history destinations without live readings.

[Signed-in Assist answers](docs/assist-answers.md) require separate approval in
HI and selection in the conversation agent. Cloud agents may retain answers.

### Option A - Marketplace or HACS (Recommended)

Select **[v2.2.0](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.2.0)** when your package manager offers it.
For earlier download limitations, see
[exact-tag recovery](docs/release-packaging.md#earlier-versions-and-current-evidence-limits)
if you need an older package.

On **2026.11+**, open **Settings → Marketplace**, find **Humidity Intelligence**,
select the intended available version, then **Install**. A fresh installation can
open its setup flow directly. For historical releases on earlier Core versions, open **HACS →
Integrations**, select the intended version, download HI, restart, and add it through
**Settings → Devices & services**. Updates require a full restart.

<!-- ha-marketplace:exclude-start -->
[![Open Humidity Intelligence in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=senyo888&repository=humidity-intelligence&category=integration)

[Open in HACS for earlier releases](https://my.home-assistant.io/redirect/hacs_repository/?owner=senyo888&repository=humidity-intelligence&category=integration)
<!-- ha-marketplace:exclude-end -->

The button opens the repository page; it does not install automatically. See the
[older-version installation limits](docs/release-packaging.md#earlier-versions-and-current-evidence-limits)
and [2026.11 compatibility](docs/home-assistant-2026.11.md), including corrected AQ units.

### Option B - Manual package upgrade

Keep rollback copies **outside `custom_components`**. Another directory declaring the
HI domain can interfere with integration discovery. After startup, verify Home
Assistant's loaded integration version and confirm entities and services are available.
Use the [loader identity fields](docs/release-governance.md#candidate-registration-evidence)
in native diagnostics; HI's own disk-backed version field alone is insufficient.

Use the exact contents of `custom_components/humidity_intelligence/` from the chosen
release or candidate and replace the complete existing directory at:

```text
/config/custom_components/humidity_intelligence/
```

Follow the [manual package update guide](https://github.com/senyo888/humidity-intelligence/wiki/HACS-and-Updates#manual-package-update)
for backup, full-restart and rollback steps.
For a fresh installation, after restarting open **Settings → Devices & services →
Add integration**, select **Humidity Intelligence**, and complete its setup.

---

<a id="frontend-dependencies"></a>

## Dashboard add-ons

Humidity Intelligence runs fully at the backend level. The richer dashboard experience depends on a small set of frontend cards.

You can complete setup without them, but if you want the **full visual system (badges, charts, reason panel, mobile/tablet layouts)**, these are strongly recommended.

### Core Recommendation

Use Marketplace on supported Core versions. Check the minimum for the specific release before updating.

### Optional frontend cards

The following projects power the visual layer of Humidity Intelligence:

- [card-mod](https://github.com/thomasloven/lovelace-card-mod)
  Advanced styling engine used for dynamic visuals, glow states, and conditional UI rendering.
- [button-card](https://github.com/custom-cards/button-card)
  Core building block for badges, status indicators, and interactive UI elements.
- [mod-card](https://github.com/thomasloven/lovelace-card-mod)
  Structural wrapper used to apply styling cleanly across complex card layouts.
- [apexcharts-card](https://github.com/RomRider/apexcharts-card)
  Powers historical graphs, trend analysis, and environmental visualisation.

### Installation Notes

- Install frontend cards through Marketplace or the legacy HACS **Frontend** section.
- After installing, hard refresh your browser or use a new session to avoid caching issues.
- If you skip these, the system still runs, but UI elements may not render correctly.

### Acknowledgements

Huge respect and thanks to the creators of these projects. Humidity Intelligence builds on top of their work:

- **Thomas Loven** for card-mod and mod-card
- **Custom Cards Community** for button-card
- **RomRider** for apexcharts-card

These tools are foundational to the Home Assistant ecosystem and give the dashboard layer its polish.

### Suggested Setup Approach

If you are unsure:

1. Open Marketplace or HACS
2. Install the frontend dependencies above
3. Continue with the configuration flow

Or:

- Skip for now
- Complete backend setup first
- Add the UI layer afterwards

### Configuration Method

Recommended: staged setup. Add a small core sensor set first, complete setup,
save the integration, then return through Options to add the remaining sensors,
rooms, zones, air-quality inputs, humidifiers, alerts, and dashboard exports.
This gives you a saved baseline before the configuration grows.

Advanced: full setup. If your sensor layout is already mapped, add every sensor
during first setup and continue through the whole flow in one pass.


---

## Migration Guide - v1 to v2

V1 was template-based. V2 is a structured integration with configuration flow and
runtime validation.

**Migration is required.** Follow the
[preserved V1-to-V2 migration guide](https://github.com/senyo888/humidity-intelligence/blob/v2.0.12/README.md#migration-guide---v1-to-v2)
for HACS setup, V1 cleanup, the drift helper and dashboard checks.

---

## Full Configuration Flow

First install follows a staged setup path. Essentials stay visible first; expert controls sit inside live **Show advanced tuning** sections so normal setup stays approachable.

Setup shape:

1. Welcome and setup strategy
2. Operating schedule & limits
3. Sensors
4. Temperature change settings
5. Zones
6. Humidifiers
7. Air Quality
8. Alerts and CO Emergency
9. UI cards and optional dashboard add-on status

Key setup guidance:

- add humidity and temperature telemetry for active levels
- use the first-run welcome page as the high-level setup strategy: save the smallest
  useful initial sensor set, then return through Options for detailed tuning
- assign telemetry to stable, readable rooms and levels
- review any Home Assistant Area/Label setup suggestions before saving them as
  explicit HI room or level values; Area and Label metadata is advisory only
- let HI calculate temperature trends from configured temperature sensors unless you
  already have trusted slope entities; if the collapsed Advanced source list submits
  empty, HI falls back to the configured/saved temperature sources instead of
  inventing a hidden source or re-rendering a confusing validation error
- optionally set Level 1 / Level 2 display labels from Zones before Zone 1 / Zone 2 setup; labels are display-only and fall back to `Level 1` / `Level 2`
- keep zone labels and output mappings clear enough for reason text and diagnostics
- use recommended thresholds first, then tune from options after observing behavior
- in v2.2, open **Sensors → Ventilation guidance** and select temperature and humidity from the same outdoor instrument. HI includes your mapped rooms by default. Confirm whole-house coverage only if that outdoor exposure represents them. [Guided setup](https://github.com/senyo888/humidity-intelligence/wiki/Configuration-Walkthrough#add-window-and-exterior-door-advice-in-v22) · [Room exclusions, shared rooms and contacts](docs/ventilation-guidance.md#open-plan-rooms)
- keep AQ and CO telemetry grounded in configured Home Assistant entities
- use zone boost levels for alert escalation where alerts resolve to a mapped zone
- use the generated dashboard export after setup or option changes

Tablet is preselected on the final setup page. Choosing any layout requests the cached set of Manual-card files. Clear the selection to skip the initial export. You can review dashboard add-ons later in Settings. `show_output_entity_details` is display-only and controls whether generated cards include the expandable output details panel.
Level display labels are also display-only. Changing them updates generated-card/config-flow/support text after options are saved and cards are refreshed. Entity IDs, helpers, levels, zones, outputs, and runtime lanes keep their existing identities.

Home Assistant Area and Label setup assistance is read-only. HI may suggest room or
level defaults from registry metadata, and diagnostics may report sanitized mismatch
counts, but runtime control keeps using saved HI telemetry, zone, AQ, humidifier, and
alert mappings.

Detailed manual:

- [Configuration Walkthrough](https://github.com/senyo888/humidity-intelligence/wiki/Configuration-Walkthrough)
- [Air Quality and CO Safety](https://github.com/senyo888/humidity-intelligence/wiki/Air-Quality-and-CO-Safety)
- [Generated Dashboards](https://github.com/senyo888/humidity-intelligence/wiki/Generated-Dashboards)

---

## UI Gallery

The standalone **HI Ventilation Guidance** card uses the same advice as Mobile and Tablet. Export it for your own HI entry once guidance is enabled. The Wiki gallery also indexes the other layouts:

- [UI Gallery](https://github.com/senyo888/humidity-intelligence/wiki/UI-Gallery)

Canonical YAML, preview assets, and contribution rules remain versioned in this repository:

- [Gallery source](ui-gallery/README.md)
- [Default V2 Mobile AQ](ui-gallery/default-v2-mobile-aq/README.md)
- [Default V2 Tablet Zone 1 Cooking](ui-gallery/default-v2-tablet-zone-1-cooking/README.md)
- [Default V1 Mobile (deprecated)](ui-gallery/default-v1-mobile/README.md)
- [Contributing UI Gallery examples](ui-gallery/CONTRIBUTING.md)

The Wiki is a visual navigation layer. Repository files remain the source of truth
for dashboard YAML, generated-card compatibility, entity semantics, and contribution
review.

For new gallery submissions, open a repository pull request. Do not treat Wiki-only
YAML as canonical install guidance.

---

## Post-Configuration Workflow

When modifying options:

1. change one section at a time
2. choose **Save changes** on the main settings menu to persist the staged changes
3. run `humidity_intelligence.refresh_ui` or export cards where the current release guidance calls for it
4. verify Current Air Control mode, gate chips, reason text, and output behavior
5. if you enabled guidance, open the logo and select a room to check the reported indoor and outdoor pairs. Re-export the standalone card too if you use it.

Sensor **Keep sensor changes** and monitoring-rule confirmation stage edits only.
**Keep editing** on the close confirmation returns to the originating sensor form
with entered values retained. **Close without saving** abandons the unsaved
session. Home Assistant's own close button also discards the unsaved session.

Common post-configuration areas:

- `Sensors`: add, edit, or delete telemetry rows; Area/Label suggestions are
  advisory defaults only and become HI truth only if saved into explicit fields
- `Operating schedule & limits`: edit time, presence, alert-only behaviour and advanced operating settings
- `Zones`: choose a zone to edit its triggers, outputs and thresholds. **Edit level names** changes the labels used for each level.
- `Humidity targets and temperature comfort`: the humidity profile guides control and risk evaluation. The temperature range describes comfort on the dashboard. Each group keeps its custom limits when you switch profiles.
- `Humidifier control`: add or edit per-level humidifier lanes
- `Air quality control`: select a level, then choose its triggers and outputs.
  Adding triggers or activating a lane with missing thresholds opens one threshold review for that level. **Keep these thresholds**
  stages the lane until **Save changes** on the main settings page. Returning to the
  lane from the review discards that visit’s edits. In **Advanced tuning**, use
  **Set thresholds for selected triggers** to set a missing threshold or replace
  a saved value the editor cannot display.
  Sensors without an assigned level can still contribute to house readings.
- `Dashboard add-ons`: inspect optional frontend-card availability
- `Temperature change settings`: configure temperature-trend calculation and source overrides
- `Output monitoring`: configure optional reporting and exact source rules; use
  **Keep changes and return**, then **Save changes** to persist them. See the
  [output-monitoring guide](docs/output-observation.md) for discard and recovery details;
  includes [reusable meanings and optional guidance](docs/custom-monitoring-meanings.md)
- UI: run `humidity_intelligence.dump_cards` and replace Manual-card YAML
  after visibility, template, mapping or generated-card option changes.
  [Revision footer](docs/ui-revision-status.md): UI compatibility and separate Marketplace/HACS update reports

Detailed manual:

- [Configuration Walkthrough](https://github.com/senyo888/humidity-intelligence/wiki/Configuration-Walkthrough)
- [Generated Dashboards](https://github.com/senyo888/humidity-intelligence/wiki/Generated-Dashboards)
- [Troubleshooting Generated UI](https://github.com/senyo888/humidity-intelligence/wiki/Troubleshooting-Generated-UI)

---

## How to Use Services

Open **Developer Tools -> Actions** and select the `humidity_intelligence` domain.
Use `refresh_ui` to refresh the rendered card cache, then `dump_cards` or `view_cards`
to export YAML for a Manual card. External export, control, cleanup and snapshot
services require an authenticated admin context.

The [Services Reference](https://github.com/senyo888/humidity-intelligence/wiki/Services-Reference)
contains examples, entry scoping, file locations, permissions and cleanup rules.
Use [Generated Dashboards](https://github.com/senyo888/humidity-intelligence/wiki/Generated-Dashboards)
for the complete card workflow and
[Release Validation for Users](https://github.com/senyo888/humidity-intelligence/wiki/Release-Validation-for-Users)
for support checks.

---

## Support, Diagnostics, and Issue Triage

If the outdoor marker is grey and labelled **Last reported**, open **Calculation and sample evidence** in the affected room. HI names the measurements it is waiting for. [Timing and readiness](docs/ventilation-guidance.md#what-qualifies-a-measurement)

For bugs or configuration help, include your HI and Home Assistant versions, the
symptom and what you tried. Native Home Assistant diagnostics are the preferred
attachment: **Settings -> Devices & services -> Humidity Intelligence -> Download
diagnostics**. Review the complete file before uploading it to a public issue;
user-configured display and level labels may remain. Self-check and release reports
may contain entity IDs and should stay private until reviewed or sanitized.

Start with [Getting Help](https://github.com/senyo888/humidity-intelligence/wiki/Getting-Help)
and [Diagnostics and Support Bundle](https://github.com/senyo888/humidity-intelligence/wiki/Diagnostics-and-Support-Bundle).
They cover issue selection, diagnostics, privacy review and the optional browser-local
[Support Bundle Inspector](https://senyo888.github.io/humidity-intelligence/inspector/).
For ideas and wider changes, use the Community Ideas & Proposals issue form.

---

## Runtime Simulation Validation

HA Lab evidence is advisory and optional. Its absence does not block promotion.

Maintainer runtime validation includes a backend-consumed fake telemetry harness
for `HI Air Control Mode` and `HI Air Control Reason` truth. It is test-only:
no Home Assistant helpers, services, dashboards, automations, or fake fan output
writes are created by default.

Run it from the repository root:

```bash
python3 "tests 2/test_air_control_mode_simulation.py"
```

The harness covers normal, telemetry unavailable, zone pressure, AQ pressure,
disabled/manual/global gates, baseline-clear CO telemetry, and explicit opt-in
CO emergency pressure. Details are in
[Runtime Simulation Validation](docs/runtime-simulation-validation.md).

---

## Release Notes

### v2.3.0-rc.1 — HI MCP (Unpublished candidate)

![Humidity Intelligence v2.3 · HI MCP · Ask HI about your home](assets/release_banner/v2.3_hi-mcp.png)

“Would opening the window in the study help?” Ask a compatible assistant,
then ask “Why?” HI checks the latest readings and tells you when only part
of the room reported. Explore six read-only answers through [Assist](docs/assist-answers.md),
[MCP](docs/mcp-answers.md) or a [shared device](docs/household-answers.md).

Requires Home Assistant 2026.12.2 or newer. Mobile and Tablet retain revision 71.

[Upgrade and rollback](docs/releases/v2.3.0-rc.1.md)

### v2.2.0 — Ventilation Guidance (Current Stable)

Published 6 December 2026. [Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.2.0).

![Humidity Intelligence v2.2 Ventilation Guidance release illustration](assets/release_banner/v2.2_ventilation-guidance.jpg)

The optional **HI Ventilation Guidance** card shows room and outdoor conditions at a glance. Tap its logo for the humidity target graph or its body for room details and history. Mapped windows and exterior doors help HI explain when to keep venting or consider closing. Final RC1 cards remain compatible. Upgrading from v2.1.3? Refresh the HI mappings and re-export each layout you use. Replace the complete saved card at revision 65 or earlier. [What’s new, card upgrades and rollback](docs/releases/v2.2.0.md)

<!-- Current Stable is expanded. Earlier releases and candidates remain
under Previous Releases; CHANGELOG.md retains the complete detailed history. -->
<details>
<summary>Previous Releases</summary>

### v2.3.0-beta.23 — Follow up about a room (Earlier unpublished candidate)

Ask “Which rooms could benefit from airing?” then “What about the study?”
HI checks that room against the latest guidance and your current access.
You can also ask “How many fans are on?” or follow a question about the
ventilation logo with “What about tapping it?” Asking leaves controls alone.

Requires Home Assistant 2026.12.2 or newer. Mobile and Tablet stay at revision 71.

[Upgrade and rollback](docs/releases/v2.3.0-beta.23.md)

### v2.3.0-beta.22 — Ask about current conditions (Earlier unpublished candidate)

Ask “Are the HI outputs reporting?” and then “How many?” to check reporting
and coverage. Ask about the chip rows or follow a logo hold question with
“And if I just tap it?” to hear what the card does. Signed-in readers with
access to the mapped fans can ask how many mapped fan outputs are reported on, separately from HI’s
decision. The answer gives counts and cannot confirm physical airflow.

Requires Home Assistant 2026.12.2 or newer. Mobile and Tablet stay at revision 71.

[Upgrade and rollback](docs/releases/v2.3.0-beta.22.md)

### v2.3.0-beta.21 — Keep Output Status connected after a rename (Earlier unpublished candidate)

Changing the Output Status entity ID now keeps monitoring connected. The next
source update appears under the new ID. Disabling or removing a running sensor
stops its current observer. Turn off output monitoring in HI to keep it off.
Equipment control is unchanged.

Requires Home Assistant 2026.12.2 or newer. Mobile and Tablet stay at revision
71. Replace saved cards that reference the former ID.
[Upgrade and rollback](docs/releases/v2.3.0-beta.21.md)

### v2.3.0-beta.20 — Current Air Control on busy dashboards (Earlier unpublished candidate)

Current Air Control checks the sources it needs on busy dashboards. AQ stays
first if air quality controls ventilation. A separate amber warning can name
a room when HI can verify the source. Read the reason for any skipped boost,
even if the warning is absent.

Requires Home Assistant 2026.12.2 or newer. Replace the full Mobile and Tablet
cards with revision 71. The standalone ventilation card is unchanged.
[Upgrade and rollback](docs/releases/v2.3.0-beta.20.md)

### v2.3.0-beta.19 — When automatic control is on hold (Earlier unpublished candidate)

Ask “How’s HI today?” for a house summary, or “Is there an alert?” for the
last alert check. HI explains what it could verify during a hold. Ask how a
fan affects humidity, then ask for more detail.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.19.md)

### v2.3.0-beta.18 — Which rooms need attention? (Earlier unpublished candidate)

Ask “Which rooms are at risk of condensation?” HI groups the rooms it can check
and explains any gaps. Ask “Tell me more” in Assist for details. You can also
ask whether the selected equipment can dry the air.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes, risk readings and rollback](docs/releases/v2.3.0-beta.18.md)

### v2.3.0-beta.17 — Alerts alongside ventilation (Earlier unpublished candidate)

Ask “Is there an alert?” or “Is AQ active?”
HI separates the alerts it recorded from the response it selected. If it
couldn’t match an alert to equipment for a boost, you’ll hear that too.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.17.md)

### v2.3.0-beta.16 — Follow up in Assist (Earlier unpublished candidate)

Ask “Is Zone 1 active?” then “And Zone 2?” HI checks each answer afresh.
During collection, ask “How many samples does the Stability Score still need?”

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.16.md)

### v2.3.0-beta.15 — Correct a room in Assist (Earlier unpublished candidate)

Asked about condensation in the wrong room? Say “I meant the study.”
HI checks the new room before answering. You can also ask “Is HI showing
Ready or an alert?” or “What needs to change before we open a window
in the study?” HI uses its latest verified decision or comparison.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.15.md)

### v2.3.0-beta.14 — Ask about the house and individual rooms (Earlier unpublished candidate)

Ask “How’s the house humidity?” or “What’s the mould risk in the study?”
Follow up with “And the kitchen?” Check which zone HI selected, what
triggered the response or how humidity compares with its seven-day mean.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes, data sharing and rollback](docs/releases/v2.3.0-beta.14.md)

### v2.3.0-beta.13 — Window advice during an equipment hold (Earlier unpublished candidate)

When everyone is recorded as away, HI can still answer “Would airing the
study help?” It checks current conditions and moisture risks while the
existing hold continues to govern equipment. Room sharing stays as configured.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.13.md)

### v2.3.0-beta.12 — Shorter follow-ups (Earlier unpublished candidate)

Ask whether airing a shared room could help. If HI is waiting for
readings, ask “What needs to change?” to hear what the comparison needs.
After checking outputs, ask “How many are reporting?” for a count.
When every mapped output has reported, Assist can answer briefly and
keep any setup or maintenance notice.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.12.md)

### v2.3.0-beta.11 — Room advice in conversation (Earlier unpublished candidate)

Ask “Would airing the kitchen help?” and follow up with “And the study?”
or “What would need to change?” HI uses the room’s latest comparison
and keeps its cautions with the answer. Choose which room names each
destination can share in [HI options](docs/assist-answers.md).

Ask “How many more do we need?” after checking the Stability Score or
“How many are reporting?” after asking about outputs. Assist can follow
the topic and recognise common spelling slips.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.11.md)

### v2.3.0-beta.10 — Explaining an alert (Earlier unpublished candidate)

Try “How’s HI today?” and then “Stability Score”. Assist can give the
current score or explain how far collection has progressed. An assistant
can put ordinary results into its own words and suggest a useful follow-up.

Ask why HI gave an alert priority or what needs to change before it can
reconsider. [Signed-in Assist](docs/assist-answers.md) keeps short replies
about window choices on topic during an alert. All six tools tell clients
when to keep HI’s exact wording. The assistant controls the final reply.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.10.md)

### v2.3.0-beta.9 — Which room do you mean? (Earlier unpublished candidate)

If outdoor air is too cold for one room but could help another, ask “Which one?”
[Signed-in Assist](docs/assist-answers.md) can offer both reasons. Say “The
cold one” or “Both”, then ask “What would need to change?” HI checks the
latest evidence each time. All six tools remain read-only.

Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.9.md)

### v2.3.0-beta.8 — Keep talking to HI (Earlier unpublished candidate)

“Why those two rooms?” A routine sensor update can arrive while you’re
asking. HI checks the rooms and their reasons again. If the group still
matches, ask “What would need to change?” to hear what would help each room.

[Signed-in Assist](docs/assist-answers.md) can also recheck a missing result
and explain what a fan decision can tell you. All six tools remain read-only.
Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.8.md)

### v2.3.0-beta.7 — Follow the explanation (Earlier unpublished candidate)

“Would opening the windows help?” If the answer varies by room, ask “Which
rooms?” or “What would need to change?” Compatible assistants can explain
the current comparison in their own words. HI supplies the evidence and
keeps control of the decision. Alerts, holds and gaps still take priority.

[Choose which room names to share](docs/assist-answers.md#room-names-in-explanations)
separately for Assist, MCP and local household devices. Each list starts empty.
Requires Home Assistant 2026.12.2 or newer. Keep revision 68 cards.
[Changes and rollback](docs/releases/v2.3.0-beta.7.md)

### v2.3.0-beta.6 — Clearer window advice (Earlier unpublished candidate)

“Why should I open the windows?” HI can now explain when a reading is
missing or the outdoor location still needs confirmation. Both can apply
even when some rooms have useful advice. [What to check](docs/assist-answers.md#when-hi-cannot-advise-on-windows)

All six [Assist answers](docs/assist-answers.md) remain read-only and opt-in.
Keep revision 68 cards. Requires Home Assistant 2026.12.2 or newer.
[Upgrade and rollback](docs/releases/v2.3.0-beta.6.md)

### v2.3.0-beta.5 — Ask HI in Assist (Earlier unpublished candidate)

“Why should I open the windows?” A compatible Assist agent can now ask HI
for the reason, including any hold or missing evidence. It can also explain
fan decisions, Stability Score movement, humidification, output monitoring
and the dashboard. All six tools are read-only.

[Signed-in Assist answers](docs/assist-answers.md) start off. Choose a trusted
agent and add HI to its tools. Each answer uses the signed-in person’s access.
A cloud agent may retain answers. [Shared household devices](docs/household-answers.md)
keep their separate local connection. Requires Home Assistant 2026.12.2 or newer.
Keep revision 68 cards. [Upgrade and rollback](docs/releases/v2.3.0-beta.5.md)

### v2.3.0-beta.4 (Earlier unpublished candidate)

Beta 4 added everyday English questions and improved interrupted responses
in the optional household client. [Beta 4 notes](docs/releases/v2.3.0-beta.4.md)

### v2.3.0-beta.3 (Earlier unpublished candidate)

Beta 3 introduced all six read-only household explanations and support for
approved shared devices. [Beta 3 notes](docs/releases/v2.3.0-beta.3.md)

### v2.3.0-beta.2 (Earlier unpublished candidate)

Beta 2 allowed the five live tools to coexist with other APIs on Home
Assistant’s MCP Server. [Beta 2 notes](docs/releases/v2.3.0-beta.2.md)

### v2.3.0-beta.1 (Earlier unpublished candidate)

Beta 1 introduced revision 68 and five optional explanations on a dedicated
read-only MCP Server. [Beta 1 notes](docs/releases/v2.3.0-beta.1.md)

### v2.2.0-rc.1 (Earlier unpublished candidate)

RC1 introduced revision 66 and corrected combined-room readings and backup reporting. [RC1 notes](docs/releases/v2.2.0-rc.1.md)

<a id="v213--air-quality-in-focus-stable-release-preparation"></a>

### v2.1.3 — Air Quality in Focus (Previous Stable)

Published 24 November 2026. [Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.3).

![Humidity Intelligence v2.1.3 — Air Quality in Focus](assets/release_banner/v2.1.3_release.gif)

Mobile and Tablet can show each monitor’s VOC index, the concentration averages, or both.
If Diagnostics goes offline, mapped AQ averages with verified readings stay visible.
Operating-mode colours match across the live card and history. Unavailable sources are
identified, and timestamped AQ details stay open while readings update. When you enable
an AQ lane with a missing threshold, Settings asks you to confirm it.

Both layouts use **revision 27**. After upgrading, re-export and replace saved Mobile
and Tablet cards at **revision 26 or earlier**, including cards from the final RC.
[Release notes and upgrade guidance](docs/releases/v2.1.3.md)

### v2.2.0-beta.6 — V2.2 Beta 6 (Earlier unpublished candidate)

The final beta added named openings, tracked humidity after opening a window, and brought both V2 layouts to revision 65. [Beta 6 notes and card compatibility](docs/releases/v2.2.0-beta.6.md)

### v2.2.0-beta.5 — V2.2 Beta 5 (Earlier unpublished candidate)

Ventilation settings show room coverage and keep advanced choices when you save. Room details can show several named windows and exterior doors. When Home Assistant reports an opening is open, HI can suggest closing it if venting would move the room away from target. [Beta notes and card compatibility](docs/releases/v2.2.0-beta.5.md)

### v2.2.0-beta.4 — V2.2 Beta 4 (Earlier unpublished candidate)

Mobile and Tablet name the rooms under the guidance logo. The Whole house table shows what venting could do in each room. Tap a room name to see which reading is holding up the comparison. The full guidance panel on all three cards leads with the room’s warming and cooling conclusion.
[Beta notes and card compatibility](docs/releases/v2.2.0-beta.4.md)

### v2.2.0-beta.3 — V2.2 Beta 3 (Earlier unpublished candidate)

Window advice compares your rooms with the outdoor air and explains when
opening windows may help. Tap the centred logo for the indoor target and
24-hour temperature and humidity graphs. Hold the logo to pause or resume advice
on Mobile, Tablet and the mini-card. An active alert keeps the logo red. Mobile
and Tablet use **revision 48**. Their shaded target graph opens in a phone-safe dialog. The mini-card retains its own palette.
[Beta notes and card compatibility](docs/releases/v2.2.0-beta.3.md)

### v2.2.0-beta.2 — Earlier unpublished candidate

Beta 2 added shared pause, alert-specific advice and the ventilation mini-card. [Beta 2 notes](docs/releases/v2.2.0-beta.2.md)

### v2.2.0-beta.1 — Earlier unpublished candidate

Beta 1 introduced optional outdoor moisture guidance and revision-34 Mobile and Tablet cards. [Beta 1 notes](docs/releases/v2.2.0-beta.1.md)

### v2.1.3-rc.1 (Earlier unpublished candidate)

Mobile and Tablet keep summary dialogs open during telemetry updates, label their
opening snapshots and preserve the selected history range. History colours distinguish
operating modes. AQ chips show units, retain configured missing readings and colour
complete averages using HI display bands. Each monitor’s VOC index appears on its
own display-only chip. Existing VOC concentration mappings keep their ppb or ppm
units. Risk and reason displays follow the availability of their source.

Both layouts now use revision 26. For installations with both VOC types, open the AQ badge to choose which readings appear on your cards. After upgrading, refresh the mappings, export
each layout you use and replace saved cards at revision 25 or earlier.
[RC compatibility and upgrade](docs/releases/v2.1.3-rc.1.md)

### v2.1.3-beta.1 (Earlier unpublished candidate)

V2 Mobile and Tablet show recorded modes in distinct colours, label AQ measurements
with their units and keep configured unavailable readings visible. Risk and reason
displays check their source first. Summary dialogs capture the opening values and
keep your place in history as telemetry changes. The revision footer uses less space.

**VOC index (display only)** adds an optional labelled reading for each provider.
Existing VOC mappings continue to use ppb/ppm. The AQ colour follow-up advances
both layouts from revision 17 to 18. Fresh exports colour complete measurements
using HI display bands and label concentration chips **VOC**. [Compatibility and downgrade](docs/releases/v2.1.3-beta.1.md)

<a id="v212-stable-source-preparation"></a>

<a id="v212-current-stable"></a>

### v2.1.2 (Previous Stable)

**v2.1.2** was published 8 November 2026.

![Humidity Intelligence v2.1.2 — Home Assistant 2026.11 Harmonization](assets/release_banner/v2.1.2_release.png)

**Home Assistant 2026.11 Harmonization** brings smaller Marketplace downloads,
consistent air-quality units, complete-evidence CO clearance and clearer update
status. It also corrects optional generated-card references so unconfigured sources
cannot bind unrelated legacy entities. Both V2 layouts advance to **revision 16**;
refresh/export and replace complete saved cards, including beta.1 revision-14 cards.
[Validation and upgrade details](docs/releases/v2.1.2.md) distinguish the changed
package from earlier installer and Stable-instance evidence.
[Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.2).

Thanks to [@Slaybcn](https://github.com/Slaybcn) for the report and logs, and
[@Thorsten1982](https://github.com/Thorsten1982) for confirming the Marketplace
installation problem in [#145](https://github.com/senyo888/humidity-intelligence/issues/145).

<a id="v211-stable-source-preparation"></a>

<a id="v211-current-stable"></a>

### v2.1.1 (Previous Stable)

**Previous Stable: v2.1.1** — published 24 October 2026.

![Humidity Intelligence v2.1.1 — single-level cards and clearer update status](assets/release_banner/v2.1.1_release.png)

Single-level exports and self-check counts follow saved Options. Configured-unavailable
inputs and genuine mapping failures remain visible.

- HACS update evidence stays separate from UI compatibility and loaded-code identity.
  Outputs text/percentages and issue-summary privacy filtering are hardened.
- Calculated trends use each minute's latest reading. Weighting can change slope-based
  decisions; lane priority and CO protection remain.
- Revision **13**, schema/generator **1** remain compatible with beta.4/RC.1 cards.
  Older cards need fresh exports and complete replacement. Install the full package
  and restart; no configuration/entity migration. Restart clears Stability history.

Final source preserves RC.1 runtime and cards; manifest/guidance give a new package
identity. [Complete notes](docs/releases/v2.1.1.md) cover
[#129](https://github.com/senyo888/humidity-intelligence/issues/129), validation and
[upgrade/rollback](docs/release-governance.md#v211-stable-source-preparation).
[Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.1) ·
24 October 2026. HACS refresh and loaded package identity remain separate checks.

### v2.1.2-beta.1 (Beta prerelease)

Published 7 November 2026 as an opt-in prerelease: Marketplace ZIP delivery,
canonical AQ units, complete-evidence CO clearance and revision-14 cards.
[Release notes](docs/releases/v2.1.2-beta.1.md) retain the native Marketplace fresh
install and manually seeded v2.1.1 upgrade results, exact beta identity and
[validation limits](docs/releases/v2.1.2-beta.1.md#validation-and-limits).

<a id="v210-current-published-stable"></a>

### v2.1.0 — Stability Score (published 12 October 2026)

![Humidity Intelligence V2.1 Stability Score release header](assets/release_banner/v2.1_release.png)

V2.1 introduces **Stability Score**, its evidence and deduction breakdown, recorded
history and hold-to-disable presentation. It adds clearer badge explanations,
optional output monitoring, reusable monitoring meanings and a compact Current Air
Control row. See the [V2.1 overview](#v21--stability-score) and
[complete change history](CHANGELOG.md#v210--published-stable-2026-10-12).

- [Published on 12 October 2026](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.0)
  as a non-prerelease GitHub Release from the reviewed `v2.1.0` tag.
- Uses a rolling 72-hour window, explicit evidence coverage and safety ceilings.
  Recent movement compares actual scores within 60 minutes; LED colour shows the
  latest change. Improving scores can coexist with poor current conditions.
- Sets built-in autumn humidity targets to **50–60%**, with humidity danger at
  **64%**. Other seasons, custom derivation, lane ordering and CO precedence remain.
- Includes the RC review corrections for recovery without routine AQ, event-loop
  Diagnostics publication, Drift snapshots, monitoring setup and display-preference
  errors. Loading or unavailable preferences keep the backend-rendered badge visible.
- Retains touch/keyboard detail controls and hold-to-disable. Both V2 layouts use
  **revision 9**, stamp schema/generator 1 and Stability schema 3/formula 4.
- Requires no V2 configuration or entity migration. Install the complete package and
  restart Home Assistant; restart/reload clears in-memory Stability history. Run
  `refresh_ui`, export with `view_cards` or `dump_cards`, and replace the complete
  YAML in older V2 cards, plus V1 Mobile for its Drift correction. Refresh the client.
  Existing v2.1.0-rc.1 revision-9 cards remain compatible; final version metadata does not
  make them stale.
- Preserves the reviewed runtime and generated-card bytes from v2.1.0-rc.1. The final package
  has its own manifest identity; v2.1.0-rc.1 installation evidence is recorded separately
  from final-package registration. Publication does not establish that an existing
  Home Assistant installation has loaded the final package.

<a id="v211-rc1-current-unpublished-candidate"></a>

### v2.1.1-rc.1 (Earlier unpublished candidate)

Consolidated the dashboard and hardening fixes, then corrected self-check Options
counts. [PR #132](https://github.com/senyo888/humidity-intelligence/pull/132) merged
the RC into develop with revision 13 unchanged. See [RC history](CHANGELOG.md#v211-rc1--earlier-unpublished-candidate).

<a id="v211-beta4-current-unpublished-candidate"></a>

### v2.1.1-beta.4 (Earlier unpublished candidate)

Introduced the quiet no-update footer and right-aligned **↑ Update available** cue,
retaining skipped, progress and unverified states. Both layouts advanced to revision
13 with schema/generator 1. Its package and saved-card replacement requirements remain
in the [historical candidate notes](CHANGELOG.md#unreleased--v211-beta4).

### v2.1.1-beta.3 (Earlier unpublished candidate)

Adds a separate **HACS update status** beside the existing UI revision LED.
Green still means **UI current**; the software label reports an update, no update,
a skipped release, progress or unverified information. Open the footer for both
version details and **View update** in Home Assistant.

- HACS is optional. HI reads its reported state without new network polling or
  automatic installation; downloaded and running code remain separate claims.
- Both V2 layouts advance to **revision 12**, superseding 1–11; stamp schema/generator
  1 remain. Install the complete package, restart, regenerate and replace saved cards.
- Retains the #129 single-level fix and beta.2 hardening. No configuration migration;
  restart resets Stability history. At that checkpoint, published Stable was v2.1.0.
- [Candidate notes](CHANGELOG.md#unreleased--v211-beta3) and the
  [footer state guide](docs/ui-revision-status.md#software-update-observation) describe
  the limits. Beta.2's optional Lab evidence does not validate this new package.

### v2.1.1-beta.2 (Earlier unpublished candidate)

Fixes [#129](https://github.com/senyo888/humidity-intelligence/issues/129): freshly
exported V2 Mobile and Tablet cards can verify their UI revision when only one level
is configured. Unconfigured-level humidity and temperature chips are omitted; configured sensors retain
their unavailable state and missing-mapping warnings.

- Both layouts use **revision 11**, superseding 1–10; schema/generator 1 remain.
  Native Outputs renders device text safely; issue-summary filtering is hardened.
- Calculated trends keep the latest reading per minute within one hour. Frequent
  readings can change slope values and slope-dependent decisions; lane priority remains.
- Restart after installation, then `refresh_ui`, export and replace saved V2 cards.
  Restart resets Stability history; no configuration migration. At that checkpoint, Stable was v2.1.0.
- [Candidate notes](CHANGELOG.md#unreleased--v211-beta2) include coverage limits;
  [optional Lab verification](docs/issue-129-verification.md) records four passing
  single-level cases on beta.2 and remains non-blocking.

### v2.1.1-beta.1 (Earlier unpublished candidate)

Introduced the [#129 single-level export fix](CHANGELOG.md#unreleased--v211-beta1)
with V2 revision 10. Its [optional Lab verification](docs/issue-129-verification.md)
retains four passing live cases and a stopped, incomplete soak for beta.1.
This candidate was not published as a beta or made available through HACS.

Earlier candidate entries retain their original preparation and validation scope.
References to the published Stable at those checkpoints are historical; see
[v2.2.0](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.2.0) for the current Stable release.

<a id="v2012-maintenance-candidate-not-published"></a>

<a id="v2012-previous-published-stable"></a>

### v2.0.12 (Earlier Published Stable)

![Humidity Intelligence v2.0.12 release header celebrating repository-level HACS inclusion](assets/release_banner/v2.0.12_release.png)

- [published on 9 September 2026](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.0.12)
  as a non-prerelease GitHub Release; available through the HACS default listing
- makes Manual override a complete ordinary-output handover with a clear reason:
  pending non-CO work is cancelled and existing outputs are left unchanged; CO
  emergency remains the sole ventilation exception
- evaluates time gates in Home Assistant local time, makes timer callbacks and
  countdown updates lifecycle-safe, and respects Home Assistant 2026.9 child-device
  Area inheritance for setup suggestions
- retains entity IDs, service names, lane priorities and native diagnostics schema 1;
  `v205_release_check` supports v2.0.12
- requires a full restart but no configuration/data migration or Manual-card re-export;
  generated-card bytes are unchanged in this release
- the observed beta.4-to-Stable update registered the exact final package after one
  completed restart. Historical beta validation used two; that is not a permanent
  installation requirement. Keep rollback copies outside `custom_components`

### v2.1.0-rc.1 (Earlier unpublished release candidate)

- Prepared the approved V2.1 public content and completed the review corrections,
  including adaptive Outputs validation, AQ recovery, Diagnostics publication,
  monitoring setup, Drift details and display-preference handling.
- Advanced both V2 layouts to revision 9, with schema/generator 1 retained. The exact
  revision-9 package completed Stable and Lab installation checks; advisory Lab
  observation remains separate from source promotion and publication.
- Remained unpublished. See [the complete RC.1 changes](CHANGELOG.md#unreleased--v210-rc1).

### v2.1.0-beta.12 (Earlier unpublished candidate)

V2.1 introduces **Stability Score**, its evidence and deduction breakdown, retained
score history and hold-to-disable presentation. It also adds badge explanations and
available history, optional output monitoring, reusable monitoring meanings,
configuration transaction fixes and a compact Current Air Control status row.
See the [V2.1 overview](#v21--stability-score) and [complete change history](CHANGELOG.md)
for the cumulative update. The latest beta.12 refinement:

- sets the built-in autumn humidity band to **50–60%**, retaining the **64%**
  danger threshold. Target-relative mould and humidifier behavior follow the new
  band; other seasons and custom targets remain unchanged
- shows recent score movement against an actual recorded reference within 60
  minutes. LED colour still shows the latest change; the halo describes the
  72-hour score. Improving scores can coexist with poor current humidity
- preserves scoring, evidence, history, touch/keyboard details and hold-to-disable behavior. Both V2 layouts
  advance to revision 7; stamp schema/generator 1 and Stability schema 3/formula 4 remain
- requires no configuration migration. For an authorized update, install the complete
  package, restart, then export and replace saved cards. Restart resets in-memory
  Stability history; rollback restores the package and saved cards separately
- [Complete beta.12 changes](CHANGELOG.md#v210-beta12--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; this source candidate does not claim deployment or publication


<a id="v2011--poetic-justice-current-published-stable"></a>

### v2.0.11 — Poetic Justice (Previous Published Stable)

![Humidity Intelligence v2.0.11 Poetic Justice release banner](assets/release_banner/v2.0.11_release.png)

[![Latest Release](https://img.shields.io/github/v/release/senyo888/Humidity-Intelligence?display_name=tag&sort=semver)](https://github.com/senyo888/Humidity-Intelligence/releases) [![Project Site](https://img.shields.io/badge/Project%20Site-GitHub%20Pages-5aa8d6)](https://senyo888.github.io/humidity-intelligence/) [![License](https://img.shields.io/github/license/senyo888/Humidity-Intelligence)](LICENSE) [![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/senyo888) [![Star Humidity Intelligence](https://img.shields.io/badge/Star%20%2F%20Support-Humidity%20Intelligence-2ea44f?logo=github&logoColor=white)](https://github.com/senyo888/humidity-intelligence)

- was published on 11 August 2026 as a non-prerelease GitHub Release and immutable tag
  from exact commit `0dd3e68ab9f35608641dc64efc4b2c4bfacb06ce`; it is the
  preceding published Stable release at the v2.0.12 preparation checkpoint
- is now available through the existing HACS default integration listing; the later
  HACS inclusion milestone does not alter the published v2.0.11 package bytes or tag
- restores the established centred Stability Score preview across generated V2
  Mobile, V2 Tablet, and both canonical gallery cards by keeping the name's
  button-card grid area as the quoted string `'n'`
- retains the fixed 82px circle, seven LEDs, and neutral-white six-second breathing
  preview when Stability diagnostics are absent; the card remains passive
  and does not calculate or influence a score
- treats an explicitly present but empty or malformed nested `stability_score`
  payload as `NO SCORE`, while preserving explicit collecting/unavailable states and
  existing completed-score colors
- extends the existing `v205_release_check` version-compatibility boundary through
  v2.0.11 without renaming the service or changing its runtime/device-read-only
  validation purpose
- preserves deterministic lane ordering, output behaviour, configuration and stored
  data, entity IDs/states, service names, and generated-card backend truth
- requires a full Home Assistant restart after installing the package because its
  manifest and release-check service code changed. Existing Manual cards require
  `refresh_ui`, a fresh `dump_cards` or `view_cards` export, complete YAML
  replacement, and a frontend refresh if cached
- requires no config-entry, entity-registry, stored-data, threshold, lane-order,
  service-name, or dashboard-registration migration

### v2.1.0-beta.11 (Earlier unpublished candidate)

- polishes Stability details: headline first, individual deductions, a total and one
  calculation; backend rounding, clamping and ceilings stay separate
- makes the existing score-history expander clearer, with recorded samples and
  honest gaps, partial coverage and unavailable states
- hold the badge to save a display-only preference for your account and HI entry;
  **Disabled** keeps a distinct aurora/LED appearance. Hold again restores it;
  touch/tap details, collection, scoring and control continue
- advances both V2 layouts to revision 6; schema/generator 1 and formula 4 remain.
  Install the complete package, restart, then export and replace saved cards;
  restart resets the in-memory baseline and history
- retains existing configuration, entities and services; rollback restores the prior
  complete package and matching card YAML
- [Complete beta.11 changes](CHANGELOG.md#v210-beta11--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; this candidate has no release tag or HACS publication

### v2.1.0-beta.10 (Earlier unpublished candidate)

Introduced formula 4, individual-first AQ evidence, an adjustment recovering over
six observed-clear hours, synchronized score/LED feedback and ten-minute score
history. Both V2 layouts used revision 5. Restart resets its in-memory baseline.
[Complete beta.10 changes](CHANGELOG.md#v210-beta10--earlier-unpublished-candidate).

### v2.1.0-beta.9 (Earlier unpublished candidate)

- repairs touch activation in V2 mobile/tablet HI-owned native buttons while
  preserving existing System/Manual actions and native Home Assistant controls
- restores revision verification after reconnect using fresh available Diagnostics
  evidence, including button-card's persistent state wrapper
- retains details/history navigation, manual dismissal and the two-minute inactivity
  contract; [interaction inventory and touch evidence](docs/ui-interactions.md)
- advances both V2 layouts to UI revision 4, generator contract 1; install the complete
  package, restart, then export and replace saved mobile/tablet Manual-card YAML
- retains beta.8 reusable monitoring meanings and guidance, backend control, entity
  primary states and Stability scoring; restart resets in-memory Stability history
- no configuration migration is required; rollback restores the preceding complete
  package and matching card YAML
- [Complete beta.9 changes](CHANGELOG.md#v210-beta9--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; source preparation does not establish live deployment or publication



### v2.1.0-beta.8 (Earlier unpublished candidate)

- reusable entry-local monitoring meanings pair a name with an existing HI
  classification and optional **What to do** guidance; source rules stay independent
- previews cover rename, reclassification and guarded deletion; changes remain
  staged until the main **Save changes** action
- missing meanings remain explicit monitoring gaps; built-in guidance and existing
  severity/icon behavior remain authoritative, with custom instructions shown alongside
- preserves beta.7 UI behavior, renderer revisions, control ownership and Stability
  scoring; existing settings require no manual migration
- install the complete package and restart; restart resets in-memory Stability
  history. Compatible adaptive cards receive the added backend text without re-export
- downgrade restores the earlier package, matching saved options and monitoring
  custody together; [configuration and recovery](docs/custom-monitoring-meanings.md)
- [Complete beta.8 changes](CHANGELOG.md#v210-beta8--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; candidate preparation does not establish deployment or publication

### v2.1.0-beta.7 (Earlier unpublished candidate)

- two-minute inactivity closing for HI-owned details and adaptive Outputs, with
  manual dismissal retained; [scope and legacy/native exceptions](docs/ui-inactivity.md)
- restrained V2 mobile/tablet depth and a compact bottom-left UI revision indicator;
  current, update, differing and unverified states reflect the declared UI contract
- corrects unavailable System/Manual and humidity displays, removes frontend comfort
  advice, and preserves configured native/adaptive Outputs alongside the UI footer
- maintains UI revisions independently of package versions, with release checks for
  revision updates; this package advances the layouts to revision 3 and generator contract 1
- preserves deterministic control, entity primary states, existing controls and
  accepted Stability behavior; no configuration or entity migration is required
- install the complete package and restart, then export and replace the full saved
  V2 Manual-card YAML; refresh cached clients if needed. Restart resets Stability history
- [Complete beta.7 changes](CHANGELOG.md#v210-beta7--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; package preparation does not establish installation or publication

### v2.1.0-beta.6 (Earlier unpublished candidate)

- clearer Outputs maintenance suggestions, neutral configured-rule names and source
  details; faults, unknown readings and incomplete monitoring remain explicit
- native settings use clearer labels and staged-save guidance; Keep editing returns
  to the sensor form being edited, while Save changes remains the final options save
- retains compact Outputs, accepted Stability, **Baseline** drift progress, badge
  summaries and histories; control logic, entity semantics and mappings are unchanged
- install the full package, restart Home Assistant and refresh frontend resources
  and saved cards; no migration is required. Restart resets Stability collection
- [Complete beta.6 changes](CHANGELOG.md#v210-beta6--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; earlier beta evidence does not establish beta.6 validation

### v2.1.0-beta.5 (Earlier unpublished candidate)

- compact Outputs summaries highlight conditions and monitoring gaps, with full
  evidence and existing native controls available in one on-demand window
- shared Outputs identity uses `mdi:hvac`; individual device icons remain specific
- retains accepted Stability, **Baseline** drift progress, badge summaries and histories
- control behavior, existing entity semantics and configured mappings are unchanged
- install the full package, restart Home Assistant and refresh frontend resources
  and saved cards; no migration is required. Restart resets Stability collection
- [Complete beta.5 changes](CHANGELOG.md#v210-beta5--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; previous beta observation does not establish beta.5 validation


### v2.1.0-beta.4 (Earlier unpublished candidate)

- adds opt-in, read-only output observation, structured diagnostic rules, identity
  recovery, context-only retirement and reviewed companion mapping import
- adds packaged adaptive Outputs and native fallback, with backend-owned attention,
  coverage and complete configured controls in fresh mobile/tablet exports
- retains beta.3's badge summaries, recorded histories, room colours, **Baseline**
  drift progress and accepted Stability; control and existing entity semantics remain
  unchanged
- install the full package and restart Home Assistant; restart begins a fresh
  in-memory Stability collection. Existing settings require no migration
- to enable the optional UI, register its resource, regenerate fresh exports and
  replace saved Manual cards. [Setup and rollback](docs/output-observation.md)
  explain companion migration and native fallback
- [Complete beta.4 changes](CHANGELOG.md#v210-beta4--earlier-unpublished-candidate). At that checkpoint, published Stable was v2.0.12; beta.3 soak evidence does not establish beta.4 validation



### v2.1.0-beta.3 (Earlier unpublished candidate)

- collects every change since beta.2 (`76285b0`): V2 badge summaries, compact
  Ready/Zone 1/Zone 2/AQ badges, clearer Stability details and friendly explanations
- adds 24-hour/seven-day risk and room timelines, mode/reason history and separate
  AQ charts; room colours match labelled legends across histories and ranges within
  the page session. Risk, availability, units and timestamps retain their meaning
- uses compact circular Close controls and transparent Back/Close navigation;
  includes the shared history renderer, deterministic embeds and packaging checks
- retains beta.2’s **Baseline · N%** drift progress and observational Stability;
  backend Python, entity semantics and control decisions are preserved
- upgrade from beta.2: install the complete candidate, run `refresh_ui`, create fresh
  exports with `dump_cards`/`view_cards`, replace saved V2 Manual cards and refresh
  the dashboard. This UI update preserves the running collection; Home Assistant
  loads the new manifest identity at its next full restart, which resets Stability
  collection. Earlier Python baselines require the cumulative package restart
- configuration and stored data carry forward. Refresh-loading work remains deferred.
  See [the changelog](CHANGELOG.md#v210-beta3--earlier-unpublished-candidate) for complete scope,
  validation coverage and source-specific Lab evidence



### v2.1.0-beta.2 (Local candidate; not published)

- adds backend-derived **Baseline · N%** progress to the seven-day drift badge while
  usable drift data is still being collected; missing or invalid coverage stays unknown
- opens a short explanation on tap, with **View history** opening native Home
  Assistant history for the same drift entity and **Close** dismissing details
- retains the observational Stability work introduced in beta.1; drift calculations,
  Stability scoring, control decisions and entity semantics are unchanged by this badge update
- requires refreshed exports (`refresh_ui`, then `dump_cards`/`view_cards`) and complete
  replacement of pasted Manual cards; no configuration or stored-data migration is required
- remains local and unpublished. An authorized package installation requires a full
  restart for the included Python changes; local validation does not establish deployment,
  release readiness or HACS availability


### v2.1.0-beta.1 (Unpublished candidate)

- adds the [accepted Stability Score](docs/stability-score-accepted-baseline.md):
  backend calculation, ten-minute sampling, evidence/caps, readable Diagnostics,
  compact badge, retained full-circle movement and Recent trend details
- restores the shared Diagnostics builder connection for live collection and scores;
  malformed/out-of-range display values now fail closed across all four card surfaces
- classifies isolated scenario tooling correctly in controller packaging and extends
  `v205_release_check` to v2.1.0 beta/rc/stable while retaining v2.0.5–v2.0.12 support;
  its existing name, schema, admin gate and runtime/device-read-only purpose remain
- preserves Manual handover, CO-first lane order, humidifier independence and existing
  entity IDs/native states; no configuration or stored-data migration is required
- requires full restart after an authorized installation, then `refresh_ui`, fresh
  `dump_cards`/`view_cards`, complete pasted-card replacement and frontend/cache
  refresh. Restart/reload resets history: 303 new valid samples are needed within the
  432-bucket window. Package and card rollback remain separate
- shows one collection LED per valid sample and opens whole-badge details in a native
  dialog with Close, snapshot labeling and Diagnostics fallback; see
  [testing and compatibility](docs/stability-testing.md).
  Local validation does not establish deployment, release readiness or HACS availability

<a id="v2010-previous-published-stable"></a>

### v2.0.10

![Humidity Intelligence v2.0.10 release banner](assets/release_banner/v2.0.10_release.png)

[![Latest Release](https://img.shields.io/github/v/release/senyo888/Humidity-Intelligence?display_name=tag&sort=semver)](https://github.com/senyo888/Humidity-Intelligence/releases) [![Project Site](https://img.shields.io/badge/Project%20Site-GitHub%20Pages-5aa8d6)](https://senyo888.github.io/humidity-intelligence/) [![License](https://img.shields.io/github/license/senyo888/Humidity-Intelligence)](LICENSE) [![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/senyo888) [![Star Humidity Intelligence](https://img.shields.io/badge/Star%20%2F%20Support-Humidity%20Intelligence-2ea44f?logo=github&logoColor=white)](https://github.com/senyo888/humidity-intelligence)

- was published on 2026-08-10 as a non-prerelease GitHub Release and tag from exact
  `main` commit `02b0f17291c7996aca793a8807a5830ede768013`; GitHub Releases and HACS
  remain the public release and installed-package records
- adds deterministic reconciliation for configured `humidifier`, `fan`, and `switch`
  humidifier outputs, including observed-state confirmation, bounded retry/fault
  handling, availability recovery, output isolation, and safe shared-output ownership
- adds the backward-compatible `hi.reason.v1` `display_reason` attribute and clearer
  backend-authored cause, action, demand, dispatch, observed-state, gate, alert, and
  degraded explanations while retaining technical state and `full_reason`
- moves the installable package into
  `custom_components/humidity_intelligence/`, removes HACS `content_in_root`, and keeps
  the installed component path unchanged
- places ventilation and humidifier chips on one horizontal Current Air Control row
  across V2 Mobile, V2 Tablet, and both canonical gallery templates: `On` and
  `Requested` are cyan; `Idle`, `Retrying`, `Stopping`, and `Isolated` amber; `Fault`
  and `Degraded` red; and `Unknown` grey
- preserves one deterministic ventilation decision per cycle, canonical lane order,
  thresholds, configuration schema, stored data, entity IDs/states, and service names;
  humidifier output reconciliation and explanatory/diagnostic attributes change
  intentionally
- closes a diagnostics privacy gap found during forward validation by replacing mapped
  runtime entity rows with aggregate availability counts and removing mapping keys
  from `dump_diagnostics`; runtime mappings and control behaviour are unchanged
- retains `create_dashboard` for call compatibility but changes it to a deterministic,
  admin-gated, no-write Manual-card guidance action. Callers relying on automatic
  dashboard creation or removal must use `refresh_ui` plus `dump_cards`/`view_cards`
  and the Home Assistant Manual-card workflow; existing dashboards and legacy IDs are
  retained
- requires a full Home Assistant restart after installing the Python package. Existing
  Manual cards also require `refresh_ui`, a fresh `dump_cards` or `view_cards` export,
  complete YAML replacement, and a frontend refresh if cached
- requires no config-entry, entity-registry, stored-data, threshold, lane-order, or
  service-name migration
- records advisory beta.7 soak evidence for exact campaign
  `P22C-20260808T073919Z-9162eca3`: 9/9 scheduled slots passed with identity verified
  and no failed or missed slots. Private Stable-instance diagnostics also passed for
  the installed beta.7 package; neither evidence class proves that the later stable
  package bytes were installed on that instance

### v2.0.9

- set integration metadata to stable `2.0.9` and aligned the release documentation;
  GitHub Releases and HACS remain the authoritative publication and installed-package
  records
- added the optional browser-local HI Support Bundle Inspector preflight so users
  can inspect supported diagnostics and copy a bounded advisory handoff before
  sharing; diagnostic contents are not uploaded, logged, analyzed remotely, or
  stored by the Inspector
- restricted `dump_diagnostics` and `v205_release_check` custom filenames to the
  exact lowercase `humidity_intelligence_*.json` namespace, preserving both defaults
- moved caller-selectable diagnostics and release-check reports from the config root
  into `<config>/humidity_intelligence/exports/`, without automatically migrating or
  deleting legacy root reports
- moved the fixed `humidity_intelligence_self_check.json` report into the same secure
  exports directory and all generated card YAML into
  `<config>/humidity_intelligence/ui/`; registered dashboards remain under
  `<config>/dashboards/<url_path>.yaml`
- added no-follow, descriptor-relative, same-directory atomic YAML writes, exact
  purge ownership, and entry-qualified filenames for multi-entry installations
- required an authenticated admin user context for every external `dump_diagnostics`,
  `self_check`, `v205_release_check`, `dump_cards`, and `view_cards` call; contextless
  background callers and non-admin users are rejected before work begins, while
  trusted HI setup/options/release-test generation uses the internal exporter and
  startup refresh remains cache-only
- required an authenticated admin user context for every external `flash_lights`,
  `create_local_backup`, and `list_saved_versions` call; non-admin and contextless
  callers are rejected before light, snapshot, or inventory work, while
  `list_saved_versions` remains read-only and engine-owned visual alerts use a
  separate trusted helper after deterministic lane selection
- extended the backward-compatible `v205_release_check` manifest contract through
  the v2.0.9 beta/rc/stable line
- privacy-filtered local issue-triage body summaries before report escaping, removing
  private HA endpoints, credentials, device IDs, local paths, and entity IDs
- admin-gated targeted and all-entry `pause_control` / `resume_control` calls plus
  explicit dashboard creation and generated-file/dashboard purge
- made purge target truth blocking and exact before deletion, with unsafe filesystem
  candidates rejected and partial file/dashboard failures reported
- escaped dynamic HTML in the retained V1 Mobile source/gallery templates and
  deprecated that layout for new dashboards while preserving it through v2.0.9;
  planned removal remains a separate v2.1 proposal
- migration impact: no stored-data migration. Report consumers must move from
  `<config>/<filename>` to `<config>/humidity_intelligence/exports/<filename>`;
  card consumers must move to `<config>/humidity_intelligence/ui/<filename>`. Legacy
  root JSON/YAML remains untouched with no dual-write, copy, symlink, move, or
  automatic deletion. Verify fresh owned-directory output before switching consumers.
  Callers using another custom report filename must rename it. Contextless background
  automations/scripts can no longer invoke the external writer, `flash_lights`,
  `create_local_backup`, or `list_saved_versions` services; use an authenticated
  admin UI or API call. Runtime visual-alert continuity is unchanged because the
  engine uses its trusted internal helper. Any future automated trusted route
  requires separate design approval
- runtime/UI impact: entity semantics, deterministic lane ordering, and output
  selection are unchanged. Generated-card logic and rendered backend-truth semantics
  are unchanged, while export paths and multi-entry filename qualification change.
  V1 users must re-export and re-copy their card to receive the escaped template
- restart impact: fully restart Home Assistant after installing updated package code;
  a config-entry reload alone is insufficient
- recorded advisory HA Lab evidence for package commit `c54e9e1`: full-package backup
  and source/remote hash verification passed, the maintainer completed the restart,
  post-restart diagnostics/service/runtime checks passed, and approved single-entry
  admin write smoke produced valid owned-directory JSON/YAML with expected
  permissions and post-write continuity
- HA Lab did not live-test non-admin rejection, multi-entry naming, purge removal,
  concurrent/fault-injected writes, legacy-root retention, or rendered Lovelace UI;
  those boundaries remain covered by local tests or require separate live evidence

Release details for v2.0.1 through v2.0.8, including legacy migration notes, are maintained in [CHANGELOG.md](CHANGELOG.md).

</details>

---

<p align="center">
  <sub>Explore our other projects</sub><br>
  <a href="https://senyo888.github.io/thermal-intelligence/">
    <img src="assets/site/thermal-intelligence-logo-96.png" alt="" width="48" height="48"><br>
    <strong>Thermal Intelligence →</strong>
  </a>
</p>
