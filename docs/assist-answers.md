# Ask Humidity Intelligence in Assist

HI v2.3.0 offers six read-only tools to a
compatible Home Assistant conversation
agent. Access starts off. It works independently of the [MCP Server](mcp-answers.md) and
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

## Asking for an explanation

**New in v2.3.0.** Try “Should I open the study window?” and follow up
with “Please explain” or “Could you explain your reasoning?” HI checks the
latest comparison for the study. If a warning has taken priority, you hear
that warning. “Please explain your reason” after a question about Zone 2
refers to Zone 2. To ask about the dashboard itself, name the Reason field.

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

Ask “How is the kitchen doing?” for HI’s current humidity comparison.
Follow with “And the study?” to change rooms. Keep the number when a
name includes one. “Which rooms could benefit from airing?” asks about
the rooms with a possible benefit, subject to the published precautions.
A short reply like “the other room” depends on an earlier, still valid
two-room choice.

Try “What about the study?” on the next turn, even if no room could
benefit. HI checks the room again, including current warnings and access.
After a filtered list, name the room rather than saying “the other one”.
If HI gives advice for one room, ask “Can you explain that, please?” to hear the reasoning behind it.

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

The tools are `hi_explain_ventilation_guidance`, `hi_explain_control`,
`hi_explain_stability`, `hi_get_humidification`, `hi_get_output_monitoring`
and `hi_explain_dashboard`. Discover names on each new chat. Pass an empty
object. HI resolves the current user’s short English question from the turn.
The dashboard tool can also route a current question. Unsupported or ambiguous
wording may need clarification. Requests cannot supply source IDs, a selected
user, a replacement question or telemetry. An explanation grants no authority
over configuration, equipment or other tools.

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

## Environmental and panel questions

Ask “How are the four top badges?”, “Is the study at risk of mould?” or “Is Zone 1 active?” using the existing dashboard question. Meaning and navigation help still work without telemetry. Current answers require a valid publication. A risk is an estimate, a skipped zone check leaves demand unknown, and a visual alert request cannot confirm delivery of a notification.

**Check sharing before upgrading.** Existing grants can now disclose house humidity in percent, the difference from the seven-day average in percentage points and assessed risks. An approved room name can also identify the room in a risk answer. This applies to shared listeners and, where configured, the agent’s model provider. Review each channel and room selection separately. See [grant review and upgrade guidance](releases/v2.3.0.md#upgrade-and-verification).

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
