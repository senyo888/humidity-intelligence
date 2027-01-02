# Ask HI at home

In HI v2.3.0 and later, anyone at an approved shared
device can ask what HI recorded without signing in. The device needs a
compatible local adapter. An ordinary phone uses its own verified resident
session. HI never operates equipment in response to an explanation request.

HI may still have current window advice while automatic equipment control
is on hold. These answers describe the effect of airing. They disclose no
presence sources or schedules and give the device no control permissions.

| Ask in everyday words | What HI can tell you |
| --- | --- |
| Why should I open the windows? | Whether airing could help, make conditions worse or conflict with a temperature limit. Check outdoor air quality and rain exposure before acting on conditional advice. |
| Why is the fan running? | HI’s last completed decision and any hold or limitation. This cannot prove who started a fan or that it ran. |
| Has the Stability Score changed? | Net movement, latest change, minutes and seconds, a new baseline, recorded warnings or gaps in evidence. |
| Is humidification needed? | Demand, command attempts and reported state separately. An observation can predate a command. |
| Are the outputs reporting? | Monitoring coverage, pending updates and types of problem. Coverage alone cannot establish equipment health. |
| What happens when I hold the logo? | Card meanings and gestures, even when readings are missing. Ask about a current result to use the corresponding household explanation. |

For a signed-in conversation agent, see the separate
[Assist guide](assist-answers.md). That route can send an answer and permitted facts to an explicitly chosen cloud provider. Local household sharing never
authorises that transfer.

