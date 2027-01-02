![Humidity Intelligence changelog header](assets/change-log.png)

# Changelog

All notable changes to Humidity Intelligence will be documented in this file.

This project follows a practical changelog format for Home Assistant and HACS users. Add new entries under a fresh `Unreleased` section before publishing a future release.

## v2.3.1 — Stable

### Talking with HI

- Ask signed-in Assist to explain the Reason field or compare fan reports with HI’s last request. Fan reports cannot confirm physical airflow.
- Prevent duplicate house humidity samples in the seven-day mean and keep danger sensors updating regardless of startup order.
- Resume a saved CO emergency after restart. Clearance requires fresh qualifying changes from every source and a new two-minute hold. [CO protection and limits](docs/releases/v2.3.1.md#co-protection)

- Accept the final `2.3.1` version in the controller package builder and the admin-only `v205_release_check`. Both packages still require `helpers/evidence_request.py`.
- Retain RC.1 control behaviour and revision 77 on Mobile and Tablet. Keep revision 77 layouts from the published RC.1. Replace complete layouts through revision 76, including v2.3.0 revision 74.
- [Changes since v2.3.0, upgrade and rollback](docs/releases/v2.3.1.md) cover signed-in Assist, CO protection, reported fan modes, the seven-day humidity mean and danger sensors.

## v2.3.1-rc.1 — Talking with HI (prerelease, 2027-01-01)

[Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.3.1-rc.1)

- Prevent repeated house humidity reports from skewing the seven-day mean when HI recalculates drift or checks the controls.
- Fix a startup race that could leave the humidity, mould and condensation danger sensors showing old readings.
- Accept RC.1 in the controller package builder and the admin-only `v205_release_check`. Both package formats still require `helpers/evidence_request.py`.
- Retry a continuing fixed-speed request on the next normal evaluation if a fan reports Off after running at a different speed. Repeated Off reports do not reset the retry limit.
- Recheck current evidence and permissions when signed-in Assist repeats a structured follow-up in the same turn. An ambiguous subject still needs clarification.
- Resume a saved CO emergency after reload or restart. Require new qualifying changes from every configured source and a full two-minute hold. No settings migration is required.
- Request fixed speed even when a fan in Auto retains the target percentage. Mobile and Tablet revision 77 show Auto in Outputs. Refresh mappings and replace complete layouts through revision 76, including v2.3.0 revision 74. [Upgrade and rollback](docs/releases/v2.3.1-rc.1.md)

## v2.3.1-beta.1 — Talking with HI (unpublished)

- Let compatible Assist and MCP clients request the evidence behind an answer using the existing read-only tools. Older calls remain available.
- In signed-in Assist, distinguish a check-in or a question about the current Reason field from dashboard help. After an overview or a current Reason answer, [“Please explain”](docs/assist-answers.md#asking-for-an-explanation) rechecks the decision and explains it in context.
- In signed-in Assist, [compare each fan’s report](docs/assist-answers.md#fan-reports) with HI’s last selected target. A difference can prompt one recheck without operating equipment.
- Identify the reading that prevents an airing comparison when HI can verify it. Keep independently qualified room advice scoped to the shared room, with precautions and coverage limits.
- Answer HI alert questions from the last completed decision. Missing alert evidence stays unknown.
- Filter interleaved retries in the optional Zigbee2MQTT listener. Update the [separate listener](docs/ventilation-guidance.md#optional-verified-reports-for-zigbee2mqtt) to use this fix.
- Require a recent change from every CO source throughout the two-minute clearance hold. Repeated low values cannot extend the four-minute limit. A steady low can leave protection active indefinitely.
- Recheck returning ventilation outputs during CO protection. Bound repeated ordinary requests and reconcile shared AQ outputs when a provider returns or a run window ends.
- During humidity danger, allow one extra check per fan while its speed target stays the same. The fan must first report the target, then a lower speed above zero for at least five seconds. Ordinary control limits still apply.
- Separate assumed and restored states from reported operation. An assumed-only humidifier cannot confirm Off for a new turn-on request.
- Check only dashboard resources already loaded by Home Assistant. Setup, Options and diagnostic checks no longer trigger migration of legacy Lovelace resources.
- Added ventilation and humidifier categories for discovery. Home Assistant uses the standard icon for logo requests. Cards retain the original high-resolution artwork.
- The release check and controller package builder recognise this beta. Refresh mappings and replace Mobile and Tablet cards with revision 76. [Compatibility and rollback](docs/releases/v2.3.1-beta.1.md)

## v2.3.0 — Stable (2026-12-20)

[Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.3.0) · [Join the HI MCP discussion](https://github.com/senyo888/humidity-intelligence/discussions/181)

### HI MCP

- Ask about Stability Score, air control, ventilation, humidification, output monitoring and the dashboard. Signed-in Assist, authenticated MCP and approved household clients each have their own opt-in. Read-only explanations leave equipment control with HI.
- In the same Assist conversation, ask “Please explain” to revisit a result. HI rechecks the evidence and your access. MCP and household clients send the complete question each time.
- Room names start private. The settings screen explains that window advice and mould and condensation risk summaries can name several rooms shared with that route.
- Keep recorded CO warnings and maintenance notices in answers. Flag incomplete coverage without losing verified room warnings. Repeated follow-ups keep the same room within a turn.
- The humidification tool now reports demand as `not_established` when an enabled lane has no mapped outputs. Clients should show that HI could not assess demand. An assessed lane with no demand still reports `inactive`.
- HI asks for clarification when a warning’s timing is unclear. It cannot verify an earlier warning from a screenshot.
- Protect existing trend sensor pairings during room edits. Saving answer settings alone leaves environmental control running.
- Preserve independent CO indications and show the selected AQ mode on both layouts. The Stability Score dialog states its warning once before the movement and calculation.
- The release check and controller package builder now accept 2.3.0. Control priorities and answer permissions remain unchanged from RC.2.
- Requires Home Assistant 2026.12.2 or newer. Run `humidity_intelligence.refresh_ui` before exporting. Replace Mobile and Tablet layouts through revision 73, including RC.2, with full revision 74 exports. [Upgrade and rollback](docs/releases/v2.3.0.md)

## v2.3.0-rc.2 (earlier unpublished candidate)

- In signed-in Assist, “Please explain” and “Please explain your reason” now refer to the preceding HI answer. HI rechecks the current evidence and access for the same subject, including a named room or zone. [Follow-up examples](docs/assist-answers.md#asking-for-an-explanation)
- Asking for current window advice returns guidance. Follow up with “What is the explanation?” for the reason. HI distinguishes its air quality decision from help with the measurement row.
- Output advice and maintenance questions use the monitoring report. With permission to read Output Status, signed-in Assist can distinguish filter, refill, cleaning and battery notices and explain the suggested checks. Card update questions explain the revision indicator.
- First setup now offers a way back from Air Quality when no level has a suitable sensor. You can also return to Sensors from Temperature change settings without losing your last confirmed trend choice. HI asks you to reselect provided trend sensors after a temperature sensor change. Setup and Options require confirmation before moving a trend sensor to another source. First setup also flags settings left without a matching level. Existing installations need no migration.
- Mobile and Tablet retain revision 71. [Upgrade and rollback](docs/releases/v2.3.0-rc.2.md)

## v2.3.0-rc.1 (earlier unpublished candidate)

### HI MCP

Six optional read-only tools explain Stability Score, air control, ventilation, humidification, output monitoring and the dashboard. Connect [Assist](docs/assist-answers.md), an [authenticated MCP client](docs/mcp-answers.md) or an [approved household device](docs/household-answers.md) separately. Access is off by default. The candidate requires Home Assistant 2026.12.2 or newer.

### Changes since Beta 23

- Keep signed-in Assist follow-ups about a single room scoped to that room. Clarify ambiguous group references and recheck access, warnings and freshness before answering.
- Report partial coverage with the affected airing advice. Include unnamed rooms in list totals without revealing their identities.
- Retain Mobile and Tablet revision 71. [Upgrade and rollback](docs/releases/v2.3.0-rc.1.md)

### Testing and documentation

- Restore the offline Stability Score demo, including playback, calculation access and focus after dismissal.
- Verify that Home Assistant can serve both packaged brand images locally. The integration images and equipment behaviour are unchanged.

## v2.3.0-beta.23 (unpublished)

- Check fresh guidance and access when a resident names a room after asking which rooms could benefit from airing. Keep a filtered list scoped and surface intervening holds or warnings.
- Answer direct fan counts from permitted reports. Explain tap and hold follow-ups on the ventilation logo without reading room data.
- Keep Mobile and Tablet revision 71. [Upgrade and rollback](docs/releases/v2.3.0-beta.23.md)

## v2.3.0-beta.22 (unpublished)

- Answer more everyday questions about humidification, reporting counts, fan reports and control. Explain chip rows, HI’s purpose and what a second gesture on the same logo does.
- Follow the same registered Output Status sensor across an ID or label edit. Recheck access on each read and discard answers queued before the edit.
- Keep Mobile and Tablet revision 71. [Upgrade and rollback](docs/releases/v2.3.0-beta.22.md)

## v2.3.0-beta.21 (unpublished)

- Keep Output Status subscribed when its entity ID changes. Preserve unavailable readings and normal cleanup on disable or removal. Equipment control and monitoring permissions are unchanged.
- Cover repeated ID changes with the production sensor, native storage and a Home Assistant entity platform. Check diagnostic serialization, configuration saves and clean interpreter shutdown in CI.
- Keep Mobile and Tablet revision 71. Replace any saved card that still uses an old entity ID. [Upgrade and rollback](docs/releases/v2.3.0-beta.21.md).

## v2.3.0-beta.20 (unpublished)

- Use entry-specific sources for Current Air Control alert state, context and humidity differences. Read current values directly and ignore identifiers reused by unrelated entities.
- Keep the selected response first in Current Air Control. Show a separate amber warning when a configured alert coexists with another response. Keep CO emergency and selected alert emphasis.
- Advance Mobile and Tablet to revision 71. Refresh and replace saved cards to use the change. Dashboard help covers revisions 68 through 71. The standalone ventilation card is unchanged.
- Check the final alert context binding before advertising a layout. Show unknown control status while waiting for an automatic decision, reject unsupported modes and guard CO indication against a reused switch ID.
- Recognise warning labels that contain a room. Route current warning questions through the existing control explanation.
- Keep the six read-only answers, access rules, thresholds and control priorities. [Upgrade and rollback](docs/releases/v2.3.0-beta.20.md).

## v2.3.0-beta.19 (unpublished)

- Distinguish a house check-in, readiness, alert verification and demand during an automatic hold. Include permitted house readings when available.
- Let Assist rephrase an unassessed zone or air quality check while keeping the hold notice. Explain why air movement alone cannot confirm drying.
- Keep six read-only tools, evidence permissions, control priorities and revision 68 cards.

## v2.3.0-beta.18 (unpublished)

- Group current mould and condensation findings across shared rooms. Ask for more detail or check what selected equipment can do. Preserve warnings, holds and limits on available evidence.
- Use the controller’s full-precision risk assessment for verified input pairs. Near a threshold this can change risk labels and future Stability Score inputs. Check external automations that use these readings.
- Keep six read-only tools, existing access rules, control priorities and revision 68 cards.

## v2.3.0-beta.17 (unpublished)

- Answer the specific control question when HI selected ventilation but could not match a moisture alert to equipment. Describe the missing boost once.
- Keep every recorded moisture warning on consecutive Assist turns. Restore the full explanation when the evidence changes.
- Retain all six read-only tools, access rules, control behaviour and revision 68 cards.

## v2.3.0-beta.16 (unpublished)

- Answer more ways of asking how many valid samples the Stability Score still needs. Check the published counts each time.
- Lead with the requested zone, Ready, notification, air quality or alert result. Distinguish a skipped demand check from a decision to leave a zone unselected.
- Let a compatible conversation agent phrase a focused answer around the current moisture warning. Keep the full response for CO, control faults and holds.
- Keep all six tools, existing permissions and revision 68 cards.

## v2.3.0-beta.15 (unpublished)

- Let a resident correct the room in a mould or condensation question in Assist. After a failed room match, retain only the risk topic and require a fresh room check.
- Use the completed control decision when asked whether HI is Ready or showing an alert. Keep any gaps in alert evidence explicit.
- Use the published window comparison for direct questions about what would need to change before airing a room. Retain warnings and holds.
- Keep the six tools, sharing options and revision 68 layouts unchanged.

## v2.3.0-beta.14 (unpublished)

- Report house humidity, target position, mould and condensation risk and signed seven-day drift through the existing read-only tools. A normal check-in can include these readings.
- Explain individual risk in approved rooms using the controller’s room measurements and risk assessment. Check the current room grant, source identities and reading age on each question.
- Retain zone numbers, alert types, evaluated responses and visual alert requests. State when demand, notification delivery or physical operation is unconfirmed.
- Add the environmental reader to the package. Mobile and Tablet remain at revision 68.

## v2.3.0-beta.13 (unpublished)

- Allow window comparisons during a verified away hold after checking for moisture risks. Keep the automatic equipment decision, pauses, CO priority and sharing choices intact.
- Recheck the completed decision and its expiry when showing or sharing advice. Missing or uncertain presence evidence keeps the hold.
- Accept the new package version. Mobile and Tablet retain revision 68.

## v2.3.0-beta.12 (unpublished)

- Assist can lead with the requested number when all mapped outputs have reported. Setup and maintenance notices stay visible. Incomplete readings, faults, safety issues and pending checks keep the full protected answer.
- A follow-up on unavailable window advice explains what evidence is needed. Whole-house limitations remain explicit.
- The package builder and admin release check accept the new candidate. Mobile and Tablet remain at revision 68.

## v2.3.0-beta.11 (unpublished)

- Ask about a shared room’s humidity relative to target or whether airing could help. Room questions and selected card requests use the same current HI comparison. Spelling corrections retain room numbers and qualifiers.
- Assist recognises more ways to ask for score progress and output counts. Reporting counts stay distinct from setup notices and equipment operation. A follow-up about the other room needs a verified pair and a prior choice.
- The additional exact candidate version is accepted by the package builder and admin release check. Keep revision 68 cards. Existing room-sharing choices remain in effect.

## v2.3.0-beta.10 (unpublished)

- Short topic replies and common spelling slips can start a new HI question. A general check-in asks about the latest control decision. Signed-in Assist can give the verified displayed score or sample progress and allow natural wording for routine check-ins, progress and first baselines.
- Signed-in Assist keeps room-choice replies on window advice while a moisture alert takes priority. Fan follow-ups distinguish the meaning of an alert from the conditions for reassessment.
- Monitoring notices, missing context, pending reports and coverage gaps require exact delivery, including on the first question.
- All six signed-in tools set a delivery mode even when no facts can be shared. Compatible clients can bypass generation on protected replies with an optional helper. [Client integration and rollback](docs/releases/v2.3.0-beta.10.md)

## v2.3.0-beta.9 (unpublished)

- Signed-in Assist can clarify two separate single-room recommendations by reason, answer for either or both and recheck them across routine updates. Permission checks, alert priority and room sharing still apply.
- Moisture alert follow-ups explain the next check. Conditions answers ask clients to retain the need for a fresh comparison. [Upgrade and rollback](docs/releases/v2.3.0-beta.9.md)

## v2.3.0-beta.8 (unpublished)

- Signed-in Assist can recheck a topic after temporary missing evidence or score collection. All live reads still require current permission and a fresh result.
- Counted groups can survive routine updates when the same rooms, sharing choices, advice and cautions still match. Mixed window summaries distinguish the affected rooms by reason.
- Follow-ups explain control decisions, humidification demand and reporting limits. The six read-only tools, saved cards, configuration and control behaviour stay compatible. [Upgrade and rollback](docs/releases/v2.3.0-beta.8.md)

## v2.3.0-beta.7 (unpublished)

- All six signed-in Assist tools can return structured evidence and a fallback. Ordinary explanations can vary with the question. Preserve mandatory cautions, holds, alerts, uncertainties and refusals.
- Window advice distinguishes the reasons for different room results. Assist can follow a short conversation and checks the evidence and permissions again each time. MCP and local clients can request a room comparison. Room names require a separate choice per route.
- No control, sensor, equipment, saved card or minimum Core change. The package builder and admin release check recognise this candidate. [Compatibility and rollback](docs/releases/v2.3.0-beta.7.md)

## v2.3.0-beta.6 (unpublished)

- Window answers explain when outdoor readings lack whole-house confirmation. Missing, stale and other reading limitations remain visible alongside that gap. Alerts, holds and access checks retain priority.
- Assist, the household interface and dashboard explanations use the same published evidence. The native MCP result can include the optional outdoor confirmation gap. No change to control, configuration, permissions or saved cards.
- The admin release check and package builder recognise Beta 6. [Upgrade and rollback](docs/releases/v2.3.0-beta.6.md)

## v2.3.0-beta.5 (unpublished)

- Added [signed-in Assist answers](docs/assist-answers.md) for six read-only HI questions. Choose an agent in HI and add the provider to its tools. Agents can process and retain answers in the cloud. This opt-in is independent of MCP and shared devices.
- Each request checks the active login, conversation and agent. Live answers also check source permissions. A stale settings form cannot restore withdrawn access. The last withdrawal leaves an empty provider so other selected tools remain available.
- More ways to ask about window advice, extractor fans, Stability, humidification and equipment reporting reach the recorded evidence. Asking about a control cannot operate it.
- The admin release check recognises Beta 5. The controller package requires both Assist modules. Saved revision 68 cards remain compatible. [Upgrade and rollback](docs/releases/v2.3.0-beta.5.md)

## v2.3.0-beta.4 (unpublished)

- Questions such as “Should we open the windows?”, “Did the score drop?” and “Are my devices reporting?” now request HI’s published result. Current answers retain warnings, missing evidence and permission checks. Card definitions remain available separately.
- The optional Python client can discard one interrupted display response within its original deadline. A lost connection still requires approval. The companion is distributed separately from HI.
- The admin release check and package builder accept Beta 4. Saved revision 68 cards remain compatible. [Upgrade and rollback](docs/releases/v2.3.0-beta.4.md)

## v2.3.0-beta.3 (unpublished)

- Added [local household answers](docs/household-answers.md) for an enrolled device without a personal login or a direct resident session with permission checks. Access starts off and requires a compatible local adapter. Sharing an explanation grants no access to underlying entities or equipment controls.
- Window advice distinguishes temperature holds, moisture direction and uncertainty. Queued answers expire and are checked again before delivery.
- The package builder requires all six tools. The admin release check recognises Beta 3. Home Assistant 2026.12.2 and revision 68 remain the compatibility baseline. [Upgrade and rollback](docs/releases/v2.3.0-beta.3.md)

- Added [Explain the HI dashboard](docs/mcp-answers.md#explain-the-hi-dashboard) for revision 68 Mobile and Tablet and the standalone ventilation card. A selected conversation agent can provide general help. Live follow-ups use the corresponding household or authenticated MCP evidence checks. No card export or control behaviour changed.

## v2.3.0-beta.2 (Earlier unpublished candidate)

- A second opt-in lets the five read-only HI answers share Home Assistant’s MCP Server. The server’s API selection, administrator requirement and other tools stay under Home Assistant control. Both options default to off. Beta 1 settings retain their original scope.
- HI checks the server selection and user at discovery and call time. A local discovery error withdraws the HI tools. An edit limited to these permissions leaves control and score collection running.
- Core 2026.12.2 remains the minimum. The package builder and admin release check recognise Beta 2. Mobile and Tablet revision 68 remain compatible. [Update and rollback](docs/releases/v2.3.0-beta.2.md)

## Earlier unpublished candidate — v2.3.0-beta.1

- Mobile and Tablet revision 68 add clearer score warnings, recorded durations, a calculation heading, a fixed Close control, a separately scrolling details area and focus recovery. The scoring formula is unchanged.
- Five opt-in read-only answers use Home Assistant’s MCP Server. They cover the Stability Score, Air Control, humidification, output monitoring and Ventilation Guidance. Missing evidence and access limitations remain explicit.
- Core 2026.12.2 is the minimum for this candidate. The admin release check and package builder recognise this exact beta. [Update and rollback](docs/releases/v2.3.0-beta.1.md)

## v2.2.0 — Published Stable (2026-12-06)

- Optional room and whole-house guidance compares indoor and outdoor air for window and exterior-door advice, alongside HI’s automated equipment response. The indoor target graph, guidance history and standalone card use the same room evidence.
- Stable uses the final RC1 card exports. Mobile and Tablet retain revision 66, stamp schema 1 and generator contract 1. Existing settings carry forward. [Upgrade and rollback](docs/releases/v2.2.0.md#updating-and-rollback)
- The admin release check and controller package builder recognise the final version and the same required guidance files as RC1.

## v2.2.0-rc.1 (earlier unpublished release candidate)

- Combined rooms now accept a complete mean when a template reports its sensor count as text. An incomplete helper or a mismatched count still withholds the full-room average.
- HI reports a saved backup separately from any cleanup warning. Guidance retries temporary observer and MQTT failures, checks opening positions before naming the first window and counts only the rooms affected by a temperature hold. The controller packager and admin release check now recognise the RC1 version.
- Mobile and Tablet advance to revision 66 with stamp schema 1 and generator contract 1. Re-export all three guidance cards for dialog inactivity, disconnect handling, pause feedback and prompt withdrawal when the active alert changes. [Updating and rollback](docs/releases/v2.2.0-rc.1.md#updating-and-rollback)

## v2.2.0-beta.6 — V2.2 Beta 6 (earlier unpublished candidate)

- Revision 65 keeps badge names, guidance and control labels readable on the dark HI card in both Home Assistant themes.
- The four top-row summaries show the active humidity target, explain the condensation and mould estimates, and express seven-day drift in percentage points. The full and graph-only guidance panels have centred close icons.
- Revision 64 names the open window or exterior door in the closing headline. The next line gives the reason. Long names and reasons support manual scrolling. The compact card is named **HI Ventilation Guidance**. Its logo opens the graph and its body opens the full guidance panel.
- Revision 63 puts the opening action first beneath an active moisture alert. An open window or exterior door shows a reminder to recheck humidity before closing it. The reason field carries the humidity reading.
- Revision 62 marks the room with a confirmed moisture alert in the ventilation panel. Other rooms keep their own window advice and temperature limits. The red logo keeps the alert in view.
- Revision 61 lets you swipe the warming or cooling estimate at your own pace on Mobile, Tablet and the mini-card. A tap on the mini-card estimate opens the full guidance.
- Revision 60 keeps warming and cooling estimates on one line. A long estimate scrolls automatically, pausing at each end. The full sentence is also available in the Whole house details.
- Revision 59 shows where warming or cooling within the comfort band could improve humidity when cold or heat limits venting. The logo considers warming within 0.4 °C of the lower temperature target and cooling within 0.3 °C of the upper target. The supporting lines wrap on narrow screens.
- Revision 58 shows the majority room response on Mobile, Tablet and the ventilation mini-card. A confirmed opening that needs closing takes precedence. Rooms with a different opening opportunity keep their own advice.
- Revision 56 acknowledges reported open windows and exterior doors. Qualified room observations can suggest one additional closed window after 30 minutes with the same openings.
- Routine changes in room humidity count towards the trend as HI updates its air control decision. Window advice resumes once HI confirms the decision.
- When an open window or exterior door can help dry a room near or below its minimum temperature, HI allows a larger outdoor temperature difference before suggesting closure. The closing threshold is more than 4 °C colder, rising to more than 8 °C colder when room humidity is more than 2.5 percentage points above its upper target.
- Revision 57 names the source beside the indoor readings when part of a combined room qualifies. Open-plan areas use their configured means when all members qualify together. A member with a complete temperature and humidity pair can provide window advice while other members wait for readings. The configured sensor inventory now expands beneath the sensor settings actions. [Beta 6 notes](docs/releases/v2.2.0-beta.6.md)

## v2.2.0-beta.5 — V2.2 Beta 5 (unpublished candidate)

- HI holds ordinary window advice when outdoors is more than 3 °C colder or more than 2 °C warmer and venting could worsen temperature within 0.5 °C of the corresponding limit or beyond it. A confirmed moisture alert can still advise brief venting and flag the temperature risk. The in-range dry warning applies within three percentage points of the lower humidity target when incoming air would be below that target.
- Ventilation settings show room coverage. A routine save retains room exclusions, system effort displays and indoor sensor approvals.
- Each room can have multiple named windows or exterior doors. HI can suggest closing an opening when Home Assistant reports it open and the room’s qualified advice is adverse, including after restart or reconnection. Existing mappings work without a reporting checkbox. An uncertain position withdraws the suggestion.
- Setup and Settings check enabled presence conditions. Setup keeps invalid custom bounds visible for correction and offers a working Back route for humidity-only sensor mappings.
- Mobile and Tablet advance to revision 55. Re-export the mini-card for the same room detail. [Beta 5 notes](docs/releases/v2.2.0-beta.5.md)

## v2.2.0-beta.4 — V2.2 Beta 4 (unpublished candidate)

- The logo names rooms that could benefit from venting and rooms where it is best avoided. Whole house shows each room’s temperature, humidity and ventilation advice, including missing and last-reported readings.
- Tap a room name to open its sample evidence. Stale or misaligned readings show the age or spread at the last check using that room’s timing source.
- Ventilation advice flags when outdoor air could cool an already cold room or warm an already warm one. Room options lead with the warming and cooling conclusion within the configured temperature comfort band.
- During a moisture alert, room details show whether venting could help or which readings HI is waiting for. Revision 53 uses **Window ventilation advised** when room humidity could benefit. The equipment reason identifies the response HI selected. Re-export the standalone mini-card to pick up the shared guidance panel. [Beta 4 notes](docs/releases/v2.2.0-beta.4.md)

- Revision 54 gives the narrow-phone headline more space. HI holds ordinary window recommendations when outdoors is more than 3 °C colder and the room is at or below its upper temperature target. Corrective advice for a confirmed moisture alert is exempt from that temperature rule. Each room’s four readings may span up to 10 minutes and must still be no more than 15 minutes old.

## v2.2.0-beta.3 — V2.2 Beta 3 (unpublished candidate)

- Raise the winter humidity target from 45–55% to 49–60% RH for both automatic winter selection and the Winter preset. Humidity danger starts at 68% RH in every season. Custom thresholds still follow the selected band.

- Revision 48 uses the main ALERT chip’s red for the HI logo on Mobile, Tablet and the mini-card.

- Revision 47 fits the expanded mini-card title bar to the panel’s rounded edges and keeps it in place while scrolling on a phone.

- Revision 46 lights the centre ring when the indoor bubble is within both target bands. The temperature and humidity ranges stay beneath the graph.

- Revision 45 shows the last-reported outdoor reading with a solid grey ring. It turns amber when the outdoor pair qualifies.

- Revision 44 brings HI’s slate, sky-blue and warm highlights into the Mobile and Tablet guidance panels. Subtle shading gives the round graph depth in both the full and compact views. The standalone mini-card keeps its own palette. [Beta 3 notes](docs/releases/v2.2.0-beta.3.md)

- Show the second logo line only when it adds guidance. Revision 43 lets the humidity target sit directly below an ordinary alert.

- Fit the full guidance panel and compact target graph inside phone safe areas. Revision 42 keeps the close control reachable in portrait and landscape.

- Add automatic **Based on value changes** timing. HI can compare a room and outdoors without a bridge extension when all four values change within the last 15 minutes and within five minutes of one another. Mobile, Tablet and mini exports show the timing source in revision 41.

- Show available outdoor temperature and humidity on the round graph for Mobile,
  Tablet and the ventilation mini-card. A dimmed ring labelled **Last reported**
  distinguishes an outdoor pair that is still awaiting qualification. Mobile and
  Tablet exports advance to revision 38.

- Select one clock automatically for each room. HI prefers four physical sample
  times and otherwise checks four verified measurement reports received by Home
  Assistant. Revision 39 shows which clock each room uses. Each of the
  four reports must be at most 15 minutes old and within five minutes of the
  others. Revision 40 uses the reported values directly for airing estimates.
  Sensor accuracy specifications are no longer required. [Setup and supported sources](docs/ventilation-guidance.md#automatic-timing-for-each-room)

## v2.2.0-beta.2 — V2.2 Beta 2 (unpublished candidate)

- Keep qualified window advice available alongside normal extraction and in Manual
  and Alert-only. During a moisture alert, show a helpful drying opportunity in
  the affected room when the measurements support it. Active alerts own the red logo.
- Hold the logo on Mobile, Tablet or the ventilation mini-card to pause or resume
  advice across the installation. A paused logo turns pink-purple when alerts clear.
- Advance Mobile and Tablet to revision 37. Qualified rooms can supply the logo
  colour during incomplete house coverage. Inset the graph markers and return
  from guidance settings without requiring another indoor sensor.
  [Beta 2 notes and compatibility](docs/releases/v2.2.0-beta.2.md)

## v2.2.0-beta.1 — Earlier unpublished candidate

- Add optional window advice for existing HI rooms using a configured outdoor
  temperature and humidity pair. Each comparison needs four physical readings
  up to 15 minutes old and within five minutes of each other.
- Keep qualified room advice available in Manual and Alert-only. Priority alerts
  take precedence. Whole-house advice requires every configured room to qualify.
- Advance Mobile and Tablet to revision 34. Narrow cards keep the logo headline,
  reading detail and humidity target on three lines. The ventilation panel includes a
  compact indoor-target graph, 24-hour house and outdoor history, and optional
  system effort. [Beta notes and compatibility](docs/releases/v2.2.0-beta.1.md)

## v2.1.3 — Published Stable (2026-11-24)

**Air Quality in Focus** advances Mobile and Tablet to revision 27. Both cards keep
verified AQ averages visible during a Diagnostics outage, pick up returning history
sources and retain acknowledged VOC choices. Keyboard focus stays in AQ details when
a recovery button disappears. Replace saved cards through revision 26, including the final RC.

Settings now handles unreadable VOC index rows, legacy zone output selections and
missing thresholds when enabling zones or AQ lanes. The controller package builder
and admin release check accept the exact Stable version. See the
[release notes and upgrade instructions](docs/releases/v2.1.3.md).

## v2.1.3-rc.1 — earlier unpublished candidate

- Admit RC.1 to the controller package builder and the admin release check.
- Revision 22 added the per-user VOC chip preference in AQ details. Revision 23 keeps failed saves retryable across reconnects and distinguishes index configuration from AQ telemetry availability. Revision 24 restores live updates after a retry, accepts late write confirmations, and keeps an unconfirmed choice across a temporary Diagnostics outage. Revision 25 retains the last verified VOC filter during a preference refresh and labels a successful request as accepted by Home Assistant. Revision 26 restores that filter after Diagnostics recovers, keeps a working subscription after a resend and offers separate read and resend actions. Existing concentrations and per-monitor indices keep their own units and roles.
- Advance Mobile and Tablet to revision 21. AQ chips show the measurement in its
  threshold colour and expose the range to screen readers. House averages include
  valid unlevelled inputs. Risk badges distinguish reported risk from room names.
- Require a matching entry on the display-only VOC index feed. Cancel queued
  dialog actions on dismissal and when the user leaves history. If a native details
  destination disappears, keep the current dialog open.
- Align semantic mode colours across the current status chip, history ribbon and
  legend. Preserve the live safety indicators.

See [RC compatibility and upgrade](docs/releases/v2.1.3-rc.1.md).

## v2.1.3-beta.1 — earlier unpublished candidate

- Use a fixed mode palette in V2 history ribbons and legends. Preserve aliases and recorded unavailable states.
- Revision 18 restores HI display-band colours for complete AQ averages and shortens concentration chip labels to VOC. Both layouts show the owning units and keep partial or unavailable measurements neutral.
- Share the current mode and validated reason presentation across V2 summaries. Guard retained risk and reason attributes in current details and recorded reason samples.
- Match Tablet Risk icons to the red borders, tighten revision-footer spacing and retain the full focusable target.
- Keep labelled opening snapshots and inspected history through routine telemetry. Close a dialog when its owner or source binding changes.
- Add explicit per-source VOC indices with a separate Options collection and read-only sensor. Counts appear in support diagnostics. Concentration thresholds and Stability use their existing inputs.

See the [candidate compatibility and rollback record](docs/releases/v2.1.3-beta.1.md).

<a id="v212--stable-source-preparation"></a>

## v2.1.2 — Stable (2026-11-08)

[Published release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.2). The verified
80-file install ZIP matches the accepted Stable-instance package; final Marketplace
discovery and installation remain separate observations.

**Home Assistant 2026.11 Harmonization.** Includes component ZIP delivery,
Marketplace/HACS observation, canonical AQ units, complete-evidence CO clearance,
preserved gate settings and saved slope identities.

- Drain active evaluations and owned background tasks before successful unload;
  discard queued follow-up evaluations after stop.
- Own public admin flash calls across loaded entries and drain them on final
  unload. Preserve services when another entry remains loaded.
- Bound the runtime-drain wait to 30 seconds before platform teardown. Failed or
  interrupted unload retains stopped entry data, cleanup tasks and light locks;
  late completion cannot reopen admission. Resolve the service fault and restart
  Home Assistant. See [unload recovery](docs/runtime-unload.md).
- Restore captured alert-light state when a flash is interrupted, retaining locks
  until accepted service calls finish. Retiring light workers remain owned without
  blocking CO ventilation or other control evaluation. A ten-second deadline stops
  further restoration submissions; accepted device work can extend cleanup beyond
  a failed unload without abandoning its light locks.
  Keep old workers revoked after Manual handover even when Manual turns off;
  free their active slots immediately so fresh AUTO workers do not wait for the
  old repeat interval. Propagate cancellation and log failed or timed-out
  restoration without claiming a physical result.
- Distinguish a current high CO reading from incomplete clearance evidence,
  clearance hold and readings that have not yet fallen below the clear threshold.
- Retain staged gate values when returning to setup, and reject unmatched leftover
  supplied-slope pairs in multi-source configurations.
- Fix generated optional JavaScript references that could bind unrelated legacy
  entities when those sources were not configured. Remove absent source bindings
  before mapping, preserving explicitly mapped entities even when their names look
  like legacy placeholders. Keep missing/unavailable configured-input checks intact.
- Advance both V2 layouts to revision **16**, superseding 1–15; stamp schema and
  generator contract remain **1**. Refresh/export and replace complete saved V2
  cards, including beta.1 revision-14 cards, after a complete update and restart.
- Name Marketplace in setup and Dashboard add-ons guidance on Home Assistant
  2026.11 or later, retaining HACS guidance for earlier supported versions.
- Warn through Home Assistant Repairs when configured CO sources lack supported
  units, without inferring units or changing control behavior.
- Restore unambiguous calculated kitchen slopes from separately configured sources;
  preserve supplied-slope identity and reject other-room or ambiguous fallbacks.
- Harden maintainer-note checks against fenced examples and locale-dependent
  decoding; show working installation choices before the Install instruction.
- Preserve canonical README, website and Wiki headers; place the release write-up
  below established content and retain the maintainer-owned notes workflow.

This changes the generator package beyond the previously tested revision-14
candidate. Earlier Marketplace/HACS installer and manual Stable-instance results
remain bound to their exact packages. See the [validation and upgrade record](docs/releases/v2.1.2.md).
The PR #147 corrections also change component bytes beyond the accepted
`cc709769` package; its Stable acceptance remains historical evidence.
The PR #148 flash-restoration correction changes the package again; the earlier
`d6174038` Lab and Stable results retain their original package and test scope.
The lifecycle package `8cdd3ae` passed fresh native Lab setup and manual
Stable-instance acceptance with all 80 files verified, five valid card exports
and no failed checks. Stalled-unload behavior has native regression coverage;
it was not fault-injected live, and physical output response was not tested.
The final `9f52a22` component passed its own Stable acceptance with 80 files
verified, 13 passes, 3 explained warnings and no failures. Published tag `v2.1.2`
at `7b578f5` contains those same component bytes. Final Marketplace installer
delivery remains separate from package verification and manual acceptance.

Thanks to [@Slaybcn](https://github.com/Slaybcn) for reporting the Marketplace
installation failure and sharing logs in [#145](https://github.com/senyo888/humidity-intelligence/issues/145),
and to [@Thorsten1982](https://github.com/Thorsten1982) for confirming the same issue.

## v2.1.2-beta.1 — Beta prerelease (2026-11-07)

Historical opt-in prerelease from `senyo888-patch-1`; at its publication, `main`
and then-current Stable v2.1.1 were unchanged.
[Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.2-beta.1).

- Deliver the component through a named release ZIP, avoiding the full source
  archive that exceeds Marketplace's 100 MiB limit in [#145](https://github.com/senyo888/humidity-intelligence/issues/145).
- Build from immutable tracked blobs, verify every packaged file, enforce size
  limits and retain reproducible CI review artifacts. Publication requires the
  verified asset on the draft release; CI does not publish.
- Hide default-branch downloads explicitly because branches have no release asset.
  Keep manual exact-source installation and document the legacy HACS 2.0.5
  older-release first-install limitation in [release packaging](docs/release-packaging.md).
- Extend the existing release-check and controller-artifact version acceptance
  through v2.1.2; their ownership, call schemas and control boundaries are unchanged.
- Add exact Marketplace/HACS update observation and remove package-manager files
  from optional frontend-card requirements. Unsupported/ambiguous evidence stays unverified.
- Normalize VOC, CO/CO₂ and PM2.5 units consistently before runtime, aggregate and
  Stability evaluation; expose bounded input-quality diagnostics and canonical units.
- Require complete, valid CO evidence throughout a fresh monotonic clearance hold;
  retain the latch across missing/invalid evidence and fix clearance timer ownership.
- Preserve hidden gate settings in conditional 2026.11 forms, with older-HA fallback.
  Save supplied-slope identity pairs explicitly and stop ambiguous positional remapping.
- Retain runtime custody when platform unloading fails.
- **UI revision 14:** both V2 layouts supersede 1–13; stamp schema/generator remain 1.
  Export and replace saved cards for Marketplace support. No automatic source,
  threshold or history migration. See [2026.11 compatibility](docs/home-assistant-2026.11.md).
  Complete-package updates require restart; restart clears in-memory Stability history.

## v2.1.1 — Stable (2026-10-24)

![Humidity Intelligence v2.1.1 release header highlighting single-level V2 cards and clearer update status](assets/release_banner/v2.1.1_release.png)

The complete update from v2.1.0 retains the reviewed RC.1 behavior from
[PR #132](https://github.com/senyo888/humidity-intelligence/pull/132), finalized in
[#133](https://github.com/senyo888/humidity-intelligence/pull/133) and merged to main in
[#134](https://github.com/senyo888/humidity-intelligence/pull/134).
[Release and downloads](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.1).
HACS availability and loaded Home Assistant identity remain separate checks.

- Fixes single-level V2 exports without a dummy second level, respecting saved
  Options while retaining configured-unavailable and missing-mapping truth.
- Separates optional HACS update evidence from UI compatibility. Routine no-update
  text stays in details; update/skipped/progress/unverified states remain explicit.
  Opening details never installs or restarts anything.
- Hardens Outputs text/percentages and issue-summary privacy filtering, bounds
  calculated trends to each minute's latest actual reading, and corrects self-check
  telemetry counts after Options changes. Trend weighting can affect slope-based
  decisions relative to v2.1.0; lane priority and CO protection remain unchanged.
- Changes only final manifest identity and packaged guidance from RC.1. Runtime,
  service schemas, translations, renderer/generator and card/gallery YAML retain
  their reviewed bytes. Both layouts remain **UI unchanged and compatible**:
  revision 13, stamp schema 1 and generator contract 1.

Install the complete package and fully restart Home Assistant when an upgrade is
approved. Beta.4 and RC.1 revision-13 cards need no extra export for this version
bump; older cards need fresh exports and complete replacement. No configuration
or entity migration is required. Restart/reload resets in-memory Stability history.
Retain the previous package and compatible saved cards separately for rollback.

Thanks to [@Ak1Sun](https://github.com/Ak1Sun) for reporting
[#129](https://github.com/senyo888/humidity-intelligence/issues/129).
See [complete release notes](docs/releases/v2.1.1.md) and the
[Stable compatibility record](docs/release-governance.md#v211-stable-source-preparation).

<a id="unreleased--v211-rc1"></a>

## v2.1.1-rc.1 — Earlier unpublished candidate

![Humidity Intelligence v2.1.1 release header highlighting single-level V2 cards and clearer update status](assets/release_banner/v2.1.1_release.png)

Prepared the complete v2.1.1 release candidate for maintainer review. At that checkpoint,
published Stable was v2.1.0; no RC tag, GitHub Release, HACS offering or installation is
established by this source preparation.

Thanks to [@Ak1Sun](https://github.com/Ak1Sun) for reporting the single-level V2
export issue in [#129](https://github.com/senyo888/humidity-intelligence/issues/129).

- Retains the single-level V2 export correction (#129), Options precedence,
  configured-unavailable visibility and explicit required-mapping failures.
- Retains native Outputs plain-text escaping and finite percentage handling,
  bounded calculated trends using each minute's latest actual reading, and robust
  decorated issue-summary privacy filtering. Trend weighting can affect slopes
  and slope-dependent decisions; this release is not solely a presentation change.
- Retains optional HACS-reported update evidence and the quiet revision-13 footer.
  UI compatibility, provider-reported versions and loaded package identity remain
  separate. Opening details performs no download, installation or restart.
- Corrects `self_check` telemetry counts after Options replaces or removes sensors.
  This changes report accuracy only; configuration, runtime control and service
  schemas remain unchanged. RC.1 is therefore not a manifest-only beta.4 bridge.
- Aligns packaged UI and release guidance. Both V2 layouts are **UI unchanged and
  compatible** with beta.4: revision 13, stamp schema 1, generator contract 1;
  update-observation schema remains 1. Existing revision-13 cards stay current.

Install the complete package and restart HA to load the report fix and version.
From v2.1.0 or older candidates, regenerate and replace complete saved V2 cards;
beta.4 revision-13 cards need no replacement for RC.1 alone. No configuration or
entity migration is required. Restart/reload resets in-memory Stability history.
Rollback restores the prior complete package and saved cards separately; older
backends can report **UI differs** for revision-13 cards. See the
[RC compatibility record](docs/release-governance.md#v211-rc1-package-verification).

<a id="unreleased--v211-beta4"></a>

## v2.1.1-beta.4 — Earlier unpublished candidate

Makes the V2 software-update footer quieter while retaining its independent UI
revision indicator. At that checkpoint, published Stable was v2.1.0; this candidate is not a tag,
GitHub Release or HACS offering.

- Hides the routine **No update reported** label from the footer and removes the
  separator. Its provider evidence remains available in the existing details and
  accessible button name; silence does not prove that the latest code is running.
- Shows **↑ Update available** at the lower right when HACS reports an update.
  Skipped, in-progress and unverified states remain visible at the right. The UI
  revision LED/status stays on the left, including replacement and mismatch warnings.
- Retains one real 44px details button, natural wrapping, keyboard/touch access,
  focus and dialog cleanup. **View update** keeps its guarded native HA handoff;
  opening the footer does not install, download, restart or write control outputs.
- Advances both V2 layouts to **revision 13**, superseding 1–12. Stamp schema and
  generator contract remain 1, as does the backend update-observation schema.
  HACS source resolution, state classification, channel/refresh policy, runtime
  lanes, entity/service contracts and Stability calculation are unchanged.

Install the complete package and restart HA to load the version/revision metadata,
then regenerate exports and replace the complete saved V2 cards. Restart/reload
resets in-memory Stability history; no configuration or entity migration is needed.
Rollback restores the previous complete package and saved card YAML separately:
revision-13 cards against beta.3 revision-12 metadata report **UI differs**.
Existing beta.3 deployment/soak evidence remains bound to beta.3 and non-blocking;
this source change leaves that observation running and makes no beta.4 deployment
or completed-soak claim. See [footer details](docs/ui-revision-status.md).

<a id="unreleased--v211-beta3"></a>

## v2.1.1-beta.3 — Earlier unpublished candidate

Adds optional, provider-reported software update information to the V2 card footer.
At that checkpoint, published Stable was v2.1.0; source preparation does not publish a beta or make
it available through HACS.

- Preserves the UI revision LED's existing current/update/differs/unverified meaning.
  A separate visible label reports HACS update, no-update, skipped, in-progress or
  unverified status; one details panel explains both and opens HA's existing update
  details. Opening the footer never installs, downloads or restarts anything.
- Resolves the official HI HACS update entity by registry identity, surviving renames.
  Missing, disabled, ambiguous and malformed sources remain unverified. Existing
  Diagnostics refreshes read the optional source; no network poller, listener,
  release-channel selector or version-ordering policy is added.
- Labels HACS downloaded and available versions explicitly. These do not attest
  running code or a successful recent Internet check. Native/support exports omit
  the locally resolved source entity ID; dynamic version text is escaped.
- Advances both V2 layouts to **revision 12**, superseding 1–11. Stamp schema and
  generator contract stay 1; separate update-observation schema 1 is additive.
  The shared footer occupies a real 44px interaction target and wraps on narrow
  screens while preserving touch, keyboard, focus and dialog cleanup.
- Retains beta.2's #129 and hardening changes. Lane ordering, CO protection,
  environmental inputs, output ownership and Stability behavior are unchanged.

Install the complete package and restart HA to load the backend addition, then
`refresh_ui`, export and replace the complete saved V2 cards. Restart/reload resets
in-memory Stability history; there is no configuration or entity migration.
Rollback restores the prior complete package and saved card YAML separately.
Revision-12 cards against revision-11 metadata report “UI differs”; absent software
metadata stays unverified. See [footer details](docs/ui-revision-status.md).
Beta.2 Lab/soak evidence remains optional, non-blocking and bound to that earlier
package. No beta.3 deployment or completed soak is claimed.

<a id="unreleased--v211-beta2"></a>

## v2.1.1-beta.2 — Earlier unpublished candidate

Development candidate for [#129](https://github.com/senyo888/humidity-intelligence/issues/129),
with follow-up input-handling and calculated-trend hardening.
At that checkpoint, published Stable was v2.1.0; this entry does not announce a beta release or HACS availability.

- Fixes V2 Mobile and Tablet exports remaining “UI unverified” in single-level
  installations. Humidity and temperature chip inventories include only levels
  present in effective telemetry, including saved Options, and remove their
  inactive-level JavaScript references.
- Keeps configured-but-unavailable averages visible and genuine required mapping
  failures explicit. Stale registry entries cannot reintroduce removed levels.
- Advances both layouts to **11**, with compatible revisions 1–10
  explicitly superseded. Stamp schema and generator contract remain 1; entry binding,
  revision comparison and failure handling retain their meaning.
- Adds real-entity-creation regression fixtures, generated YAML and JavaScript checks,
  configuration-transition coverage, and revision-9 upgrade/rollback checks.
- Extends the existing read-only release-check and controller package version
  recognition through the v2.1.1 beta/rc/stable line. Service authorization, report
  ownership, package format and external-controller authority remain unchanged.
- Renders native Outputs device names, presets and states as text in both V2 layouts
  and their gallery mirrors. Percentages require a finite numeric attribute;
  malformed values fall back to the existing preset or on/off display.
- Bounds calculated temperature trends to the latest actual reading per minute,
  at most 61 points within one hour. Updates remain immediate and refresh only the
  affected source. Frequent readings therefore have different weighting; calculated
  slopes and slope-dependent decisions can change. Five-minute periodic sampling,
  units, provided slopes and entity IDs retain their existing contracts.
- Keeps decorated issue-summary privacy filtering responsive for repeated Markdown
  characters while preserving credential and device-ID redaction.
- Lane priority, CO protections, gates and the Stability formula are unchanged.
  No configuration or entity migration is required.

Install the complete candidate package and restart Home Assistant to load the Python
changes. Restart/reload clears in-memory Stability history. Run `refresh_ui`, export
with `view_cards` or `dump_cards`, replace the complete saved V2 Manual-card YAML,
and refresh the client. Rollback restores the previous complete package and its
saved cards; a revision-11 card against a revision-9 or revision-10 backend reports
“UI differs”. The optional [Lab record](docs/issue-129-verification.md) records all
four single-level Mobile/Tablet cases passing on this beta.2 package, with exact
restoration and explicit coverage limits. This evidence remains non-blocking; the
live #129 matrix does not exhaustively validate the other follow-up changes.
Source validation and house-agent review do not establish live installation or release.

<a id="unreleased--v211-beta1"></a>

## v2.1.1-beta.1 — Earlier unpublished candidate

Earlier candidate for [#129](https://github.com/senyo888/humidity-intelligence/issues/129).
At that checkpoint, published Stable was v2.1.0; this entry does not announce a beta release or HACS availability.

- Fixes V2 Mobile and Tablet exports remaining “UI unverified” in single-level
  installations. Humidity and temperature chip inventories include only levels
  present in effective telemetry, including saved Options, and remove their
  inactive-level JavaScript references.
- Keeps configured-but-unavailable averages visible and genuine required mapping
  failures explicit. Stale registry entries cannot reintroduce removed levels.
- Advances both layouts from revision 9 to **10**, with compatible revisions 1–9
  explicitly superseded. Stamp schema and generator contract remain 1; entry binding,
  revision comparison and failure handling retain their meaning.
- Adds real-entity-creation regression fixtures, generated YAML and JavaScript checks,
  configuration-transition coverage, and revision-9 upgrade/rollback checks.
- Extends the existing read-only release-check and controller package version
  recognition through the v2.1.1 beta/rc/stable line. Service authorization, report
  ownership, package format and external-controller authority remain unchanged.
- Control lanes, CO priority, gates, entity creation and Stability calculations are
  unchanged. No configuration or entity migration is required.

Install the complete candidate package and restart Home Assistant to load the Python
changes. Restart/reload clears in-memory Stability history. Run `refresh_ui`, export
with `view_cards` or `dump_cards`, replace the complete saved V2 Manual-card YAML,
and refresh the client. Rollback restores the previous complete package and its
saved cards; a revision-10 card against a revision-9 backend reports “UI differs”.
Source validation and house-agent review do not establish live installation or release.

<a id="unreleased--v210"></a>

## v2.1.0 — Published Stable (2026-10-12)

Published on 12 October 2026 as a non-prerelease
[GitHub Release](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.1.0),
with tag `v2.1.0` at `6da820967173d3d29910c909a3a2a688965aa3ac`.
The final package preserves the reviewed RC.1 revision-9 runtime and generated-card
bytes. Publication and an individual Home Assistant installation remain separate facts.

### V2.1 highlights

- Adds observational Stability Score: a rolling 72-hour view of humidity, steadiness,
  room balance, moisture risk, configured air quality and recovery, with explicit
  evidence coverage, deductions, rounding and safety ceilings. Scoring has no output
  authority; missing evidence can limit or prevent a score.
- Adds recorded score history, recent movement against an actual reference within
  60 minutes, and saved hold-to-disable presentation. Restart/reload clears the
  in-memory history. Disabled presentation retains collection, details and control.
- Expands badge explanations and histories, refines native touch/keyboard interaction
  and adds two-minute inactivity dismissal for V2 custom HI details and expanded adaptive Outputs.
- Adds opt-in output observation and reusable monitoring names/guidance through the
  existing saved options transaction. Native controls retain their action contracts;
  reported state and command evidence do not establish physical device performance.
- Sets built-in autumn humidity targets to 50–60%, retaining humidity danger at 64%.
  Other seasons and custom derivation remain unchanged. CO precedence, ventilation
  lane ordering, independent humidifier lanes and global gates remain intact.
- Includes the RC.1 corrections below and the approved website, README, Home Assistant
  introduction and V2.1 release artwork.

### RC.1 to final source

- Changes version metadata to `2.1.0` and aligns current release documentation and
  contract assertions. Runtime Python, services, translations, entity semantics,
  renderer JavaScript and generated-card YAML are unchanged from reviewed RC.1.
- **UI unchanged**: both V2 layouts remain revision 9, with stamp schema/generator 1.
  Existing revision-9 cards stay compatible; the version bump requires no new export.
  Upgrades from older V2 cards require complete fresh exports; V1 Mobile needs its
  RC.1 Drift correction. No V2 configuration or entity migration is required.
- Final installation requires the complete package and a full Home Assistant restart,
  which resets in-memory Stability history. The final manifest produces a distinct
  package identity. RC.1 installation and advisory soak evidence remain bound to
  their original package and are not final-package registration evidence.

The beta and RC entries below retain their original preparation and evidence scope.
Their publication statements describe those historical checkpoints, not the current
Stable release above.

<a id="unreleased--v210-rc1"></a>

## v2.1.0-rc.1 — Earlier unpublished release candidate

Unpublished release candidate prepared from beta.12. Its final revision-9 package
completed installation validation on Stable and Lab. Earlier acceptance remains tied
to the corresponding earlier package. The advisory revision-9 Lab campaign is separate
from final-source preparation; no completed-soak, tag or HACS publication is claimed.

- Prepares the approved README and website content, Home Assistant introduction,
  selected V2.1 release artwork and decorative clockwise header LEDs. Website and
  Wiki publication remain separate from source preparation.
- Moves detailed setup, service and support guidance into the prepared Wiki
  material and keeps the README focused on the integration and current release.
- Corrects the stale scenario test expectation without changing runtime behavior;
  aligns documentation and metadata checks with the candidate identity.
- Corrects `v205_release_check` recognition of adaptive Outputs panels on Mobile
  and Tablet. Native and adaptive panels are both accepted when enabled; missing
  panels and panels present while disabled still fail. This changes diagnostic
  validation only, with no control-engine or generated-card changes.
- Corrects recovery scoring for installations with no routine AQ sensors, including
  CO-only configurations. Missing configured AQ still prevents full recovery;
  missing-AQ score limits and independent CO protections remain unchanged.
- Keeps Diagnostics polling publication on Home Assistant’s event loop alongside
  scheduled updates, avoiding concurrent mutation of Stability history and movement.
- Preserves open Drift detail snapshots during telemetry updates, contains monitoring
  discovery errors without replacing saved settings, and skips unchanged adaptive
  Outputs payload validation while continuing to update native controls.
- Distinguishes unavailable display-preference reads from unconfirmed writes, and
  prevents the touch-test checkout from retaining its GitHub token.
- Keeps the backend-rendered Stability badge visible while its display preference
  loads or cannot be read; only confirmed Disabled hides it. Preference feedback
  and backend no-score states remain explicit. Repairs the beta.12 interaction-guide link.
- **UI revision advanced**: both V2 layouts use revision 9, superseding revisions
  1–8. Stamp schema/generator 1 and Stability schema 3/formula 4 remain. Export and
  replace saved V2 cards. V1 Mobile also needs replacement YAML for its Drift fix.
  Control-engine logic and existing entity IDs are unchanged.
- Requires no configuration migration. An authorized package update requires a full
  restart and resets in-memory Stability history. Installation and final release
  validation remain separate from RC source preparation.

## v2.1.0-beta.12 — Earlier unpublished candidate

Unpublished source candidate extending beta.11. At that checkpoint, published Stable was v2.0.12;
installation, restart, tag, GitHub Release and HACS publication are separate actions.

- Changes built-in autumn humidity targets from 47–58% to 50–60%, retaining the 64%
  high-risk threshold: above 60% is above target; 64% or higher meets humidity danger.
  No separate danger override is added. Existing custom derivation stays unchanged
  (50–60% custom gives 67.5% high risk). Target-relative mould interpretation and humidifier start/
  recovery follow the new band. Other seasons, custom overrides, temperature bands,
  lane order and CO precedence remain unchanged.
- Bounds the Stability LED arc to net displayed-score change against an actual
  recorded reference from the last 60 minutes. The backend retains at most seven
  first-publication references, one per ten-minute slot, with exact observation
  times. One angle conversion avoids accumulated rounding drift. This changes
  movement presentation, not score weights, rounding, caps or evidence rules.
- Keeps LED colour tied to the latest update and exposes both net change and the
  actual comparison interval. Unchanged scores use neutral LEDs; old references
  expire on the next owned update without implying a new measured change. Missing
  scores or publication gaps over eleven minutes establish a fresh movement baseline.
- Preserves the 72-hour score/classification halo, sampled history, collection,
  Partial/unavailable states and saved hold-to-disable preference. Recent improvement
  can coexist with poor current humidity; the humidity and reason panels retain
  current-condition truth.
- Uses authoritative humidity high-risk bounds in generated cards. Missing or invalid
  bounds now show neutral context instead of an invented target-high-plus-eight limit.
- Advances both V2 layouts from revision 6 to 7, superseding revisions 1–6. Stamp
  schema/generator 1 and Stability schema 3/formula 4 remain. No config-entry or entity
  migration is required. An authorized installation needs the complete package and
  restart, then fresh exports and complete saved-card replacement. Restart clears
  in-memory Stability history; rollback restores package and cards separately.

## v2.1.0-beta.11 — Earlier unpublished candidate

Unpublished candidate extending beta.10. At that checkpoint, published Stable was v2.0.12;
no tag, GitHub Release or HACS publication is claimed.

- Polishes Stability details with the displayed score first, every individual
  deduction retained, a total and one calculation below the breakdown. Rounding,
  the zero floor and safety ceilings remain separate from the calculated score;
  incomplete explanations are explicitly unavailable.
- Refreshes the existing Score history expander with latest recorded score, range,
  sample coverage and a readable 0–100 chart. Only retained observations are drawn;
  missing scores, absent history and updates between samples remain distinct.
- Adds hold-to-toggle Stability presentation on the existing badge. Disabled keeps
  the badge visible with distinct static aurora/LEDs; hold restores the display.
  Tap, Enter and a short Space press open details/history; holding Space on the
  focused badge performs the same hold action. Scoring, collection and control
  continue. Home Assistant saves the preference for the signed-in user and HI entry
  across sessions; failures remain explicit. No extra control is added.
- Advances both V2 layout revisions from 5 to 6 for this presentation refinement,
  preserving schema/generator 1 and formula 4. The package advances to beta.11.
  Fresh exports and full saved-card replacement are required to display it.
- Aligns configuration, monitoring, score and upgrade guidance with the current
  v2.1 implementation. Replaces current state examples with privacy-sanitized
  captures with neutral example labels; old score explanation images remain private,
  and retained configuration images carry an earlier-layout note. Website and Wiki source
  preparation remain separate from publication.
- Repairs native configuration-flow test cleanup and verifies Save changes through
  shutdown and a fresh Home Assistant instance. Setup/options behavior is unchanged;
  [native test guidance](docs/config-flow-testing.md) records the separate dependency
  shutdown issue and requires a clean process exit as well as passing assertions.

## v2.1.0-beta.10 — Earlier unpublished candidate

Unpublished candidate extending beta.9. At that checkpoint, published Stable was v2.0.12;
no tag, GitHub Release or HACS publication is claimed.

- Refines LED feedback: unchanged scores retain position with neutral LEDs, movement
  completes within 300 ms, details explain each change, and further score
  changes at the arc limit receive one brief pulse (respecting reduced motion).

- Uses configured individual AQ conditions per level for Stability, with configured
  IAQ fallback only where no individual conditions are enabled. Missing individual
  readings remain incomplete; engine triggers and CO protections are unchanged.
- Replaces routine AQ headline ceilings with one additional adjustment of up to
  twelve points. Six hours of observed-clear evidence reduces it to zero; missing
  or interrupted evidence pauses recovery, and a new crossing resets it.
- Publishes the score and LED movement together. Small increases use soft green,
  stronger increases bright green; declines use orange/red. Blue remains baseline
  collection. One-to-four-point changes are gentle; five or more are strong,
  independently of retained arc position.
- Adds a backend-valued calculation breakdown, plain-language trend and coverage,
  selected AQ scope, recovery status and a graph of actual ten-minute score samples.
- Uses formula 4 with additive schema-3 Diagnostics fields and advances both V2
  layout revisions to 5. Existing entity IDs, service schemas and control remain.
- Requires a fresh baseline; older combined AQ samples cannot be reinterpreted.
  Restart/reload resets scoring, AQ recovery and graph history. Installation and
  saved-card replacement require separate activation; rollback restores the prior
  package and corresponding cards. See the [Stability contract](docs/stability-score-accepted-baseline.md).

## v2.1.0-beta.9 — Earlier unpublished candidate

Unpublished candidate extending beta.8. At that checkpoint, published Stable was v2.0.12;
no tag, GitHub Release, HACS publication or deployment is claimed here.

- Repairs native-button touch activation in canonical V2 mobile/tablet surfaces,
  preserving existing button-card control actions and Home Assistant handoffs.
- Restores UI revision verification after reconnect when button-card reuses its
  states wrapper; connected, ready and fresh available Diagnostics evidence remain required.
- Retains mouse/keyboard activation, details/history navigation, manual dismissal
  and existing inactivity custody. [Interaction contract and evidence limits](docs/ui-interactions.md).
- Advances both V2 layout revisions to 4 with generator contract 1. Activation
  requires the complete package and restart, followed by fresh export and full
  saved-YAML replacement for both layouts; refresh cached clients as needed.
- Preserves beta.8 custom monitoring meanings/guidance, deterministic control,
  entity primary states and Stability scoring. Restart resets in-memory history.
  No configuration migration is required; retain the preceding package and card YAML
  for rollback.

## v2.1.0-beta.8 — Earlier unpublished candidate

Unpublished candidate extending beta.7. At that checkpoint, published Stable was v2.0.12;
no tag, GitHub Release, HACS publication or deployment is claimed here.

- Adds entry-local reusable monitoring meanings: a custom name, an existing HI
  classification and optional plain-text **What to do** guidance. Each source keeps
  its own detection rule; guidance supplements the standard device advice.
- Stages creation, reuse, rename, reclassification and guarded deletion in the
  existing options transaction. Previews show affected rules; only the main
  **Save changes** persists edits. Nested cancellation preserves earlier drafts.
- Preserves explicit gaps for missing saved meanings and distinguishes shared-source
  associations. Existing configurations continue with built-in meanings and an empty
  library; no manual migration is required.
- Keeps output control, lane ordering, entity primary states and Stability scoring
  unchanged. Backend-authored text uses the existing frontend contract.
- Activation requires the complete package and restart; options save retains the
  existing reload lifecycle and its in-memory-history reset. Downgrade requires the
  matching prior settings and monitoring custody, as well as the earlier package.
  [Configuration, lifecycle and rollback](docs/custom-monitoring-meanings.md).

## v2.1.0-beta.7 — Earlier unpublished candidate

- Adds two-minute inactivity closing to HI-owned details and adaptive Outputs.
  Real interaction renews the timer; manual dismissal remains immediate. Native HA
  more-info and the existing shared legacy Outputs timer retain their ownership.
  [Inactivity contract](docs/ui-inactivity.md).

Unpublished candidate packaging the reviewed UI harmonisation after beta.6. Published
Stable remains v2.0.12; no tag, GitHub Release or HACS publication is implied.

- Preserves V2 mobile/tablet geometry and actions while adding restrained neutral
  depth and a small bottom-left rendered-UI-revision indicator. The footer uses
  a 4px top margin while retaining its 44px hit area and existing bottom inset.
- Distinguishes matching, explicitly superseded, differing and unverified revisions
  using additive Diagnostics metadata, independently of integration version.
  Export/download success and browser refresh are not proof of YAML replacement.
- Corrects unavailable System/Manual labels, missing or malformed humidity values,
  frontend comfort action advice, and positional names in native Outputs.
- Keeps control engine, lane priority, entity primary states, service schemas,
  shared Outputs expansion and the accepted Stability presentation unchanged.
- Activation requires the complete package and a restart for Python metadata,
  then fresh export and full replacement of saved V2 cards. Restart resets
  in-memory Stability history. No configuration migration or new frontend resource.
  [Revision contract and rollback](docs/ui-revision-status.md).

- Makes UI compatibility review and revision/stamp validation part of every
  version update, with a source-change guard and LED contract checks in CI.
- Preserves the revision footer comments while generating configured native and
  adaptive Outputs, preventing fallback from dropping the observation summary.
- Declares the existing optional HTTP frontend dependency for Hassfest and setup
  ordering when HTTP is configured. HTTP remains optional; runtime control and
  entity semantics are unchanged.

The package identity advances to `2.1.0-beta.7`; the existing V2 layout revisions
remain `2` with generator contract `1`, each explicitly superseding revision `1`.
This package-only version change does not claim installation or publication.

Validation maintenance also replaces stale beta-version and whole-package-count
assertions with manifest identity and exact tracked branding checks. Real-selector
tests initialize Home Assistant before its validation-library compatibility layer;
native tests run separately from lightweight HA scaffolds. These repairs change
test setup and expectations, with no additional product behavior change.

### Upgrade from beta.6

Install the complete package and restart Home Assistant, then export and replace
the complete saved V2 Manual-card YAML. Refresh the client if older content remains
cached. No configuration or entity migration is required. Restart resets in-memory
Stability history. Rollback restores the prior full package and matching saved cards.

## v2.1.0-beta.6 — Earlier unpublished candidate

Unpublished development candidate based on beta.5 (`f1d6f48`). At that checkpoint, published Stable was v2.0.12; no tag or HACS publication is implied.

- Separates neutral configured meanings such as Filter replacement from active
  Filter replacement suggested alerts. Faults remain explicitly reported.
- Clarifies monitoring coverage, source readings and detail-window labels while
  preserving exact rules, counts, severity, unavailable states and isolation truth.
- Uses task-oriented native configuration labels and explains which changes are
  staged, retained by Back, discarded locally, or persisted by Save changes.
- Returns Keep editing to the originating sensor form after the flow's close
  confirmation, retaining its draft without saving the options transaction.
- Preserves configuration keys, defaults, strict comparisons, lane ordering, existing
  entity semantics, native output controls and backend ownership of UI meaning.

- Aligns current README, output-monitoring instructions and website candidate copy
  with beta.6 labels and the final Save changes boundary. Historical release notes
  retain their original wording.

### Upgrade from beta.5

Install the complete package and restart Home Assistant, then refresh the frontend
resource and regenerate saved mobile/tablet cards. Restart resets in-memory
Stability collection. No entity or configuration migration is required. Rollback
restores the complete beta.5 package and matching cards/resources.

## v2.1.0-beta.5 — Earlier unpublished candidate

Unpublished development candidate based on beta.4 (`a3f135e`). At that checkpoint, published Stable was v2.0.12; no tag or HACS publication is implied.

- Uses `mdi:hvac` for shared Outputs identity while retaining individual device icons.
- Reduces the Outputs expansion to a compact backend-authored summary, up to two
  conditions, exact totals, explicit overflow and important monitoring context.
- Places complete evidence and preserved native controls in one on-demand window.
  Missing observation keeps controls available and clears stale evidence; older
  payloads retain the full fallback presentation.
- Preserves control logic, lane ordering, thresholds, mappings and entity semantics.
- Validated with focused backend, native HA API, export and frontend DOM tests;
  actual target UI acceptance is recorded separately.

### Upgrade from beta.4

Install the complete package and restart Home Assistant, then refresh the frontend
resource and regenerate saved mobile/tablet cards. Restart resets in-memory
Stability collection. No entity or configuration migration is required. Rollback
restores the complete beta.4 package and matching cards/resources.

## v2.1.0-beta.4 — Earlier unpublished candidate

Unpublished development candidate based on beta.3 (`345a840`). At that checkpoint, published Stable was v2.0.12. No release tag or HACS publication is implied.

- Integrates optional, read-only output observation with structured exact-rule
  confirmations, identity-bound recovery, per-association context-only retirement,
  and explicit companion mapping import. It defaults disabled.
- Adds an optional packaged adaptive Outputs card, backend-authored attention and
  coverage, and normal mobile/tablet exports with complete native output controls.
- Preserves beta.3's Stability implementation, drift progress, badge summaries,
  history panels, room colours, lane decisions and existing entity semantics.
- Handles initial setup and unchanged HA state reports without false missing-output
  claims; event timestamps prevent delayed older reports from clearing newer
  registry quarantine.
- Uses a neutral devices icon for shared Outputs and domain-specific row icons;
  fans no longer represent switches, humidifiers or lights. Native V2 and gallery
  headers follow the same convention. The dark Outputs surface owns readable text
  colours locally, including native child rows, when HA uses a light theme.
- Accepts Home Assistant read-only configuration mappings when generating adaptive
  cards; a targeted regression protects the live options/export boundary.
- Bounds observations and identity custody, excludes detailed payloads from Recorder,
  redacts mapping identities in diagnostics, and isolates optional setup failures.
- Validated locally with pure/regression suites, real HA 2026.5.1/2026.9.3 APIs and
  synthetic browser cases. Target deployment evidence remains separately recorded.

### Upgrade from beta.3

Install the complete package and restart Home Assistant to load the new Python
modules. Restart resets in-memory Stability collection; this is a new observation
period, not continuation of the beta.3 soak. No configuration/entity migration is
required for existing HI settings. To use the optional UI, enable observation,
register its module resource, regenerate cards and replace saved Manual-card YAML.
Existing companion users explicitly import reviewed bindings and remove the old
competing frontend resource. See [setup and rollback](docs/output-observation.md).
Rollback restores the complete beta.3 package and prior cards/options/resources.

## v2.1.0-beta.3 — Earlier unpublished candidate

Development candidate, prepared from all changes since the beta.2 version commit
`76285b0`, through `4f86e66`. At that checkpoint, published Stable was v2.0.12; this beta remains
an unpublished candidate.

### V2 badge summaries

- Mould and condensation history give source rooms individual colours with matching
  labelled legends, retained across histories and ranges within the page session.
- Humidity, Condensation, Mould, Current Air Control, Ready, Zone 1, Zone 2 and AQ
  open short explanations before history. Summaries
  identify the actual mapped history source and retain unavailable states.
- Ready, Zone 1, Zone 2 and AQ use compact text-only badges with their existing
  active and alert emphasis. Stability details put the snapshot notice below the
  content and keep Close within a viewport bounded by device safe areas.
  V2 dialogs use compact circular X controls with accessible Close labels and
  comfortable touch targets; explanations use positive, direct language.
  History navigation keeps its background transparent so scrolling content remains
  visible between Back and Close.
- Badge explanations and history messages use plain, friendly language. Recorded
  changes and value selectors have clearer labels, and history availability messages
  offer useful next steps while retaining source status and safety context.
- V2 Mobile and V2 Tablet share the changes. V1 is unchanged. Refresh exports and
  replace pasted Manual cards; this template-only change requires no Python restart
  or configuration/data migration. Runtime control and entity semantics are unchanged.
- Condensation and Mould show recorded risk levels and source rooms on separate
  timelines. Current Air Control shows operating-mode changes and separately
  timestamped recorded reasons. Each source retains its own timing; operating mode
  represents controller state.
- AQ shows separate recorded aggregate charts for available IAQ, PM2.5, VOC and CO
  sources. Missing units are stated, unavailable values break traces, and recorded
  unit changes are kept separate. Values follow the recorded backend aggregates.
- History loads on demand for 24 hours or seven days, with Back, Close and native
  entity-details access. Missing, failed and bounded partial results are explicit;
  history availability continues to depend on Home Assistant Recorder and access.
  Recorder retention, backend control and dashboard refresh behavior are preserved.

### Packaging and validation

- Adds the canonical shared history renderer and deterministic embed-sync tooling
  for both V2 templates and their gallery mirrors. The complete controller package
  contract now includes the renderer (56 files).
- Extends automated validation for summary interactions, recorded history, generated
  entity mappings, packaging, drift and Stability details. Source-room colours have
  regression coverage for matching legends and identity across embedded histories.

### Upgrade from beta.2

- Install the complete beta.3 package when applying this candidate, then run
  `humidity_intelligence.refresh_ui` and export fresh V2 cards with `dump_cards` or
  `view_cards`. Replace each saved Manual card with its complete fresh export and
  refresh the dashboard client to load it.
- The beta.2-to-beta.3 changes are UI assets, packaging checks and documentation;
  backend Python, entity semantics, lane priority and stored data are preserved.
  UI activation uses refreshed exports while the existing runtime and Stability
  collection continue. Home Assistant loads the new manifest identity on its next
  full restart; restarting resets the in-memory Stability collection. Installing
  from an earlier Python baseline requires the cumulative package restart.
- V1 retains its beta.2 behaviour. Dashboard refresh-loading improvements remain
  deferred. Rollback restores the earlier package and saved dashboard cards together.
- The implemented UI through `4f86e66` received Lab checks before this version bump;
  those observations identify the tested UI source. Beta.3 package/loaded-version
  evidence is recorded separately when installed and activated.

## v2.1.0-beta.2 — Earlier unpublished candidate

Version introduced at `76285b0`; subsequent V2 summary and history work is collected
under beta.3 above. At that checkpoint, published Stable was v2.0.12.

### Seven-day drift badge

- Shows backend-derived **Baseline · N%** collection progress before usable drift
  data is available. Missing or invalid coverage remains unknown rather than implying progress.
- Opens a concise explanation on tap, with **View history** opening native Home
  Assistant history for the same drift entity and **Close** dismissing details.
- Preserves drift calculations, Stability scoring, control decisions and entity
  semantics. Regenerate exports and replace pasted Manual cards to receive the UI;
  no configuration or stored-data migration is required.

## v2.1.0-beta.1 — Earlier unpublished candidate

Committed and pushed through `144570b` on `senyo888-patch-1`, with earlier
collection work through `07dc87a`. This candidate remains unpublished: no tag, GitHub Release or HACS
offering. At that checkpoint, published Stable was v2.0.12.

### Accepted Stability Score integration

- Corrects early baseline progress with one clockwise LED per valid sample. Strict
  count/ratio checks keep malformed evidence unlit; the origin clears as collection
  begins. Scored movement and the separate red history track retain their behavior.
- Uses the whole badge action to open a detached details dialog with a visible Close
  button, snapshot label, navigation cleanup and native Diagnostics fallback.
  Readable Diagnostics includes baseline and failure evidence. Refresh exports and
  replace pasted cards; updated Python requires restart, which clears baseline history.
  No configuration migration or control-lane changes are required.

- Retains known failed or missed scheduled sample buckets in memory for the rolling
  72-hour window. A separate thin red track shows that history in non-scored
  collection/evidence states; details give the exact count when marks overlap.
  Backend-owned history is bounded to 432 unique UTC slots, expires with the window,
  and never infers pre-start or offline failures. Successful recovery of a bucket
  clears its failure mark. Restart/reload clears this history with the baseline.
  The Python update requires a restart; no configuration or stored-data migration
  is required. Scoring, score-movement LEDs and control decisions are unchanged.
- Shows collection progress as a clockwise LED fill from the top, using backend
  progress toward the minimum valid-sample requirement. Collection details now show baseline
  progress against that minimum (303), instead of the 432-bucket rolling capacity,
  and explain collection separately from score movement. Outside collection the
  tally is explicitly labelled rolling-window coverage. Incomplete progress never
  fills the whole ring; backend score and evidence transitions remain immediate.
  This presentation-only change preserves scoring, control and entity semantics.
  Regenerate exports and replace pasted Manual cards to receive the updated UI;
  no configuration or stored-data migration is required.
- Restores the accepted shared Diagnostics builder connection so the live sensor
  receives collection progress and scores. Regression checks use the real builder.
- Classifies the isolated scenario tooling for controller packaging and updates
  package-count checks for the two added helpers. V2.1.0 artifacts use the explicit
  `hi-package-public-v21-conventional-1` contract; the V2.0 contract stays unchanged.
  Downstream controller acceptance of the new contract is not yet verified.

- Rejects malformed or out-of-range displayed scores without numeric coercion across
  all four cards. Invalid payloads show a dash, neutral halo and `NO SCORE`, without
  stale healthy text or movement. Valid scores, including zero, remain unchanged.

- Integrates the accepted observational Stability backend, ten-minute UTC sampler,
  bounded diagnostics and readable explanation. Six components use a 72-hour window;
  eligibility needs 303 of 432 valid buckets plus consecutive/balance evidence.
  Configured AQ evidence, penalties, caps and unavailable states stay backend-owned.
- Replaces the historical preview in generated V2 Mobile/Tablet and default gallery
  cards with the accepted score, retained full-circle movement, independent LED
  colours, Partial/reduced-motion treatment and Recent trend details; the later
  correction above uses a detached native dialog with native Diagnostics fallback.
- Preserves control entity IDs/native states, Manual handover, CO-first ordering and
  independent humidifier authority. No configuration or stored-data migration is
  required. Python installation requires a full restart; regenerate exports, replace
  pasted Manual cards and refresh frontend caches. Restart/reload resets in-memory
  score history and movement. Package and card rollback are separate operations.
- Adds the [accepted contract](docs/stability-score-accepted-baseline.md) and
  [synthetic scenario/validation guide](docs/stability-testing.md). Details use a
  native dialog with native more-info fallback. This work is unreleased; earlier preview entries
  below remain historical release truth.

- Extends the existing `v205_release_check` compatibility boundary to v2.1
  beta/rc/stable while retaining v2.0.5–v2.0.12 support. The service name, schema,
  admin requirement, report path and runtime/device-read-only purpose are unchanged.

## v2.0.12 — Published Stable (2026-09-09)

Published as a non-prerelease [GitHub Release](https://github.com/senyo888/humidity-intelligence/releases/tag/v2.0.12).
The exact final package registered after one completed restart in the observed
beta.4-to-Stable update; historical beta validation's two restarts do not establish
an installation rule. No configuration/data migration or Manual-card re-export is
required for v2.0.12; its generated-card bytes are unchanged.

### Historical v2.0.12 candidate preparation

The entries below retain their original candidate scope and evidence limitations;
references to unpublished candidates are historical, not current publication status.

![Humidity Intelligence v2.0.12 release header celebrating repository-level HACS inclusion](assets/release_banner/v2.0.12_release.png)

- Reorganised the README into independent expandable sections after the open
  introduction and support section, retaining safety, installation and migration
  guidance. Version-specific notes link to the published release record.
- Replaced the release header's central glass droplet with the official HI logo,
  retaining the wording and overall composition. Integration branding and generated
  dashboard assets are unchanged.
- Prepared `2.0.12` Stable metadata on the develop-based release lane after RC
  promotion. The RC-to-Stable component delta is the manifest version only;
  documentation and matching tests distinguish preparation from publication.
  The exact final package subsequently registered after one completed restart in
  the validated beta.4-to-Stable update, with diagnostics and release checks passing.
- Advanced the development identity to `2.0.12-rc.1` for the forward promotion from
  `senyo888-patch-1` to `develop`, then `main`. The beta.4-to-RC delta changes only
  manifest identity, release documentation, and associated tests. Beta.4 live
  validation remains bound to its tested package; the RC is a new package digest.
- Recorded the two completed restarts used for beta.4 candidate validation, with
  separate loaded-identity and registration checks. This is not an established
  installation rule for final v2.0.12: its exact package registered after one
  completed restart in the validated beta.4-to-Stable update. Keep rollback copies
  outside `custom_components` so duplicate domains cannot interfere with discovery.
- Humanised the Manual reason field into one coherent explanation of the active mode,
  the ordinary outputs HI will leave unchanged, who remains in control, how to return
  to AUTO, and the continuing CO emergency exception. This is a presentation-only
  change; Manual authority, output behavior, lane order, and safety behavior are
  unchanged.
- Advanced the development identity to `2.0.12-beta.4` so the humanised Manual reason
  wording has a distinct package identity for Home Assistant validation. Earlier
  beta.3 validation remains historical evidence for its exact package and does not
  transfer to beta.4.
- Fixed Manual override so it performs a complete non-CO output handover: pending
  alert, AQ, and humidifier retry work is neutralized; existing fan, switch, and
  humidifier states are left unchanged; raw runtime mode/reason and diagnostics report
  Manual truth; and humidifier observation uses additive `manual_hold` reconciliation
  without claiming an HI command. Native diagnostics, the recorder-safe diagnostics
  entity, support dumps, and the release check expose bounded runtime-control truth.
  The shared privacy-safe runtime-control helper increases the tracked installable
  component payload from 52 files to 53; package paths otherwise remain unchanged.
  CO emergency still forces only its configured
  ventilation outputs to 100%, and normal AUTO persistence resumes after Manual is
  turned off. This does not add temporary manual operation while AUTO remains enabled.
- Advanced the development identity to `2.0.12-beta.3` so the Manual override repair
  and its runtime-control diagnostics have a distinct package identity for Home
  Assistant validation. Earlier beta.2 evidence remains historical evidence for its
  exact package and does not transfer to beta.3.
- Advanced development identity to `2.0.12-beta.2` so the Home Assistant 2026.9
  alignment remains distinct from the earlier beta.1 testing bytes. This was a validation candidate, distinct from the final v2.0.12 package.
- Recorded completed inclusion in the HACS default integration repository, added the
  official My Home Assistant repository button, and replaced normal first-install
  custom-repository instructions with the default-store search and download path.
  Historical V1-to-V2 repository-type migration guidance remains available for users
  who need it.
- Corrected the configured time gate to use Home Assistant local time instead of the
  host or container wall clock. Same-day, inclusive boundary, overnight, spring-
  forward, and both autumn-fold cases are covered without changing lane order, CO
  priority, output ownership, or gate actions.
- Replaced `HITimerSensor` raw sleeper tasks with lifecycle-owned Home Assistant
  one-shot callbacks, aware UTC duration arithmetic, generation invalidation, exact
  expiry, and bounded `remaining` publication no more than once per minute. Timer
  unique IDs, entity IDs, `active`/`idle` states, and reset-to-idle restart behavior
  remain unchanged.
- Prevented pause-timer `active` to `active` countdown-only state events from starting
  a full engine cycle, while retaining immediate evaluation for primary-state changes.
- Extended the backward-compatible `v205_release_check` manifest range and result
  wording through v2.0.12 beta/rc/stable. The service name, schema, admin gate, owned
  report path, runtime/device-read-only side effects, and physical-output limitation
  remain unchanged.
- Kept native diagnostics schema `1`, redaction, aggregate mapped-entity privacy, and
  Inspector compatibility unchanged. The installed integration version continues to
  come from `manifest.json` after the updated package is loaded.
- Aligned setup assistance with Home Assistant 2026.9 child-device Area inheritance:
  it now uses the supported Area Registry lookup and inherits a parent device's Area
  when the child has no Area of its own. Missing, broken, nested, cyclic, or incomplete
  parent metadata produces no inherited Area suggestion, and manual HI mapping remains
  authoritative.
- Added the v2.0.12 release header and aligned README, Pages source, release/user
  checklists, support diagnostics guidance, and issue forms with current HACS and
  v2.0.11 publication truth. Generated-card, gallery-card, and Stability bytes
  remain unchanged.
- A full Home Assistant restart is required after installing changed Python and
  service code. No config-entry, entity-registry, stored-data, threshold, lane-order,
  service-name, or dashboard migration is required, and v2.0.12 requires no Manual-
  card re-export.
- Added a `senyo888-patch-1`-only deterministic package workflow for the separately
  governed HI Lab Controller. It builds from exact tracked Git blobs, emits a strict
  file/hash manifest, reproduces the package before upload, retains the immutable
  Actions artifact for seven days, and attaches GitHub provenance to the manifest.
  This adds no Humidity Intelligence runtime, entity, service, dashboard, HACS,
  version, installation, deployment, rollback, tag, release, or Stable behavior.

## 2.0.11 - 2026-08-11

![Humidity Intelligence v2.0.11 Poetic Justice release banner](assets/release_banner/v2.0.11_release.png)

[![Latest Release](https://img.shields.io/github/v/release/senyo888/Humidity-Intelligence?display_name=tag&sort=semver)](https://github.com/senyo888/Humidity-Intelligence/releases) [![Project Site](https://img.shields.io/badge/Project%20Site-GitHub%20Pages-5aa8d6)](https://senyo888.github.io/humidity-intelligence/) [![License](https://img.shields.io/github/license/senyo888/Humidity-Intelligence)](LICENSE) [![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/senyo888) [![Star Humidity Intelligence](https://img.shields.io/badge/Star%20%2F%20Support-Humidity%20Intelligence-2ea44f?logo=github&logoColor=white)](https://github.com/senyo888/humidity-intelligence)

- Published **Poetic Justice**, stable identity `2.0.11`, on 11 August 2026 as a
  non-prerelease GitHub Release and immutable tag from exact commit
  `0dd3e68ab9f35608641dc64efc4b2c4bfacb06ce`. The release contains the bounded
  post-v2.0.10 Stability badge correction and extends the existing
  `v205_release_check` range through v2.0.11 beta/rc/stable. Humidity Intelligence was
  subsequently included in the HACS default integration repository; that distribution
  milestone does not rewrite the v2.0.11 tag or package bytes.
- Restored the established Stability preview badge treatment in generated V2 cards:
  the name's `grid-area` is now the quoted string `'n'`, preventing Home Assistant's
  YAML parser from coercing it to Boolean `false` and creating an implicit second
  button-card grid column. This returns the fixed-width 82px circle and its
  `Stability Score` wording to their shared centred layout without widening or
  stretching the badge. The original seven LEDs and neutral-white six-second breathing
  shimmer remain active when future v2.1 diagnostics are absent. The badge reads
  `2.1 / PREVIEW` through a dedicated preview class, so the familiar visual treatment
  does not claim that a completed backend score exists. An explicitly present but
  empty or malformed nested `stability_score` payload degrades to `NO SCORE`;
  collecting and unavailable diagnostics remain explicit, while real backend score and
  classification values keep their existing gauge colours. Reduced-motion preferences
  disable the shimmer.
  This is a presentation-only correction: Stability remains passive, no score is
  calculated in the card, and runtime decisions, lanes, outputs, entities,
  configuration, and services are unchanged. Existing Manual cards require a fresh
  export, complete YAML replacement, and browser/app refresh.

## 2.0.10 - 2026-08-10

![Humidity Intelligence v2.0.10 release banner](assets/release_banner/v2.0.10_release.png)

[![Latest Release](https://img.shields.io/github/v/release/senyo888/Humidity-Intelligence?display_name=tag&sort=semver)](https://github.com/senyo888/Humidity-Intelligence/releases) [![Project Site](https://img.shields.io/badge/Project%20Site-GitHub%20Pages-5aa8d6)](https://senyo888.github.io/humidity-intelligence/) [![License](https://img.shields.io/github/license/senyo888/Humidity-Intelligence)](LICENSE) [![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/senyo888) [![Star Humidity Intelligence](https://img.shields.io/badge/Star%20%2F%20Support-Humidity%20Intelligence-2ea44f?logo=github&logoColor=white)](https://github.com/senyo888/humidity-intelligence)

- Fixed a diagnostics privacy gap found during Stable-instance forward validation:
  native diagnostics now report mapped runtime entities only as aggregate availability
  counts, and `dump_diagnostics` no longer emits mapping keys. Entity-ID-shaped map
  keys and mapped entity values are not retained in either sanitized support export.
  The HI Support Bundle Inspector accepts the privacy-safe aggregate schema. This
  changes diagnostics presentation only; control decisions, mappings, entities, and
  outputs are unchanged.
- Clarified the project-wide release boundary: HA Lab deploy, restart, playback, and
  soak evidence is optional advisory context. A pass, failure, blocked run,
  incomplete matrix/soak, or absence of Lab evidence is not a promotion, PR, tag,
  GitHub Release, HACS publication, or Stable-release blocker. Canonical validation,
  review, CI, version governance, and explicit maintainer gates remain unchanged.
- Advanced the implementation identity to `2.0.10-beta.7`. Backend-authored reason
  copy now reads as natural, complete household sentences while preserving one
  `hi.reason.v1` role and truth per line. Cause and action remain separate; every
  retained action is independently scoped so bounded compaction cannot leave an
  orphaned conclusion. Humidifier demand wording names the adjusted profile demand
  start and recovery-off thresholds without misreporting them as the displayed target
  floor, and observed Home Assistant output state retains the physical-moisture
  limitation. The schema, code vocabulary/meanings, argument semantics, technical
  reason state, lane ordering, thresholds, gates, service dispatch, and entity
  semantics are unchanged; bounded presentation line grouping may split differently.
- The beta.7 candidate supersedes beta.5's deliberate second humidifier row: V2
  Mobile, V2 Tablet, and
  both canonical gallery templates now present ventilation and humidifier chips in
  one horizontally scrollable Current Air Control row. `On` and `Requested` are cyan;
  `Idle`, `Retrying`, `Stopping`, and `Isolated` are amber; `Fault` and `Degraded` are
  red; and `Unknown` is grey. Existing Manual cards require
  a fresh export and full YAML
  replacement. A packaged Python update requires a full Home Assistant restart; no
  config-entry, registry, stored-data, service, threshold, or lane migration is
  required. Beta.6's invalidated cadence transfers no validation or soak credit.
- Advanced the implementation identity to `2.0.10-beta.6` with backend-owned
  reason language harmonisation after live
  review found that the inherited AQ-plus-humidifier explanation still read as
  joined diagnostic records. AQ observation and selected action remain adjacent
  but retain separate `observed`/`why` and `selected`/`action` contract lines:
  `Downstairs IAQ is 34, at or below the response point of 60.` followed by
  `For Downstairs, HI selected 66% for ...`. Concurrent humidifier truth now
  continues naturally with `Separately, Downstairs needs humidification ...`,
  while every split line remains independently scoped by its resolved level. The
  retained pair preserves thresholds and reconciliation truth, and an observed-on
  claim keeps its physical-output limitation. Retry, isolation,
  unavailable, and fault copy replaces internal terms such as `bounded retry`,
  `output mismatch`, and `service calls are suppressed` with calm direct language.
  The `hi.reason.v1` schema, line codes, roles, scopes, truth values, arguments,
  maximum bounds, technical reason state, lane selection, dispatch, and entity
  semantics are unchanged. Presentation ordering is intentionally hardened: AQ levels
  are explicitly ordered Downstairs
  then Upstairs even if input details arrive reversed. Long multibyte friendly-output
  summaries fall back to a generic count, and the existing stable retention priorities
  compact any remaining UTF-8-heavy explanation before the 4 KiB contract boundary,
  preserving retained-line semantics and original order instead of dropping
  `display_reason`. Existing V2 and Manual cards consume the revised backend
  attribute automatically; no card replacement, frontend-cache clear, configuration
  migration, or entity migration is required. A packaged Python update requires the
  normal Home Assistant restart. The committed beta.5 identity and its evidence must
  not be overwritten or transferred. Beta.6 is a fresh local identity; push,
  deployment, playback, and soak remain separate gates.
- Advanced the implementation identity to `2.0.10-beta.5` and tightened the V2
  Current Air Control chip strip for mobile readability. Humidity
  Danger chips now stop after the resolved alert type, room, and zone; measurements
  and thresholds remain intact in backend alert telemetry and the plain-language
  explanation. Other alert contexts are not shortened.
  Humidifier chips now read `Downstairs Humidifier` or `Upstairs Humidifier`, and the
  Home Assistant-observed `output_on` state is presented as `On`. When Zone 1 or Zone
  2 and a humidifier lane are active together, humidifier telemetry moves to a second
  row so the independent control families remain visually distinct. V2
  Mobile, V2 Tablet, and canonical gallery cards stay aligned. Existing pasted Manual
  cards must be refreshed/exported and re-copied to receive this presentation-only
  change. There is no Python runtime, entity/config migration, lane-order, or
  output-behaviour change; a future versioned HACS package should still follow the
  normal full-restart installation path.
- Advanced the implementation identity to `2.0.10-beta.4` and completed the
  backend-owned alert-lane wording catalogue. Zone and air-quality headlines now
  explicitly say `response lane selected`; alert headlines use `High humidity alert
  lane selected`, `Mould alert lane selected`, or `Condensation alert lane selected`,
  with the first explanation sentence stating the selected Danger or Risk alert.
  Visible mould prose translates internal ordinal levels into Normal, Watch, Risk,
  or Danger ranges while bounded numeric values remain available in structured
  `display_reason` arguments for deterministic traceability and future localisation.
  Friendly room/zone/output names remain resolved, sanitized labels with generic
  fallbacks, and raw entity IDs remain prohibited. This is presentation-only: lane
  priority, thresholds, output selection, and service dispatch are unchanged. Entity
  identity, state, schema, and structured truth semantics are unchanged; backend
  presentation text changes intentionally. Card YAML, configuration, and stored data
  are unchanged. The humidity profile label is retained only as a private presentation
  fact from the exact profile used to calculate that alert threshold, so no public
  alert-telemetry key is added and the label cannot drift from its threshold. A full
  Home Assistant restart is required to load beta.4 Python;
  no card replacement, frontend-cache refresh, or migration is required.
- Moved the exact 52-file installable integration payload into the conventional
  `custom_components/humidity_intelligence/` layout and removed HACS
  `content_in_root`. HACS, Hassfest, release checks, tests, scripts, and documentation
  now validate the tracked package directly instead of constructing a temporary CI
  package. The existing component icon and logo now live under the supported local
  `brand/` subdirectory, as a byte-identical install mirror of the repository brand
  source, so HACS and Home Assistant can discover them without increasing the package
  count. The integration installation root is unchanged, although those two asset
  paths move. This brand-only correction adds no restart or frontend-cache requirement;
  a full Home Assistant restart remains required for the cumulative beta.3 code update.
  No config, entity, or stored-data migration is required.
- Made every material humidifier explanation independently recognizable as
  `Humidifier response — {resolved label}: ...`. Demand thresholds, Home Assistant
  dispatch evidence, observed output state, retry/fault/isolation truth, and the
  physical-moisture caveat remain distinct; long configured labels split into two
  self-contained bounded lines. Known unavailable service/entity evidence now states
  that no request was sent, and inactive isolation remains visible exactly once on
  gate and CO paths. This changes backend presentation text only, requires no
  generated/Manual-card replacement or frontend cache refresh, and does not change
  control, entity state, configuration, or deterministic lane ordering.
- Added the versioned backend-owned `hi.reason.v1` presentation contract as the
  `display_reason` attribute on the existing Air Control Reason entity. The existing
  state, `full_reason`, truncation behavior, and `humidifier_status` remain backward
  compatible; invalid presentation data is omitted without interrupting control.
- Added plain-language backend presentation for normal, disabled, manual, pause,
  time/presence
  gates, unavailable presence, unavailable telemetry, zones, air quality, mapped and
  degraded alerts, CO emergency, output isolation, and humidifier reconciliation.
  Ventilation copy reports selected output intent because current fan writers do not
  expose dispatch or observed-state confirmation; humidifier copy retains its stronger
  requested/observed/physical-output distinctions.
- Replaced the V2 Mobile, Tablet, and canonical gallery reason composers with one
  strict `hi.reason.v1` consumer. The reason area now renders only the escaped
  backend headline and ordered line text, always keeps calm neutral explanations
  visible, and atomically falls back to escaped `full_reason`, state, or `Reason
  unavailable.` for absent, malformed, or future contracts. The 60-pixel scrolling
  viewport remains; V1 Mobile is unchanged.
- Classified unavailable-only presence evidence as degraded `presence_unavailable`
  presentation without changing the existing fail-closed gate effect. One present
  source still allows control, and CO emergency continues to bypass gates.
- Advanced the implementation identity to `2.0.10-beta.3`. Beta.1 and beta.2 evidence
  remain historical evidence for their exact commits; the incomplete beta.2 soak was
  superseded rather than failed. Beta.3 requires renewed package-layout,
  reason-contract, runtime-invariance, generated-UI, privacy, and HA Lab evidence
  before promotion.
- Converted the legacy `create_dashboard` service into an admin-gated,
  compatibility-only guidance action. It now fails safely before mapping, rendering,
  Lovelace imports, notifications, or filesystem writes and directs users through
  `refresh_ui`, `view_cards`, and Home Assistant's Manual-card workflow. New setup no
  longer offers automatic dashboard creation; older stored selections remain inert
  without migration.
- Removed dashboard ownership and unsupported dashboard-delete behavior from
  `purge_files` and config-entry removal. HI-generated exports are explicitly
  Manual-card fragments, not complete dashboard documents; Home Assistant dashboards
  are retained and remain user-managed. A full Home Assistant restart is required to
  load the changed Python service behavior.
- Separated humidifier demand from command dispatch and Home Assistant-observed
  output state. The existing humidifier-active helpers now mean effective demand
  after normal runtime gates and before humidifier-output isolation; they no longer
  imply that a device is physically producing moisture.
- Added deterministic per-output reconciliation for configured `humidifier`, `fan`,
  and `switch` outputs. Demand-active/output-off mismatches receive one immediate
  command and at most two delayed retries, with confirmation windows, bounded
  backoff, fault latching, recovery on later observed-state changes, and no blind
  turn-on while an output is missing, unknown, or unavailable.
- Added configured humidifier outputs as evaluation sources so output state changes
  request prompt coalesced reevaluation. The normal engine interval remains the
  periodic safety net after missed events, restart, reload, or availability recovery.
- Aggregated shared humidifier outputs before dispatch so two lanes produce at most
  one non-conflicting output write per cycle and one recovering lane cannot turn off
  an output still demanded by the other. Cross-family or active cross-entry output
  ownership is suppressed and reported as degraded.
- Added sanitized runtime, native-diagnostics, diagnostics-sensor, self-check, and
  release-check reconciliation truth: desired/observed categories, last command
  intent/result/time, attempt state, mismatch age, fault category, and bounded
  history without configured output entity IDs. These surfaces can prove HI demand,
  dispatch intent, and Home Assistant-observed state; they cannot prove physical
  moisture production.
- Updated generated V2 Mobile and Tablet chips/reason text plus the canonical gallery
  YAML examples to distinguish Requested, On, Idle, Isolated, Retrying,
  Stopping, Unknown, Degraded, and Fault states. V1 Mobile is unchanged. Existing
  pasted Manual cards must be re-exported and re-copied to receive the new display
  contract.
- Extended the backward-compatible `v205_release_check` service contract through
  the v2.0.10 beta/rc/stable line without renaming the service. The branch now
  carries explicit `2.0.10-beta.3` manifest identity for renewed HA Lab beta validation.
  No config/options schema, stored-data migration, or entity creation is part of
  this unreleased implementation slice.

## 2.0.9 - 2026-07-28

- Added the optional HI Support Bundle Inspector to the Pages artifact as a
  separate, noindex preflight at `/humidity-intelligence/inspector/`. Diagnostic parsing and
  handoff generation remain browser-local with zero automatic or network
  diagnostic-content egress; the only export is user-triggered copying of the
  allowlisted handoff. Native Home Assistant diagnostics remain the preferred
  support attachment and the repository/Wiki remain support truth. Wiki update
  status: `updated`; existing diagnostics guidance remains authoritative, and the
  Services Reference now documents the final external service permission boundaries.
  Release-documentation status: `updated` by this entry.
- Set integration metadata to stable `2.0.9`, aligned the release documentation, and
  extended the backward-compatible `v205_release_check` manifest contract through
  the v2.0.9 beta/rc/stable line. GitHub Releases and HACS remain the authoritative
  publication and installed-package records.
- Removed the HACS `country` metadata so Humidity Intelligence can be listed
  globally instead of being limited to the GB store scope.
- Restricted custom filenames for `dump_diagnostics` and `v205_release_check` to
  the exact lowercase `humidity_intelligence_*.json` namespace so those report
  writers cannot overwrite unrelated basename files in the Home Assistant config
  folder. Defaults are unchanged. Automations or scripts using another custom
  report filename must be updated, and Home Assistant must be fully restarted after
  installing the package update; a config-entry reload alone is insufficient.
- Moved caller-selectable diagnostics and release-check reports into the owned
  `<config>/humidity_intelligence/exports/` directory with descriptor-relative
  no-follow directory creation, same-directory atomic replacement, and no config-root
  fallback. Existing config-root reports are retained without automatic migration.
  Report consumers must update their full path. Concurrent writes are serialized and
  the last atomic replacement wins. Entry-scoped purge does not delete export reports;
  only unscoped all-entry purge may remove the exact default diagnostics export,
  while release-check and custom reports remain retained.
- Completed the runtime-owned artifact namespace: the fixed entity-bearing
  `self_check` report now uses the secure report writer at
  `<config>/humidity_intelligence/exports/humidity_intelligence_self_check.json`,
  while generated `dump_cards`, `view_cards`, setup/options, and release-test card
  YAML now writes under `<config>/humidity_intelligence/ui/`. Startup refresh remains
  cache-only. Existing root
  JSON/YAML is retained without copy, dual-write, symlink, move, or automatic
  deletion; consumers must update paths after verifying fresh owned-directory output.
- Clarified the setup/options UI and service/support guidance for existing users:
  first-run and options notifications point to exact owned UI paths, `dump_cards`
  versus `view_cards` notification behavior is explicit, legacy root cards are marked
  stale, and retained-file manual cleanup is documented without wildcard or
  registered-dashboard deletion.
- Added descriptor-relative, no-follow, same-directory atomic YAML replacement with
  directory/file identity revalidation and no config-root fallback. External
  `self_check`, `dump_cards`, and `view_cards` calls now require authenticated admin
  context before work begins; trusted integration-owned UI regeneration calls the
  internal exporter directly. Adding a second entry re-exports all loaded entries
  with qualified card names; removing back to one re-exports the remaining entry
  with unqualified names while retaining the remaining entry's superseded qualified
  files for exact purge.
- Narrowed cleanup to exact owned artifacts. Entry-scoped purge may remove the
  selected entry's default and release-test card exports plus its registered
  dashboard, but no reports. Unscoped all-entry purge may also remove the fixed
  default diagnostics and self-check reports. Config-entry removal separately owns
  only the removed entry's exact default/release-test card exports and registered
  dashboard. Custom card/report names, release-check reports, remaining-entry
  superseded qualified files, and legacy root artifacts remain retained.
- Required authenticated admin user context for every `dump_diagnostics` and
  `v205_release_check` call. Non-admin, unknown-user, and contextless background
  callers are rejected before report lookup, cache work, path resolution, writes, or
  notifications. Direct authenticated admin UI/API calls remain supported.
- Required admin user context for targeted and all-entry `pause_control` /
  `resume_control` calls, explicit `create_dashboard`, and `purge_files`. Existing
  background automations/scripts whose action context has no `user_id` can no longer
  invoke those mutation services, even when configured by an admin. Use an
  authenticated admin UI or API session; any future automated trusted route requires
  separate design approval. First-run dashboard creation remains available through
  the trusted config-entry setup path.
- Required authenticated admin user context for every external `flash_lights`,
  `create_local_backup`, and `list_saved_versions` call. Non-admin, unknown-user,
  and contextless callers are rejected before light, snapshot, or inventory work.
  `list_saved_versions` remains read-only but is gated because its persistent
  notification exposes package-local snapshot metadata. Engine-owned visual alerts
  use a separate trusted internal helper after deterministic lane selection, so
  alert continuity, entity semantics, and lane ordering are unchanged.
- Made `purge_files` validate its complete fixed set of direct HI-generated file and
  configured-dashboard targets before mutation, publish the exact existing target
  preview with a blocking notification, reject unsafe/non-regular filesystem
  candidates, and report file or dashboard deletion failures as an incomplete purge.
- Escaped dynamic room, target-profile, condensation, and mould text in the V1 Mobile
  source and gallery templates. V1 Mobile remains exportable through v2.0.9 but is
  deprecated for new dashboards in favor of V2 Mobile; removal is deferred to a
  separate v2.1 migration proposal. Existing pasted V1 cards must be re-exported and
  re-copied to receive the escaping fix.
- Redacted private Home Assistant URLs and hosts, local network addresses, bearer
  credentials and tokens, device IDs, local user paths, and Home Assistant entity IDs from
  locally generated issue-triage body summaries before Markdown/HTML escaping.
  Public issue links remain available for maintainer triage.

## 2.0.8 - 2026-07-05

- Declared Home Assistant `2026.5.1` as the minimum HACS install/update
  compatibility floor and surfaced the requirement in installation guidance.
- Migrated computed humidity, target, drift, and delta sensor percentage units from
  the deprecated Home Assistant `PERCENTAGE` unit constant to
  `UnitOfRatio.PERCENTAGE` for Home Assistant Core `2026.7` compatibility, with a
  legacy `%` fallback for older supported Core versions. Entity IDs, values, lane
  ordering, services, diagnostics semantics, and generated-card display behavior are
  unchanged.

- Added a first-run welcome page before Frontend Dependencies that explains the
  staged setup method, with README guidance and telemetry copy updated so users
  can safely save a small initial sensor set and return through Options later.
- Fixed Temperature Slope setup/options submission so collapsed Advanced source
  lists that submit empty fall back to the configured temperature sensors instead
  of re-rendering the same form with a hidden validation error.
- Added Home Assistant Area/Label setup assistance for telemetry configuration:
  HI can use registry metadata to suggest room/level defaults and diagnostics
  mismatch counts, while saving only explicit HI telemetry fields. Areas and Labels
  are advisory only and do not affect lane ordering, entity semantics, generated-card
  truth, output control, or migration behavior.
- Blocked default generated V2 dashboard YAML from shipping runtime mutation controls:
  pause/resume and the standalone View Cards service button are now
  read-only/default-safe surfaces. The System and Manual buttons keep the
  v2.0.7 tap-to-toggle helper behavior, and the output details expander keeps
  the v2.0.7 UI-only helper toggle so the bottom Outputs section still opens
  from the card. Backend services remain available through Home Assistant
  service/admin workflows.
- Replaced the generated V2 Pause LIVE tile with a passive compact
  gauge-style Stability preview badge. The badge reads future v2.1 Stability
  Score diagnostics from the existing HI diagnostics sensor when present,
  otherwise it degrades without calculating scores, requiring a new sensor, or
  creating a control path. Current/complete Stability shimmer is paced at 10 beats
  per minute with a 6 second animation cycle.
- Hardened the Stability preview fallback so null or empty future score values stay
  in the default future/preview state instead of rendering as a real score of zero,
  and aligned the tablet/gallery System and Manual card glow with the mobile layout.
- Made Home Assistant setup-assist suggestions an explicit telemetry form preview
  action so advisory Area/Label-derived defaults are reachable without changing the
  normal save path.
- Kept global pause/resume support, but global all-entry pause/resume calls now
  require an admin user context. Per-entry calls remain scoped to the supplied
  config entry.
- Hardened release hygiene and support output handling: the tracked secret scan now
  fails closed when no tracked files are selected, issue-triage reports are written
  through a confined private atomic writer, and diagnostics/support exports favor
  sanitized structure/count/status summaries and redaction. `self_check` and
  release-validation reports may still include configured/generated entity IDs needed
  to debug missing mappings, so treat those exports as local/private until reviewed or
  sanitized before public sharing.
- Expanded issue-triage public-safety checks to reject macOS, Linux, and Windows
  local absolute paths, and bucketed mapped runtime entity state in native diagnostics
  into privacy-safe availability categories instead of exposing raw Home Assistant
  state text.
- Extended the existing `v205_release_check` manifest-version contract to accept
  the v2.0.8 beta/rc/stable line while preserving the backward-compatible service
  name.
- Release-candidate preparation impact: manifest metadata is stable `2.0.8`, while
  GitHub release publication, tagging, branch promotion, and the user-facing package
  record stay with the normal maintainer approval flow.
- Runtime impact: deterministic lane ordering, output-writer boundaries, entity
  semantics, and migration shape stay aligned with the existing backend contract.
  Generated dashboards should be refreshed or re-exported after update when users rely
  on default V2 cards or pasted Manual-card YAML.

## 2.0.7

- Promoted integration metadata to stable `2.0.7`.
- Added a GitHub Pages SEO landing site for search discovery, with static public
  copy, the Humidity Intelligence logo, wide home-telemetry hero artwork,
  sitemap/robots crawl helpers, structured search metadata, pinned Pages workflow
  actions, README routing, and repository source-of-truth boundaries. Runtime
  behavior, entity semantics, generated dashboards, HACS metadata, and migration
  requirements are unchanged.
- Documented HA Lab as advisory Operational Beta Validation Infrastructure and added
  PR/release-governance wording for reporting sanitized HA Lab evidence without
  changing runtime, UI, entity semantics, migration, or release authority.
- Hardened visual-alert service validation, diagnostics credential-key redaction,
  generated V2 card HTML rendering, and local issue-triage report escaping without
  changing deterministic lane ordering, entity semantics, or migration behavior.
- Fixed PM2.5 aggregate runtime truth by ensuring new PM2.5 aggregate sensors use canonical PM25 entity slugs and by normalizing existing HI PM2.5 aggregate entity IDs from `pm2_5` to `pm25` during setup.
- Hardened generated-card AQ output details so unresolved optional AQ aggregate rows
  are pruned instead of rendering stale `Entity not found` rows, and added
  generated-card entity reference availability checks to `self_check` and
  `v205_release_check`.
- Expanded generated-card entity reference checks so stale IDs embedded inside
  generated-card JavaScript/string expressions are reported, not only YAML `entity:`
  rows.
- Filtered generated-card release-validation extraction so JavaScript service names,
  predicate prefixes, object properties, and entity-prefix strings no longer fail
  generated-card entity availability checks.
- Recorded HA Lab advisory validation for commit `55dc2b9`: lab identity, HI
  presence/diagnostics, scenario-matrix read-only baseline, and Stage 3 six-sensor
  runtime-readiness checks passed after lab-only deploy and manual restart, without
  stable-instance access, service calls, helper mutation, dashboard mutation,
  restart, reload, or output writes by Codex.
- Added diagnostics, `self_check`, and `v205_release_check` reporting for PM2.5
  aggregate entity-ID normalization conflicts when a canonical `pm25` target entity
  already exists.
- Sanitized generated V2 card templates, gallery exports, and test fixtures so
  public artifacts use canonical HI placeholders instead of maintainer-local
  presence, alarm, tracker, or room-sensor entity IDs.
- Refined generated V2 Current Air Control cards so degraded or unmapped alert
  candidates no longer occupy primary chip-row space; no-automation context remains
  visible in reason text.
- Fixed generated V2 Current Air Control cards so missing or unavailable
  `sensor.air_control_mode` no longer falls back to `normal` / `READY`; backend
  `telemetry_unavailable` now renders as explicit degraded UI truth ahead of stale
  helper-derived alert or AQ display state.
- Kept startup UI refresh option semantics deterministic by removing the
  unconditional startup `dump_cards` task; startup now follows the configured
  `auto_refresh_ui_on_startup` refresh path, while explicit UI install,
  option-visibility changes, and manual `dump_cards` still write card files.
- Added Configuration Walkthrough links to setup Frontend Dependencies, post-configuration Frontend Dependencies, and final UI export guidance.
- Added GitHub Wiki support-manual routing from the README, including configuration, services, diagnostics, generated dashboard, HACS/update, AQ/CO safety, troubleshooting, and release-validation guidance.
- Added release/PR checklist support for recording Wiki update status as `updated`, `no-op`, or `blocked` when public manual guidance is affected.
- Added a Wiki Services Reference, footer navigation across public Wiki content pages, and a Wiki banner asset for a clearer support-manual experience.
- Declared native Home Assistant diagnostics as an integration after-dependency so hassfest accepts the diagnostics support surface without changing runtime control behavior.
- Changed generated V2 Current Air Control cards so red control-row styling follows selected alert/CO runtime truth, while degraded or unmapped alert candidates remain in reason text instead of command-state red.
- Moved optional Level 1 / Level 2 display-label editing into setup Zones and post-configuration Zone Options before Zone 1 / Zone 2 editing; labels are sanitized, fallback to `Level 1` / `Level 2`, and affect generated-card/config-flow/support display text only.
- Migration note: users with manually referenced PM2.5 aggregate entity IDs using `pm2_5` should update those references to `pm25` after restart; generated cards should be regenerated/re-copied when PM2.5 aggregate surfaces are used.

## 2.0.6

- Promoted integration metadata to stable `2.0.6`.
- Added a degraded `telemetry_unavailable` runtime mode when required humidity or configured temperature telemetry is unavailable, standing down lower-priority control lanes instead of reporting a normal/all-clear state.
- Fixed global gate preemption so an active humidity-danger alert lane clears its active alert switch, held alert context, and Current Air Control alert chip when the gate takes authority.
- No migration is required for the global gate preemption fix; after updating HI, reload/restart Home Assistant, then run `humidity_intelligence.dump_cards` or re-copy any pasted dashboard YAML and refresh dashboard/browser cache to see the Current Air Control card update.
- Fixed CO emergency clearing so HI schedules a recheck at the two-minute clear deadline instead of waiting for the next normal control interval.
- Added direct backend simulation validation for `HI Air Control Mode` and `HI Air Control Reason`, covering normal, telemetry unavailable, zone, AQ, gate, and opt-in CO pressure scenarios without adding runtime fake telemetry paths.
- Fixed setup/options telemetry add and edit pages so users can cancel back to the previous telemetry page without losing already-saved flow data, with explicit close-without-saving confirmation on HI-controlled Cancel actions.
- Fixed Zone 2 setup/options defaults and trigger labels so Zone 2 trigger ownership is shown and stored as Zone 2 / Level 2 unless explicitly changed.
- Added explicit local HI-only snapshot services for advanced maintenance: `create_local_backup` and `list_saved_versions`.
- Exposed compact local snapshot status through diagnostics, self-check, and optional release-check freshness inputs.
- Kept local snapshot support manual and package-local only; no restore flow, automatic rollback, HACS interception, startup snapshotting, or whole-instance backup behavior is included.
- Added a Community Ideas & Proposals issue form for ideas, dashboard suggestions, compatibility requests, documentation improvements, diagnostics/support-flow ideas, and automation/control suggestions.
- Updated contributor, support, and report-only triage wording so community ideas remain manual intake signals, not implementation authority.
- Added clean-install setup/repair guidance for the `HI House Humidity Drift 7d` Statistics helper dependency.
- Added a non-blocking Home Assistant Repairs issue only when `sensor.house_humidity_mean_7d` is missing.
- Differentiated missing helper, helper not ready or unavailable, non-numeric helper, low history coverage, and invalid source states without fabricating drift values.
- Refined optional Current Air Control temperature chip colours to use backend-owned seasonal cold, comfort, warm, and hot boundaries.
- Retuned Spring and Summer temperature chip comfort/warm bands while keeping the backend-owned seasonal boundary model unchanged.
- Exposed the resolved temperature warm boundary through comfort sensor attributes and diagnostics so generated cards read seasonal thresholds from backend truth.
- Kept setup/options Frontend Dependencies pages frontend-only; drift dependency truth remains available through diagnostics, self-check, release-check, drift sensor attributes, and Repairs.
- Preserved the existing drift calculation and legacy `sensor.house_humidity_mean_7d` compatibility.
- Kept lane ordering, AQ, humidifier, alert, output, migration, restore, HACS update, and runtime-control behavior unchanged except for the explicit `telemetry_unavailable` mode/entity truth correction.

## 2.0.5

- Reorganised setup and options so essentials stay visible while tuning controls move behind Advanced sections.
- Changed Advanced tuning from submit-gated reveal toggles to in-form collapsible sections so tuning controls open and retract immediately without changing saved runtime behavior.
- Added recommended-default guidance across setup/options without changing deterministic runtime behavior.
- Added `show_output_entity_details` as a UI-only generated-card option; new installs default to the cleaner V2 output display unless it is enabled.
- Made `Thresholds & Comfort` easier to scan by keeping comfort mode visible and moving custom comfort/threshold tuning into Advanced.
- Changed first-install UI export default to `v2_tablet`.
- Kept custom humidity target bounds behind Advanced in post-configuration Global Gates and reviewed setup/options parity for the v2.0.5 UX flow.
- Preserved canonical `dump_cards` behavior: unscoped exports all cached/generated layouts; scoped `layout` exports only the specified layout.
- Preserved deterministic runtime lane ordering, alert hierarchy, CO emergency behavior, humidifier independence, and public entity semantics.
- Added `v205_release_check`, a read-only Home Assistant service for test-repo validation of the v2.0.5 generated-card and `dump_cards` contracts.
- Changed setup/options dependency display, `self_check`, `v205_release_check`, and `dump_diagnostics` frontend dependency reporting to use the same Lovelace resource inspection path via `LOVELACE_DATA.resources.async_items()`, returning detected URLs or a non-blocking `not_inspectable` status instead of legacy false negatives.
- Added native Home Assistant diagnostics for Humidity Intelligence config entries so users can download a redacted support file for GitHub issues.
- Updated issue templates and local issue triage to prefer attached native Home Assistant diagnostics, suggest `has-diagnostics` when present, and suggest `needs-bundle` for bug/support reports without one.
- Hardened `HI House Humidity Drift 7d` so missing or unavailable `sensor.house_humidity_mean_7d` statistics dependency is reported in sensor attributes, `self_check`, `v205_release_check`, and diagnostics instead of failing silently.
- Fixed calculated room temperature slope sensors so they publish a seeded state immediately after setup instead of waiting for a later source update, preventing restored-but-unavailable slope chips after HI restarts.
- Fixed calculated temperature slope diagnostics mapping so every configured slope source prefers Home Assistant's registered entity id when it differs from the predicted `sensor.hi_*` fallback.
- Promoted integration metadata to stable `2.0.5`; branch/version governance now allows beta, rc, or stable labels on `senyo888-patch-1`, rc or stable labels on `develop`, and stable releases on `main`.

## 2.0.4

- Promoted integration metadata to stable `2.0.4`.
- Added alert-to-zone binding for humidity, mould, and condensation alerts so the originating room resolves to its configured zone boost level.
- Added mould risk and condensation risk alert trigger types alongside the existing danger triggers.
- Enforced deterministic priority across CO emergency, humidity danger, mould danger, mould risk, condensation danger, condensation risk, Zone 1, Zone 2, AQ, and normal lanes.
- Added deterministic multi-alert conflict reporting in the reason panel and debug logs.
- Added the `auto_refresh_ui_on_startup` option, enabled by default, to refresh HI UI mapping shortly after Home Assistant startup without blocking startup.
- Removed the HACS URL from frontend dependency flow output while retaining HACS detection.
- Fixed alert flash color payloads so internally triggered visual alerts send RGB lists accepted by Home Assistant service validation.
- Added user-friendly headers to V2 card YAML exports with Manual-card paste instructions, `dump_cards` refresh guidance, and frontend dependency reminders.
- Fixed alert flash payloads so optional visual-indicator power entities are omitted when unset, avoiding schema errors and repeated debug logs.
- Refined Air Control UI chips so AQ and humidity rows use House, Upstairs, Downstairs ordering and removed the Kitchen temperature-slope chip from the humidity row.
- Refined Air Control humidity chips to use configured zone-room humidity telemetry, skip legacy bespoke delta chips, and list room humidity deltas alphabetically.
- Added an optional Air Control temperature chip row controlled from Temperature Slope settings, showing house/level temperatures, configured zone-room temperatures, and room temperature slopes.
- Added automatic/custom temperature comfort configuration with runtime comfort sensors used by V2 temperature chip colours.
- Expanded post-configuration zone editing so humidity high, air quality, condensation risk, and mould risk thresholds remain editable per zone.
- Fixed calculated temperature slope chip fallback to use Home Assistant slug-compatible generated slope entity IDs and configured slope source checks.
- Renamed user-facing dependency wording to Frontend Dependencies across setup, options, services, self-check output, and docs.
- Added README v2.0.4 upgrade guidance to run `humidity_intelligence.dump_cards` and paste the generated YAML into existing Manual dashboard cards for UI changes.
- Enlarged the HI icon/logo artwork within the required 256x256 canvas so it appears larger in Home Assistant and HACS surfaces.
- Clarified Global Gates target-profile labels as `Humidity Intelligence target profile mode` and `Humidity custom target`, and added explicit alert visual rule removal in setup and options flows.
- Simplified alert chipsets so they render only the alert lane/status chip and the resolved alert source/context chip.
- Changed humidity/mould/condensation visual alerts to flash 10 times, restore prior light state, wait 30 minutes, and repeat only while the same alert remains active.
- Expanded diagnostics with target profile mode, active profile/season/custom target, zone/alert mappings, visual alert config, active alert resolution, unavailable entities, and warnings.
- Reduced live `HI Diagnostics` state attributes to a compact recorder-safe summary; full diagnostics remain available from `dump_diagnostics`.
- Fixed alert helper switch churn so active alerts no longer flip their UI helper switches off/on during every evaluation cycle.
- Added single-flight automation evaluation and stopped internal status helper switches from retriggering evaluation, preventing alert-clear dogpiles when humidity returns to normal.
- Fixed startup UI refresh scheduling to use Home Assistant's thread-safe task creator, preventing unsafe `hass.async_create_task` calls during startup.
- Fixed startup UI refresh cleanup so Home Assistant builds where `hass.create_task` returns no task handle do not raise during the startup event.
- Removed custom trigger entities and custom binary sensor alert configuration so alerts remain internally calculated from HI telemetry, risk logic, and room/zone resolution; legacy custom alert rows are stripped from config-flow saves.
- Removed CO output-device selection from the main alert flow; CO Emergency now uses configured CO telemetry and existing configured ventilation outputs.
- Added clearer zone boost guidance and warnings when boost levels are not higher than normal zone fan levels.
- Added an alert handling setting for internally calculated humidity, mould, and condensation alert handling while keeping CO Emergency independent.
- Fixed alert boost hold behavior so selected alert zone outputs are not returned to auto while the alert lane is active.
- Changed alert conflict handling to keep the current actionable alert boost until that originating alert clears, unless a higher-priority alert appears.
- Changed unmapped/degraded alert handling so unsafe alert candidates are reported in the reason text while automation continues to the next eligible priority.
- Added degraded-mode handling when an alert sensor, room, zone, or output mapping is incomplete.
- Fixed built-in humidity, mould, and condensation alert candidates so they enter the alert lane, resolve to the mapped zone boost level, and populate `HI Active Alert Context` even when no matching explicit alert row is configured.
- Fixed V2 alert chip detection so generated cards recognise real alert switch entity IDs and the active alert context companion chip.
- Changed Humidity Danger alerts to use the active target profile high-risk threshold instead of any saved static humidity threshold.
- Updated alert metadata/reason text so Humidity Danger reports its active profile threshold source while CO Emergency keeps its configured ppm threshold.
- Fixed CO emergency evaluation so it remains the absolute top-priority lane before gates, pause, manual override, and normal control locks.
- Added GitHub community health files, issue forms, validation workflows, and contributor guidance.
- Added CI SAST/security checks, Bandit configuration, broader diagnostics redaction, and cleanup error logging.
- Added Hassfest validation workflow for Home Assistant custom integration checks.
- Updated Hassfest compatibility by staging the root-content HACS layout as `custom_components/humidity_intelligence`, aligning manifest keys, shared flow errors, and Lovelace after-dependency metadata.
- Added pre-Hassfest staged metadata normalization and verification so CI validates the generated custom component tree, not stale root metadata.
- Added a V2 UI Gallery with default mobile, tablet, and legacy mobile examples plus contributor/reference documentation.

<details>
<summary>Previous Releases</summary>

## 2.0.3

- Promoted integration metadata to stable `2.0.3`.
- Documented minimum Home Assistant version `2026.4.3`.
- Added direct repository links for `card-mod`, `button-card`, `mod-card`, and `apexcharts-card` to frontend dependency status output.
- Added a post-configuration Frontend Dependencies options step so dependency checks remain accessible after initial setup.
- Reordered the options menu for setup-flow clarity: Frontend Dependencies, Sensors, then Global Gates.
- Refreshed README frontend dependency guidance with a HACS-first installation path and acknowledgements.
- Updated the top badges so HACS reads `Custom Integration` and Home Assistant compatibility is visible directly.

## 2.0.2

- Corrected humidity badge semantics to target-relative `below_target`, `in_target`, `above_target`, and `high_risk` states.
- Surfaced the active target season/profile in the UI target display.
- Updated condensation and mould risk evaluation to use season-aware deterministic thresholds.
- Expanded humidifier telemetry reasons with lane scope, trigger condition, measured values versus thresholds, and recovery logic.
- Added runtime debug logging for the active target profile, seasonal adjustments, humidity badge classification, and humidifier trigger/stop events.

## 2.0.1

- Fixed Fahrenheit telemetry normalization by converting internal temperature calculations to Celsius before averages, spreads, deltas, and thresholds.
- Fixed IAQ/AQ aggregation so `unknown`, `unavailable`, and non-numeric states are excluded and the aggregate is unknown only when no valid values remain.
- Added aggregate exclusion debug logging with explicit `unknown`, `unavailable`, `non_numeric`, and `unit_mismatch` reasons.
- Added zone-mapping duplicate warnings in setup/options and a duplicate-diagnostics sensor state.
- Added `alert_only_mode` for monitoring and alerts without output-control lanes.
- Improved generated-UI placeholder pruning so unconfigured optional outputs and controls, including alert-only controls, are hidden.
- Fixed alert-only card rendering by pruning invalid leftover `conditional` blocks after entity pruning.
- Updated Current Air Control reason behavior so alert-only mode reports monitoring/alert context separately from output-control wording.
- Made `alert_only_mode` option changes trigger UI card refresh/export regeneration and a notification.
- Expanded options editing so previously skipped lanes and alerts can be revisited and added later.
- Expanded post-configuration lane management so humidifier and AQ lanes can be restored after removal, with explicit telemetry add/update/remove logging.
- Made alert target lights optional across config, options, services, and runtime; alerts remain active without flash entities.
- Hardened service input validation for filenames, URL paths, layouts, and bounded flash parameters, and expanded diagnostics redaction for sensitive attributes.

### Legacy migration notes

- `alert_only_mode` is available under Global Gates in setup and options. Disable it to restore normal control entities and lane behavior.
- `HI Zone Mapping Duplicates` (`hi_<entry_id>_zone_mapping_duplicates`) exposes duplicate zone-mapping status and details.
- New computed sensors are `HI Active Target Season` (`hi_<entry_id>_target_season`) and `HI House Humidity State` (`hi_<entry_id>_house_humidity_state`).
- Generated V2 cards prune unresolved optional control/output entities instead of leaving stale references.
- Manual-card dashboards should use the latest exported YAML after changing `alert_only_mode` so the UI and reason panel match the selected mode.

</details>
