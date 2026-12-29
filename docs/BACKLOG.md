# Backlog

Status legend: `todo` | `doing` | `done` | `blocked`  
Priority: `P0` (now) · `P1` (next) · `P2` (later)

Agents must update this file when starting/finishing an item, with stamp in [CHANGELOG.md](CHANGELOG.md).

## Phase 1: MVP

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-001 | P0 | done | Repo scaffold: license, pyproject, venv, Docker stub, gitignore |
| MC-002 | P0 | done | English governance docs (SPEC, ADR, backlog, orchestration, agent guides) |
| MC-003 | P0 | done | Config + policy gate (`DEV`/`TEST`/`PROD`) with unit tests |
| MC-004 | P0 | done | PHI/PII redactor (HL7 + JSON/XML) with unit tests |
| MC-005 | P0 | done | XML decompile / pull workspace layout + base XML preservation test |
| MC-006 | P0 | done | Topology builder (basic graph + configMap key extraction) |
| MC-007 | P0 | done | MCPServer (mcp≥2.3) registering Phase 1 tools by policy |
| MC-008 | P0 | done | Mirth API client + `respx` mocked HTTP tests + PROD registration test |
| MC-009 | P1 | done | Live smoke script + live pass against oielab (2026-12-05; 2 channels) |
| MC-010 | P1 | done | Anonymized oielab channel + HL7 fixtures under `tests/fixtures/` |
| MC-011 | P1 | done | Audit logger coverage tests |
| MC-012 | P1 | done | CI workflow (ruff, mypy, pytest) on GitHub |

### Phase 1: Peer Review Fixes ([Antigravity Audit](reviews/2026-12-05-phase1-audit.md))

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-013 | P0 | done | Fix critical PHI redaction bypass (OIE message nesting), HL7/XML/audit scrub, XXE-safe parser |
| MC-014 | P0 | done | Fix OIE 4.7 REST/XStream client (`dashboardStatus`, config map, templates, logout, RBAC 403, quoted paths, system info) |
| MC-015 | P0 | done | Fix backup path traversal, ENV/TARGET, PROD password/TLS, config paths, registered_tools, `.dockerignore`, password_file |
| MC-016 | P1 | done | Per-step decompile (`steps.json`), connector property values, topology endpoints + Channel Writer scope, oielab fixture tests |
| MC-017 | P1 | done | `mypy --strict` clean on `src/mirthcraft`; Makefile no longer swallows mypy |
| MC-018 | P1 | done | Expanded tests: diagnostics/OIE payload, audit, cli, backup sanitize, oielab fixture, config security |
| MC-019 | P1 | done | SPEC contracts, FastMCP wording cleanup, OIELAB relative paths, spec1→scratch, git init |

## Phase 2: Authoring

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-020 | P1 | done | Patch-based XML compile + semantic script round-trip tests + `mirthcraft compile` CLI |
| MC-021 | P1 | done | `linter.py` + coding_standards validation gate (`validate_workspace` MCP + `mirthcraft validate`) |
| MC-022 | P1 | done | `push_channel` / `push_code_template` with dry-run + lint gate |
| MC-023 | P1 | done | `deploy_channels` / `control_channel` (DEV) |
| MC-024 | P1 | done | `run_test_scenario` against oielab HL7 listener (MLLP) |
| MC-025 | P2 | done | tree-sitter JS syntax checks (`js_syntax` errors; brace heuristics remain warnings) |

### Phase 2: Peer Review Fixes ([Antigravity Audit](reviews/2026-12-05-phase2-audit.md))

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-026 | P0 | done | Enforce policy gate + audit + PROD isolation on `mirthcraft push --apply` CLI & `MirthClient` mutations; enforce workspace path containment & MLLP host allowlist in `testing.py`/`authoring.py` ([P2-01, P2-02, P2-09](reviews/2026-12-05-phase2-audit.md)) |
| MC-027 | P0 | done | Fix multi-channel `_deploy`/`_undeploy` XStream XML `<set>`, `list_code_templates` unwrapping, code-template pull + single-`<codeTemplate>` push, MLLP full-frame `recv` loop, MCP lifespan `aclose()` + login lock ([P2-03, P2-04, P2-06](reviews/2026-12-05-phase2-audit.md)) |
| MC-028 | P0 | done | Fix `linter.py` stale convenience `.js` trap, comment/string-aware brace check, `is_transformer` path match, `code_templates/` scan, plus `xml_engine.py` empty `<script/>` & stale-dir cleanup ([P2-05, P2-08](reviews/2026-12-05-phase2-audit.md)) |
| MC-029 | P1 | done | Implement Phase 2 `diff_channel`, return structured error results on `MirthApiError`, fix `config.py`/`server.py:105`/`smoke_oielab.py`, fix 7 `mypy src tests` errors, add Phase 2/XStream tests, align `SPEC.md` ([P2-07, P2-09, P2-10](reviews/2026-12-05-phase2-audit.md)) |

## Phase 3: Release + HTTP

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-030 | P2 | done | `prepare_prod_release` offline DEV↔PROD tree compare (MCP + CLI; reuse script diff primitives) |
| MC-031 | P2 | done | MCP prompts (`full_flow_code_review`, `investigate_channel_errors`, `safe_channel_change`, `prepare_release_review`) |
| MC-032 | P2 | done | Streamable HTTP transport (`serve --transport http`) + Compose `http` profile port `127.0.0.1:18090` |

## Phase 4: DB companion

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-040 | P2 | done | Document `db-mcp` contract and sample agent workflow ([db-mcp.md](db-mcp.md)) |
| MC-041 | P2 | done | Offline helper + CLI `map-channel-ids` for `channel_id` ↔ `local_channel_id` |

