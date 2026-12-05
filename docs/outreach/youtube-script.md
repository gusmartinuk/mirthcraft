# YouTube Demo Script & Shot List (`OPS-012`)

- **Owner:** Gus Martin
- **Format:** Split-screen walkthrough (Left: Cursor IDE with MirthCraft MCP, Right: live Open Integration Engine 4.7.0 Web / Administrator Dashboard on `https://127.0.0.1:18443`)
- **Target length:** 4 to 5 minutes (plus a 45 to 60s native LinkedIn cut marked below)
- **Style:** English, zero em dashes (ADR-0011), 100% synthetic HL7 data (zero real PHI)

---

## Pre-Recording Setup Checklist

1. Start sibling `oielab` (`cd ../OpenIntegration && make up`) and open the OIE Administrator / Dashboard on the right half of the screen.
2. Confirm MirthCraft `0.3.1+` is wired to `oielab` (`dev` profile) in Cursor (`mirthcraft doctor` all green).
3. Start from a clean demo workspace (`~/.mirthcraft/workspace` empty or freshly pulled) so `pull_channels` visibly populates the file tree.
4. Prepare a second terminal tab ready with `mirthcraft --target prod info` (or a `PROD` MCP profile) for Scene 6.
5. Verify no real passwords, tokens, or personal hostnames appear in open tabs or terminal history.

---

## Scene-by-Scene Script (4:30 target)

### Scene 1: The Hook & Problem (`0:00–0:30`)

- **Screen:** Quick glance at an OIE channel XML file (hundreds of lines of XStream XML) next to the OIE Administrator tabs.
- **Narration:**
  > "If you work with Mirth Connect or Open Integration Engine, you already know why generic AI coding tools fall short here. Channel exports are thousands of lines of fragile XStream XML, message stores hold real PHI, and nobody wants an LLM touching production. I built MirthCraft, an open-source MCP bridge designed specifically for Mirth Connect and Eclipse OIE, to fix those three problems."

---

### Scene 2: Pull & Edit a Live HL7 Channel (`0:30–1:30`) *[LinkedIn Cut Start]*

- **Left (Cursor):** Type prompt:
  > `Pull the HL7 ADT channel from OIE into the workspace, then add a source filter accepting only ADT^A01 and ADT^A08, wrap the transformer in try/catch with logger.error, validate, diff against the server, and run a dry-run push.`
- **On screen:**
  - `pull_channels` creates `channels/oielab-hl7-adt-mllp-.../` with `.mirth_base.xml` (untouched) and clean per-step `.js` / `.json` files.
  - Cursor edits only the `.js` step files, runs `validate_workspace` (coding standards + Rhino E4X syntax check), runs `diff_channel`, and runs `push_channel(dry_run=true)`.
- **Left (Cursor):** Approve apply + deploy:
  > `Apply the push and deploy the channel.`
- **Right (OIE Web UI):** Click **Refresh**. Show the channel revision incrementing and open the source filter/transformer in OIE to confirm the exact JS change is live.
- **Narration:**
  > "Notice the LLM never writes raw Mirth XML. It edits clean JavaScript files, passes our Rhino E4X linter, diffs against the live engine, and patches the original base XML deterministically. Hit refresh in OIE: the new revision and script are live."

---

### Scene 3: Create a New Channel Without Writing XML (`1:30–2:10`)

- **Left (Cursor):** Type prompt:
  > `Scaffold a new channel named "Lab ORU Alert" from our pulled base XML, add a transformer step that logs abnormal OBX-8 flags, validate, push, and deploy it.`
- **On screen:** `scaffold_channel` clones the known-good base XML with a fresh UUID and name, Cursor edits the transformer `.js`, lints, pushes, and deploys.
- **Right (OIE Web UI):** Click **Refresh** on Dashboard. Show **`Lab ORU Alert`** appearing live as **`STARTED`**.
- **Narration:**
  > "Even creating a brand-new channel never invents XStream XML from scratch. MirthCraft clones a verified base, retargets only the top-level ID and name, and deploys it cleanly."

---

### Scene 4: Auto-Generate Channel Documentation (`2:10–2:50`)

- **Left (Cursor):** Invoke the built-in **`document_channel`** MCP prompt (or type):
  > `Use the document_channel prompt to generate Markdown technical documentation with a Mermaid flow diagram for all pulled OIE channels under docs/channels/.`
- **On screen:** Cursor calls `get_channel_topology` + `get_config_map_keys` (masked values), reads the pulled scripts, and writes clean Markdown files. Open the rendered Markdown preview showing:
  - Mermaid `flowchart LR` diagram
  - Connector / port table
  - Filter & transformer logic summary
  - `configurationMap` keys (no secret values)
