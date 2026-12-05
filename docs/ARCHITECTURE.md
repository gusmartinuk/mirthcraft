# Architecture

## Context diagram

```mermaid
flowchart LR
  subgraph agents [AI_Agents]
    Cursor[Cursor]
    Antigravity[Antigravity]
    OpenHands[OpenHands]
  end
  MCP[MirthCraft_MCP]
  WS[Local_Git_Workspace]
  OIE[oielab_OIE_4_7]
  Mirth[Mirth_OSS_planned]
  Audit[audit_jsonl]

  Cursor --> MCP
  Antigravity --> MCP
  OpenHands --> MCP
  MCP --> WS
  MCP --> OIE
  MCP --> Mirth
  MCP --> Audit
```

## Internal modules

| Module | Responsibility |
| --- | --- |
| `server.py` | MCPServer (mcp≥2.3) bootstrap; policy-gated tool registration |
| `config.py` | Settings, YAML profiles, tool allow-lists |
| `client/mirth_api.py` | Async REST client (login, CSRF, TLS, retry) |
| `core/xml_engine.py` | Decompile / patch compile |
| `core/linter.py` | Coding-standards gate (`validate_workspace`) |
| `tools/authoring.py` | Compile + lint + push (dry-run default) |
| `tools/lifecycle.py` | Deploy / undeploy / start-stop-pause-resume-halt |
| `core/mllp.py` / `tools/testing.py` | Synthetic HL7 MLLP scenario runner |
| `core/redactor.py` | HL7 / JSON / XML PHI-PII masking |
| `core/topology.py` | Channel dependency graph |
| `core/audit.py` | JSONL audit trail (no raw payloads) |
| `tools/*` | Tool business logic separated from MCP decorators |

## Trust boundaries

1. **Policy boundary** — tools absent from `list_tools` under `PROD` / `TEST` restrictions.
2. **Redaction boundary** — every message-content tool return path calls `Redactor`.
3. **XML fidelity boundary** — `.mirth_base.xml` is the only compile base; never synthesize XStream class graphs from scratch.
4. **Secret boundary** — passwords via env / secrets files; config map values masked.

## Transports

| Transport | Status | Use |
| --- | --- | --- |
| `stdio` | Phase 1 | IDE / agent local launch |
| Streamable HTTP | Phase 3 | Docker shared service |

---
Updated: 2026-12-05T16:23:13Z  
AI: Composer (Cursor)  
Change: Added MLLP test scenario modules.
