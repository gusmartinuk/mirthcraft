# MirthCraft: Technical Specification

Normative product and engineering specification for MirthCraft.

## 1. Summary

MirthCraft exposes Mirth Connect and Open Integration Engine (OIE) to AI coding agents through the Model Context Protocol (MCP). It is a controlled management, development, and diagnostics bridge; not a thin REST proxy.

### Core principles

1. **Token economy + deterministic XML engine**: The LLM never hand-edits raw Mirth channel XML. MCP decompiles XML into workspace `.js` / `.json` files and recompiles by patching `.mirth_base.xml`.
2. **Environment zero-trust**: Profile (`DEV` / `TEST` / `PROD`) is locked at process start. Forbidden tools are **not registered** (absent from `list_tools`), not merely rejected at runtime.
3. **Privacy by design**: Message payloads pass a deterministic PHI/PII redactor before returning to the model.
4. **Hybrid IDE + Git workflow**: Authoring and review happen in a local Git workspace; MCP handles sync, validation, test injection, and release prep.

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

Java is **not** used for the MCP server. Rhino JS syntax checks use **tree-sitter** (`js_syntax` lint errors) plus comment/string-aware brace heuristics (warnings).

## 4. Lab targets

| Profile key | System | Binding |
| --- | --- | --- |
| `dev` (default) | Sibling OpenIntegration **oielab** (OIE 4.7.0) | `https://127.0.0.1:18443`, see [lab/OIELAB.md](lab/OIELAB.md) |
| `mirth_oss` | Open-source Mirth Connect lab (`labs/mirthoss`, Connect 4.5.2) | `https://127.0.0.1:19443`, see [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md) |
| `bridgelink` | BridgeLink OSS lab (`labs/bridgelink`, Innovar 26.9.0) | `https://127.0.0.1:20443`, see [lab/BRIDGELINK.md](lab/BRIDGELINK.md) |
| `test` / `prod` | Operator-defined instances | `config/environments.yaml` |

Labs are **external** (sibling path + env). No git submodule; no shared compose project required.

## 5. Policy matrix

| Policy | Allowed capability groups | Forbidden |
| --- | --- | --- |
| `PROD` | Discovery, Diagnostics, Topology, Backup, Release diff | Write, deploy, undeploy, start/stop, reprocess, test inject |
| `TEST` | Discovery, Diagnostics, Pull, Test runner, Dry-run | Direct prod mutation; authoring push |
| `DEV` | All tools | Deletes outside allowlist |

Redaction is mandatory and non-disableable on **all** profiles (`DEV` / `TEST` / `PROD`).

## 6. MCP surface (Phase map)

### Phase 1 (MVP: complete)

Tools: `get_server_info`, `list_channels`, `get_channel_topology`, `list_code_templates`, `get_config_map_keys`, `get_channel_stats`, `search_error_messages`, `list_messages`, `count_messages`, `get_message_trace`, `search_server_events`, `search_server_logs`, `pull_channels`, `pull_code_templates`, `pull_global_scripts`, `validate_workspace`, `scaffold_channel`, `export_backup`.

Resources: `mirthcraft://standards/coding-rules`, `mirthcraft://env/active-profile`, `mirthcraft://workspace/manifest`.

### Phase 2 (authoring: peer-review hardening)

- All profiles: `diff_channel` (local scripts vs server or `.mirth_base.xml`).
- DEV: `push_channel`, `push_code_template`, `push_global_scripts`, `deploy_channels`, `control_channel` (default `dry_run=true`).
- DEV/TEST: `run_test_scenario` (MLLP HL7 injection from `tests/scenarios.yaml`).

### Phase 3

- DEV + PROD: `prepare_prod_release` (offline compare of active workspace to a PROD `pull_channels` tree or `export_backup` directory; no second live Mirth session).
- MCP prompts (all profiles): `full_flow_code_review`, `investigate_channel_errors`, `safe_channel_change`, `prepare_release_review`, `document_channel`.
- Streamable HTTP: `mirthcraft serve --transport http --host 127.0.0.1 --port 8080` (alias for MCP `streamable-http`, path `/mcp`). Compose profile `http` publishes `127.0.0.1:18090→8080` via `mirthcraft-http`.

