# Designing a Zero-Trust MCP Bridge for Mirth Connect and Open Integration Engine (OIE)

*Engineering Case Study (`OPS-013`) · Draft ready for Gus Martin's personal website*

---

## Why I Built MirthCraft

Healthcare integration engines like **Mirth Connect** and **Eclipse Open Integration Engine (OIE)** sit at the center of hospital HL7 v2, FHIR, and clinical messaging pipelines. While AI coding assistants have transformed web and backend development, applying them directly to healthcare integration engines hits three hard walls:

1. **Fragile XStream XML:** A single channel export is thousands of lines of XStream-serialized XML mixing Java class metadata with embedded Rhino JavaScript. Letting an LLM rewrite raw channel XML wastes tokens and routinely corrupts connector graphs.
2. **PHI / HIPAA / GDPR exposure:** Message stores and error traces contain real patient identifiers (`PID`, `NK1`, `GT1`, `IN1`, free-text clinical notes). Pasting payloads into an AI chat is a compliance non-starter.
3. **Production blast radius:** Giving an AI agent unrestricted REST API access to a live integration engine is unacceptable in clinical environments.

**MirthCraft** is an open-source (Apache-2.0) Model Context Protocol (MCP) bridge built in Python 3.12+ to bring modern Git + AI IDE workflows to Mirth Connect and OIE without compromising clinical safety.

- **GitHub:** https://github.com/gusmartinuk/mirthcraft
- **PyPI:** https://pypi.org/project/mirthcraft/
- **Video Walkthrough:** *(Embed YouTube link from `OPS-012` here)*

---

## Four Core Architectural Decisions

```mermaid
flowchart LR
    IDE["AI IDE (Cursor / Claude / Antigravity)"] -->|MCP stdio or HTTP| Gate["Policy Gate (DEV / TEST / PROD)"]
    Gate -->|Read-only & Diagnostics| Redactor["Deterministic PHI Redactor"]
    Gate -->|DEV Authoring| XML["Patch-Based XML Engine (.mirth_base.xml)"]
    Redactor -->|HTTPS + CSRF| Engine["Mirth Connect 4.5.2 / Eclipse OIE 4.7.0"]
    XML -->|Lint + Diff + Dry-Run| Engine
```

### 1. Deterministic XML Patching (Never Invent XStream Graphs)

When MirthCraft pulls a channel (`pull_channels`), it stores the exact server bytes in `.mirth_base.xml` and extracts editable per-step JavaScript and JSON files (`scripts/source_transformer/01_step.js`, `steps.json`, `connector.json`). The AI edits only clean `.js` files. Before any upload, MirthCraft lints scripts with a Rhino E4X-aware tree-sitter syntax gate, diffs against the live server, and patches only the targeted script nodes back into `.mirth_base.xml`. Even creating a new channel (`scaffold_channel`) clones a verified base XML and retargets only the top-level `<id>` and `<name>`.

### 2. Zero-Trust Environment Policy Gates

Every MirthCraft process locks its profile (`DEV`, `TEST`, or `PROD`) at startup. Under `PROD`:

- Write, deploy, undeploy, start/stop, and test-injection tools are **never registered** (absent from `list_tools`, not merely rejected at runtime).
- TLS verification (`verify_ssl: true`) is strictly enforced and cannot be overridden.
- Credentials stay profile-scoped; `PROD` never falls back to `DEV` environment variables.
- Release comparisons (`prepare_prod_release`) run offline against a separate PROD pull or backup tree, avoiding dual live sessions.

### 3. Mandatory, Non-Disableable PHI Redaction

Every diagnostic tool (`search_error_messages`, `get_message_trace`) and test ACK response passes through a deterministic redactor before returning to the model, across all environments (`DEV`, `TEST`, and `PROD`). Sensitive HL7 segments, nested OIE message payloads, XML/JSON fields, and audit logs are scrubbed automatically so engineers can debug stack traces and segment structures without exposing patient identities.

### 4. Read-Only Channel Documentation on Any Environment

One of the highest-friction chores in healthcare IT is keeping channel documentation accurate for compliance audits and team handovers. MirthCraft ships a built-in read-only MCP prompt (`document_channel`) that combines pulled scripts, channel topology, and masked `configurationMap` keys to generate Markdown technical specs with Mermaid flow diagrams. Because it is strictly read-only, teams can safely run it against `PROD` without enabling any write capabilities.

---

## Dual-Engine Validation & Zero-Friction Onboarding

With NextGen Healthcare transitioning Mirth Connect 4.6+ to a commercial-only license, many healthcare teams operate both legacy **Mirth Connect 4.5.2** and **Eclipse Open Integration Engine (OIE)** (or BridgeLink). MirthCraft is continuously validated against both live engines (OIE 4.7.0 and Mirth Connect 4.5.2) with 176+ automated tests (`pytest`, `mypy --strict`, `ruff`) and clean-room wheel verification.

Anyone can evaluate MirthCraft in 30 seconds without a Mirth server or Python virtualenv setup:

```bash
# 30-second offline demo (synthetic HL7 channel, no server required)
uvx mirthcraft demo

# 2-minute interactive setup for your own Mirth / OIE server
uvx mirthcraft init
uvx mirthcraft doctor
```

Credentials are stored outside Git and outside `mcp.json` in `~/.mirthcraft/secrets/<profile>.pass` (`0600` permissions on POSIX), leaving IDE configs secret-free and working-directory-safe.

---

## What I Learned Building It

- **Peer review between independent AI agents catches real security bugs:** Running an independent audit pass caught nested OIE message redaction edge cases, Rhino E4X parser traps, and CLI path-traversal risks before public releases.
- **Healthcare IT needs constraints first, features second:** Removing capabilities in `PROD` and enforcing dry-run defaults by construction made the tool immediately credible to senior integration engineers.

---

*Trademarks: Mirth® and Mirth Connect® are registered trademarks of NextGen Healthcare. MirthCraft is an independent Apache-2.0 open-source project and is not affiliated with, endorsed by, or sponsored by NextGen Healthcare or the Eclipse Foundation.*

---
Updated: 2026-12-05T19:21:55Z  
AI: Antigravity  
Change: Drafted personal website engineering case study (OPS-013).
