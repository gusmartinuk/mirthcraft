# MirthCraft Public Launch & Outreach Plan

- **Owner:** Gus Martin
- **Status:** In progress (Step 1 complete)
- **Last updated:** `2026-12-05T19:01:52Z`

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
- [ ] `OPS-011`: commit, tag `v0.3.1`, publish GitHub Release + PyPI Trusted Publish so the live PyPI page reflects the clean `README.md` and `0.3.1` onboarding fixes.

### Step 2: YouTube Demo Video + LinkedIn Native Clip (`OPS-012`)

- **Target length:** 3 to 4 minutes (tight, zero filler).
- **Working angle:** *"Safe AI for Mirth Connect & Open Integration Engine (OIE): Building an MCP Bridge Without PHI Leaks or Broken XML"*.
- **Outline:**
  1. `0:00–0:30` **The problem:** why pasting raw Mirth XML or HL7/PHI into an LLM breaks production and violates privacy.
  2. `0:30–1:45` **Live Cursor + Mirth/OIE demo:** pull an ADT channel, inspect `.js`/`.json` + `.mirth_base.xml`, edit a transformer step, run `validate` (linter + Rhino E4X), `diff`, and dry-run `push`.
  3. `1:45–2:45` **Safety gates:** show `PROD` profile omitting write/deploy tools from `list_tools`, and show a redacted HL7 error trace where PID/patient fields are masked before reaching the model.
  4. `2:45–3:30` **Try it in 30 seconds:** `uvx mirthcraft demo` / `uvx mirthcraft init`, plus links to GitHub, PyPI, and Gus's personal site.
- **Derivative clip:** cut a 45 to 60 second highlight (pull + redaction + PROD gate) for native LinkedIn video upload.
- **Next deliverable:** full spoken script + shot list (to be drafted in `docs/outreach/youtube-script.md`).

### Step 3: README Demo GIF / Visual Preview (`MC-105`)

- Export a crisp 30 to 45 second terminal/Cursor GIF (or linked video thumbnail) from the Step 2 recording and embed it near the top of `README.md`.

### Step 4: Personal Website Engineering Case Study (`OPS-013`)

- **Format:** 1-page architectural case study on Gus's personal site (e.g., `/projects/mirthcraft`).
- **Working title:** *"Designing a Zero-Trust MCP Bridge for Mirth Connect and Open Integration Engine (OIE)"*.
- **Sections:** Context & healthcare constraints, 4 core architectural principles (with architecture diagram), dual-engine validation (OIE 4.7.0 + Mirth Connect 4.5.2), embedded YouTube demo, 30-second quickstart, GitHub/PyPI links, trademark disclaimer.
- **Next deliverable:** full draft (to be written in `docs/outreach/case-study.md`).

### Step 5: LinkedIn Two-Post Series (`OPS-014`)

- **Post 1 (Launch + 45s native video):** concise problem framing, 3 concrete safety decisions, Mirth Connect + Eclipse OIE compatibility, open-source Apache-2.0 release, links to GitHub/PyPI/case study/YouTube.
- **Post 2 (1 week later, engineering deep dive):** why deterministic XML patching beats LLM XML generation, plus lessons from running an independent multi-AI peer-review loop (catching PHI nesting redaction and Rhino E4X edge cases).
- **Next deliverable:** final post drafts (to be written in `docs/outreach/linkedin-posts.md`).

---

## Asset Checklist

- [ ] Live PyPI `mirthcraft==0.3.1` with clean em-dash-free `README.md` (`OPS-011`)
- [ ] GitHub repo description and topics (`mcp`, `mirth-connect`, `open-integration-engine`, `hl7`, `healthcare-it`, `python`)
- [ ] YouTube 3 to 4 min walkthrough + thumbnail (`OPS-012`)
- [ ] 45 to 60s LinkedIn native clip + README GIF (`MC-105`)
- [ ] Personal site case study page live (`OPS-013`)
- [ ] LinkedIn Post 1 and Post 2 published (`OPS-014`)

---
Updated: 2026-12-05T19:01:52Z  
AI: Antigravity  
Change: Created ordered Phase 7 launch and outreach plan (OPS-011 through OPS-014).
