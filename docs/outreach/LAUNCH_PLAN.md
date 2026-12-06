# MirthCraft Public Launch & Outreach Plan

- **Owner:** Gus Martin
- **Status:** Step 1 + MC-105/MC-106 complete; **human product soak** before Step 2 video
- **Last updated:** `2026-12-05T21:45:00Z`

## Goal & Positioning

Use MirthCraft as a flagship open-source engineering portfolio piece across Gus's personal website, LinkedIn, and YouTube to build sector authority in Healthcare IT / HL7 interoperability. Keep the existing `mirthcraft` GitHub and PyPI identity (Apache-2.0) without registering a separate product domain; all traffic and search authority flow to Gus's personal site, GitHub, and PyPI.

### Core Sector Positioning

Healthcare IT teams are rightly skeptical of generic AI hype. Every public artifact highlights **engineering discipline**, not magic:

1. **PHI/HIPAA/GDPR privacy by design:** deterministic `Redactor` masks message payloads before they ever reach the model (mandatory on all profiles).
2. **Zero-trust PROD gate:** `PROD` never registers write, deploy, control, or test-injection tools (`list_tools` omits them by construction).
3. **Deterministic XML authoring:** LLMs never invent raw Mirth XStream XML; they edit clean `.js` / `.json` files and MirthCraft patches `.mirth_base.xml`.
4. **Timely ecosystem relevance:** native support for both **Mirth Connect** and **Eclipse Open Integration Engine (OIE)** (plus BridgeLink compatibility).

### Style & Legal Rules (All Public Channels)

- **No em dashes (U+2014):** applies to all copy on GitHub, PyPI, YouTube scripts/descriptions, personal site, and LinkedIn ([ADR-0011](../adr/0011-no-em-dash-writing-style.md)).
- **Trademark disclaimer:** include the non-affiliation note (*Mirth® and Mirth Connect® are registered trademarks of NextGen Healthcare; MirthCraft is an independent Apache-2.0 project*).
- **Zero real PHI:** every screenshot, terminal capture, and video frame uses synthetic fixtures only.

---

## Ordered Launch Sequence

### Step 1: Repo Polish & `v0.3.1` Release (`MC-100`–`MC-104`, `OPS-011`)

- [x] `MC-100`–`MC-102`: onboarding polish (`verify_ssl` preset defaults, `uvx`/binary fallback in `mcp.json`, interactive Cursor merge prompt, Windows PowerShell `uv` install).
- [x] `MC-103`: trademark non-affiliation section added to `README.md`.
- [x] `MC-104`: repo-wide em dash removal + `ADR-0011` + `tests/test_style_no_em_dash.py` guard test.
- [x] `OPS-011`: commit, tag `v0.3.1`, publish GitHub Release + PyPI Trusted Publish so the live PyPI page reflects the clean `README.md` and `0.3.1` onboarding fixes.
- [x] `MC-106`: built-in read-only `document_channel` MCP prompt (works on `DEV`, `TEST`, and `PROD`).

### Step 2: YouTube Demo Video + LinkedIn Native Clip (`OPS-012`)

- **Status:** Automated split-screen recording harness ready (`scripts/record_split_demo.py` via Playwright + Google Chrome + `ffmpeg`); awaiting final punchy scenario list + OpenAI voiceover track from Gus.
- **Format:** Automated split-screen live demo (Left: **OpenHands** Web UI at `http://127.0.0.1:8000` with MirthCraft MCP, Right: live **Open Integration Engine 4.7.0 Web Admin** at `https://127.0.0.1:18443/oie-webadmin/`). Uses a dedicated `mirthcraft_dev` service account (not `admin`) so OIE Events clearly shows AI attribution.
- **Audio:** Optional OpenAI TTS narration track merged cleanly via `ffmpeg` (`--audio`).
- **Target length:** 4 to 5 minutes (tight, zero filler).
- **Working angle:** *"Safe AI for Mirth Connect & Open Integration Engine (OIE): Building an MCP Bridge Without PHI Leaks or Broken XML"*.
- **Full script & shot list:** [youtube-script.md](youtube-script.md)
  1. `0:00–0:30` **The problem:** fragile XStream XML, PHI risk, PROD blast radius.
  2. `0:30–1:30` **Pull, edit, lint, push & deploy live:** OIE Dashboard refresh shows updated revision and JS.
  3. `1:30–2:10` **New channel without writing XML:** `scaffold_channel` clones a verified base and deploys live into OIE Dashboard.
  4. `2:10–2:50` **Auto-generate channel documentation:** built-in `document_channel` prompt generates Markdown + Mermaid flow diagram + connector/configMap tables (works on read-only `PROD`).
  5. `2:50–3:45` **Live MLLP HL7 test + PHI redaction:** OIE counters jump `Received: 1, Sent: 1`; error trace reaches Cursor with `[REDACTED]` patient fields.
  6. `3:45–4:30` **Zero-trust `PROD` gate + 30-second try:** `PROD` `list_tools`, offline `prepare_prod_release`, and `uvx mirthcraft demo`.
- **Derivative clip:** cut a 45 to 60 second highlight for native LinkedIn video upload (markers in [youtube-script.md](youtube-script.md)).

### Step 3: README Demo GIF / Visual Preview (`MC-105`)

- [x] Offline CLI GIF via `make record-demo` → `docs/assets/mirthcraft-demo.gif` embedded near the top of `README.md` (independent of the live OPS-012 OBS take).

### Step 4: Personal Website Engineering Case Study (`OPS-013`) - done

- **Live:** https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/
- **Format:** 1-page architectural case study on Gus's personal site.
- **Working title:** *"Designing a Zero-Trust MCP Bridge for Mirth Connect and Open Integration Engine (OIE)"*.
- **Sections:** Context & healthcare constraints, 4 core architectural principles (with architecture diagram), dual-engine validation (OIE 4.7.0 + Mirth Connect 4.5.2), embedded YouTube demo, 30-second quickstart, GitHub/PyPI links, trademark disclaimer.
- **Source draft:** [case-study.md](case-study.md)

### Step 5: LinkedIn Two-Post Series (`OPS-014`)

- **Post 1 (Launch + 45s native video):** concise problem framing, 3 concrete safety decisions, Mirth Connect + Eclipse OIE compatibility, open-source Apache-2.0 release, links to GitHub/PyPI/case study/YouTube.
- **Post 2 (1 week later, engineering deep dive):** why deterministic XML patching beats LLM XML generation, plus lessons from running an independent multi-AI peer-review loop (catching PHI nesting redaction and Rhino E4X edge cases).
- **Full drafts:** [linkedin-posts.md](linkedin-posts.md)

---

## Asset Checklist

- [x] Live PyPI `mirthcraft==0.3.1` with clean em-dash-free `README.md` (`OPS-011`)
- [ ] GitHub repo description and topics (`mcp`, `mirth-connect`, `open-integration-engine`, `hl7`, `healthcare-it`, `python`)
- [x] YouTube Video 1 live (`https://youtu.be/sIrRH7nsMc8`, `OPS-012`)
- [x] YouTube Video 2 live (`https://youtu.be/DGy5m_0Fyns`, `OPS-012`)
- [x] README GIF (`MC-105`, `make record-demo`)
- [ ] 45 to 60s LinkedIn native clip (`OPS-012`)
- [x] Personal site case study page live (`OPS-013`) - https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/
- [ ] LinkedIn Post 1 and Post 2 published (`OPS-014`)

---
Updated: 2026-12-06T14:50:00Z  
AI: Composer (Cursor)  
Change: Marked OPS-013 done; LinkedIn drafts use the live case study URL.
