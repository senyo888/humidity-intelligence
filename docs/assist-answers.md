# Ask Humidity Intelligence in Assist

HI offers six read-only tools to a compatible Home Assistant conversation agent. Access starts off. It works independently of the [MCP Server](mcp-answers.md) and
[local household devices](household-answers.md). No personal MCP setup is needed.

| Ask in English | What HI can explain |
| --- | --- |
| Why should I open the windows? | Whether airing could help, any hold, uncertain evidence and precautions. |
| Why is the fan running? | HI’s last decision and any limits. A decision cannot confirm physical operation. |
| Has my Stability Score changed? | Overall and latest movement, timing, warnings, an initial baseline or insufficient evidence. |
| Is more humidity needed? | Humidification demand, command attempts and reported operation. |
| Are the outputs reporting? | Monitoring coverage, pending reports and faults. Reporting alone cannot establish equipment health. |
| What happens when I hold the logo? | What the gesture does. Asking leaves the control untouched. |

**[Join the HI MCP discussion](https://github.com/senyo888/humidity-intelligence/discussions/181)** · Share a question and the answer you hoped for. Please leave out personal details.

## From a check-in to a follow-up

In **HI v2.3.1**, a compatible agent can choose which HI facts to check
as you talk. Try this sequence in one signed-in conversation.

| You ask | What HI checks |
| --- | --- |
| Can I have a summary from HI? | The last control decision. During routine monitoring or a simple automatic hold, HI can also include permitted humidity, seven-day drift and risk readings. |
| Any alerts from HI? | The last decision and the alerts HI could verify. A missing assessment stays unknown. |
| Would opening a window help? | Current airing advice, precautions and any limits on the comparison. |
| What exactly isn’t lining up? | The latest comparison. When HI can identify a timing or location issue it explains the problem and what to check. Otherwise the cause stays uncertain. |
| What about the study? | A fresh comparison for that shared room, including how humidity compares with target. |
| Actually, I meant the kitchen. | The kitchen’s own comparison, if available and shared. |
| Are the outputs reporting? | The latest monitoring report. |

A general question such as “Any advice from HI?” starts a check-in even
after another subject. Name the topic for a specific request, such as
“Any window advice from HI?” or “What’s HI’s Stability Score?”
“Hi” by itself starts as a greeting. If HI asks whether you mean an update
on conditions, you can confirm on the next turn. Ask separately about
software updates, the card revision or a particular reading. A check-in
cannot establish the health of every device or changes since yesterday.

Ask “How humid is it and would airing help?” to request two checks. A
missing outdoor comparison can leave a useful indoor reading. To follow
up on several results, name the one you mean. The agent chooses which
tools to call, so recognition and final wording can vary by client.

## Asking for an explanation

**New in v2.3.0.** Try “Should I open the study window?” and follow up
with “Please explain” or “Could you explain your reasoning?” HI checks the
latest comparison for the study. If a warning has taken priority, you hear
that warning. “Please explain your reason” after a question about Zone 2
refers to Zone 2. To ask about the dashboard itself, name the Reason field.

“What does the Reason field say now?” asks for the decision at HI’s
last check, even after a question about a particular zone or air quality.
HI can explain the decision without quoting the text on your screen.
If HI was monitoring normally, follow up with “Please explain” to hear
why a fan could still be running even though HI didn’t call for ventilation.
HI checks the decision again. It doesn’t look up fan readings or house
averages for this question.
If a moisture alert takes priority, ask “What needs to change?” to hear
what HI needs to check again.
“What does the Reason field mean?” explains how to read it.

After an HI overview, “Please explain” asks what the current decision
means. For example, HI can explain why a house average can hide a room
outside its target, or which checks take priority over a zone request.
During an automatic hold, HI explains which checks it skipped without
revealing the private cause of the hold.
After a humidity danger alert in an overview or the current Reason field,
“Please explain” describes how a single room can trigger the alert even
when the house average is lower. If HI also reported mould risk, it
explains what that risk means without claiming mould is present.
When mould or condensation takes priority, the explanation describes
how HI uses the gap between room temperature and the dew point. It
doesn’t establish that mould has grown or a surface is wet.
“What needs to change?” asks what could lead to a different decision.
HI checks the latest evidence each time.

Stay in the same signed-in conversation and follow up on the preceding topic
within two minutes. HI checks access again. If the subject is unclear, name
the room or topic in a complete question. An explanation never operates equipment.

“What’s the window advice at the moment?” checks the current guidance.
Follow up with “What is the explanation?” for the reason behind that advice.
If you name a room, HI checks the same room again.

“What does HI say about air quality?” asks whether air quality called for a
response at the last check. “What about the air quality chip row?” asks what
the measurements mean. Check the row in **Current Air Control** for the
actual values and units. A control decision cannot tell you the current
particle concentration or rule out a carbon monoxide alarm.

For an air quality update, ask “How’s the indoor air quality?” After
an air quality decision, try “Which pollutant triggered that?” HI checks
the decision again. It can name a recorded trigger such as fine particles.
If the only trigger was the indoor air quality index, HI can explain that
the index crossed its threshold without guessing which pollutant caused it.

## Fan reports

Ask “How many fans are on?” or “Are the fans running?” for a count of enabled zone and air quality
fan outputs that Home Assistant reports as on. A shared output counts once.
Purifiers can appear in this group. The count covers the whole group even
when the question mentions extractors. A late registration or an edit to a
fan, including its label, can invalidate an existing reader. Check the
mapping and refresh the binding before relying on the count again. This
differs from a rename of HI’s own Output Status sensor.

The count needs access to every mapped fan in that group and a usable recent
report from each one. A switch alone cannot identify a fan. A fan output
can represent equipment such as a purifier. An on state cannot prove airflow.

In signed-in Assist, ask “Which fans are on, at what speeds, and do they
match HI’s targets?” Follow up with a specific fan or “Check again”.
The dashboard tool uses `fan_reports`. All fans enabled in zone or air
quality mappings must be readable and explicitly exposed to Assist.
Check sharing before using this with a model provider.
HI can name a fan from its Home Assistant
label when it identifies a unique approved room, part of an approved
combined area or a supported floor. A combined selection needs a current
matching guidance roster and verified member mappings. Its full name
can select a single fan. One member’s name cannot identify another member’s
fan. Other outputs get numbers for this list only.
A name identifies the fan. It cannot establish which area the fan ventilates.
The personal MCP count and shared decision answers stay unchanged.

HI compares each fan’s report with its own target from the last completed
decision. A fan can report Auto even when HI selected a percentage. Auto
lets the fan choose its speed and gives no fixed percentage. A missing
target, preset or speed can leave the match unknown. HI ignores restored,
assumed and stale reports.

If a report differs, HI waits one second at most once per turn and checks
again. A repeated difference needs a newer report for the same target and
decision. When a report includes a sample time, that time must also advance.
HI reads existing Home Assistant data without refreshing or operating the
device. A match cannot prove which command ran or establish physical speed.

Ask “Does HI own fan control?” for HI’s latest decision and its limits.
Other controls can operate the same equipment. Neither a fan reading nor
the decision establishes exclusive control. A CO emergency takes priority.
No question operates equipment.

For live humidification or output coverage, try “Does HI think we need
humidification?” or “Are the HI outputs reporting?” Follow with “Why is
that?” or “How many are reporting?” in the same chat. An immediate tap
question can refer to the logo you just asked about. A change of subject,
an expired conversation context or an ambiguous item requires a new reference.

## Output notices and the card version

**New in v2.3.0.** Ask “Do any HI output devices need my
attention?”, “Do any output devices need maintenance?” or “Are the outputs working
correctly?” With permission to read Output Status, Assist can report filter
replacement, refill, cleaning or low battery notices. Ask “Please explain”
for the suggested checks. HI counts notices and affected outputs separately.
One output can have several notices. A diagnostic source needing review is a
monitoring issue. It does not establish a device fault. A clear report
cannot prove equipment is working. Open Outputs to identify the devices.

Existing authorised Assist agents and their model providers can receive these
additional categories and counts. No device names or source labels are shared.
The local household interface continues to give broad categories.

“Is the HI UI up to date?” asks about the card revision. Assist cannot see
the saved card on your screen. At the bottom left, **UI current** means the
displayed revision matches installed HI. **UI update** means a newer
compatible card is available. **UI differs** means there is no confirmed
upgrade path between revisions, for example after rolling back HI. Use a
matching export. **UI unverified** means revision evidence is missing,
incompatible or disconnected. The integration update indicator is separate.

## Rooms and quantities

“Should I open any windows?” checks the house. If a room lacks a
comparison, HI can still identify other rooms where airing could help.
It keeps the missing evidence and any precautions in the reply.

You can also ask “Would opening a window improve humidity?” or “Should
I close a window?” For closing, HI explains where it advises holding off
on airing and why. That comparison cannot confirm an open window or
predict how humidity would change after closing it. After a question
about one shared room, “What about closing it?” checks that room again.
After a house list, “What needs to change?” checks the current reasons
for that advice. If HI can’t verify the timing for the whole house, it
can still explain what would help in rooms it could check. For example,
warmer outdoor air could lift a cold limit in those rooms. HI needs a
fresh comparison before it can recommend airing. To ask about one room,
name it. These questions never operate a window.

If no room has a usable comparison, HI explains what prevents it from
suggesting opening a window or assessing whether closing one would help.
Ask “What needs to change?” for the missing evidence.

During a moisture alert, HI puts window advice on hold. It needs a new
comparison after the alert clears before it can suggest opening a window.
It can’t tell whether closing one would improve humidity.

Try “Would warming or cooling any rooms improve relative humidity?”
Then ask “And the study?” or “Why?” HI checks the indoor readings again.
A room can have a useful estimate even when its readings are too far
apart in time from the outdoor readings for window advice. If the indoor
pair is missing, “Please explain” tells you why the estimate needs both
readings and how recent and close together they must be. If HI can use
readings from only part of a combined area, it explains why that part
alone can’t represent the whole area.

The estimate stays within the configured comfort range. It assumes
unchanged water vapour. Air conditioning can also remove moisture.
HI distinguishes humidity already on target from a possible improvement.
Missing estimates count as unknown. A room name requires sharing with
Assist. These answers leave heating, cooling and ventilation untouched.

Ask “How is the kitchen doing?” for HI’s current humidity comparison.
Follow with “And the study?” to change rooms. Keep the number when a
name includes one. “Which rooms could benefit from airing?” asks about
the rooms with a possible benefit, subject to the published precautions.
A short reply like “the other room” depends on an earlier, still valid
two-room choice.

You can also start with “Does HI have any heating or cooling advice?”
HI checks the house. Give a room name on its own to narrow the next
answer. A short name can identify a shared combined area when the match
is unique. HI needs readings from the whole area for a temperature estimate.
After the house estimate, “Which rooms are in target?” uses the latest
indoor assessment even if the outdoor readings are too old for airing advice.

After house window advice, including a list of rooms, “Name the rooms
that are in target” starts a fresh humidity comparison across the house.
“Which of those rooms?” can need clarification because it refers to a
previous list. You can also ask “Name the rooms above the humidity
target”. HI checks the latest comparison
and only names rooms shared with Assist. Other rooms still count. A room
can be within target even when airing would take humidity out of range.
If whole-house airing advice is unavailable, HI can still list rooms
confirmed in range by a complete indoor assessment. It tells you how
many rooms it could check. An area with only partial indoor readings
cannot qualify for that list.

Try “What about the study?” on the next turn, even if no room could
benefit. HI checks the room again, including current warnings and access.
After a filtered list, name the room rather than saying “the other one”.
If HI gives advice for one room, ask “Can you explain that, please?” to hear the reasoning behind it.

“Does HI report any condensation or mould risk events?” checks both
current risk ratings and the latest recorded alert assessment. The two can
differ. Ask “Which rooms?” to check current risks for shared rooms.
“Please explain” then keeps those risks in focus and checks the latest readings.
This check cannot show a history of events or confirm damage.

After asking what the ventilation logo does, try “What about tapping it?”
or “What about holding it?” These questions explain the gesture without
reading current room conditions or activating the control.

Ask “How many samples does the Stability Score still need?” or “How many
samples have we collected so far?” HI leads with the figure you asked for.
Try “How many more do we need?” immediately after a score check, or
“How many are reporting?” after output monitoring. Counts use fresh
evidence. A missing score stays unavailable during collection.

## Talking through an answer

Start with “How’s HI today?” for the latest control decision. This is a
check-in, not a day’s history or a check of every device. “Stability Score”,
“windows”, “fan”, “humidification”, “outputs” and “dashboard” each start a
fresh question. Short choices work even after a pause. HI recognises common
phrasing and minor spelling slips in distinctive topic names. Say “What
does the Stability Score mean?” for the guide instead.

### Room comparisons

After a recommendation for one room, “What makes you say that?” keeps the focus on that room. To switch rooms, name the next one.
If “Which ones?” has no clear group, HI asks what you mean. Ask “Should I
open the windows?” to start a new house comparison. HI checks access and
current warnings again, including after a pause.

A room can count even when its name is private. A partial reading means
only part of the area reported. Keep the exact answer when HI marks it
for preservation, including partial readings or a mix of named and unnamed rooms.

Ask “Which rooms need attention?” or “Which rooms are at risk of mould?”
After a mould question, try “Which rooms?”, “Tell me more” or “What about
the study?” HI checks the current shared rooms again. If a reading or
permission changes, the answer can change. A risk band describes conditions.
It cannot confirm mould growth or water on a surface.

“Which rooms need attention and what is HI doing about it?” adds HI’s last
decision. The rooms on the list might not have caused that response.
“What can the selected equipment do?” checks its intended function. HI
can recognise a verified purifier selection. It cannot tell from a decision
which rooms the equipment serves or whether it removed moisture. These
questions use the dashboard tool and require no extra tool selection.

The first reply groups matching room ratings. For a question such as
“Can the fan dry the room?”, HI normally explains the equipment first.
Ask “Tell me more” in the same conversation for the recorded decision and
its limits, or include “in detail” in the question. Warning and hold
messages can take priority and stay longer. HI reads the evidence again.
A change to the room list or permissions can change what you hear.

### Score and movement

For a current score request, signed-in Assist can give the validated
display value alongside the baseline or comparison and any warnings.
While HI is collecting, ask “How close are we?” for the number of valid
samples still needed to reach the minimum. Older samples leave the rolling
window, so the count can drop. There is no guaranteed finish time. An
explicit question about movement keeps the comparison by itself.

Ask “Should I crack a window?” A compatible agent can explain how many
rooms could benefit and why others differ. Follow up with “Which two rooms?”,
“Why those two?” or “What about the kitchen?” A specific room requires an
approved name. If the same two rooms still have the same advice and cautions
after a refresh, HI can keep answering about them. If membership changes,
ask “Should I open the windows?” for a fresh comparison.

If outdoor air is too cold for one room but could help another, “Which one?”
can bring up a choice. Say “The cold one”, “The one where airing could
help” or “Both”. Ask “What needs to change?” before choosing to hear both
conditions separately. This works with room names turned off. A unique
choice requires two distinct groups of one and no other conflicting
subgroup. For other ties or a changed comparison, ask for fresh advice.

A moisture alert takes priority. Ask “Can you tell me more?” to find out
where to check the alert, or “What needs to change?” to hear why HI must
reassess before giving routine advice. Replies like “Both” during an alert stay on window advice and cannot
select a room. Each follow-up repeats the warning before its explanation.
A question never clears an alert.

Try “Is Zone 1 active?” then “And the other zone?” in the same chat.
Each answer uses the latest decision. A priority alert can leave zone
demand unchecked. HI cannot tell you that a skipped zone is off.
Ask about a particular alert to check what HI actually recorded.
A visual alert request does not establish whether you received a notification.

After a fan question, try “Can you explain that?” If a moisture alert had
priority, HI can explain its meaning. “What needs to change?” explains why
another reason might still call for ventilation once that alert clears.
A recorded control decision alone cannot establish that equipment ran.

After a missing reading, ask “What about now?” HI checks again. While
the Stability Score is collecting, ask “What about the latest change?” to
hear what is still needed. If an indoor or outdoor reading is missing or stale,
ask “What needs to change?” or “What about now?” A recognised room
can stay selected. Start a counted group question again. HI keeps
a room question separate from whole-house advice. A denial ends that
line of questions. If HI was monitoring conditions, “Can you explain that?” describes what its
decision tells you and how a separate fan reading could help.

Ask “Tell me more” after a score question to explore overall movement and
the latest change. The latest change is included in the total. A fan question
can explain the controller's decision. Only independent evidence could
establish physical operation. An assistant may ask for a clearer question.
Short follow-ups need the same active conversation and immediately preceding
topic within two minutes. Start a new question after switching devices or agents.

## Room names in explanations

Open HI settings and choose **Room names in explanations**. Select only the
room names that each destination may receive, then choose **Save changes**.
All three lists start empty. You can share names separately with signed-in
Assist, authenticated MCP and local household clients. Each choice covers
all authorised clients on that route, including future clients. The local
choice includes shared devices and visitors. An Assist or MCP provider may
store these names or process them in the cloud. These lists never grant
access to a tool, a source sensor or a control.

The choices come from HI's current room comparison. A name must be unique
and match a recognised space such as Kitchen, Study or Bedroom 2. A custom
label, a person's name or a duplicate can remain anonymous. Check the HI logo
and select the room on the dashboard for details when a name is unavailable.
Selecting a room shares its name, evaluated comparison and assessed mould
and condensation risks. Several approved rooms can
be named together. A verified filtration role can also be shared with a
permitted reader of the decision and selected outputs. Raw readings,
opening positions and identifiers stay out of the explanation.

### Combined room names

If you see **Studio/Office** in the list, select it for the destinations
you want to use. You can say “Would warming the studio and office help?”
or “And the office?” HI answers for the combined area and uses its full
name. A short name works when it uniquely identifies the area. A separate
Office takes precedence. When two combined areas share a word, give the
full name of the one you mean.

HI recognises complete room types separated by a slash, an ampersand,
a plus sign, a hyphen, a space or “and”. Keep numbers and qualifiers such
as “Guest Bedroom 2”. A name containing unrecognised text stays private.
Two labels with the same spoken form cannot be shared separately.
If only part of the area has usable readings, HI cannot estimate the
temperature effect for the whole area.

### Changes to room sharing

A renamed room may need a fresh selection. If a saved name temporarily
disappears, HI can share it again when the same room and name return.
Changing one destination's selection saves only the names selected there
and removes any missing names from that destination. Other destinations
keep their own lists.

To keep the visible selections and withdraw only the missing names, tick
**Remove saved names missing from this list**. To withdraw all names for a
destination, clear its selections. If none are selected, tick the removal
option instead. When no names qualify, this option reads **Remove saved room
names for this destination**. Choose **Save changes** to confirm.

When guidance is missing or expired, you can still remove saved names
from each destination. Leaving a list untouched keeps its saved names.
Wait for current guidance to add names. If the choices change while
you edit, HI asks you to review them again. Earlier chat history may
still contain previous replies.

## When HI cannot advise on windows

If the last comparison identified an old reading, HI can say which
temperature or humidity reading needs refreshing. A room name requires
sharing for that destination. If the indoor and outdoor readings are too
far apart in time, HI may know only that the comparison failed.

Ask “Please explain” or “What needs to change?” HI rechecks the same room
and the latest result. It needs readings no more than 15 minutes old and
within ten minutes of each other. A new verified report can count even
when the number stays the same. A cached number cannot establish that a
new measurement arrived. See [how HI checks timing](ventilation-guidance.md#automatic-timing-for-each-room).
Missing evidence alone cannot establish a fault or tell you to open a window.

Individual rooms can have useful comparisons even when HI cannot give advice
for the whole house. During a confirmed away hold, HI can still compare
a shared room when alert handling is enabled and current risk checks pass. Automatic control stays
on hold. Alerts, pauses, time restrictions and uncertain presence still
take priority. When HI reports
incomplete guidance, it explains any unconfirmed outdoor coverage alongside
a missing or stale reading. Waiting for another reading cannot establish
whether a location represents the house.

In **Ventilation guidance**, confirm **This exposure represents outdoor air for
the whole house** only if the paired readings reflect incoming air throughout
the home. A shared device or a full set of room readings cannot establish that.
If unsure, leave it off and check any available guidance for individual rooms.
Asking an agent a question never changes this choice.

## Connect a conversation agent

Use a build containing this feature on Home Assistant Core 2026.12.2 or newer.
Have an administrator set up a test agent that supports selecting Home
Assistant tool APIs. Test from a phone with a personal login. For a dedicated
device without a personal login, use the separate local household adapter.

**Review where answers go first.** Selected agents can receive approved names,
structured facts, an answer, its status and its reason. Their providers may process them in the cloud.
Home Assistant chat history, traces, logs and provider history can retain them.
An old answer can be included in a later prompt. Revoking access prevents new
reads and cannot retract a delivered answer. Only select agents suitable for
the people using the account and the information being shared.

1. In HI’s settings, open **Signed-in Assist answers**. Select the intended
   conversation entity, check its identity and choose **Save changes**.
2. In that agent’s settings, add **HI signed-in answers** alongside its
   existing tools. Keep unrelated tools and permissions intact. The older
   **Humidity Intelligence** API alone provides general dashboard help in Assist.
3. Use the Assist pipeline assigned to that agent. Start a new conversation.
   Ask one question from the table. In the trace look for an HI tool call.
   Compare its answer with HI’s published result, including warnings. A plausible
   answer from humidity sensors alone does not confirm the connection.
4. Repeat with an ordinary account. Verify that a missing source permission
   gives a denial and a stale reading gives an unavailable explanation.
   Check an unrelated request still works. Test the actual model and spoken
   output before relying on it. The model chooses which tools to call and
   how to phrase its answer. Local intents or automations can take precedence.

If the agent is missing from the list, check that its conversation entity is
enabled and registered. After replacing or renaming an agent, review the grant
again. Review the grant before switching a provider, model or processing
destination on an existing agent. Start a fresh conversation after a settings
or login change. If you
withdraw access, remove **HI signed-in answers** from the agent, then deselect
it in HI and save. Do this before unloading, downgrading or removing HI.
A missing selected API can prevent Home Assistant from loading the other tools.

## Client contract

The conversation provider is `humidity_intelligence_assist`. Use a registered
conversation entity with the platform and agent ID of its own active entry.
Save the selection under Home Assistant’s `llm_hass_api` on that entry or its
conversation subentry. Use the current HA Assist WebSocket, chat session and
chat log. Supply the real turn through `async_provide_llm_data`. This path
requires an active human user with a normal session. A user ID, long-lived
token, background request or MCP connection cannot stand in for that session.
A person with administrator rights can ask as themselves. Never put an
administrator login on a shared client to grant other people access.

### Requesting evidence

Discover the six tools on each new chat. For a live question, choose a
`topic` on the corresponding tool. A general summary uses
`hi_explain_control` with `{"topic":"overview"}`. On a subsequent room
question use `hi_explain_ventilation_guidance` with
`{"topic":"windows","scope":"room"}`. For a reason in that room, call it
again with `{"topic":"previous","scope":"previous","purpose":"reason"}`.

| Tool | Available topics |
| --- | --- |
| `hi_explain_control` | `overview`, `control`, `alerts` |
| `hi_explain_ventilation_guidance` | `windows`, `temperature_effect` |
| `hi_explain_stability` | `stability` |
| `hi_get_humidification` | `humidification` |
| `hi_get_output_monitoring` | `outputs` |
| `hi_explain_dashboard` | `humidity`, `drift`, `mould`, `condensation`, `environment`, `room_risks`, `equipment`, `fan_reports` |

- **Purpose** defaults to `current`. Use `reason` or `detail` for explanation.
  Use `comparison` for published score movement, drift, airing or indoor temperature effects.
  This cannot request a time range.
- **Scope** can be `house`, `room` or `previous`. Include `house` when
  interpreting a new indirect household question. Use `room` when a
  resident names a room. HI reads the name from the actual turn and
  checks the current sharing selection. Room humidity comes from
  `windows` as a position against target. `humidity` gives a house percentage.
- **Follow-ups** can use `topic` set to `previous` on the original tool.
  Preserve the original subject and scope unless the resident changes
  them. Repeating the same structured follow-up in one turn checks
  current access and evidence again. It does not extend the time limit
  on the original reference. Ask for clarification when several subjects fit.
- **Multiple subjects** need one call per independent topic in the same
  turn. Retain every result’s restrictions. Give priority warnings first.
  Keep a protected answer intact even when another result can be rephrased.

The original `{}` calls remain available. Use them for definitions and
gestures, focused controls and alerts, counts and choices between rooms.
The dashboard tool can still route a current question. HI checks the
actual signed-in turn, including recognised conflicts and room or time
limits. The model interprets unfamiliar wording. HI cannot verify every
interpretation. If the intended scope is uncertain, ask before requesting
facts. Never substitute a wider read for an unknown room. Requests cannot
supply source IDs, a selected user, room text, a replacement question or
telemetry. No explanation can operate equipment or change settings.

A temporary gap can preserve the topic alone for a general question.
For a stale, missing, misaligned or untimed reading, the requested room
can stay selected. Only a recognised label from the question is retained.
A counted group must be selected again. Each turn requires a new
authorised read. Room references and group comparisons are private to the
active chat. Clients must not infer a room from an earlier count. Treat
`facts.focus` as an optional hint and accept unfamiliar values.

Read `status`, `reason` and `answer`. When `delivery` is `explain`, use
only this turn's `facts` and fallback. Answer naturally and include any
`required` text once. It can contain a caution about rooms where airing
could worsen conditions or the duration of a score comparison.
Preserve timing, uncertainty and limits. For
`preserve`, a missing delivery mode or missing evidence, use the supplied
answer unchanged. HI can request this for a short list of names and to
preserve each condition and the need for a fresh comparison. Check final
transcripts for alerts, holds and warnings. A model can still change the wording. An `answered` result describes
what HI published. For `unavailable`, explain the returned limitation, clarify
the item or respect a refusal. A `denied` read must stop there. Never infer an
answer from prior turns, query other sensors to reconstruct it or retry through a
shared device. The agent must make a fresh call for a current result.

### Who writes the final reply?

HI decides what it can share. The conversation agent controls the last words
displayed or spoken. Every signed-in tool result now specifies `delivery`.
On `explain` turns the agent can improve on HI’s suggested wording and
offer a relevant next question. This includes a routine check-in, a first
baseline without warnings and verified collection progress. Progress still
has status `unavailable`. Keep both sample counts and say clearly that
there is no score yet. Never infer a trend from one score. For
`preserve`, send only `answer`, including any warning or refusal. Skip model
generation, personal greetings and briefing text. Keep approved room names
already present. The output overview keeps its protected wording for gaps and notices.
For a quantity question, `focus: report_count` allows a short count when all
mapped outputs have reported and control context is complete. Keep any
required coverage, setup or maintenance notice verbatim once. A count
cannot establish equipment health or operation. Missing or pending reports,
problems, safety notices and missing context still require the full answer. Apply the rule before streaming anything. A prompt to copy the answer cannot guarantee the result.

On focused control turns, give the requested answer first. When a moisture
notice appears in `required`, include it once. A consecutive question with
an unchanged notice can skip repeating secondary risk details. HI still
names each danger and the priority alert. A new danger, a changed
warning or a direct alert question gets the full details. A zone selection
does not confirm physical operation. Generic critical control replies, CO,
faults and refusals still use `preserve`.

During an automatic hold, a check-in can include the house readings this
client may receive. A readiness question describes the recorded mode. An
alert question says when HI could not verify the alert status. When the
only limitation is the automatic hold and HI did not assess demand, an
assistant can rephrase the zone or air quality check. Keep the required
hold notice exactly once. Never guess why the hold began or when it ends.
Other hold answers keep `preserve`.

When HI selects ventilation for air quality or a zone alongside an alert it
could not match to equipment, the answer addresses the requested panel item
and preserves the warning. Consecutive questions can skip background only
when the published facts still agree. Every named moisture alert and the
missing boost remain explicit. These answers use `preserve`. A timed run
does not establish that a trigger is still present.

A compatible Home Assistant client can use the optional helper below. Call it
with the successful, trusted HI tool result for this user and this turn,
immediately after the normal authorised call. Do not accept model-supplied
JSON, stale chat history or another tool's result as a substitute.

```python
from custom_components.humidity_intelligence.assist import async_render_answer

# The client buffers any ordinary draft. Emit only the returned text.
text = await async_render_answer(result, explain=write_draft)
```

The optional async function `write_draft(data)` returns a complete string
without displaying or speaking it. It runs only for an eligible explanation.
The helper falls back to HI's answer when no writer is configured, generation
fails, a required caution is missing or repeated, or the numbers in a
current score or progress draft differ from HI’s answer. Clients still have to
check factual accuracy, turn ownership and authorisation before delivery.
Discard cancelled or superseded turns. Use the same final string for chat
and speech. Other clients can implement this policy directly.

Enabling HI's tools on a stock conversation agent does not install this
helper into its output path. Test the actual client with personalisation
enabled, an active alert, a denial and an ordinary question. Compare both
the final text and spoken answer with the current tool result.

### Rechecking a buffered overview

A signed-in client that buffers the whole reply can check an overview
or a current Reason or individual fan answer just before displaying or speaking it. Call the original issuing tool's
synchronous `recheck_overview(hass, llm_context, result.data)` inside the
same active turn, with the original API context and the exact result object.
Use the underlying HI tool if Home Assistant has wrapped its name.
Each tool recognises only its 16 most recent non-denied results. A copy,
an altered result or a result outside that limit receives a denial.
The check reads current authorised evidence without a new model call or
a change of conversation topic. It adds no tool, service or grant.

- For an overview, current Reason field, individual fan comparison or their follow-ups,
  use the returned `answer` in full, including any new
  priority, limitation or caution. Discard the earlier draft. A denial
  or unavailable result must also replace any earlier claim.
- A Reason check reads only the authorised control decision. It does
  not fetch the extra house readings an overview can include. A definition
  of the field stays with dashboard help. For other identified results,
  the hook returns `None` and their usual delivery rules still apply.
- For fan comparisons, call `requires_fan_report(text, previous=False)` on
  the same API to guard a skipped read. Set `previous=True` only after a
  checked fan comparison in the same conversation. If the client cannot
  verify a requested read, withhold the draft. Only the delivery recheck
  can mark a single authorised fan request with `fan_report_only`. This
  does not confirm a separate request or action.
- For a skipped call, the registered `humidity_intelligence_assist` API
  exposes `requires_overview(text, previous=False)`. It can flag a
  missing overview or live Reason read even within a mixed question. Set `previous=True`
  only after a verified overview or Reason answer in the preceding turn for the
  same user, agent and conversation within two minutes. This identifies a
  follow-up without reading any household data or granting access.
- If the required read, issuing tool or check is missing, withhold the
  unverified answer. Keep any unverified part of a mixed request separate.
  Never repeat an action to verify a reply.

A client that has already streamed the draft cannot retract those words.
The last check covers the instant of handoff. Later changes need a new read.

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

For mould or condensation, “I meant the study” can correct the previous
room in the same Assist chat. When HI cannot verify a room, it can keep
the risk topic for a correction. The follow-up expires after two minutes
of inactivity or an unrelated turn. HI keeps no failed room label or
readings in its routing context. Each correction needs fresh access and
evidence. A new window question uses window guidance immediately.
