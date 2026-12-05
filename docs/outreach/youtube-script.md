# YouTube Demo Script & Shot List (`OPS-012`)

- **Owner:** Gus Martin
- **Format:** Split-screen walkthrough (Left: Cursor IDE with MirthCraft MCP, Right: live Open Integration Engine 4.7.0 Web / Administrator Dashboard on `https://127.0.0.1:18443`)
- **Target length:** 4 to 5 minutes (plus a 45 to 60s native LinkedIn cut marked below)
- **Style:** English, zero em dashes (ADR-0011), 100% synthetic HL7 data (zero real PHI)
- **Automation split:** README GIF is fully automatic (`make record-demo`, MC-105). This YouTube take stays live (Cursor + OIE) for credibility.
- **Status (2026-12-05):** Deferred until after Gus's product soak on oielab + Mirth Connect; OBS take paused.

---

## Pre-Recording Setup Checklist

### Lab & channels (OIE 4.7.0)

1. Start sibling `oielab` (`cd ../OpenIntegration && make up`) and open Web Admin on the right half: `https://127.0.0.1:18443/oie-webadmin/` (self-signed).
2. From MirthCraft repo: `make seed-demo` (or `make seed-demo EMPTY=1` right before rolling so `pull` visibly fills the tree).
3. Confirm live channels:
   - **`oielab-hl7-adt-mllp`** (`ca3ba3d7-…`) **STARTED**, MLLP host port **`16661`** (container `6661`).
   - Ignore **`oielab-rbac-probe`** (invalid / disabled; do not open it on camera).
4. **No OIE Admin JS shell clicks required.** Scene 2 edits channel-level `scripts/preprocessor.js` (always present in pulled XML). MirthCraft patches existing script nodes only; it does not invent new XStream filter/transformer elements.
5. Optional: note current Received/Sent counters so Scene 5 increments are obvious. `cd ../OpenIntegration && make send-hl7` should return `MSA|AA`.

### MirthCraft / Cursor wiring

6. Merge env from `~/.mirthcraft-demo/mcp-env.json` into Cursor MCP `mirthcraft` server env (password file path, workspace, `verify_ssl=false`).
7. `mirthcraft doctor` all green; package `0.3.1+` (editable checkout shows `document_channel` for Scene 4).
8. Second terminal tab ready for Scene 6: `env -u MIRTHCRAFT_VERIFY_SSL mirthcraft --target prod info`.
9. Screen layout: 50/50 split, font large, hide password files / `.env` / OS notifications. Synthetic HL7 only (`DOE^JOHN`, `PAT001`).

### README GIF (`MC-105`, separate from this take)

10. Offline CLI GIF is produced by `make record-demo` → `docs/assets/mirthcraft-demo.gif` (no OBS required). Keep this YouTube take for LinkedIn/YouTube only.

---

## Scene-by-Scene Script (4:30 target)

### Scene 1: The Hook & Problem (`0:00–0:30`)

- **Screen:** Quick glance at an OIE channel XML file (hundreds of lines of XStream XML) next to the OIE Administrator tabs.
- **Narration:**
  > "If you work with Mirth Connect or Open Integration Engine, you already know why generic AI coding tools fall short here. Channel exports are thousands of lines of fragile XStream XML, message stores hold real PHI, and nobody wants an LLM touching production. I built MirthCraft, an open-source MCP bridge designed specifically for Mirth Connect and Eclipse OIE, to fix those three problems."

---

### Scene 2: Pull & Edit a Live HL7 Channel (`0:30–1:30`) *[LinkedIn Cut Start]*

- **Left (Cursor):** Type prompt:
  > `Pull the HL7 ADT channel from OIE into the workspace, edit scripts/preprocessor.js to log "ADT preprocess" with a short comment, validate, diff against the server, and run a dry-run push.`
- **On screen:**
  - `pull_channels` creates `channels/oielab-hl7-adt-mllp-.../` with `.mirth_base.xml` (untouched) plus scripts (including always-present `preprocessor.js`).
  - Cursor edits only `preprocessor.js`, runs `validate_workspace`, `diff_channel`, and `push_channel(dry_run=true)`.
- **Left (Cursor):** Approve apply + deploy:
  > `Apply the push and deploy the channel.`
- **Right (OIE Web UI):** Click **Refresh**. Show the channel revision incrementing and open the channel Scripts / Preprocessor tab to confirm the JS change is live.
- **Narration:**
  > "Notice the LLM never writes raw Mirth XML. It edits a clean JavaScript file, passes our linter, diffs against the live engine, and patches the original base XML deterministically. Hit refresh in OIE: the new revision and script are live."

---

### Scene 3: Create a New Channel Without Writing XML (`1:30–2:10`)

- **Left (Cursor):** Type prompt:
  > `Scaffold a new channel named "Lab ORU Alert" from the pulled ADT base XML, validate, push, and deploy it.`
