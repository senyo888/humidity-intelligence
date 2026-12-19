# HI Household Adapter

An optional Home Assistant companion for a dedicated local speaker, kiosk or
assistant. Someone at an approved device can ask “Why should I open the windows?”
without a personal login. The device has its own certificate. HI decides which
answers can be shared and returns its published explanation, including uncertainty.
Everyone using that endpoint, including visitors, has the same access.

Client 0.1.1 uses adapter 0.1.0 and protocol v1 with HI 2.3.0-beta.4, 2.3.0-beta.5, 2.3.0-beta.6, 2.3.0-beta.7, 2.3.0-beta.8, 2.3.0-beta.9, 2.3.0-beta.10, 2.3.0-beta.11, 2.3.0-beta.12, 2.3.0-beta.13, 2.3.0-beta.14, 2.3.0-beta.15, 2.3.0-beta.16, 2.3.0-beta.17, 2.3.0-beta.18, 2.3.0-beta.19, 2.3.0-beta.20, 2.3.0-beta.21, 2.3.0-beta.22, 2.3.0-beta.23, 2.3.0-rc.1, 2.3.0-rc.2 or 2.3.0
and HA Core 2026.12.2. The companion is
distributed separately from HI. It provides no microphone, speech synthesis,
Lovelace card or automatic connection to an Assist agent. A compatible client
must implement the local protocol or use [client.py](client.py). No MCP server,
API key, Home Assistant token or control permission is needed.

## Who can use it

- Use one persistent connection per dedicated household endpoint. The endpoint
  must verify the server, keep requests and replies local, and prevent recording,
  forwarding or reuse by other clients. Never embed the key in a web page.