## Labs / ops

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-050 | P1 | done | Document oielab password wiring (`docs/lab/PASSWORD_WIRING.md`) |
| MC-051 | P2 | done | Mirth OSS lab scaffold (`labs/mirthoss`, ADR-0009) + skip-friendly `smoke_mirth_oss.py` dual-lab hook |
| MC-052 | P2 | done | Public GitHub repo publish checklist ([PUBLISH_CHECKLIST.md](PUBLISH_CHECKLIST.md)) |

## Post-v0.1.1 Hardening (v0.1.2: [Antigravity Audit](reviews/2026-12-05-v0.1.1-release-audit.md))

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-060 | P0 | done | Fall back to `bundled_config_dir()` in `redaction_rules_path()` / `coding_standards_path()` when custom `MIRTHCRAFT_CONFIG` lacks sibling YAMLs; add YAML sync test ([R-01](reviews/2026-12-05-v0.1.1-release-audit.md)) |
| MC-061 | P0 | done | Handle Rhino E4X syntax (`msg.PID.@id`, `msg..PID`, `msg.OBX.(...)`, `default xml namespace`) in `js_syntax.py` / `linter.py` without false `js_syntax` errors ([R-02](reviews/2026-12-05-v0.1.1-release-audit.md)) |
| MC-062 | P1 | done | Fix `prepare_prod_release` false `dev_only` template drift on `backup` layout, `MirthClient` atomic `_session_generation` re-login, `mllp.py` total deadline + buffer cap, `paths.py` basename/wheel root, `pull/push_code_template` edge cases ([R-03–R-07](reviews/2026-12-05-v0.1.1-release-audit.md)) |
| MC-063 | P1 | done | Refresh PyPI `README.md` (remove `0.1.0` / optional publish text), gate `publish.yml` on tests + version match, clean `CHANGELOG.md` release headers, align `SPEC.md`/`ROADMAP.md`/`docker-compose.yml`/`pyproject.toml` `[http]` ([R-08–R-10](reviews/2026-12-05-v0.1.1-release-audit.md)) |

## Phase 5 / v0.2.0: Ergonomics + completeness

Grounded in SPEC gaps + [live dual-lab tour](reviews/2026-12-05-live-dual-lab-tour.md) (2026-12-05).

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-070 | P0 | done | Fix `run_test_scenario` fixture allowlist for relative `../` paths + copy HL7 beside E2E scenarios; scoped login password-file error text ([live tour](reviews/2026-12-05-live-dual-lab-tour.md)) |
| MC-071 | P0 | done | CLI parity for agent/shell workflows: `pull`, `backup`, `list-channels`, `topology`, `deploy`/`control` (mirror MCP tools; keep PROD registration rules) |
| MC-072 | P1 | done | `export_backup` include code template libraries (+ global scripts when API exposes them) per SPEC §9 |
| MC-073 | P1 | done | Seed synthetic code-template library on oielab + mirthoss; E2E pull → edit → dry-run push |
| MC-074 | P1 | done | `validate_workspace` / CLI `validate`: warn or non-ok when zero script files scanned (avoid empty-workspace false confidence) |
| MC-075 | P1 | done | PyPI-first Cursor/Antigravity MCP snippets (`pip install mirthcraft` + PATH/`python -m mirthcraft` + PASSWORD_FILE); keep clone/editable as alternate |
| MC-076 | P2 | done | Global scripts workspace layout + pull/push (patch-based; preserve `.mirth_base.xml`) |
| MC-077 | P2 | done | Channel scaffold from pulled base / fixture (still no invented XStream graphs) |
| MC-078 | P2 | done | Optional live `db-mcp` lab wiring notes + smoke against oielab Postgres read-only role |
| MC-079 | P2 | done | Dual-lab MCP ergonomics: document dual-server recipe polish and/or multi-profile serve mode |
| MC-080 | P2 | done | `prepare-prod-release` UX: `--prod-tree` alias, clearer messaging when templates skipped / trees empty |