- **On screen:** `scaffold_channel` clones the known-good `.mirth_base.xml` with a fresh UUID and name (no hand-written XStream), lints, pushes, and deploys.
- **Right (OIE Web UI):** Click **Refresh** on Dashboard. Show **`Lab ORU Alert`** appearing live as **`STARTED`**.
- **Narration:**
  > "Even creating a brand-new channel never invents XStream XML from scratch. MirthCraft clones a verified base, retargets only the top-level ID and name, and deploys it cleanly."
- **Cleanup after take:** undeploy/delete `Lab ORU Alert` from OIE so the lab stays tidy.

---

### Scene 4: Auto-Generate Channel Documentation (`2:10–2:50`)

- **Left (Cursor):** Invoke the built-in **`document_channel`** MCP prompt (or type):
  > `Use the document_channel prompt to generate Markdown technical documentation with a Mermaid flow diagram for all pulled OIE channels under docs/channels/.`
- **On screen:** Cursor calls `get_channel_topology` + `get_config_map_keys` (masked values), reads the pulled scripts, and writes clean Markdown files. Open the rendered Markdown preview showing:
  - Mermaid `flowchart LR` diagram
  - Connector / port table
  - Script / logic summary
  - `configurationMap` keys (no secret values)
- **Narration:**
  > "Every integration team hates maintaining channel docs, yet compliance and handovers always require them. Because `document_channel` is completely read-only, you can even run it against a read-only PROD profile to document dozens of legacy channels in minutes."

---

### Scene 5: Live MLLP Test + Redacted Message Forensics (`2:50–3:45`) *[LinkedIn Cut Core]*

- **Left (Cursor):** Type prompt:
  > `Run the synthetic HL7 ADT^A01 MLLP test scenario adt_a01_smoke against the ADT channel.`
- **On screen:** `run_test_scenario` sends framed MLLP HL7 to `:16661` and receives `MSA|AA` (ACK message type may show as `[REDACTED_NAME]` in the tool result: that is the redactor).
- **Right (OIE Web UI):** Click **Refresh** on Dashboard. Show Received/Sent counters increment live.
- **Left (Cursor):** Open message forensics via `get_message_trace` / `search_error_messages` on the ADT channel:
  - Point to OIE message store (synthetic `DOE^JOHN` / `PAT001` visible in OIE).
  - Point to Cursor response (`PID` / patient fields automatically replaced with `[REDACTED]`).
- **Narration:**
  > "When we inspect a message, MirthCraft's deterministic redactor strips PHI before the payload ever reaches the model. The AI still sees the segment structure, never the patient identity." *[LinkedIn Cut End]*

---

### Scene 6: Zero-Trust PROD Gate + 30-Second Try (`3:45–4:30`)

- **Left (Cursor / terminal):** `env -u MIRTHCRAFT_VERIFY_SSL mirthcraft --target prod info` (or a PROD MCP profile) and show write/deploy/test tools absent from `registered_tools`. Optionally `prepare_prod_release` against an offline PROD tree.
- **Close:** flash `uvx mirthcraft demo` and GitHub / PyPI links.
- **Narration:**
  > "In PROD, write and deploy tools do not even exist in `list_tools`. Everything is open source under Apache-2.0 on GitHub and PyPI. You can try the offline demo in 30 seconds with `uvx mirthcraft demo`. Links are in the description."

---

## LinkedIn Native Video Cut (45 to 60 seconds)

Trim directly from the main recording:
1. `0:00–0:15` Pull + Cursor edits `preprocessor.js` + OIE Dashboard refresh shows updated channel.
2. `0:15–0:35` Live MLLP HL7 send (`MSA|AA`) + OIE Dashboard counters jump + `[REDACTED]` message trace in Cursor.
3. `0:35–0:50` Quick flash of auto-generated Mermaid channel doc + `PROD` read-only tool list + `uvx mirthcraft demo` overlay.

---

## YouTube Description & Chapters Draft

```text
MirthCraft is an open-source (Apache-2.0) MCP bridge for Mirth Connect and Eclipse Open Integration Engine (OIE).

In this live split-screen demo (Cursor + OIE 4.7.0), we pull an HL7 ADT channel, edit Rhino JS safely without hand-writing XStream XML, clone and deploy a new channel, auto-generate Markdown + Mermaid channel documentation, send live synthetic HL7 over MLLP, inspect a PHI-redacted message trace, and verify the read-only PROD policy gate.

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
0:30 Pull, edit preprocessor.js, and deploy (live OIE refresh)
1:30 Clone a new channel without writing XML (scaffold_channel)
2:10 Auto-generate channel docs + Mermaid diagram (works on read-only PROD)
2:50 Live MLLP HL7 test + automatic PHI redaction
3:45 Zero-trust PROD gate, offline release diff, and 30-second demo

Trademarks: Mirth(R) and Mirth Connect(R) are registered trademarks of NextGen Healthcare. MirthCraft is an independent Apache-2.0 open-source project and is not affiliated with NextGen Healthcare or the Eclipse Foundation.
```

---
Updated: 2026-12-05T21:45:00Z  
AI: Composer (Cursor)  
Change: Marked OPS-012 deferred for product soak.