**[Join the HI MCP discussion](https://github.com/senyo888/humidity-intelligence/discussions/181)** · Share a question and the answer you hoped for. Please leave out personal details.

## Questions about fans

A shared client can explain HI’s latest decision and why that alone cannot
prove a fan is running. Sharing the decision does not grant access to
individual fan states or their aggregate count. A personal route checks
[fan report permissions](assist-answers.md#fan-reports) on every read.

## Asking about one room

Supply the full question on each request, such as “How is the humidity
in the kitchen?” or “Would airing the study help?”. This returns an
evaluated comparison for a shared room when available. A client must
honour holds and cautions. Missing access to a room cannot be filled
from another device’s answer.

An approved combined name such as **Studio/Office** describes one area.
A question about the office can select it if that part uniquely identifies
the area. Use the complete name to resolve ambiguity. Keep the full name
and any partial coverage warning in the answer.

## Asking for a current result

“Should we open the windows?” and “Would opening the windows help?” ask for
the same recorded guidance. “Did the score drop?” asks for a comparison and
“Are my devices reporting?” asks about output monitoring. A question about
the meaning of a badge or what a gesture does still uses the card guide.
When the subject is unclear, name one item. Clients should use fixed tool
names when they recognise a request outside the supported English phrases.

### Room comparisons

Send a complete dashboard question such as “Which rooms need attention?”
or “Which rooms have condensation risk?” Only names shared for this route
with a verified pair of inputs can appear. Watch is an early indication.
An omitted room or a low result cannot confirm that an alert has cleared.
Reissue the complete question on a follow-up. Never replay a saved list.

“What can the selected equipment do?” uses the completed decision.
“Which rooms need attention and what is HI doing about it?” includes the
room comparison separately when available. Keep the answer intact, including
holds, warnings and any limits on coverage. No device name or command is
included. The local client still needs its own approved connection.

For more detail, send a fresh complete request with “in detail” at the
end, such as “Which rooms need attention in detail?” A brief equipment
reply can leave the routine control decision for that second question.
Use the new response in full, even if it changes after a reading, alert or
permission changes.

Before upgrading, review existing shared devices and room
grants. A visitor at an approved device could hear several shared rooms at
once. The approved control answer can also reveal that HI selected filtration
even when no room names are shared. Disable sharing if that is unsuitable.

## Enable a local client

Use Home Assistant Core 2026.12.2 or newer. **Household sharing starts off.**
Anyone at an approved device, including a visitor, can hear all six answers.
Use a dedicated local display or speaker that does not send questions or
answers to a cloud processor. HI does not install an assistant, issue device
certificates, create a network listener or automatically connect existing
Assist agents, dashboards or speakers.

The [separate household adapter](../tools/household_adapter/README.md) provides
a local TLS listener, a device provisioning utility and a Python reference client.
It is an optional development companion outside the HI download. Disabling
sharing withdraws access. Disable the adapter entry to close its port.

1. As an administrator, open HI’s options, choose **Household explanations**,
   enable **Share household explanations** and save. This lets a trusted
   local adapter submit direct resident requests and offer devices for approval.
   It gives no shared device access yet.
2. Connect the dedicated device through its compatible adapter. Reopen
   **Household explanations**. Match the adapter and the entire SHA-256
   certificate fingerprint against the intended device using an independent
   trusted display or its provisioning record. Leave unrecognised entries clear.
3. Select the matching connection and save within five minutes of connecting.
   If you try to approve an expired or disconnected device, HI cancels
   that save and keeps the previous settings. Reconnect, reopen settings
   and check the fingerprint again before retrying.
   If you also edit settings that reload HI, choose **Keep editing** to
   review the draft or **Save without new device approvals** to apply
   those settings first. After the reload, reconnect each intended
   device and approve its new connection separately.
   Ask one of the questions above.
   No personal login, tool name, additional MCP setup or approval per question
   is required. A client may handle more phrasing than HI’s English shortcuts.
4. Deselect the connection and save to revoke it. Disable sharing and save
   to withdraw the whole interface. Reconnects, certificate changes, adapter
   or HI reloads and restarts require a fresh connection and approval. A
   restored options file alone cannot reinstate access.

The [authenticated MCP Server and general conversation guide](mcp-answers.md)
have separate settings. A shared connection cannot enumerate or use other
Home Assistant tools. Selecting **Humidity Intelligence** in a conversation
provides only general definitions. The separate **HI signed-in answers** API
uses personal permissions. Neither selection transfers a shared device’s grant.

## Adapter contract v1

Use the integration’s `household.get_household(hass, entry_id)` in trusted
Home Assistant code on the event loop. A missing host means access is unavailable.
Obtain the host for the intended HI entry on each new connection. The adapter
must be a loaded config entry in the same Home Assistant instance. Its code is
trusted to bind one actual client per route, keep delivery local, close on
disconnect and prevent forwarding. HI cannot isolate arbitrary privileged
integration code. A network address, account name, device ID, UI selection
or missing user is never proof of a shared device.

**Shared device.** The adapter accepts an authenticated local connection with
a distinct client certificate and private key per device, verifies its trust
chain and revocation and requires mutual TLS. The client must verify the host.
Pass the accepted pair to
`await host.async_serve(adapter_entry, reader, writer, local_only=True)`.
This method takes ownership of the stream. HI verifies the server-side
connection, certificate validity and pin. Unapproved offers expire after
five minutes. An approval made within that period remains valid for the
connection even if the next poll arrives later. Approval binds the stream to
the current HI and adapter entries. Replacement retires earlier handles.
Only a random selection value remains in options. Neither the fingerprint nor
a saved selection can authenticate another connection.

Use one UTF-8 JSON object per line, at most 2,048 bytes including the newline.
Request once the device is approved. Each response carries `version: 1`.
Send `{"list": true}` to discover the six read-only names. For example,

```json
{"question":"Why should I open the windows?"}
{"tool":"hi_explain_control"}
{"tool":"hi_explain_dashboard","selected":"logo","layout":"v2_tablet","revision":68,"question":"Why now?"}
```

A client may map ordinary questions to the five fixed names with no arguments.
Dashboard help accepts [the documented display hints](mcp-answers.md#explain-the-hi-dashboard).
A client may also send the short question alone for local English routing.
Strip the client’s own wake word first. Clarify an ambiguous item. Never
interpret a help request as an instruction to act.

**Direct personal client.** A trusted local adapter calls
`host.resident(adapter_entry, current_session, local_only=True)` for the
resident’s actual authenticated turn. The synchronous callback must return
the current HA-validated normal refresh-token object from the active session,
or `None` on disconnect, expiry or loss of identity. Do not pass a token
string, look up a user by a supplied identifier, impersonate a resident or
delegate an administrator’s session. HI rechecks the registered session,
active user and [source permissions](mcp-answers.md#what-the-five-live-questions-return),
including each contributing humidifier output. This route rejects elevated,
system and long-lived credentials. A personal denial must never fall back to
the shared route. Administrators can still use authenticated MCP directly.

**Local handoff.** A host managing its own renderer can use
`host.offer(adapter_entry, writer, local_only=True)` instead of the stream
handler and keep the returned route private. The same device approval applies.
For either kind of route, `host.discover(route)` lists the supported names.
Use `host.ask(route, question=text)` for immediate delivery. If delivery may
wait, call `host.begin(route, tool, **arguments)` and retain only its opaque
reference. Call `host.deliver(route, reference)` immediately before output.
A newer request replaces the previous one. The reference lasts at most ten
seconds. A change of permission, connection, publication or alert state can
invalidate it sooner. For a persistent display use `display=True` at delivery,
poll `host.visible(route)` and clear on `None`, disconnect or loss of freshness.
Always call `host.disconnect(route)` at teardown. Stream clients must present
immediately, avoid queueing or caching and discard after disconnect. Once a
reply has left HI it cannot be withdrawn from another client.

## Outcomes and disclosure

In-process methods return a reply object. The stream serialises its fields.
Use the supplied `answer` as a fallback. For ordinary replies, explain the
current facts naturally. Preserve every warning, hold, timing detail and
limitation. Deliver protected wording and refusals intact.
Never reuse a previous reply when a new request fails.

| Status | Interpretation |
| --- | --- |
| `answered` | The fixed `reason` and `answer` describe a supported publication or a versioned card definition. A warning, hold or first baseline can be the answer. |
| `unavailable` | No supported answer. Reasons include `stale_input` for an old reading, `expired` for an expired result, `changed` for a superseded result, `clarify` for ambiguity and `refused` for a command. |
| `denied` | No access. No source, existence or freshness details. Do not retry under another identity. |

The optional `facts` object describes this answer. Current room groups can
contain [individually approved names](assist-answers.md#room-names-in-explanations).
To follow up without a personal chat session, send the current question
and a display hint, for example `{"selected":"logo","question":"Which rooms?"}`.
This always describes the latest comparison. A household client should ask
for clarification when a reference depends on a previous result.
An `outdoor_unconfirmed` result means HI lacks confirmation that the outdoor
readings represent the house. A missing, invalid, misaligned or stale reading
can be the primary limitation while that confirmation is also missing.
HI can identify an affected reading and, when shared, the room. An approved
room with its own qualified comparison can still receive advice with a
whole-house coverage notice. Keep the notice and every airing precaution.
Never infer approval from room availability.
A dashboard follow-up uses the same projection as the matching live question.
For a new question without display hints, “windows”, “humidification” and
“Stability Score” also work as short topic choices. A check-in such as
“How’s HI today?” asks about the latest control decision. The household
score answer still gives comparison or collection information. Ask what a
badge means, or supply just its selection, for a definition.
A reported colour or selected item cannot verify what the display currently shows.
If only the colour is unverified, keep the authorised warning first even with
`unavailable` status. A red logo suggests an alert. If HI cannot match it,
withhold routine window advice and check the alert before airing.

| Tool | Permitted structured facts |
| --- | --- |
| `hi_explain_ventilation_guidance` | Counts and comparisons by advice, humidity position, likely direction, limitations and precautions. An approved named question returns only that room. Alerts and pauses take priority. A verified away hold can allow comparisons. |
| `hi_explain_control` | Family, attention, emergency response selection, unmatched or manual alert, alerts-only state, CO exception, limitations and unconfirmed operation. A schedule or presence hold has one general description. |
| `hi_explain_stability` | Comparison status, incomplete evidence, recorded warning, net and latest point changes, duration and whether the reference advanced. Collection can give valid and required sample counts. |
| `hi_get_humidification` | Demand, partial evidence, attempted command and its completeness and error flags, reported state and completeness, limitations and unconfirmed operation. |
| `hi_get_output_monitoring` | Coverage, mapped, reporting and awaiting counts, broad attention categories, incomplete control context and unconfirmed health. |
| `hi_explain_dashboard` | Subject, label, versioned meaning, navigation or the matching live projection. HI can group permitted room risk bands and identify verified filtration as a design function. No saved screen lookup. |

Household results omit unapproved names, contact positions, occupancy, schedules, raw
sensor readings, identifiers, precise timestamps and configuration values.
Someone comparing a control hold with available window advice could infer
which rule applied. These answers cannot establish who is home. Consider
this when choosing shared devices and avoid inferring occupancy in clients.
A recorded alarm is never proof of current clearance. The adapter must not
log questions, credentials or answers or retain cross-session history.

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