### Phase 4

Separate read-only `db-mcp` integration (out of process). See [`db-mcp.md`](db-mcp.md). Offline `mirthcraft map-channel-ids` maps `channel_id` ↔ `local_channel_id` from a `d_channels` dump (no DB session inside MirthCraft).

### Phase 5 / v0.2.0

Ergonomics + dual-lab completeness (`MC-070`–`MC-085`): global scripts, scaffold clone, CLI audits, E4X lint hardening, PyPI packaging.

### Phase 6 / v0.3.0: Zero-friction onboarding ([ADR-0010](adr/0010-zero-friction-onboarding.md))

- User home `~/.mirthcraft/` (`MIRTHCRAFT_HOME`); config discovery `./config` → user home → bundled; strict explicit `MIRTHCRAFT_CONFIG` (`MC-090`).
- CLI: `mirthcraft doctor`, `mirthcraft init`, `mirthcraft demo` (`MC-091`–`MC-093`).
- YAML profile fields: `password_file`, `workspace`; defaults `workspace` / `audit_dir` (no plaintext `password` keys).
- Primary desktop MCP launch: `uvx mirthcraft serve` (stdio). Docker reserved for HTTP/CI + optional `labs/mirthoss` sandbox; not desktop stdio (`MC-094`–`MC-095`).

## 7. Workspace layout after `pull_channels`

Per-step files are the lossless representation (ADR-0007 Option A / ADR-0008). Concatenated convenience `*.js` views are **not** generated by default; if present, the linter ignores them as source of truth.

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
│   ├── source_connector.json
│   └── destinations/
│       └── NN_<name>/
│           ├── connector.json   # includes key property values (host/port/…)
│           ├── filter/ / transformer/ / response_transformer/
│           │   ├── steps.json
│           │   └── NN_<step>.js|.json
└── tests/
    └── scenarios.yaml

workspace/code_templates/<library_slug>/   # Phase 2 pull/push
├── .mirth_base.xml
├── library.meta.json
└── <template_slug>.js

