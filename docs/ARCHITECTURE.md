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
  Mirth[mirthoss_4_5_2]
  Audit[audit_jsonl]
  DBMCP[db_mcp_out_of_process]

  Cursor --> MCP
  Antigravity --> MCP
  OpenHands --> MCP
  MCP --> WS
  MCP --> OIE
  MCP --> Mirth
  MCP --> Audit
  agents -.-> DBMCP
```

## Internal modules

| Module | Responsibility |
| --- | --- |
| `server.py` | MCPServer (mcp≥2.3); policy-gated tools + prompts/resources |
| `config.py` | Settings, YAML profiles, tool allow-lists, scoped passwords |
| `client/mirth_api.py` | Async REST client (login, CSRF, TLS, retry, XStream helpers) |
| `core/xml_engine.py` | Decompile / patch compile; editable script collection |
| `core/linter.py` + `core/js_syntax.py` | Coding-standards gate + tree-sitter JS syntax |
| `tools/authoring.py` | Compile + lint + push + `diff_channel` (dry-run default) |
| `tools/lifecycle.py` | Deploy / undeploy / start-stop-pause-resume-halt |
| `tools/release.py` | Offline `prepare_prod_release` (DEV↔PROD tree) |
| `tools/db_bridge.py` | Offline `channel_id` ↔ `local_channel_id` map |
| `core/mllp.py` / `tools/testing.py` | Synthetic HL7 MLLP scenario runner |
| `core/redactor.py` | HL7 / JSON / XML PHI-PII masking |
| `core/topology.py` | Channel dependency graph |
| `core/audit.py` | JSONL audit trail (no raw payloads) |
| `prompts/` | MCP workflow prompts |
| `tools/*` | Tool business logic separated from MCP decorators |

## Trust boundaries

1. **Policy boundary** — tools absent from `list_tools` under `PROD` / `TEST` restrictions.
2. **Redaction boundary** — every message-content tool return path calls `Redactor`.
3. **XML fidelity boundary** — `.mirth_base.xml` is the only compile base; never synthesize XStream class graphs from scratch.
4. **Secret boundary** — passwords via env / secrets files; profile-scoped env names (no OIE→mirthoss bleed).
5. **DB boundary** — SQL forensics stay in out-of-process `db-mcp` ([db-mcp.md](db-mcp.md)).

## Transports

| Transport | Status | Use |
| --- | --- | --- |
| `stdio` | Ready | IDE / agent local launch |
| Streamable HTTP | Ready | `mirthcraft serve --transport http`; Compose profile `http` → `127.0.0.1:18090` |

## Labs

| Profile | Engine | URL |
| --- | --- | --- |
| `dev` | OIE 4.7.0 oielab | `https://127.0.0.1:18443` |
| `mirth_oss` | Mirth Connect 4.5.2 | `https://127.0.0.1:19443` |

---
Updated: 2026-12-05T16:49:06Z  
AI: Composer (Cursor)  
Change: Reflect Phase 3–4 modules, dual labs, streamable HTTP.
