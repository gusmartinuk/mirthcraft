# MirthCraft — Technical Specification

Normative product and engineering specification.  
Supersedes the historical Turkish draft in gitignored `scratch/spec1.md` for all implementation decisions.

## 1. Summary

MirthCraft exposes Mirth Connect and Open Integration Engine (OIE) to AI coding agents through the Model Context Protocol (MCP). It is a controlled management, development, and diagnostics bridge — not a thin REST proxy.

### Core principles

1. **Token economy + deterministic XML engine** — The LLM never hand-edits raw Mirth channel XML. MCP decompiles XML into workspace `.js` / `.json` files and recompiles by patching `.mirth_base.xml`.
2. **Environment zero-trust** — Profile (`DEV` / `TEST` / `PROD`) is locked at process start. Forbidden tools are **not registered** (absent from `list_tools`), not merely rejected at runtime.
3. **Privacy by design** — Message payloads pass a deterministic PHI/PII redactor before returning to the model.
4. **Hybrid IDE + Git workflow** — Authoring and review happen in a local Git workspace; MCP handles sync, validation, test injection, and release prep.

## 2. Naming (locked)

| Component | Value |
| --- | --- |
| GitHub repository | `mirthcraft` |
| Python package path | `src/mirthcraft/` |
| MCP server name | `mirthcraft` |
| CLI | `mirthcraft` |
| Resource URIs | `mirthcraft://…` |
| Environment prefix | `MIRTHCRAFT_` |
| License | Apache-2.0 |

## 3. Tech stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12+ |
| MCP | Official `mcp` SDK ≥2.3 (`MCPServer`; formerly FastMCP) |
| HTTP | `httpx` (async, cookies, TLS) |
| XML | `lxml` |
| Schemas | Pydantic v2 + pydantic-settings |
| Config | YAML (`config/*.yaml`) |
| Quality | pytest, pytest-asyncio, respx, ruff, mypy |
| Container | Docker + Compose (Docker Desktop OK) |

Java is **not** used for the MCP server. Rhino JS syntax checks are delegated to Python tooling (`tree-sitter` / linters) in Phase 2.

## 4. Lab targets

| Profile key | System | Binding |
| --- | --- | --- |
| `dev` (default) | Sibling OpenIntegration **oielab** (OIE 4.7.0) | `https://127.0.0.1:18443` — see [lab/OIELAB.md](lab/OIELAB.md) |
| `mirth_oss` | Open-source Mirth Connect lab | Planned — see [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md) |
| `test` / `prod` | Operator-defined instances | `config/environments.yaml` |

Labs are **external** (sibling path + env). No git submodule; no shared compose project required.

## 5. Policy matrix

| Policy | Allowed capability groups | Forbidden |
| --- | --- | --- |
| `PROD` | Discovery, Diagnostics, Topology, Backup, Release diff | Write, deploy, undeploy, start/stop, reprocess, test inject |
| `TEST` | Discovery, Diagnostics, Pull, Test runner, Dry-run | Direct prod mutation; authoring push |
| `DEV` | All tools | Deletes outside allowlist |

Redaction is mandatory and non-disableable on `PROD`.

## 6. MCP surface (Phase map)

### Phase 1 (MVP — in progress)

Tools: `get_server_info`, `list_channels`, `get_channel_topology`, `list_code_templates`, `get_config_map_keys`, `get_channel_stats`, `search_error_messages`, `get_message_trace`, `pull_channels`, `validate_workspace`, `export_backup`.
Phase 2 (DEV): `push_channel`, `push_code_template` (default `dry_run=true`), `deploy_channels`, `control_channel`.
Phase 2 (DEV/TEST): `run_test_scenario` (MLLP HL7 injection from `tests/scenarios.yaml`).

Resources: `mirthcraft://standards/coding-rules`, `mirthcraft://env/active-profile`, `mirthcraft://workspace/manifest`.

### Phase 2

Authoring + validation gate + closed-loop tests: `validate_workspace`, `diff_channel`, `push_channel`, `push_code_template`, `deploy_channels`, `control_channel`, `run_test_scenario`.

### Phase 3

`prepare_prod_release`, MCP prompts, Streamable HTTP / FastAPI Docker packaging.

### Phase 4

Separate read-only `db-mcp` integration (out of process).

## 7. Workspace layout after `pull_channels`

Per-step files are the lossless representation (ADR-0007 Option A). Combined `*.js` files are convenience views only.

```text
workspace/channels/<channel_slug>-<id8>/
├── .mirth_base.xml              # exact server bytes; AI must not edit
├── channel.meta.json
├── scripts/
│   ├── deploy.js / undeploy.js / preprocessor.js / postprocessor.js
│   ├── source_filter/
│   │   ├── steps.json
│   │   └── NN_<step>.js|.json
│   ├── source_transformer/
│   │   ├── steps.json
│   │   └── NN_<step>.js|.json
│   ├── source_filter.js         # concatenated convenience view
│   ├── source_transformer.js
│   ├── source_connector.json
│   └── destinations/
│       └── NN_<name>/
│           ├── connector.json   # includes key property values (host/port/…)
│           ├── filter/ / transformer/ / response_transformer/
│           │   ├── steps.json
│           │   └── NN_<step>.js|.json
│           └── filter.js / transformer.js / response_transformer.js
└── tests/
    └── scenarios.yaml

workspace/code_templates/<library_slug>/   # Phase 2 pull/push
├── .mirth_base.xml
├── library.meta.json
└── <template_slug>.js
```

## 8. Mirth / OIE API notes

- Send CSRF header `X-Requested-With: OpenAPI` (or `XMLHttpRequest`).
- Login via `POST /api/users/_login`; logout via `POST /api/users/_logout`.
- Re-login on HTTP `401` (and CSRF/session-style `403` only). Do **not** re-login on RBAC `Missing permission` 403.
- Channel statuses use XStream alias `dashboardStatus` (not `channelStatus`).
- Code template libraries require `includeCodeTemplates=true`.
- Configuration map arrives as XStream `map.entry` — normalize before masking.
- Channel / code template import-export uses **raw XML** (XStream fidelity).
- Support env-specific TLS (`verify_ssl`, `ca_bundle_path`). `PROD` forbids `verify_ssl=false`.
- Prefer `MIRTHCRAFT_PASSWORD_FILE` over embedding passwords in `.env` (no shell substitution).

## 9. Contracts (schemas)

- Phase 1 tools may return plain `dict`/`list` JSON.
- From Phase 2 onward, all MCP tool inputs/outputs and structured errors **must** use strict Pydantic v2 models.
- Redaction is mandatory on all profiles (`DEV`/`TEST`/`PROD`); no disable flag.
- `export_backup` Phase 1: channels only. Phase 2+: also code templates + global scripts.
- `prepare_prod_release` compares offline PROD pull/backup trees to DEV workspace (no dual live sessions).

## 10. Non-goals (current)

- Bundling OIE/Mirth binaries inside this repo
- Replacing Administrator UIs
- Shipping a general-purpose DB MCP inside the same process
- Accepting real PHI in fixtures or CI

## 11. Agent compliance

Coding agents must follow [`../AGENTS.md`](../AGENTS.md) and [`AI_ORCHESTRATION.md`](AI_ORCHESTRATION.md). After every completed work unit: update docs with timestamp + AI name, run tests, update backlog status.

---
Updated: 2026-12-05T16:23:13Z  
AI: Composer (Cursor)  
Change: Phase 2 tools through run_test_scenario documented.