workspace/global_scripts/                  # Server Global Scripts (not per-channel)
├── .mirth_base.xml                        # GET /api/server/globalScripts map XML
├── global_scripts.meta.json
├── deploy.js / undeploy.js / preprocessor.js / postprocessor.js
└── manifest.json
```

## 8. Mirth / OIE API notes

- Send CSRF header `X-Requested-With: OpenAPI` (or `XMLHttpRequest`).
- Login via `POST /api/users/_login`; logout via `POST /api/users/_logout`.
- Re-login on HTTP `401` (and CSRF/session-style `403` only). Do **not** re-login on RBAC `Missing permission` 403.
- Channel statuses use XStream alias `dashboardStatus` (not `channelStatus`).
- Code template libraries require `includeCodeTemplates=true`.
- Configuration map arrives as XStream `map.entry`; normalize before masking.
- Server global scripts: `GET`/`PUT` `/api/server/globalScripts` (XStream `<map>` of Deploy/Undeploy/Preprocessor/Postprocessor).
- Server events: `GET /api/events` (wrapped as read-only `search_server_events`; redacted; not raw `mirth.log`).
- Server Log plugin: `GET /api/extensions/serverlog/?fetchSize=&lastLogId=` as read-only `search_server_logs` (fail-closed redaction; never reads log files). DEV/TEST registered; PROD only when `allow_server_logs: true` and `channel_id` is required. Mirth filters only by `lastLogId` (newer-than) and keeps ~100 lines in memory; client-side `level`/`channel_id`/`before_log_id` filters wide-scan that buffer so `limit` is matched rows. Response includes `scanned`/`matched`/`newest_id`/`oldest_id` (`next_log_id` = newest for newer-than polling). `truncated` means matched-result cut (limit/byte budget); `window_full` means the fetched Mirth page was full.
- Channel messages: `list_messages` / `count_messages` / `search_error_messages` share fail-closed filters (`since`/`until`/`status`/`text`; ADR-0012). Client builds Mirth `startDate`/`endDate`/`status` query params. Non-positive `limit`, negative `offset`, and `until < since` return `ok:false` (MC-128 / MC-129). MCP ArgModels default to ignoring extras; MirthCraft installs an **allowlist on every registered tool** (`install_tool_allowlist`: `extra=forbid` + `call_tool` pre-check) so undeclared keys return structured `ok:false` with `is_error=true` (MC-124 / MC-130). `search_error_messages` returns the same dict shape as `list_messages` so rejections validate against MCP `output_schema` (MC-127). `include_content` defaults false (256 KiB budget when true). `truncated` means limit-cap or byte-budget cut; `window_full` means a full Mirth page (page with `offset`). PROD requires `since`. `get_channel_stats` returns lifetime counters only; time-window totals use `count_messages`. Design: [design/message-query.md](design/message-query.md).
- Channel / code template import-export uses **raw XML** (XStream fidelity).
- `push_channel` preflight: refuse zero destinations, known-invalid legacy JS FQCNs, and channel XML `version` newer than the server; after apply, re-read and set `readback_ok` (HTTP accept alone is not success), sync local `.mirth_base.xml` and `channel.meta.json` `<revision>` from verified read-back (`previous_revision` -> `new_revision`), and record immutable snapshots under `workspace/.history/<channel_id>/`. Semantic revision inspection (`list_channel_revisions`, `diff_channel_revisions` returning unified JS/JSON diffs) is read-only across all policies; `rollback_channel_revision` is DEV-only with `dry_run=true` default (`MC-143`, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)).
- Support env-specific TLS (`verify_ssl`, `ca_bundle_path`). `PROD` forbids `verify_ssl=false`.
- Prefer the **Unified Control Center Hub** (`uvx mirthcraft` / `mirthcraft start`, single Master Passphrase encrypting `~/.mirthcraft/vault.enc` with `scrypt` + `AES-256-GCM` at `0600`, hardened `127.0.0.1:8765` Grid/Table Admin UI + live `/mcp` and pinned `/mcp/<profile>` gateways, live ON/OFF and capability switches with `PROD` immutably read-only, Session Key + 1-click browser pairing via `mirthcraft connect`, live MCP Activity Feed, and optional `mirthcraft[tray]` companion; [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)). Legacy `MIRTHCRAFT_PASSWORD_FILE` and `v0.4.x` per-profile vault/unlock commands ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)) remain supported for headless/CI environments; `mirthcraft doctor` emits a `credential_isolation` warning for plaintext `PROD` credentials.

## 9. Contracts (schemas)

- Phase 1 tools may return plain `dict`/`list` JSON.
- From Phase 2 onward, all MCP tool inputs/outputs and structured errors **must** use strict Pydantic v2 models.
- Redaction is mandatory on all profiles (`DEV`/`TEST`/`PROD`); no disable flag.
- `export_backup`: channels XML + code template libraries + global scripts (pull-shaped under `code_templates/` / `global_scripts/`).
- `prepare_prod_release` compares offline PROD pull/backup trees to DEV workspace (no dual live sessions).

## 10. Non-goals (current)

- Bundling OIE/Mirth binaries inside this repo
- Replacing Administrator UIs
- Shipping a general-purpose DB MCP inside the same process
- Accepting real PHI in fixtures or CI

## 11. Agent compliance

Coding agents must follow [`../AGENTS.md`](../AGENTS.md) and [`AI_ORCHESTRATION.md`](AI_ORCHESTRATION.md). After every completed work unit: update docs with timestamp + AI name, run tests, update backlog status.

---
Updated: 2026-12-11T13:40:00Z  
AI: Composer (Cursor)  
Change: Added bridgelink profile / lab pin (ADR-0015, MC-156).
