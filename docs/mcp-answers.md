# Read-only HI answers

HI provides five direct live answers and a
dashboard guide with current badge and control answers on Home Assistant Core 2026.12.2 or newer. To use these six
answers on a shared device without a personal account, see the separate
[local household interface](household-answers.md). Its permissions and output
format are independent of the MCP Server.

The authenticated MCP interface uses Home Assistant’s Model Context Protocol Server. HI does not start a
server, add an account, issue credentials, require a voice assistant or enable
equipment control through these tools. Existing card interactions remain separate.

The separate [signed-in Assist provider](assist-answers.md) introduced in Beta 5
can offer all six tools to selected conversation agents.
It has its own opt-in, identity checks and argument contract.

**[Join the HI MCP discussion](https://github.com/senyo888/humidity-intelligence/discussions/181)** · Share a question and the answer you hoped for. Please leave out personal details.

## Asking for specific facts

In **HI v2.3.1**, authenticated MCP clients can choose a live
`topic` on the [corresponding tool](assist-answers.md#requesting-evidence).
The client interprets the question, keeps its scope and makes one fresh
call for each fact requested. An indoor humidity reading can remain useful
when window advice is unavailable.

| Request | Tool | Arguments |
| --- | --- | --- |
| An HI check-in | `hi_explain_control` | `{"topic":"overview"}` |
| Recorded HI alerts | `hi_explain_control` | `{"topic":"alerts"}` |
| House humidity | `hi_explain_dashboard` | `{"topic":"humidity"}` |
| Whether airing could help in the study | `hi_explain_ventilation_guidance` | `{"topic":"windows","room":"Study"}` |
| A reason for that advice | `hi_explain_ventilation_guidance` | `{"topic":"windows","room":"Study","purpose":"reason"}` |
| Whether warming or cooling could improve relative humidity | `hi_explain_ventilation_guidance` | `{"topic":"temperature_effect"}` |
| A published score comparison | `hi_explain_stability` | `{"topic":"stability","purpose":"comparison"}` |

An overview checks the last decision and can include independently
permitted house conditions during routine monitoring or a simple automatic
hold. It cannot establish whole-system health. The displayed Stability
Score remains exclusive to signed-in Assist among these clients.
The `alerts` topic uses the completed decision. An unknown moisture alert
assessment differs from a check that recorded none. Neither confirms alarm
clearance or whether a notification arrived.

Use `purpose` set to `current` (default), `detail`, `reason` or
`comparison`. Comparison is available for windows, temperature effects, drift and score
movement. Include the full shared `room` name on each scoped request
for `windows`, `temperature_effect`, `mould`, `condensation` or `room_risks`. Room humidity
uses the window comparison against target. The house percentage is a
separate read. No `previous` or `scope` argument is available over MCP.
Resolve follow-ups in the client and ask which subject the resident means
if uncertain. Never repeat a denied request elsewhere or widen a room to
the house. The server cannot see the original chat to verify client intent.

For a shared combined area, pass its complete name, for example
`{"topic":"temperature_effect","room":"Studio/Office"}`. A unique component
can also resolve to the approved area. Keep the complete returned label on
follow-ups and preserve any limits on coverage. If the server asks for
clarification, request the full name from the resident.

Temperature effects are estimates from qualified indoor readings within
the comfort range. They can be available when an outdoor comparison is
missing. Keep the limits on coverage, the unchanged-moisture assumption
and any possible overshoot. Never turn an estimate into a thermostat
setting or a recommendation to open windows.

Topic requests return `subject`, `status`, `reason`, `answer`,
`delivery` and any available `evidence`. Keep `preserve` answers verbatim.
For `explain`, use only current evidence and include `required` exactly
once when present. Lead with warnings and preserve each independent
limitation. Never present current evidence as a historical interval.
Check for tool errors before using a result.

For card help, counts and focused alerts or zones, use the original
dashboard question and optional display hints. Keep this form separate
from topic requests. The definition-only conversation guide accepts only
the original dashboard form.

## Fan reports and current questions

Use the existing dashboard question for “Are the fans running?” or “Does HI
own fan control?” An authenticated read checks the HI decision and, for
[fan reports](assist-answers.md#fan-reports), permission for all relevant
outputs. General chip-row and dashboard help still work without these reads.

When an enabled humidification lane has no mapped output, the direct tool
reports demand as `not_established`. The resident explanation describes
that lane as unassessed. An evaluated lane with no demand can still report
`inactive`. Clients should treat an older prerelease's inactive result
with no mapped output as unassessed.

## Keeping a follow-up in context

When someone says “Please explain your reason”, repeat the same topic and room.
For the original dashboard form, repeat the full question and room in the same conversation. For
instance, after a question about airing the study, send “Would airing the
study help?” again with the logo selected. Use the new result, including any
warning or gap. If the previous subject is unclear, ask what they mean.

The server does not carry a room across requests. Selecting the logo alone
identifies the window guidance panel, not an individual room. [Signed-in
Assist](assist-answers.md#asking-for-an-explanation) handles its own context.

## Room comparisons

Pass “Which rooms need attention?” or “Which rooms are at risk of mould?”
as the complete question to `hi_explain_dashboard`. The returned groups
cover the requested conditions in Danger, Risk and Watch order and include
only current rooms shared for MCP with readable inputs. Never use missing
names, group sizes or a low reading to infer the state of the whole house.
Ask again for each follow-up. Do not carry names across clients.

“What can the selected equipment do?” returns the last verified decision
and a function when the selection supports one. “Which rooms need attention
and what is HI doing about it?” requests both views. A CO warning or
emergency takes priority. Keep the answer intact. The decision cannot
establish which room triggered it, operation, drying or a score change.
When the provider does not verify filtration, HI keeps the function unknown.

For a fuller answer, add “in detail” to the complete question. For
example, ask “In detail, can the fan dry the room?” or “Which rooms need
attention in detail?” A shorter answer can
leave routine decision details in the evidence. Keep any warnings and
uncertainty in the returned answer intact. Each call checks access afresh.

## Asking about one room

Call `hi_explain_dashboard` with `{"selected":"logo","question":"Would airing the kitchen help?"}`.
Use a full question for each new room. The room must be shared with MCP.
A scoped response uses only that comparison and its cautions after priority
checks. Avoid interpreting a missing room as a whole-house recommendation.
A generic equipment hold and current window advice can coexist. Use the
published guidance for the comparison. Do not infer occupancy from either answer.
For output advice or maintenance use `hi_get_output_monitoring`. The
condition counts distinguish suggestions such as refilling and checking a
filter. A separate diagnostic review count is not a device fault. The
dashboard guide explains the revision footer but cannot see the open card.

For output counts ask “How many outputs are reporting?”.

## Add HI to the native MCP Server

1. Back up the integration, its options and any saved dashboard cards. Upgrade
   Core first if required. Install the matching HI package.
2. Record the current tool names and permissions with a trusted client using
   Home Assistant authentication on `/api/mcp`. Check the existing selection,
   **Read-only** and **Require an administrator account** settings.
3. In HI options, choose **Read-only MCP answers**. Turn on **Enable read-only
   HI answers**. Choose the scope below and save. Both switches default to off.
   HI registers **Humidity Intelligence** as an additional API. The engine
   continues to run if the optional API is unavailable.

| Existing MCP Server | Allow HI on a shared or action-capable MCP Server | Server selection |
| --- | --- | --- |
| Expose all AI tools | On | Keep the existing settings. Home Assistant includes newly registered APIs. |
| Selected APIs alongside HI, or actions allowed | On | Include Humidity Intelligence, retaining all existing selections and restrictions. |
| Dedicated read-only HI | Off | Select only Humidity Intelligence and keep Read-only on. Existing Beta 1 setups keep this scope. |

Refresh discovery. Verify that the previous tools retain their definitions
and only the permitted HI tools appear. If another API uses an identical name,
Home Assistant can prefix both names. Check client allowlists before use and
withdraw sharing if a name conflicts. Test a permitted answer and confirm that
an inaccessible source withholds its tool. Optional sensors require their
corresponding feature to be set up. No call starts an observer or recalculates
a score. If evidence is missing, wait for HI to publish a complete evaluation.

**Only the HI tools are guaranteed read-only.** Other tools can still perform
actions. Use a client trusted with the entire selected set or restrict its
access separately. Keep existing administrator requirements. A selected API
can require an administrator for the entire merged set. The shared option
never overrides the server selection or grants anyone new permissions.
The Home Assistant administrator manages server selection, client access
and rollback. HI users need only the read access required for each answer
and the access required by the selected server.

## Explain the HI dashboard

For supported questions such as “Should we open the windows?” the guide
identifies the corresponding live tool. Reading that result still requires
its own source permissions. A definition-only conversation cannot supply a
live answer. Ask “What does the logo mean?” for general help.


The additional `hi_explain_dashboard` tool explains revisions 68 through 77 of V2 Mobile
and Tablet, plus the standalone Ventilation Guidance card. It accepts English
questions and can also explain a selected item without question text.
Supply the saved card revision when known. In revisions 70 through 77 an amber Warning
can sit beside the selected response. On 68 and 69 an active warning could
turn the primary status red. Check the reason for the decision in either case.
On revisions 73 through 77, AQ level chips only appear while AQ is selected and no CO
emergency takes priority. Native Outputs shows a published CO emergency
even when the CO switch is unavailable.

Since revision 75, Native Outputs labels restored and assumed states
as `UNKNOWN (RESTORED)` and `UNKNOWN (ASSUMED)` respectively. From revision 77,
`AUTO` appears only when the fan reports On with the Auto preset, even if
it also reports a percentage. A fan reporting Off shows `OFF`.

A room in a quoted Warning label supplies no live evidence. “Why is the
warning next to AQ there now?” uses the existing access checks for Current Air
Control. A definition alone cannot verify the room or a current alert.

| What a resident asks | What a client should do |
| --- | --- |
| What are the four circles at the top? | Explain Humidity, Condensation, Mould and 7 Day Drift in display order. |
| Why is it red? | Supply the selected item if known. Otherwise ask which item. The meaning of a colour depends on the item and sometimes the layout. |
| What does Closed mean? | Distinguish a contact’s reported position, advice to consider closing and a button that dismisses details. |
| What happens if I hold it? | Explain the selected gesture. A logo hold requests a shared pause or resume. Holding Stability changes a personal display preference. Holding Manual opens entity details. |
| Where does Ready history go? | It opens house humidity. For recorded controller decisions, use Current Air Control history. |

### Follow a room comparison

When the normal window result qualifies, `window_details` can group the
rooms by advice, humidity relative to target, likely effect and precautions.
`adverse` means HI advises holding off on airing. It makes no claim about
outdoor air quality. Preserve the reason and every applicable caution.
Only [approved MCP room names](assist-answers.md#room-names-in-explanations)
can be included. Unnamed rooms still count. Ask the guide with
`{"selected":"logo","question":"What about the kitchen?"}` for a fresh
comparison of one approved room. Ask for clarification when a group is
ambiguous. Never infer identity from counts across calls. A conflicting
red logo withholds routine advice and its evidence.

When the house comparison is incomplete, a named request can still return
that room’s qualified comparison with its precautions and a coverage notice.
An unavailable comparison can carry an optional `reading_gap` in the
published result or in a topic response’s `evidence`. It gives a `cause`,
`timing_basis` and `side` of `indoor`, `outdoor` or `comparison`. A known
`channel` can be `temperature`, `humidity` or `both`. A joint comparison
has no single channel to blame. The optional `issue` distinguishes missing
timing or location evidence from misalignment, delayed bridge reports,
future timestamps or different exposures. Keep the returned wording and
scope. HI alone checks [measurement timing](ventilation-guidance.md#automatic-timing-for-each-room).
Never infer a cause from an old answer, the value alone or a display label.

### Connect an assistant or a dashboard

Enable **Read-only HI answers** in HI options. For a conversation agent, select
**Humidity Intelligence** alongside its existing APIs. A compatible host supplies
the conversation context and routes questions to the discovered tool. This route
provides only general dashboard help, including on a trusted shared host with
no personal user in the conversation. It does not require the MCP shared-server
switch. The host still controls access to the device, any personal sign-in and
the other tools an agent can use. No anonymous network endpoint is created.
An agent that cannot select another API needs a client adapter.

For an MCP client, follow the server setup above. Authentication is required
even for definitions. A resident who can use the server can receive definitions
without access to the underlying sensors. Current answers require the actual
requester's Home Assistant permissions. Never route a shared household request
through an administrator token. A client must not retry a denial as another user.

Pass only the short question and optional display hints. For example, when a
resident points at the rightmost top badge and asks why it glows red, send

```json
{"question":"Why is it red?","selected":"drift","layout":"v2_tablet","revision":68}
```

| Optional input | Contract |
| --- | --- |
| `question` | Up to 240 characters. Omit secrets, identifiers and unrelated conversation. An empty request asks for clarification. |
| `selected` | One subject from the table below. Prefer the item the user selected. Omit it for an ambiguous voice question. |
| `layout` | `v2_mobile`, `v2_tablet` or `standalone`. Without a layout the guide can describe both gestures or thresholds. |
| `revision` | Integer for the saved full card, when known. Omit for standalone. The guide cannot inspect the displayed card. |

| Area | Selection keys |
| --- | --- |
| Overview and top row | `overview`, `top`, `humidity`, `condensation`, `mould`, `drift` |
| Window advice, also on standalone | `logo`, `rooms`, `contact`, `closing`, `close`, `graph`, `effort` |
| Current Air Control | `control`, `reason`, `humidifier`, `logo_and_aq` |
| Measurements | `readings`, `humidity_strip`, `temperature`, `pollution` |
| Lower badges | `lower`, `ready`, `zone1`, `zone2`, `aq` |
| Controls, score and outputs | `system`, `stability`, `manual`, `outputs`, `adaptive`, `footer` |

Render the returned `answer` with its `status`. For `explained`, the answer
describes a card definition and can include a separate `navigation` hint.
Without a selected item, layout or revision, a short question such as
“Stability Score” can request the matching live explanation. A general
“How’s HI today?” asks about the last control decision. Explicit meanings
and selected labels still use the guide. The five direct MCP tools keep
their existing projections, including movement for the score.

For `clarify`, ask the short follow-up. A different full-card revision or a
missing feature on the standalone layout yields `unsupported_revision` or
`not_on_layout`. An action request can be `refused`. Never translate a help
request into an equipment command, setting change or gesture.

For “why now?” an authenticated MCP request can use the applicable publication
from the five questions below or the published environmental readings. The tool checks permissions again and returns
bounded evidence and a fallback explanation. `answered` describes what HI
published. `denied` means the current read is prohibited, `stale` identifies
expired evidence, and `unavailable` means the claim cannot be established.
Preserve the distinction and every warning. A definition may still be present.
A current report can accompany an unverified colour or a partial result.
Never claim that the report reproduces an open dialog, proves physical operation
or explains a specific room without that evidence. The guide can identify the
history destination but cannot fetch historical intervals or screen snapshots.
Treat an invalid request or expired tool handle as a tool error and rediscover
after configuration changes.

## Stop access or roll back

To withdraw HI tools on a shared server, turn off sharing and save.
Remove **Humidity Intelligence** from conversation agents to stop its general guide.
The dedicated read-only selection can still provide answers. To disable the MCP tools and
general guide, first remove HI from any explicit multi-API selection, keeping the
other APIs selected. An explicit reference to an unregistered API can interrupt
discovery for the whole set. A server exposing all APIs needs no selection edit.
Turn off **Enable read-only HI answers** and save. This also clears MCP sharing.
Refresh the client and verify that the other tools remain available. If the
server was dedicated to HI, restore its previous configuration.

To withdraw all six answers on local devices and personal adapters, separately
disable [Share household explanations](household-answers.md#enable-a-local-client)
and save. Disconnect the adapter and clear its displays. Revoke the client's
Home Assistant access separately if it should lose all access.
Existing client copies and responses already delivered cannot be recalled.

The independent [signed-in Assist provider](assist-answers.md#connect-a-conversation-agent)
can still offer live answers after both switches and local sharing are off.
Before a downgrade, remove **HI signed-in answers** from each agent, then clear
its grant in HI and save. Keep unrelated APIs selected.

For a package rollback, disable the relevant options first. Check the grants,
sharing settings and room names in the backup. Restoring sharing can expose
HI again on a server that offers all APIs. Restore the matched package,
options and saved cards, then restart Home Assistant. Check control and
observer status, score collection, dialog dismissal and scrolling. A restart
begins a fresh in-memory collection.

Restore only the intended grants and explicit API selections. Refresh
discovery and check that unrelated tools work. Approve each intended
household connection again on versions that support sharing. Restoring
settings alone cannot renew that approval.

## What the five live questions return

All five direct tools retain their original response fields when called with
`{}`. For a conversational projection, use the [topic form](#asking-for-specific-facts).
Neither form accepts an entity selector, question text, service, history
range, command or configuration argument.

| Tool | Required HI sensors | Answer and limits |
| --- | --- | --- |
| `hi_explain_stability` | Diagnostics | Recorded net movement, most recent change, comparison duration and reference shift. Keeps applicable warnings and evidence gaps. A first baseline or suppressed score supplies no inferred change. |
| `hi_explain_control` | Air Control Reason and Mode | Completed response or hold, priority and limitations, including an alert without matched equipment. The recorded response does not confirm action by equipment or the current alarm state. |
| `hi_get_humidification` | Air Control Reason, Diagnostics and each contributing output | Demand by lane and observations by distinct output. Command attempts require matching evaluation evidence. An observation does not establish a later physical response. |
| `hi_get_output_monitoring` | Output Status | Published coverage, reporting and affected counts, condition categories, pending checks and setup gaps. Coverage cannot establish physical freshness or component failure. |
| `hi_explain_ventilation_guidance` | Ventilation Guidance | Whole-house position, pauses, priority or gaps and applicable room differences. Check the individual rooms before acting. A conditional result requires checking outdoor air quality and rain exposure. |

On an incomplete window comparison with `why` set to `alignment`, the
original direct read can include `alignment_issue`. The values `timing`,
`bridge`, `future` and `exposure` identify the first recorded timing,
bridge receipt, future timestamp or location problem. An absent code leaves
the exact issue unknown. Never infer it from free-form sensor text.

On incomplete window guidance, `outdoor_coverage_unconfirmed: true` records
that the outdoor readings have not been confirmed for the whole house. Keep
the primary `why` too, including a stale input. Absence of this optional field
does not confirm coverage. Never turn a room result into whole-house advice.

A tool can disappear when a sensor is removed or access changes. An unavailable
result means the answer could not be verified. It never means zero, clear or safe.
Do not treat a recorded warning as confirmation of the current alarm state.
Consult the current alert and the device directly.

## Trust and data handling

Home Assistant owns transport, authentication, token revocation, server selection
and its own logging. For MCP, HI checks the active user, API registration, loaded entry,
option and entity read permissions at discovery and invocation. HI reads states
synchronously after the final check. Disabling access to even one contributing
humidifier output withdraws the whole humidification answer. A replacement
at a reused entity ID needs a new evaluation. For unregistered outputs HI
requires the same state observation until the next evaluation. The event-driven
output observer must be active and match the published payload. Its readings
can remain unchanged until the next event. It cannot cancel an answer already handed
to Home Assistant. The API ignores client device hints. It does not infer who is
listening or impose another resident role. Conversation help adds no custom
sentences, wake word or speech output. Clients select and present answers.

Use a trusted connection and client. Home Assistant's global read-only filter
can exclude action tools from the configured endpoint. It does not reduce the underlying Home Assistant account's permissions,
control other endpoints or prevent a client from storing, forwarding or speaking
a result. Avoid verbose request tracing and server debug logging with real
household data. Never paste tokens, traces or raw diagnostics into public reports.
HI returns bounded facts. Ordinary answers can be explained in the client's
own words. Raw labels, entity identifiers, unapproved names, dispatch history,
free-form reason text and precise household timestamps remain excluded.

For regression checks run `python -m pytest -q "tests 2/test_mcp_native.py" "tests 2/test_dashboard_help.py"`
in the pinned Core environment. Check tool discovery, rejected inputs, missing
sources, revoked access and unload separately from any dashboard tests.

## Environmental and panel questions

Ask “How are the four top badges?”, “Is the study at risk of mould?” or “Is Zone 1 active?” using the existing dashboard question. Meaning and navigation help still work without telemetry. Current answers require a valid publication. A risk is an estimate, a skipped zone check leaves demand unknown, and a visual alert request cannot confirm delivery of a notification.

**Check sharing before upgrading.** Since [v2.3.0](releases/v2.3.0.md#upgrade-and-verification),
existing grants can disclose house humidity in percent, the difference from
the seven-day average in percentage points and assessed risks. An approved
room name can identify the room in a risk answer. Shared listeners and,
where configured, the agent’s model provider can receive this information.
A missing name can be shared again when the same room and name return.
Review each channel and room selection separately before following the
[v2.3.1 upgrade steps](releases/v2.3.1.md#upgrade-and-verification).

## Asking for current conditions

“Is HI showing Ready or an alert?” uses the last completed control decision.
“What would need to change before I can open the windows in the study?”
uses the current window guidance. HI checks the room grant before giving a
room comparison. An alert or hold keeps priority. A new comparison may
still be needed when it clears.

Send the whole question, including the risk and room, on each request.
Short corrections such as “I meant the study” rely on Assist chat context.

### Asking about progress and zone checks

Ask the dashboard question “How many samples does the Stability Score still
need?” for the remaining count during collection. The score stays unavailable.
“Which zone is active?” uses the completed decision. HI distinguishes a
skipped check from an unselected zone. Name the zone on each request outside
Assist. A visual alert request cannot establish delivery.

### Questions during an automatic hold

A general check-in can include the permitted house badges alongside a
simple automatic hold. A panel question describes the recorded decision.
Unassessed demand and unverified alerts stay unknown. A device explanation
cannot confirm that equipment ran or dried a room. Ask for the equipment
explanation in detail to learn what limits that conclusion.
A dashboard control question with a newer conflicting emergency indication
withholds the older decision until the evidence agrees.
