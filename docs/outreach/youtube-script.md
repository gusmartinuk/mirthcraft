# MirthCraft YouTube & LinkedIn Video Scripts (`OPS-012`)

- **Format:** Automated 1920x1080 split-screen (`scripts/record_split_demo.py` via Playwright + Google Chrome + `ffmpeg`)
  - **Left pane (960x1080):** OpenHands Web UI (`http://127.0.0.1:8000`) running MirthCraft MCP (works with Gemini, OpenAI, DeepSeek, or Claude)
  - **Right pane (960x1080):** Live Open Integration Engine 4.7.0 Web Admin (`https://127.0.0.1:18443/oie-webadmin/`)
- **Service account:** Dedicated `mirthcraft_dev` user (not shared `admin`) so OIE Events clearly shows AI attribution
- **Voiceover:** OpenAI TTS (`marin` voice) merged via `ffmpeg --audio`
- **Style:** English, zero em dashes (ADR-0011), zero real PHI, synthetic NHS/HL7 fixtures only

---

## Video 1: Main Launch Walkthrough (4:30, YouTube + 60s LinkedIn Cut)

**Title:** Safe AI for Mirth Connect & Open Integration Engine: Live MCP Demo (Zero PHI Leaks, Zero Broken XML)

### Scene 1 (0:00 to 0:35): One-Prompt PyPI Setup + Why MirthCraft Exists
- **Left (OpenHands):** Install `mirthcraft` from PyPI in one prompt; verify `mirthcraft doctor` connected as `mirthcraft_dev`.
- **Right (OIE Web Admin):** Dashboard showing active channels.
- **Narration (`marin`):**
  > "Most AI coding demos break the moment they touch a real hospital integration engine. Mirth Connect and Open Integration Engine store channels as thousands of lines of fragile XStream XML, carry real patient data in logs and traces, and cannot allow unrestricted write access in production. MirthCraft is an open-source MCP bridge built for clinical safety. You can install it from PyPI in seconds in Antigravity, Cursor, OpenHands, or VS Code."

### Scene 2 (0:35 to 1:30): Live Diagnostics + Fail-Closed NHS Redaction (`LINKEDIN CUT START`)
- **Left (OpenHands):** Ask three everyday ops questions:
  1. "How many messages ran today on our NHS validator channel?" (`count_messages`)
  2. "Show me the last 5 ERROR lines from the server log." (`search_server_logs(level="ERROR")`)
  3. "Inspect the latest error trace." (`get_message_trace`)
- **Right (OIE Web Admin):** Messages view showing the live channel counts.
- **Visual highlight:** UK Modulus-11 NHS number (`9990000018`) and patient identifiers appear as `[REDACTED_NHS]` and `[REDACTED_NAME]` in OpenHands before the model ever sees them.
- **Narration (`marin`):**
  > "Let's start with everyday operations. Using MirthCraft's time-windowed message queries and fail-closed server log tool, the agent checks today's counts and pulls the last five errors from the live engine. Notice two things: MirthCraft never touches raw mirth.log files on disk, and every UK Modulus-11 NHS number, HL7 patient identifier, and secret is automatically redacted before reaching the model."

### Scene 3 (1:30 to 2:40): Build & Deploy a Live UK NHS ODS ORD API Channel (HTTP Listener)
- **Left (OpenHands):** Pull/scaffold an HTTP Listener channel on port `1810x` / `66xx` that calls the live UK **NHS Organisation Data Service (ORD) API** (`https://directory.spineservices.nhs.uk/ORD/2-0-0/organisations/{odsCode}`) using the base URL from `configurationMap`, handles 404/timeouts cleanly, validates against `mirth_standards.yaml`, diffs, pushes (`readback_ok: true`), and deploys. Send a live HTTP request for `R1H` and receive `BARTS HEALTH NHS TRUST (Active)`.
- **Right (OIE Web Admin):** Refresh Dashboard to show the new channel deployed and live message counter jump `Received: 1, Sent: 1`.
- **Narration (`marin`):**
  > "Now let's build something real: an HTTP Listener channel that validates UK NHS Trust codes against the official NHS Organisation Data Service API. The agent never writes raw XStream XML. It edits clean JavaScript, reads the external URL from configurationMap, passes MirthCraft's Rhino E4X-aware linter, and patches the verified base XML deterministically. After deploy, we query ODS code R1H and get Barts Health NHS Trust back live, while OIE counters increment in real time."

### Scene 4 (2:40 to 3:30): Auto-Generate Channel Documentation (`document_channel`)
- **Left (OpenHands):** Run built-in read-only `document_channel` prompt to generate Markdown + Mermaid flow diagram + connector/configMap tables.
- **Right (OIE Web Admin):** Side-by-side channel summary matching the generated diagram.
- **Narration (`marin`):**
  > "Every integration engineer hates writing channel documentation by hand. MirthCraft includes a built-in read-only document_channel prompt that turns pulled scripts, topology, and masked configuration keys into clean Markdown and Mermaid diagrams. Because it is read-only, you can run it safely even against production."

### Scene 5 (3:30 to 4:20): Zero-Trust PROD Gate + Dedicated User Audit Trail (`LINKEDIN CUT END`)
- **Left (OpenHands):** Show `PROD` profile `list_tools` (write, deploy, control, and test-injection tools are not even registered). Run `search_server_events`.
- **Right (OIE Web Admin):** Open **Events** tab showing every login, channel update, and deploy attributed to `mirthcraft_dev`, never shared `admin`.
- **Narration (`marin`):**
  > "Finally, governance. Under the PROD profile, write, deploy, and control tools are never registered at all. And in OIE Events, every action is tracked under our dedicated mirthcraft_dev service user, never a shared admin account. Try the 30-second offline demo right now with uvx mirthcraft demo. Links are in the description."

---

## Video 2: Deep Dive (4:30, Multi-Protocol + MSSQL + Mirth Standards)

**Title:** Enterprise Mirth & OIE Automation: HTTP/TCP/MLLP, MSSQL Audit Logging & Custom Team Coding Standards

1. **Custom `mirth_standards.yaml` (`Mirth Standards`):** Drop a workspace `mirth_standards.yaml` enforcing camelCase, channel descriptions, script header comments, and Code Template reuse. Watch OpenHands read `mirthcraft://standards/coding-rules` and refactor a duplicated NHS validator into a shared **Code Template Library** (`push_code_template`).
2. **Multi-protocol testing (HTTP + TCP + MLLP on `66xx` ports):** Test real-world Raw TCP/HTTP ACK (`responseVariable=Postprocessor`) and HL7 MLLP flows.
3. **MSSQL Database Writer audit logging:** Bring up the local MSSQL container, configure DB credentials strictly via `configurationMap` (linter blocks hardcoded credentials), and log validated NHS lookups into SQL Server.
4. **Multi-model proof:** Show the exact same MCP workflow working across Gemini, OpenAI, and DeepSeek in OpenHands.

---

## Trademark Disclaimer (YouTube Description)

> Mirth(R) and Mirth Connect(R) are registered trademarks of NextGen Healthcare. MirthCraft is an independent Apache-2.0 open-source project and is not affiliated with, endorsed by, or sponsored by NextGen Healthcare or the Eclipse Foundation.

---
Updated: 2026-12-06T11:23:41Z  
AI: Antigravity  
Change: Rewrote YouTube script for Video 1 (OpenHands + OIE Web Admin, v0.3.6 features, NHS ODS ORD API, marin voiceover) and Video 2 (MSSQL, multi-protocol, Mirth Standards).