- **Narration:**
  > "Every integration team hates maintaining channel docs, yet compliance and handovers always require them. Because `document_channel` is completely read-only, you can even run it against a read-only PROD profile to document dozens of legacy channels in minutes."

---

### Scene 5: Live MLLP Test + Redacted Error Forensics (`2:50–3:45`) *[LinkedIn Cut Core]*

- **Left (Cursor):** Type prompt:
  > `Run the synthetic HL7 ADT^A01 MLLP test scenario against the ADT channel.`
- **On screen:** `run_test_scenario` sends framed MLLP HL7 to `:16661` and receives `MSA|AA`.
- **Right (OIE Web UI):** Click **Refresh** on Dashboard. Show **`Received: 1, Sent: 1`** live.
- **Left (Cursor):** Show an error trace via `search_error_messages` / `get_message_trace`:
  - Point to OIE message store (synthetic `PATIENT^DEMO` visible in OIE).
  - Point to Cursor response (`PID` / patient fields automatically replaced with `[REDACTED]`, while the JS stack trace and HL7 structure stay intact for debugging).
- **Narration:**
  > "When we inspect an errored message, MirthCraft's deterministic redactor strips PHI before the payload ever reaches the model. The AI still sees the exact error and segment structure, never the patient identity." *[LinkedIn Cut End]*

---

### Scene 6: Zero-Trust PROD Gate & 30-Second Try (`3:45–4:30`)

- **Screen (Terminal / Cursor):**
  - Run `mirthcraft --target prod info` showing write, deploy, control, and test-injection tools are **not registered at all** under `PROD`.
  - Run `mirthcraft prepare-prod-release --prod-tree <backup>` showing offline DEV vs PROD script drift without opening a second live PROD session.
  - Show `uvx mirthcraft demo` (30-second offline demo) and `uvx mirthcraft init` (2-minute live setup).
- **Narration:**
  > "In PROD, write and deploy tools do not even exist in `list_tools`. Everything is open source under Apache-2.0 on GitHub and PyPI. You can try the offline demo in 30 seconds with `uvx mirthcraft demo`. Links are in the description."

---

## LinkedIn Native Video Cut (45 to 60 seconds)

Trim directly from the main recording:
1. `0:00–0:15` Pull + Cursor edits JS + OIE Dashboard refresh shows updated channel.
2. `0:15–0:35` Live MLLP HL7 send (`MSA|AA`) + OIE Dashboard jumps to `Received: 1, Sent: 1` + `[REDACTED]` error trace in Cursor.
3. `0:35–0:50` Quick flash of auto-generated Mermaid channel doc + `PROD` read-only tool list + `uvx mirthcraft demo` overlay.

---

## YouTube Description & Chapters Draft

```text
MirthCraft is an open-source (Apache-2.0) MCP bridge for Mirth Connect and Eclipse Open Integration Engine (OIE).

In this live split-screen demo (Cursor + OIE 4.7.0), we pull an HL7 ADT channel, edit Rhino JS safely without hand-writing XStream XML, clone and deploy a new channel, auto-generate Markdown + Mermaid channel documentation, send live synthetic HL7 over MLLP, inspect a PHI-redacted error trace, and verify the read-only PROD policy gate.

Try it in 30 seconds (no Mirth server required):
  uvx mirthcraft demo

Connect your own Mirth / OIE server in 2 minutes:
  uvx mirthcraft init

Links:
- GitHub: https://github.com/gusmartinuk/mirthcraft
- PyPI: https://pypi.org/project/mirthcraft/
- Quickstart: https://github.com/gusmartinuk/mirthcraft/blob/main/docs/QUICKSTART.md

Chapters:
0:00 Why generic AI tools break on Mirth / OIE
0:30 Pull, edit, lint, and deploy an HL7 ADT channel (live OIE refresh)
1:30 Clone a new channel without writing XML (scaffold_channel)
2:10 Auto-generate channel docs + Mermaid diagram (works on read-only PROD)
2:50 Live MLLP HL7 test + automatic PHI redaction
3:45 Zero-trust PROD gate, offline release diff, and 30-second demo

Trademarks: Mirth(R) and Mirth Connect(R) are registered trademarks of NextGen Healthcare. MirthCraft is an independent Apache-2.0 open-source project and is not affiliated with NextGen Healthcare or the Eclipse Foundation.
```

---
Updated: 2026-12-05T19:16:49Z  
AI: Antigravity  
Change: Drafted split-screen OIE + Cursor YouTube script, LinkedIn cut markers, and description (OPS-012).