- A signed-in personal client must use the [resident contract](../../docs/household-answers.md#adapter-contract-v1).
  Never turn a denied read or a lost login into a shared request. This companion
  only serves dedicated shared devices.
- Use an isolated local network with no public routing, proxy or port forwarding.
  Loopback is the default. A private address alone cannot establish who is present.

## Offline exercise

From the repository root, use Python 3.14 with Home Assistant 2026.12.2 and
its dependencies installed. Run `python tools/household_adapter/check_native.py`.
It uses a disposable HA configuration, real options flows, loopback TLS and
synthetic readings. It exercises both device identities, all six tools, refusals,
display clearing, certificate and connection withdrawal and teardown. The fixture
does not connect to an existing HA installation.

## Set up a dedicated device

1. Outside a live observation window, back up the target and confirm it has the
   compatible HI build. Copy **only** the [hi_household_adapter](hi_household_adapter/)
   code directory into HA's `custom_components/` beside `humidity_intelligence/`.
   Keep private files outside both code directories.
2. On a trusted local machine, run the command below from this tool folder.
   Use a **new** private destination outside any checkout or served directory.
   The generator needs Python 3.14 and `cryptography`. The example uses loopback.
   For a separate device, replace the address with HA's specific private LAN IPv4
   address. Use this same literal address for HA setup and clients.

   ```sh
   python provision.py "$HOME/.hi-device-kit" --address 127.0.0.1 --devices 2
   ```

   The generator stages files privately beside the requested directory and
   publishes the kit after all files close successfully. It refuses to replace
   an existing destination. After a write failure, correct the fault and retry
   the same command.

   Retain the printed SHA-256 fingerprints in a trusted provisioning record.
   The new directory contains one `hi_household_adapter/` server bundle and
   one `device-N/` folder per device. Only the public CA certificate is shared.
   The signing key is discarded. Device and server keys are unencrypted,
   owner-only files. Protect provisioning copies and backups.
3. Transfer the **server bundle** to `<HA configuration>/hi_household_adapter/`
   containing `ca.pem`, `server.pem`, `server.key` and `devices.txt`.
   Give each endpoint only its matching device folder. Preserve owner-only
   key permissions and make sure each process can read its own files. The
   generated certificates expire after 90 days. Generate and distribute a new
   set before expiry or whenever the listening address changes.
4. Restart HA if needed for discovery. A restart clears HI's in-memory score
   history. In HI options enable **Share household explanations** and save.
   Add **HI Household Adapter** through Devices & services. Select the exact
   address and an unused port from 1024 through 65535. The default is 18766.
   Setup checks that the server certificate covers that IP address and that
   the same HI entry still has sharing enabled. If the port is busy, free it
   or recreate the adapter entry with an unused port.
   The adapter opens its own TLS listener. It does not modify HA's HTTP, Assist
   or MCP settings.
5. Connect the device. Reopen HI's **Household explanations** and compare the
   adapter name and full device fingerprint against the independent record.
   Select that connection and save within five minutes of connecting. HI
   expires unapproved offers, including idle direct connections. A late
   approval leaves the previous settings in place. Reconnect and check
   the fingerprint again. Timely approval remains valid for that connection.
   Save settings that reload HI before approving devices. If HI prompts
   you, choose **Keep editing** or **Save without new device approvals**.
   Reconnect and verify each intended device after the reload.
   Unapproved connections cannot list tools or read definitions.
   After a disconnect or restart, verify and approve
   the new connection again, even with the same certificate.

## Connect an assistant or display

With this folder on the Python import path, open a session at device startup.
Keep it open during approval. In a dedicated local voice client, call the
following only when ready to speak. The client requires Python 3.14 and the
standard library. Supply a synchronous local output function. The example
assumes you transferred `device-1/` to the endpoint's home directory.
Use the actual path to that endpoint's `device-N/` folder.

```python
from pathlib import Path
from client import Device


async def connect_device():
    return await Device.connect(Path.home() / "device-1", "127.0.0.1", 18766)


async def answer(device, say_now):
    result = await device.ask("Why should I open the windows?")
    say_now(result["answer"])
```

For a dashboard, use `await device.display("Why now?", render, notice,
selected="logo", layout="v2_tablet", revision=68)`. Both callbacks run
synchronously. `render(reply)` paints the current answer and `render(None)`
clears it. `notice(reply)` delivers a separate immediate one-off message,
including a clarification or warning. Preserve the entire answer even when
the status is unavailable. Never treat a denial as a reason to try another
identity. Keep the notice separate from the persistent answer area.

Run one turn at a time. Cancel and await an active display before changing
views. The client raises `DeviceBusy` on overlap. When a display is cancelled, the client clears it immediately and discards
the single outstanding reply within its original deadline. Wait for cancellation
to finish before starting the next turn. A healthy connection can then answer a
fresh question. Dismissing a denial during approval keeps the connection
open and the device unapproved. Loss, timeout, repeated interruption or an invalid response can
close the session. Cancelling a direct read still closes it. Clear all output on
disconnect. Reconnect and approve the new connection before asking again.
Call `await device.close()` at shutdown. The client never automatically reconnects
or queues speech. Ask again at the point of delivery after a delay.

## Protocol for other clients

Use TLS 1.3 with mutual certificate verification and IP address checking.
Only loopback or explicit private IPv4 ranges are accepted. Both peers must
be on loopback or both on the private network. The adapter accepts up to
12 established clients. Use one UTF-8 JSON object per line with a maximum
request size of 2,048 bytes including the newline. Wait for each response.
The reference client closes the connection if a reply is malformed or
does not match the request. This includes non-finite numbers inside
nested facts. Discard the reply and clear any displayed answer.

| Send | Expected behaviour |
| --- | --- |
| `{"list":true}` | Six read-only names after approval |
| `{"question":"Why is the fan running?"}` | Immediate HI explanation |
| `{"tool":"hi_explain_stability"}` | Fixed tool selection by a client with its own question routing |
| `{"question":"Why now?","selected":"logo","layout":"v2_mobile","revision":68,"display":true}` | Request a display answer linked to the selected item |
| `{"visible":true}` | Recheck the current display answer, or clear the display on `{"version":1,"clear":true}` |

Each reply includes `version` 1. Follow the [six answer contracts and status codes](../../docs/household-answers.md).
Betas 7 through 10 can include comparison groups and explicitly approved room names.
A client may ask `{"selected":"logo","question":"What about the kitchen?"}`
for a fresh comparison. Keep every warning. Never send account or permission fields. The protocol has
no write operations. Clients should strip their own wake word. Use the exact
tool names where an assistant understands a phrasing beyond HI's English shortcuts.

An answer shown persistently must come from a display request with status
`answered`. Poll visibility and clear on any other result, deadline, lost
connection, dismissal or change of turn. HI rechecks publication and access
at each poll. Its reference expires within ten seconds. The reference client
waits 250 ms between polls and allows 750 ms for each display exchange.
It also clears at a local ten-second deadline measured from the first request
and discards replies that reach the display too late.
Do not store transcripts, replies or access tokens. A reply already spoken or
sent to a client cannot be recalled.

## Withdrawal and recovery

- Deselect the connection in HI and save. To retire a device, also remove its
  full fingerprint line from `devices.txt`. The listener checks the list before
  each response and while idle. Missing, empty or malformed lists deny access.
- Turning off household explanations withdraws the HI host. The separately
  configured adapter still owns its port. Disable or remove its HA entry to
  close the listener. Reload that entry after replacing its certificates.
  To change the address or port, remove and recreate the adapter entry.
  An address change also requires new certificates. Reconnect and approve each device again.
- To roll back, withdraw grants, remove the adapter entry and remove only the
  separate adapter files under normal change control. Secure the retired keys.
  Confirm HI still collects samples and both the retired and replacement
  connections have no access. No change to HI's control settings is needed.