### Phase 5: Pre-tag Peer Review Fixes ([Antigravity Audit](reviews/2026-12-05-v0.2.0-pretag-audit.md))

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-081 | P0 | done | Fix `Settings._env_matches_target()` silent `.env` `ENV`/`TARGET` conflict bypass and CLI `--target` crash/env-leak when `MIRTHCRAFT_ENV` is set (`config.py`, `cli.py`) ([V2-01](reviews/2026-12-05-v0.2.0-pretag-audit.md)) |
| MC-082 | P1 | done | Add `AuditLogger` entries (`actor="cli"`) to CLI `deploy`, `control`, and `push-global-scripts` (offline dry-run), plus `scaffold_channel` overwrite guard and PyPI `--from-xml` help clarity ([V2-02](reviews/2026-12-05-v0.2.0-pretag-audit.md)) |
| MC-083 | P1 | done | Close global-scripts parity gaps: compare `global_scripts/` in `prepare_prod_release` (or remove dead staging copy + add note), expose `include_global_scripts` on MCP `export_backup`, reject empty-known `push_global_scripts` ([V2-03](reviews/2026-12-05-v0.2.0-pretag-audit.md)) |
| MC-084 | P2 | done | Harden Rhino E4X normalizer in `js_syntax.py` (skip strings/comments, don't swallow unclosed `.(...)`, support `.@[...]`, preserve newlines) ([V2-04](reviews/2026-12-05-v0.2.0-pretag-audit.md)) |
| MC-085 | P2 | done | Release/CI hygiene: restore `## [0.1.2]` header in `CHANGELOG.md`, run `pyproject == __version__` unconditionally in `publish.yml`, route `bulk_update_code_templates` through re-login retry ([V2-05](reviews/2026-12-05-v0.2.0-pretag-audit.md)) |

## Phase 6 / v0.3.0: Zero-Friction Onboarding

Locked by [ADR-0010](adr/0010-zero-friction-onboarding.md); implementation details in [onboarding handoff](reviews/2026-12-05-v0.3.0-onboarding-handoff.md).

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-090 | P0 | done | User home `~/.mirthcraft/` (`MIRTHCRAFT_HOME`), config discovery precedence (`./config` → `~/.mirthcraft` → bundled), strict explicit `MIRTHCRAFT_CONFIG`, and YAML `password_file`/`workspace` support for CWD-safe `uvx` MCP launches ([ADR-0010](adr/0010-zero-friction-onboarding.md)) |
| MC-091 | P0 | done | Add `mirthcraft doctor [--offline] [--json]` read-only diagnostics (config source, CWD/workspace safety, `0600` secret permission check, TLS + live Mirth login/version/channels probe with port/cert remediation hints) |
| MC-092 | P0 | done | Add `mirthcraft init` wizard (+ `--non-interactive` flags, `--preset standard|oielab|mirth_oss`, `--password-stdin`/`--password-file`, `--write-cursor` with `.bak` merge; zero secrets in `mcp.json` or YAML) |
| MC-093 | P1 | done | Bundle tiny synthetic demo XML + HL7 under `src/mirthcraft/data/demo/`, allowlist in `scaffold_channel`, and implement 30-second offline `mirthcraft demo` walkthrough |
| MC-094 | P1 | done | Create single-page `docs/QUICKSTART.md`, add Cursor MCP one-click deep-link to `README.md` (`uvx mirthcraft serve`), update `docs/MCP.md`, `SPEC.md`, and `docs/README.md` |
| MC-095 | P1 | done | Add clean-room wheel & foreign-CWD onboarding verification test/script (`build` wheel → tmp venv → `/tmp` + isolated `MIRTHCRAFT_HOME` → `demo`/`init`/`doctor`/`scaffold`/`info`) |

### Phase 6: Pre-tag Peer Review Fixes ([Antigravity Audit](reviews/2026-12-05-v0.3.0-pretag-audit.md))

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-096 | P0 | done | Validate/lowercase `init --profile` (`^[a-z0-9][a-z0-9_-]*$` + `ensure_under`), `chmod 0o700` on `secrets/`, and atomic `0o600` secret file creation in `init_wizard.py` ([V3-01](reviews/2026-12-05-v0.3.0-pretag-audit.md)) |
| MC-097 | P1 | done | Fix `init_wizard.py`: pass `config=config_path` to post-init `doctor`, wrap `format_init_text()` JSON in `{"mcpServers": ...}` with profile-aware args, skip/respect interactive TLS prompt, and `setdefault` `defaults.workspace` ([V3-02, V3-05](reviews/2026-12-05-v0.3.0-pretag-audit.md)) |
| MC-098 | P1 | done | Fix `doctor.py` TLS cert-error detection inside `httpx.ConnectError`, truly read-only missing-dir check, and password-source permission check; decouple `demo.py` from `resolve_active_profile()` + sort `*.js` ([V3-03, V3-04](reviews/2026-12-05-v0.3.0-pretag-audit.md)) |
| MC-099 | P2 | done | Bump `docker-compose.yml` image to `0.3.0`, update `docs/PYPI.md`, draft `docs/releases/v0.3.0.md`, and replace `pass` stub with real assertions in `scripts/verify_wheel_onboarding.py` ([V3-06](reviews/2026-12-05-v0.3.0-pretag-audit.md)) |

## Post-v0.3.0 Polish (v0.3.1)

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-100 | P2 | done | Fix `init_wizard.py` (`tls_answer`) so `--non-interactive --preset oielab\|mirth_oss` (without `--insecure`) respects preset `verify_ssl: false` default, matching `docs/QUICKSTART.md` |
| MC-101 | P1 | done | Fix `build_mcp_snippet()` in `init_wizard.py` to detect `shutil.which("uvx")` (using full path for GUI PATH safety) and fall back to `shutil.which("mirthcraft")` or `sys.executable -m mirthcraft` when `uvx` is not installed (prevents `spawn uvx ENOENT` for `pip`/`pipx` users) |
| MC-102 | P2 | done | Polish onboarding UX: interactive `init` prompt to auto-write Cursor `mcp.json` (`Y/n`), match `(Y/n)` vs `(y/N)` casing to preset default, list `Standard :8443` + `Custom URL` before lab presets, print engine version & channel count in `format_doctor_text()`, and add Windows PowerShell `uv` install command to `docs/QUICKSTART.md` |

## Launch & Outreach (Phase 7)

All public copy follows [ADR-0011](adr/0011-no-em-dash-writing-style.md) (no em dashes).

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-103 | P1 | done | Add NextGen / Eclipse trademark non-affiliation section to `README.md` |
| MC-104 | P1 | done | Remove all em dashes (U+2014) across tracked files and CLI strings; lock decision in [ADR-0011](adr/0011-no-em-dash-writing-style.md), `AGENTS.md`, `.cursor/rules/mirthcraft.mdc`, `CONTRIBUTING.md`, and `tests/test_style_no_em_dash.py` |
| MC-105 | P2 | done | Embed offline CLI demo GIF in `README.md` via `make record-demo` (`docs/demo/readme-demo.tape`, `docs/assets/mirthcraft-demo.gif`); live OBS take remains OPS-012 |
| MC-106 | P1 | done | Add built-in read-only `document_channel` MCP prompt (works on DEV/TEST/PROD; generates Markdown + Mermaid flow + connector/configMap tables) |

## Post-v0.3.1 bugs / soak findings (OpenHands / dual-lab)

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| MC-107 | P1 | done | Bundled demo/fixture `sample_channel.xml` rebuilt from mirthoss **4.5.2** export shape + real `plugins.javascriptstep.JavaScriptStep`; push refuses channel XML newer than server; post-push read-back sets `readback_ok` and rejects invalid fallbacks even when `server_accepted=true`. |
| MC-108 | P2 | done | Read-only MCP `search_server_events` wraps `GET /api/events` (redacted, limited); message tools unchanged; no raw `mirth.log` streaming. |
| MC-109 | P2 | done | Documented Raw/MLLP `responseVariable=Postprocessor` + postprocessor `return` recipe in QUICKSTART + MIRTH_OSS; left HL7v2 Auto-generate lab fixtures unchanged (already return AA). |
| MC-110 | P1 | done | Lint + push preflight reject zero destinations and legacy JS FQCNs; docs describe no-op JavaScript Writer (`return;`); no silent destination insert. |
| MC-111 | P2 | done | `push_channel` returns `action=rejected` when not accepted (or read-back invalid) with `next_step` hint; revision conflict labeled only from server text; docs cover update-in-place vs DELETE/recreate and Admin restart. |
| MC-112 | P1 | done | `list_events` sent `maxResults`; Mirth/OIE `EventServlet` expects `QueryParam("limit")` (4.5.2 ignored `maxResults` and returned hundreds). Send `limit`, assert it in tests, client-slice oversized payloads. |
| MC-113 | P0 | done | Redaction hardening for free-text/server logs: `(?i)nhs[_-]?number`, embedded JSON key-redact, Modulus-11 NHS detection, secret/JDBC/Bearer patterns. |
| MC-114 | P1 | done | Read-only `search_server_logs` via `GET /api/extensions/serverlog/` (`fetchSize`/`lastLogId`, client caps, channel scope, fail-closed redaction). PROD opt-in `allow_server_logs` + required `channel_id`; never read mirth.log files. |
| MC-115 | P0 | done | `list_server_logs` failed to unwrap Mirth 4.5.2 XStream JSON `{"list":{"com.mirth.connect.plugins.serverlog.ServerLogItem":[...]}}` (silent `count:0`). Add FQCN envelope unwrap, treat unknown envelopes as `ok:false`, cover with real-shape unit tests. |
| MC-116 | P1 | done | `search_server_logs` treated `limit` as fetch window so `level=ERROR` could return silent `count:0` when matches sat outside the newest-N. Wide-scan (~100) when filters active; expose `scanned`/`matched`/`newest_id`/`oldest_id`; add `before_log_id` for older pages; warn in `detail` when matched=0 but scanned>0. |
| MC-117 | P2 | done | Documented dedicated Mirth/OIE service user (`mirthcraft_dev`/`mirthcraft_ro` vs `admin` for Events auditability) and multi-client MCP install recipes (Antigravity/Cursor default + OpenHands PyPI one-prompt, VS Code Copilot/Cline/Kilo Code, Codex, Gemini CLI, Claude Code); added Playwright+ffmpeg split-screen demo recorder (`scripts/record_split_demo.py`). |
| MC-118 | P3 | done | Live 0.3.5: `search_server_logs` splits `truncated` (matched limit / byte budget) from `window_full` (fetched Mirth page full); keep `matched`/`scanned` as source of truth. |
| MC-119 | P1 | done | `count_messages` MCP tool via `GET /api/channels/{id}/messages/count` with shared fail-closed filters (`since`/`until`/`status`/`text`); PROD requires `since`. Design: [design/message-query.md](design/message-query.md), [ADR-0012](adr/0012-message-query-fail-closed-filters.md). |
| MC-120 | P1 | done | `list_messages` summary mode (`include_content=false` default, client limit cap, envelope unwrap, `matched`/`truncated`/`newest_id`/`oldest_id`); same filter vocabulary as MC-119. |
| MC-121 | P2 | done | `get_channel_stats` documents lifetime counters and points agents to `count_messages` for time-window totals. |
| MC-122 | P2 | done | `list_messages` content mode: fail-closed redaction + 256 KiB byte budget (live 0.3.7 soak). |
| MC-123 | P1 | done | Mirth Standards (`mirth_standards.yaml` workspace override + `MIRTHCRAFT_STANDARDS_FILE` env; non-blocking `require_channel_description` & `require_script_header_comment` warnings; `team_guidelines` exposed via `mirthcraft://standards/coding-rules`). |
| MC-124 | P0 | done | Live 0.3.7/0.3.8: MCP ArgModel `extra=ignore` stripped undeclared keys. 0.3.8 denylist was incomplete (`from_date`/`till` still silent). Fix: allowlist via `install_message_query_allowlist` (`extra=forbid` + `call_tool` pre-check → structured `ok:false`). |
| MC-125 | P1 | done | Live 0.3.7: `list_messages` `truncated=true` when matched==limit on a full final page. `truncated` only for limit-cap or content byte budget; `window_full` alone signals possible further pages. |
| MC-126 | P3 | todo | Configurable timezone for `today`/`yesterday` message filters (currently fixed `Etc/UTC`). |
| MC-127 | P0 | done | Live 0.3.9: `search_error_messages` unknown-key rejection returned `{ok:false}` while output_schema required `result` (list wrap); real MCP clients raised ValidationError. Fix: shim returns `dict` like `list_messages`; allowlist rejections are schema-safe + `is_error=true`; tests validate structured_content against output_schema. |
| MC-128 | P2 | done | Live 0.3.10: `limit<=0` and `offset<0` silently clamped. Now `MessageFilterError` / `ok:false` (no silent clamp); high limits still cap at 100 with `truncated`. |
| MC-129 | P2 | done | Live 0.3.10: `until < since` returned empty success. Now reject with `MessageFilterError` before Mirth is called. |
| MC-130 | P3 | done | Live 0.3.10: allowlist was message-query only. `install_tool_allowlist` hardens every registered MCP tool (`extra=forbid` + `call_tool` pre-check). |
| MC-131a | P0 | done | **Vault core ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)):** Per-profile encrypted `~/.mirthcraft/vault/<profile>.enc` (`scrypt` + `AES-256-GCM`, AAD-bound, `0600`) encrypting `base_url`, `username`, `password`, and profile settings; unit tests for wrong passphrase / tamper / AAD mismatch (`src/mirthcraft/core/vault.py`, `tests/test_vault.py`). |
| MC-131b | P0 | done | **In-process unlock CLI & RAM session ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)):** `mirthcraft unlock <profile>` (TTY passphrase prompt, RAM-only decrypted profile via `create_mcp_server(runtime_profile=...)`, loopback-by-default HTTP with per-session Bearer auth, `--web` UI alias), `mirthcraft vault list`, `mirthcraft vault migrate`. |
| MC-131c | P1 | done | **Hardened local Vault & Profile Admin UI ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)):** `mirthcraft ui` / `mirthcraft unlock --web` self-contained offline HTML panel (`src/mirthcraft/core/vault_ui.py`, `src/mirthcraft/data/vault_ui.html`; `127.0.0.1` only, one-time launch nonce, strict `Host`/`Origin`/CSRF/CSP, DOM-only rendering without `innerHTML`, write-only secrets) with profile CRUD, unlock/lock + TTL, and live connection test (`tests/test_vault_ui.py`). |
| MC-131d | P1 | done | **Vault migration & `doctor` hardening ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)):** `mirthcraft vault migrate` from plaintext `environments.yaml` + `doctor` `credential_isolation` warning for plaintext `PROD` in shared-user stdio mode (`src/mirthcraft/tools/doctor.py`). |
| MC-131e | P1 | done | **Container / network isolation ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)):** `BearerAuthMiddleware` + `MIRTHCRAFT_MCP_BEARER_TOKEN[_FILE]` on `mirthcraft serve --transport http` and isolated Docker deployment guide ([docs/lab/ISOLATED_HTTP_MCP.md](lab/ISOLATED_HTTP_MCP.md)). |
| MC-131f | P2 | superseded | Replaced by unified Control Center Hub (`MC-140`–`MC-142`, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)) so Web UI and MCP share one process and RAM session without a separate Unix-socket daemon. |
| MC-140 | P0 | done | **Unified Master Vault (`v0.5.0`, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):** Single Master Passphrase encrypting `~/.mirthcraft/vault.enc` (`scrypt` + `AES-256-GCM`, `0600`), non-destructive partial profile edit (password stays write-only, blank keeps existing), auto-isolated per-profile workspaces, and 1-click import from `environments.yaml` and `v0.4.x` per-profile vault files (`src/mirthcraft/core/master_vault.py`, `tests/test_master_vault.py`). |
| MC-141 | P0 | done | **Unified Control Center Hub & Live Governance (`v0.5.0`, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):** Single `uvx mirthcraft` (`127.0.0.1:8765`) serving hardened Grid/Table Web UI (`src/mirthcraft/data/control_center.html`) + unified `/mcp` (multi-target) and pinned `/mcp/<profile>` gateways (`src/mirthcraft/core/control_center.py`, `src/mirthcraft/core/hub_mcp.py`), instant server ON/OFF toggles, live per-server capability switches (`Read`/`Write`/`Deploy`/`Test`/`Logs`; `PROD` immutably read-only), and live MCP Activity Feed (`tests/test_control_center.py`). |
| MC-142 | P0 | done | **Dual-Mode AI Auth & Zero Black-Screen Bridge (`v0.5.0`, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):** Top-bar Session Key (copy/rotate/revoke) + 1-Click Browser Pairing (`POST /api/pair/request`, 6-char verification code, Approve/Deny banner) + zero-hang `mirthcraft connect` CLI + `423 Locked` Control Center unlock hints. |
| MC-143 | P0 | done | **Channel Revision Integrity + Semantic Revision History & Diff (`v0.5.0`, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):** Refresh `.mirth_base.xml` & `channel.meta.json` from server read-back on `push_channel` and report `previous_revision` -> `new_revision`; auto-snapshot revisions under `workspace/.history/<channel_id>/`; added `list_channel_revisions`, `diff_channel_revisions` (clean unified JS/JSON diff, not raw XML), and DEV-only `rollback_channel_revision` (`src/mirthcraft/core/revisions.py`, `tests/test_revisions.py`). |
| MC-144 | P2 | done | **Optional Cross-Platform Desktop Tray Companion (`v0.5.0`, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):** Optional `mirthcraft[tray]` extra (`src/mirthcraft/core/tray.py`, `--tray` flag, gracefully skipped headless) showing Open Control Center and Quit. |
| MC-145 | P1 | done | **MCP-First Live Channel Comparison (`compare_channels`, `v0.5.1`):** Added read-only `compare_channels` MCP tool (works across DEV/TEST/PROD and cross-server on the Control Center Hub) that compares two live channels in RAM with zero disk pulls and returns a concise summary (`+added/-removed`) plus unified JS/JSON diffs; clarified `list_channel_revisions` note when only 1 snapshot exists so AI agents never hunt on disk. Kept Control Center UI strictly focused on vault, access, and live governance. |
| MC-146 | P0 | done | **Resilient Health Checks, Lightweight `idsAndNames` Summaries, and Explicit `MirthApiError` Surfacing:** Decoupled Control Center Test, `get_server_info`, `list_channels`, `doctor`, `pull_channels`, and `export_backup` from heavy full-XML `GET /api/channels` by introducing `GET /api/channels/idsAndNames` (`MirthClient.list_channel_summaries()`) + `GET /api/channels/statuses`. Login + `/api/server/about` now prove connectivity (HTTP 200 with structured `channel_summary` status/warning instead of misleading 502), `get_server_info` preserves partial server info on summary failure, and `hub_mcp` / `server` surface `MirthApiError` as MCP `ToolError` with HTTP method, path, and status code (`tests/test_health_summary_resilience.py`). |
| MC-147 | P0 | done | **Windows Long-Path (`MAX_PATH`) Resilience in `XmlEngine` & Workspace Pulls:** Bounded deterministic slug lengths with 6-character SHA-256 collision-resistant suffixes for channels (`36`), destinations (`32`), step files (`40`), code templates, and backups (`src/mirthcraft/core/xml_engine.py`, `src/mirthcraft/tools/workspace.py`); added Windows `\\?\` extended-length path support (`_fs_path`) for deep workspace roots and contextual `OSError` reporting naming section, step index/name, and path length (`tests/test_xml_roundtrip.py`). |
| MC-148 | P1 | done | **Full Connector & Endpoint Inventory (`get_connection_map`) + JS Routing Topology (`routeMessage`/`routeMessageByChannelId`) + Safe ConfigMap Resolution:** Added read-only `get_connection_map` MCP tool (`DEV`/`TEST`/`PROD`) covering all Mirth/OIE connector categories (`tcp`/`MLLP`, `http`, `ws`/`SOAP`, `file`/`FTP`/`FTPS`/`SFTP`/`SMB`/`S3`/`WEBDAV`/`Document`, `database`/`JDBC`, `jms`, `smtp`, `dicom`, `channel`, `script`) with rich filters (`role`, `category`, `scheme`, `transport`, `state`, `enabled_only`, `uses_config_map`, `query`), safe non-secret Configuration Map value resolution (credentials/usernames always redacted), per-channel resilience on corrupt XML, and JS `routeMessage`/`routeMessageByChannelId` edge detection in both `get_connection_map` and `get_channel_topology` (`src/mirthcraft/core/connections.py`, `src/mirthcraft/core/topology.py`, `tests/test_connection_map.py`). |
| MC-149 | P1 | done | **Unified Workflow & Customizable Prompt System (A + B + C):** Single-source workflow catalog (`src/mirthcraft/core/workflows.py` + `~/.mirthcraft/workflows.json`) exposed as (A) Lotus 1-2-3 / T-code `mirthcraft_menu(code)` MCP tool (`1A`..`4C` + custom `5A`..), (B) native Hub MCP Prompts (`/mirth-connection-map`, `/mirth-debug-errors`, `/mirth-migrate-channel`, etc.), and (C) Control Center **Prompts & Tasks** form builder with server dropdowns, live prompt preview, Copy Prompt, and full user CRUD/reset (`tests/test_workflows.py`). |
| MC-150 | P0 | done | **Cursor v0.5.3 Audit Hardening & Optimistic Revision Lock:** Expanded ConfigMap secret heuristics (`sign`, `hmac`, `webhook`, `salt`, `oauth`, `jwt`, `sas`, `pem`, `pfx`, `jks`, `pgp`, `cipher`, `encrypt`), added embedded secret scrubbing in semantic JS/JSON diffs (`diff_channel_xml_semantic`), added optimistic revision lock on `push_channel` (refuses stale overwrite unless `override=True`), and synced `docs/STATUS.md` (`tests/test_connection_map.py`, `tests/test_revisions.py`, `tests/test_authoring.py`). |
| MC-151 | P0 | done | **Vault-Encrypted Persistent Session Key & Direct Docker MCP Support:** Persisted the MCP `mc_sess_...` key encrypted inside `~/.mirthcraft/vault.enc` so IDE/agent configs survive restarts and upgrades (while still failing closed with `423 Locked` when locked, and rotating cleanly on Rotate); allowed `Host: host.docker.internal` strictly on Bearer-gated `/mcp` (Admin UI stays loopback-only) so Docker-hosted agents like OpenHands connect directly with zero bridge scripts (`tests/test_master_vault.py`, `tests/test_control_center.py`). |
| MC-152 | P1 | done | **Synthetic HL7v2 / FHIR Test Message Generator (`synthesize_test_message`, `v0.6.0`):** Generates PHI-free synthetic HL7v2 or FHIR payloads with Modulus-11 valid `999`-range test NHS numbers either by preserving the exact segment/Z-segment/JSON structure of a redacted PROD/TEST message or from built-in templates (`hl7_adt_a01`, `hl7_adt_a08`, `hl7_oru_r01`, `hl7_orm_o01`, `fhir_patient`, `fhir_observation`), with optional safe fixture save under `workspace/tests/` (`src/mirthcraft/core/synthetic.py`, `tests/test_v060_pillars.py`). |
| MC-153 | P1 | done | **Reverse Dependency & Blast-Radius Impact Analysis (`analyze_impact`, `v0.6.0`):** Read-only MCP tool (`DEV`/`TEST`/`PROD`) computing direct and transitive downstream channel impact (Channel Writer + JS `routeMessage*`), Code Template call sites, ConfigMap key references (connector XML + JS `$cfg`), and `globalMap` / `globalChannelMap` writers vs readers (`src/mirthcraft/core/impact.py`, `tests/test_v060_pillars.py`). |
| MC-154 | P1 | done | **Java 17 / OIE 4.7 Migration Linter Profile (`v0.6.0`):** Added opt-in `profile="java17_migration"` to `WorkspaceLinter` and `validate_workspace` catching removed `javax.xml.bind` (JAXB), `sun.*`/`com.sun.*`, removed Java EE modules, deprecated `importPackage()`, legacy jTDS drivers, and Commons Lang 2; expanded workflow menu to 18 built-in playbooks (`1F`, `2D`, `4E`) (`src/mirthcraft/core/linter.py`, `src/mirthcraft/core/workflows.py`, `tests/test_v060_pillars.py`). |
| MC-155 | P1 | done | **Diataxis Reference Book, MkDocs Material Site, `llms.txt` & Tool Coverage Guardrail:** Authored complete reference pages for all 35 MCP tools (`docs/reference/*.md`), all 18 guided workflows (`docs/reference/workflows.md`), CLI reference (`docs/reference/cli.md`), and integration cookbooks (`docs/guides/cookbooks.md`); added `mkdocs.yml`, `.github/workflows/docs.yml` (GitHub Pages auto-deploy), `scripts/generate_llms_docs.py` (`docs/llms.txt` + `docs/llms-full.txt`), and `tests/test_docs_tool_coverage.py` enforcing 100% tool and workflow documentation coverage. |
| MC-156 | P2 | done | **BridgeLink (Innovar Healthcare) Compatibility Lab & Smoke Verification:** `labs/bridgelink` Compose pin (`innovarhealthcare/bridgelink:26.9.0`, HTTPS `:20443`, MLLP `:18661`, open range `6681–6690`), free/OSS plugins via image + `custom-extensions/`, profile `bridgelink`, `smoke_bridgelink.py`, ADR-0015 / [BRIDGELINK.md](lab/BRIDGELINK.md). |
| MC-157 | P0 | done | **Control Center Pairing & Polling DOM Refresh Fix (`v0.7.0`):** In-place pairing banner reconciliation by `request_id` with draft input preservation and JSON diff guards across `renderServers`, `renderClients`, `renderLegacy`, `renderActivity`, and `renderIdeSnippet` so typing in `Confirm code` and selecting text are never wiped by the 3-second poll (`src/mirthcraft/data/control_center.html`, `tests/test_control_center.py`). |
| MC-158 | P1 | done | **Revision-Aware Incremental Sync, Concurrency, Compact `pull_channels` & Filtered `list_channels` (`v0.7.0`):** Skip unchanged channels via local `channel.meta.json` revision match, fetch changed XMLs concurrently with per-channel error isolation, return compact summary by default (full list in `manifest.json`, `verbose=true` opt-in), and add `name_contains`, `state`, `limit`, `offset` to `list_channels`. |
| MC-159 | P0 | done | **Shared Secret Scrubber & `search_workspace` MCP Tool (`v0.7.0`):** Added `src/mirthcraft/core/secrets_scrub.py` (PEM private keys, XML secret tags preserving `${ConfigMap}`, auth headers, inline credentials, hardcoded secret detector) reused by semantic diffs and `search_workspace` (`src/mirthcraft/core/workspace_search.py`), eliminating raw filesystem access for scoped text/regex search. |
| MC-160 | P1 | done | **SSL Certificate Matrix & TLS/Secret Posture Audit (`v0.7.0`):** Added best-effort `MirthClient.get_ssl_certificates()` probe (graceful fallback on 403/404/405), `audit_certificates` (`CRITICAL`/`DORMANT`/`ORPHAN` blast radius, `local` vs `trusted`, `known_aliases`), and `audit_ssl_posture` (weak protocols/ciphers, `trustAllCertificates`, `allowExpiredCertificates`, hostname verification disabled, expiry, hardcoded secrets). |
| MC-161 | P1 | done | **Multi-Target Parallel Sweeps & Safe Bulk Certificate Rotation (`v0.7.0`):** Hub MCP `targets=[...]` / `targets=["*"]` parallel sweeps (pin-isolated) on `search_workspace`, `audit_certificates`, `audit_ssl_posture`, and `plan_certificate_rotation`; added DEV-only `apply_certificate_rotation` with in-place XML patching, dedup, optimistic revision lock, pre/post snapshots, batch manifest, and `rollback_batch_id` rollback (`src/mirthcraft/core/cert_rotation.py`). |
| MC-162 | P1 | done | **v0.7.0 Release Prep, Docs & Tests:** Bumped version to `0.7.0`, added workflows `1G`, `4F`, `4G` (21 total), updated reference book (40 tools) and regenerated `llms.txt`/`llms-full.txt`, extended policy-gate tests, and added `tests/test_v070_ssl_search_sync.py`. |
| MC-163 | P1 | done | **v0.7.1 PyPI README, Package Metadata & Docs Refresh:** Updated `README.md` (removed stale `0.5.1`, added v0.7.x highlights and top links), `pyproject.toml` (description + Reference Book / Showcase / Changelog URLs), `docs/PYPI.md` (from `0.3.11` to `0.7.1`), `docs/ROADMAP.md` (Phases 9-11), `docs/STATUS.md`, and `docs/index.md`. |

## Human / ops follow-ups (not blocking agents)

| ID | Priority | Status | Item |
| --- | --- | --- | --- |
| OPS-001 | P1 | done | First public `git push` to `gusmartinuk/mirthcraft` ([PUBLISH_CHECKLIST.md](PUBLISH_CHECKLIST.md)) |
| OPS-002 | P2 | done | mirthoss test lab keeps first-boot `admin` (+ gitignored `labs/mirthoss/secrets/admin_password`); rotation not required for local test |
| OPS-003 | P2 | done | Seed synthetic `mirthoss-sample-adt` via `scripts/seed_mirthoss.py` / `make seed-mirthoss` |
| OPS-004 | P2 | done | mirthoss realistic MLLP ADT channel + `make e2e-mirthoss-mllp` |
| OPS-005 | P2 | done | GitHub Release `v0.1.0` (+ patch `v0.1.1` bundled config) |
| OPS-006 | P2 | done | PyPI `mirthcraft==0.1.1` / `0.1.2` via Trusted Publishing ([PYPI.md](PYPI.md)) |
| OPS-007 | P2 | done | Cursor MCP snippets for public clone + mirth_oss |
| OPS-008 | P1 | done | Cut GitHub Release `v0.2.0` + PyPI Trusted Publish after Gus approval ([releases/v0.2.0.md](releases/v0.2.0.md)); MC-081–MC-085 closed |
| OPS-009 | P1 | done | Cut GitHub Release `v0.3.0` + PyPI Trusted Publish ([releases/v0.3.0.md](releases/v0.3.0.md)); MC-090–MC-099 closed |
| OPS-010 | P2 | todo | Optional: publish `mirthcraft-http` container image to GHCR for self-hosted teams (not required for local desktop IDE install) |
| OPS-011 | P1 | done | Cut `v0.3.1` patch release + PyPI Trusted Publish ([releases/v0.3.1.md](releases/v0.3.1.md)); MC-100–MC-104 closed |
| OPS-015 | P1 | done | Cut `v0.3.2` patch release + PyPI Trusted Publish ([releases/v0.3.2.md](releases/v0.3.2.md)); MC-107–MC-111 closed |
| OPS-016 | P1 | done | Cut `v0.3.3` patch release + PyPI Trusted Publish ([releases/v0.3.3.md](releases/v0.3.3.md)); MC-112–MC-114 closed |
| OPS-017 | P1 | done | Cut `v0.3.4` patch release + PyPI Trusted Publish ([releases/v0.3.4.md](releases/v0.3.4.md)); MC-115 closed |
| OPS-018 | P1 | done | Cut `v0.3.5` patch release + PyPI Trusted Publish ([releases/v0.3.5.md](releases/v0.3.5.md)); MC-116 closed |
| OPS-019 | P1 | done | Cut `v0.3.6` patch release + PyPI Trusted Publish ([releases/v0.3.6.md](releases/v0.3.6.md)); MC-117–MC-121 closed |
| OPS-020 | P1 | done | Cut `v0.3.7` patch release + PyPI Trusted Publish (MC-123 Mirth Standards, live YouTube links, absolute PyPI GIF URL) |
| OPS-021 | P1 | done | Cut `v0.3.8` patch release + PyPI Trusted Publish ([releases/v0.3.8.md](releases/v0.3.8.md)); MC-122/MC-124/MC-125 closed |
| OPS-022 | P1 | done | Cut `v0.3.9` patch release + PyPI Trusted Publish ([releases/v0.3.9.md](releases/v0.3.9.md)); MC-124 allowlist closed |
| OPS-023 | P1 | done | Cut `v0.3.10` patch release + PyPI Trusted Publish ([releases/v0.3.10.md](releases/v0.3.10.md)); MC-127 closed |
| OPS-024 | P1 | done | Cut `v0.3.11` patch release + PyPI Trusted Publish ([releases/v0.3.11.md](releases/v0.3.11.md)); MC-128–MC-130 closed |
| OPS-025 | P1 | done | Cut `v0.3.12` patch release + PyPI Trusted Publish (absolute GitHub URLs for all README links on PyPI) |
| OPS-026 | P1 | done | Cut `v0.4.0` minor release + PyPI Trusted Publish (ADR-0013: encrypted multi-profile vault, hardened local UI, `unlock`, `BearerAuthMiddleware`; `MC-131a`–`MC-131e` closed) |
| OPS-012 | P1 | done | Published YouTube Part 1 (`https://youtu.be/sIrRH7nsMc8`) and Part 2 (`https://youtu.be/DGy5m_0Fyns`) + LinkedIn native clips |
| OPS-013 | P1 | done | Published engineering case study on gusmartin.co.uk ([mirthcraft-zero-trust-mcp](https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/)) |
| OPS-014 | P1 | todo | Publish LinkedIn two-post launch series |
| OPS-027 | P1 | done | **`v0.5.0` Release, Docs & Product Showcase ([ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):** Cursor security re-audit approved, `v0.5.0` GitHub/PyPI Trusted Publish live, README/QUICKSTART/MCP refreshed, blog updated, and dedicated MirthCraft Product & Case-Study showcase live at https://gusmartin.co.uk/mirthcraft/. |

---
Updated: 2026-12-29T14:19:29Z  
AI: Antigravity  
Change: Closed MC-163 (v0.7.1 PyPI README, package metadata, docs/PYPI.md, and docs/ROADMAP.md refresh).
