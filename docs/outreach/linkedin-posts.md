# LinkedIn Launch Series Drafts (`OPS-014`)

- **Owner:** Gus Martin
- **Schedule:** Post 1 on launch day (with 45 to 60s native video cut from `OPS-012`), Post 2 one week later (engineering deep dive)
- **Style:** English, zero em dashes (ADR-0011), concise scannable paragraphs, trademark disclaimer included

---

## Post 1: Launch Post (Pair With 45 to 60s Native Split-Screen Video)

```text
Most AI coding demos break the moment they meet a real hospital integration engine.

If you work with Mirth Connect or Eclipse Open Integration Engine (OIE), you know why:
1. Channel exports are thousands of lines of fragile XStream XML.
2. Error traces carry real PHI (HIPAA / GDPR risk).
3. Nobody wants an LLM with write or deploy access to PROD.

I built MirthCraft, an open-source (Apache-2.0) MCP bridge for Mirth Connect and OIE, to bring modern Git + AI workflows (Antigravity, Cursor, OpenHands, VS Code, Codex, Gemini CLI) to healthcare integration engineers without compromising clinical safety.

In this 60-second split-screen clip (OpenHands on the left, live OIE 4.7 Web Admin on the right):
- Query live message counts, recent errors, and Server Logs with UK Modulus-11 NHS numbers and patient fields automatically [REDACTED] before reaching the model.
- Build and deploy an NHS ODS ORD API (live UK NHS Trust lookup) HTTP Listener channel without the LLM ever writing raw XStream XML (MirthCraft patches .mirth_base.xml, validates with a Rhino E4X-aware linter, and verifies post-push readback).
- Auto-generate Markdown + Mermaid channel documentation (read-only, so it works safely even on PROD).
- Audit every AI action under a dedicated `mirthcraft_dev` service account in OIE Events (never shared `admin`).

In PROD mode, write, deploy, control, and test-injection tools are not even registered in MCP list_tools.

Try the offline demo in 30 seconds (no Mirth server required):
  uvx mirthcraft demo

GitHub: https://github.com/gusmartinuk/mirthcraft
PyPI: https://pypi.org/project/mirthcraft/
Case study & full 4-minute walkthrough in the comments.

(Note: Mirth(R) and Mirth Connect(R) are registered trademarks of NextGen Healthcare. MirthCraft is an independent open-source project and is not affiliated with NextGen Healthcare or the Eclipse Foundation.)

#HealthcareIT #HL7 #MirthConnect #OpenIntegrationEngine #Interoperability #MCP #HealthTech #OpenSource
```

### First Comment for Post 1 (Links)

```text
Full split-screen walkthrough Part 1 (YouTube): https://youtu.be/sIrRH7nsMc8
Part 2 (TCP, MSSQL & Team Standards): https://youtu.be/DGy5m_0Fyns
Architecture case study on my site: https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/
Quickstart (Linux, macOS, Windows): https://github.com/gusmartinuk/mirthcraft/blob/main/docs/QUICKSTART.md
```

---

## Post 2: 1 Week Later (Engineering Deep Dive: XML Patching + Multi-AI Peer Review)

```text
Why I refused to let an LLM generate Mirth Connect / OIE channel XML (and what happened when two AI agents audited each other's code).

When building MirthCraft (my open-source MCP bridge for Mirth Connect and Eclipse OIE), the easiest shortcut would have been a thin REST wrapper that hands raw channel XML to the model.

That shortcut fails in real healthcare environments for two reasons:
- Token burn and silent XStream corruption (a single misnamed class attribute breaks channel import).
- Unreviewable Git diffs.

Instead, MirthCraft keeps .mirth_base.xml untouched as a binary-exact patch base, decompiles only per-step JavaScript and JSON into a local Git workspace, runs a Rhino E4X-aware tree-sitter linter before push, and patches only the edited script nodes back into the base XML. Even cloning a brand-new channel (scaffold_channel) retargets only top-level <id> and <name> on a verified base.

The second lesson surprised me even more: running an independent peer-review loop between two AI agents (one implementing, one strictly auditing against live OIE 4.7 and Mirth Connect 4.5.2 labs) caught subtle bugs before release:
- Nested OIE message payload paths that could bypass naive PHI redaction.
- Rhino E4X filter edge cases in tree-sitter normalization.
- Config precedence conflicts between .env and CLI overrides.

Result: 176 automated tests, strict mypy, clean-room wheel verification, and a read-only document_channel prompt that generates Mermaid channel specs safely even against PROD.

If you maintain Mirth Connect, Eclipse OIE, or BridgeLink channels, I would love your feedback:
https://github.com/gusmartinuk/mirthcraft

(Mirth(R) and Mirth Connect(R) are registered trademarks of NextGen Healthcare. MirthCraft is an independent Apache-2.0 project.)

#HealthcareIT #HL7 #OpenIntegrationEngine #MirthConnect #SoftwareArchitecture #MCP #DevSecOps
```

---
Updated: 2026-12-06T11:23:41Z  
AI: Antigravity  
Change: Updated LinkedIn Post 1 to v0.3.6+ features (OpenHands + OIE split-screen, NHS ODS ORD API, Modulus-11 NHS redaction, dedicated service user Events).
