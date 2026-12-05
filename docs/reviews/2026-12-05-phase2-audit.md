# Phase 2 End-to-End Peer Review & Audit Feedback

- **Reviewer:** `Antigravity`
- **Target audience:** `Composer (Cursor)` (implementer) and Gus (project owner)
- **UTC timestamp:** `2026-12-05T16:27:39Z`
- **Scope:** Re-verification of Phase 1 audit fixes (`f87b2bb`, `7138de7`) plus full Phase 2 core (`4a05390` `MC-021`, `c228c58` `MC-022`, `5d7a452` `MC-023`, `9232d43` `MC-024`), cross-checked against OIE 4.7.0 Java servlets (`EngineServletInterface.java`, `ChannelServletInterface.java`, `CodeTemplateServletInterface.java`, `SwaggerExamplesServlet.java`, `BasicCodeTemplateProperties.java`, `JsonXmlUtil.java`).

---

## 1. Executive Verdict

**Verdict: Solid Phase 2 momentum, but Phase 2 is NOT ready to close and Phase 3 (`MC-030`+) must NOT start until P0/P1 findings `MC-026`–`MC-029` are resolved.**

Cursor resolved nearly all Phase 1 audit items (`MC-013`–`MC-019`, `MC-009`–`MC-012`, `MC-050`, `ADR-0007`), initialized git on `main`, and brought `pytest` to **57 passed**, `ruff` to **clean**, and `mypy src/mirthcraft` to **clean**. However, reviewing the Phase 2 additions and re-checking Phase 1 edge cases revealed **CLI policy-gate bypasses (`push --apply` on `PROD`)**, **arbitrary file read / MLLP SSRF host injection in `run_test_scenario`**, **broken real-OIE multi-channel deploy payload serialization**, **multi-template corruption and broken pull/list handling for Code Templates**, **a stale-file lint trap + brace-count false positives in `linter.py`**, and **missing `diff_channel`**.

### Verification Snapshot (observed at `2026-12-05T16:27:39Z`)

| Check | Command | Result |
| --- | --- | --- |
| Unit tests | `pytest -v` | **57 passed** in `0.49s` |
| Linter | `ruff check src tests` | **Passed** (0 errors) |
| Type check (`src`) | `mypy src/mirthcraft` | **Passed** (0 errors) |
| Type check (`src + tests`) | `mypy src tests` | **FAILED — 7 `call-arg` errors in 3 test files** (`_env_file=None` on `Settings`) |
| Git status | `git status -sb` | Clean working tree on `main` (`HEAD` = `9232d43`) |

### Phase 1 Audit Re-Verification

| Phase 1 Item | Status | Notes |
| --- | --- | --- |
| `MC-013` (PHI/XML/Audit) | **Verified fixed** | Recursive `redact_mirth_payload`, `xml_safe.fromstring_safe`, `scrub_for_audit`, HL7/MLLP rules all solid |
| `MC-014` (OIE REST/XStream) | **Mostly fixed (2 gaps)** | `dashboardStatus`, configMap, RBAC 403, `quote`, systemInfo fixed; **`list_code_templates` unwrapping still broken** (`mirth_api.py:269-274`) & **`shared_client` never closed via MCP lifespan** (`server.py:44-57`) |
| `MC-015` (Security/Config) | **Verified fixed (2 minor bugs)** | `export_backup` sanitization, `PASSWORD_FILE`, PROD TLS/password guards, `.dockerignore` all fixed; `server.py:105` has `policy_allowed_tools` copy-paste & `config.py:133` env check edge case |
| `MC-016` (`xml_engine`/`topology`) | **Verified fixed (minor edge cases)** | `steps.json` per-step decompile, Channel Writer scope, external endpoints fixed; empty `<script/>` & stale destination cleanup need fixes |
| `MC-017`–`MC-019`, `MC-009`–`MC-012`, `MC-050` | **Verified fixed** | Live smoke ran (`channels=2`), fixtures & CI workflow added, `spec1.md` moved to `scratch/` |

---

## 2. Critical / P0 Findings

### P2-01 (`MC-026`) — `mirthcraft push --apply` CLI Bypasses Policy Gate, `PROD` Password Isolation, and Audit Log

- **Locations:**
  - `src/mirthcraft/cli.py:131-175`
  - `src/mirthcraft/client/mirth_api.py:286-402`
- **Root cause:**
  1. `mirthcraft push <dir> --apply` never checks `is_tool_allowed("push_channel", profile.policy)` (or even `profile.policy == PolicyProfile.DEV`)! Running `MIRTHCRAFT_TARGET=prod mirthcraft push ... --apply` pushes directly to a **`PROD`** target.
  2. `cli.py:149` computes `password = settings.password or profile.resolve_password()` without the `PROD` password-isolation guard present in `server.py:52-55`.
  3. CLI `push --apply` performs live server mutations without writing to `AuditLogger`.
  4. `MirthClient` mutating methods (`update_channel`, `create_channel`, `update_code_template`, `deploy_channel`, `undeploy_channel`, `deploy_channels`, `undeploy_channels`, `control_channel`) do not enforce `PolicyProfile.DEV` as a defense-in-depth boundary inside the client.
- **Required fix:**
  - Gate `mirthcraft push --apply` on `is_tool_allowed("push_channel", profile.policy)` (fail with non-zero exit code + clear policy error on `TEST`/`PROD`).
  - Extract shared password-resolution & audit-logging helpers so CLI mutations isolate `PROD` credentials and append to `audit.jsonl`.
  - Add defense-in-depth `if self.profile.policy != PolicyProfile.DEV: raise PermissionError(...)` inside all `MirthClient` mutating methods.

---

### P2-02 (`MC-026`) — Arbitrary File Read & MLLP SSRF / Host Injection in `run_test_scenario` + Workspace Path Escape in `authoring.py`

- **Locations:**
  - `src/mirthcraft/tools/testing.py:56-107, 138-139` (`resolve_scenario_file`, `_load_message`, `run_test_scenario`)
  - `src/mirthcraft/tools/authoring.py:51-68, 283-290` (`resolve_channel_dir`, `resolve_library_dir`)
- **Root cause:**
  1. `resolve_scenario_file(..., scenarios_path=...)` accepts any absolute path or `..`-traversing path outside `workspace`.
  2. `_load_message` reads `spec.message_file` without path containment (`msg_path.read_bytes()` on any readable host path, e.g., `/etc/passwd` or `../OpenIntegration/secrets/admin_password`).
  3. `run_test_scenario` accepts arbitrary `host` and `port` overrides (both via MCP tool params and via `scenarios.yaml`) with **no host allowlist**. Combined with (2), an agent can read an arbitrary local file and transmit its bytes over TCP to an arbitrary internal/external host or inject messages into a `PROD` MLLP listener while running under `DEV`/`TEST`.
  4. `resolve_channel_dir` and `resolve_library_dir` similarly accept arbitrary absolute paths or `..` segments outside `workspace`.
- **Required fix:**
  - Enforce `.resolve().is_relative_to(workspace.resolve())` on `scenarios_path`, `channel_dir`, `library_slug`, and `message_file` (with an explicit allowlist ONLY for `<repo>/tests/fixtures/` for synthetic lab HL7 files).
  - Restrict MLLP `host` in `run_test_scenario` to an allowlist (default `{"127.0.0.1", "localhost", "::1"}` plus optional per-profile `allowed_test_hosts` in `config/environments.yaml`).

---

### P2-03 (`MC-027`) — Multi-Channel `deploy_channels` / `undeploy_channels` Broken Against Real OIE/Mirth

- **Locations:**
  - `src/mirthcraft/client/mirth_api.py:357-385`
  - `tests/test_lifecycle.py:24-57`
- **Evidence from OIE 4.7.0 (`EngineServletInterface.java:63-99`, `SwaggerExamplesServlet.java:288,1024-1029`):**
  - `POST /api/channels/_deploy` and `POST /api/channels/_undeploy` accept `Set<String> channelIds` deserialized by XStream / `ObjectJSONSerializer`.
  - In OIE/Mirth, `Set<String>` expects XML `<set><string>id1</string><string>id2</string></set>` (or XStream JSON `{"set": {"string": ["id1", "id2"]}}`).
- **What is broken today:**
  - `mirth_api.py:366, 381` sends `content=json.dumps(channel_ids)` — a bare JSON array `["id1", "id2"]` — with `Content-Type: application/json`, which fails `ObjectJSONSerializer` / XStream deserialization on real OIE/Mirth!
  - `tests/test_lifecycle.py` only tested a 1-channel list `["abc"]`, which took the `len(channel_ids) == 1` branch and never exercised `_deploy` / `_undeploy` bulk endpoints.
- **Required fix:**
  - Build `<set><string>...</string></set>` via `lxml` and send with `Content-Type: application/xml` (matching Mirth's XStream `guid_set_xml` contract).
  - Add unit tests in `tests/test_lifecycle.py` for multi-channel `deploy_channels(["a", "b"])` and `undeploy_channels(["a", "b"])` verifying the XML payload.

---

### P2-04 (`MC-027`) — `push_code_template` Corrupts Multi-Template Libraries, Sends Wrong Root XML, and Lacks Pull Support; `list_code_templates` Still Double-Wraps

- **Locations:**
  - `src/mirthcraft/tools/authoring.py:256-419` (`_patch_template_code`, `push_code_template`)
  - `src/mirthcraft/client/mirth_api.py:259-275` (`list_code_templates`)
  - `src/mirthcraft/tools/workspace.py` (no code template pull)
- **Evidence from OIE 4.7.0 (`CodeTemplateServletInterface.java:64-195`, `BasicCodeTemplateProperties.java`):**
  - `PUT /api/codeTemplates/{codeTemplateId}` expects a single `<codeTemplate>` XML root, NOT `<codeTemplateLibrary>`.
  - `GET /api/codeTemplateLibraries?includeCodeTemplates=true` returns `{"list": {"codeTemplateLibrary": [{"codeTemplates": {"codeTemplate": [...]}}]}}`.
- **Defects found:**
  1. **Still-broken Phase 1 `list_code_templates` (`mirth_api.py:269-274`):** When `library["codeTemplates"]` is `{"codeTemplate": [...]}`, line 272 creates `wrapped = {"codeTemplate": {"codeTemplate": [...]}}`! `_normalize_list` then sees a dict without a list directly under `wrapped["codeTemplate"]`... wait: `wrapped["codeTemplate"]` is a `dict` (`{"codeTemplate": [...]}`), so `_normalize_list` returns `[library["codeTemplates"]]` — a 1-element list wrapping `"codeTemplate"` instead of the actual templates! Consequently `discovery.get_channel_topology` (`discovery.py:93-95`) still sees `tmpl.get("name") == None` and extracts **zero** code template names from real OIE responses. Fix: `_normalize_list(library.get("codeTemplates"), "codeTemplate")`.
  2. **`_patch_template_code` (`authoring.py:256-280`) breaks multi-template libraries:** It uses `root.find(".//codeTemplate")` (always picking the **first** `<codeTemplate>` in the library regardless of `template_id`!) and returns `etree.tostring(root)` — sending `<codeTemplateLibrary>` instead of the selected `<codeTemplate>` element to `PUT /api/codeTemplates/{template_id}`!
  3. **No pull path for code templates:** `pull_channels` does not pull code templates into `workspace/code_templates/` yet, so `push_code_template` relies on manually constructed directories.
- **Required fix:**
  - Fix `list_code_templates` normalization and add a real XStream payload test.
  - Add code-template decompilation (either via `pull_channels` or dedicated `pull_code_templates`) matching `SPEC.md §7` (`workspace/code_templates/<library_slug>/.mirth_base.xml`, `library.meta.json`, `<template_slug>.js`).
  - In `_patch_template_code`, locate the specific `<codeTemplate>` whose `<id>` matches `template_id`, patch its `<properties>/<code>` (or `<code>`) node, and serialize **only that `<codeTemplate>` element** (`etree.tostring(target_template, ...)`). Also add a `create`/`exists` check or clear handling for single-template vs library base XML.

---

### P2-05 (`MC-028`) — `WorkspaceLinter` Stale Convenience `.js` Trap + Comment/String Brace False Positives

- **Locations:**
  - `src/mirthcraft/core/linter.py:92-122, 163, 246-263`
  - `src/mirthcraft/core/xml_engine.py:376`
- **Defects found:**
  1. **Stale convenience `.js` trap:** `XmlEngine` writes authoritative step files (`scripts/source_transformer/01_*.js`) AND concatenated convenience files (`scripts/source_transformer.js`, `scripts/destinations/01_.../transformer.js`). `WorkspaceLinter.lint_channel_dir` runs `channel_dir.rglob("*.js")`, linting **both**. If an engineer/AI fixes an error in `01_step.js`, `push_channel` stays **blocked** because the stale `source_transformer.js` still fails lint; conversely, if someone edits `source_transformer.js`, lint passes while `compile_channel` silently ignores the edit! Exclude convenience `.js` views from `WorkspaceLinter` (or stop generating them by default).
  2. **Brace/paren heuristic false positives (`linter.py:247-263`):** `text.count("{") != text.count("}")` and `text.count("(") != text.count(")")` run on raw unstripped `text` (including comments, string literals, and regexes!). Valid Rhino JS such as `// 1) validate PID`, `logger.info('ok :)')`, or `var open = '{';` fails with **error** severity and **blocks `push_channel`**. Strip comments, quoted strings, and regex literals before counting (or report heuristic mismatches as `warning` until `MC-025` tree-sitter lands).
  3. **`is_transformer` misses per-step paths (`linter.py:163`):** Checks `"transformer" in path.name or "/transformer/" in posix`, which **misses** `source_transformer/01_set_type.js` and `response_transformer/01_resp.js`! Check `path.parent.name in {"source_transformer", "transformer", "response_transformer"}`.
  4. **Early return skips `code_templates/` (`linter.py:93-94`):** `if not channels_root.is_dir(): return ...` exits before scanning `workspace/code_templates/`.

---

### P2-06 (`MC-027`) — MLLP `sock.recv(8192)` Single-Read Truncation & Shared `MirthClient` Lifespan / Login Lock

- **Locations:**
  - `src/mirthcraft/core/mllp.py:55`
  - `src/mirthcraft/server.py:32-57`
  - `src/mirthcraft/client/mirth_api.py:107-109, 146-156`
- **Defects found:**
  1. **`sock.recv(8192)` single-read bug (`mllp.py:55`):** `recv()` returns as soon as any chunk arrives, which can truncate an MLLP ACK frame before `FS + CR` (`\x1c\x0d`) under network segmentation or larger HL7 ACKs. Loop `recv()` until `\x1c\x0d` is received, peer closes, or `ack_timeout_seconds` expires (with a max payload size cap).
  2. **Shared `MirthClient` never closed (`server.py:44-57`):** `shared_client` is lazily created in `_get_client()`, but `create_mcp_server()` passes no `lifespan` hook to `MCPServer`, so `shared_client.aclose()` (and `POST /api/users/_logout`) is **never called** on server shutdown. Also `MirthClient` itself lacks an internal `asyncio.Lock` around `_ensure_session` / `_should_relogin` re-login, so concurrent MCP tool calls can race `POST /api/users/_login`.

---

## 3. High / P1 Findings

### P2-07 (`MC-029`) — Missing `diff_channel` Tool from Phase 2 Surface

- **Locations:** `docs/SPEC.md:76`, `src/mirthcraft/config.py:58`, `src/mirthcraft/server.py`, `src/mirthcraft/cli.py`, `docs/BACKLOG.md`
- **Issue:** `diff_channel` is specified in `SPEC.md §6` (Phase 2) and already listed in `TOOL_POLICY` (`config.py:58`), yet is omitted from `REGISTERED_TOOLS`, `server.py`, `cli.py`, and `BACKLOG.md`. Implement `diff_channel` (comparing compiled local XML/scripts vs live server XML or `.mirth_base.xml`) before declaring Phase 2 complete.

---

### P2-08 (`MC-028`) — `xml_engine.py` Edge Cases (Empty `<script/>`, Stale Files, Non-Editable Sections)

- **Locations:** `src/mirthcraft/core/xml_engine.py:98-111, 323-377, 406`
- **Issues found:**
  1. **Empty `<script/>` misclassified (`xml_engine.py:406`):** `if script_node is not None and script_node.text is not None:` turns an empty `<script/>` inside a `JavaScriptStep` or `JavaScriptRule` (where `lxml` sets `script_node.text = None`) into `kind="structured"` `.json` instead of an editable empty `.js` file! Check `if script_node is not None:` (and treat `None` as `""`).
  2. **Stale directories/files on re-pull:** `decompile_channel` creates `destinations/0N_*` and `<section>/NN_*` without pruning old destination/step files when a channel is re-pulled after removing or reordering destinations/steps. Prune `scripts/destinations` and step subdirs before writing (preserving `tests/scenarios.yaml`).
  3. **Read-only scope clarity:** `compile_channel` only patches `SCRIPT_TAGS` and `kind="javascript"` filter/transformer/responseTransformer steps — edits to `connector.json`, `channel.meta.json`, `<properties><script>` (JS Reader/Writer), `<batchScript>`, or structured steps (`MapperStep`, `RuleBuilderRule`) are ignored without warning. Either surface a clear diff/warning or track Phase 2/3 support explicitly.

---

### P2-09 (`MC-026`, `MC-029`) — Config, Error Handling, Smoke & Test Hygiene Bugs

- **Locations:**
  - `src/mirthcraft/config.py:133, 221-222`
  - `src/mirthcraft/server.py:105`
  - `src/mirthcraft/tools/authoring.py:174, 235-238, 445`
  - `src/mirthcraft/tools/lifecycle.py:56-58, 97`
  - `scripts/smoke_oielab.py:50-52`
  - `tests/test_config_security.py`, `tests/test_server_policy_registration.py`, `tests/test_linter.py`
- **Issues found:**
  1. **`config.py:133` kwarg vs `.env` precedence:** `target_explicit = "MIRTHCRAFT_TARGET" in os.environ` fails if `.env` sets `MIRTHCRAFT_ENV=dev` and Python calls `Settings(target="prod")` without setting the env var — `_env_matches_target` silently overwrites `self.target` with `"dev"`! Check `"target" in self.model_fields_set` (or check `os.environ`) properly.
  2. **`config.py:221-222` global env mutation:** `os.environ.setdefault("MIRTHCRAFT_PASSWORD_FILE", ...)` leaks across `Settings` instances in the same process. Pass `password_file` via `EnvironmentProfile` / `MirthClient`.
  3. **`server.py:105` copy-paste bug:** `"policy_allowed_tools": registered_tools_for_policy(profile.policy)` calls `registered_tools_for_policy` instead of `allowed_tools` (compare with `cli.py:185`).
  4. **`authoring.py:174`:** `prepare_channel_push(..., dry_run=False)` sets `action="dry_run"` while `dry_run=False` (confusing intermediate status).
  5. **Uncaught `MirthApiError` in Phase 2 tools (`SPEC.md §9`):** `authoring.py:235-238, 445` and `lifecycle.py:56-58, 97` let `MirthApiError` raise raw exceptions instead of returning structured `PushResult` / `LifecycleResult` error objects.
  6. **`mypy src tests` fails (7 errors):** `Settings(_env_file=None)` raises `[call-arg]` in `test_config_security.py` (3x), `test_server_policy_registration.py` (3x), and `test_linter.py` (1x). Note `ci.yml:26` and `Makefile:13` only check `mypy src/mirthcraft`, so test typing errors slipped through.
  7. **`scripts/smoke_oielab.py:50-52`:** Catches **all** `Exception` and exits `0` (`SKIP`), masking real auth or JSON-parsing bugs when `oielab` IS reachable. Only `SKIP` on `httpx.ConnectError` / `httpx.TimeoutException` (or add `--strict`).
  8. **Remaining test coverage gaps:** No tests yet for multi-channel `deploy_channels`/`undeploy_channels` XML body, `list_code_templates` real XStream payload, `mirthcraft push --apply` PROD rejection, `run_test_scenario` path traversal / host allowlist rejection, `tools/discovery.py` end-to-end, `MirthClient` 401 retry + XML fallback, `Redactor.redact_xml`, `TopologyBuilder` Channel Writer edges, or MCP resources (`mirthcraft://...`).

---

### P2-10 (`MC-029`) — Documentation & Config Drift

- `docs/SPEC.md:62, 66-76`: Line 62 still says *"Redaction is mandatory and non-disableable on `PROD`"* (stale compared to `SPEC.md:137` and `ADR-0007 #5` mandating redaction on ALL profiles); line 66 still reads *"Phase 1 (MVP — in progress)"* while mixing Phase 2 tools into the Phase 1 paragraph.
- `config/environments.yaml:45-53` (`mirth_oss`): Set `password_file_env: MIRTHCRAFT_MIRTH_PASSWORD_FILE` explicitly so it doesn't default to `MIRTHCRAFT_PASSWORD_FILE`.
- `src/mirthcraft/config.py:14`: Comment still says `Phase 1 MCP server`.

---

## 4. Open Questions — Locked (ADR-0008)

Composer (Cursor) accepted the recommended options on 2026-12-05; see [ADR-0008](../adr/0008-phase2-audit-decisions.md).

1. **`diff_channel`:** **Yes** — implement under `MC-029` before Phase 3.
2. **Convenience `.js`:** **Stop generating** concatenated views by default (`steps.json` + `NN_*.js` only).
3. **Default `dry_run`:** **Standardize all mutating tools on `dry_run=True`** (including deploy/control).
4. **Code template pull:** **Separate `pull_code_templates` tool** (not folded into `pull_channels`).
5. **`MC-025`:** **Defer post-Phase 3**; `MC-028` ships comment/string-aware brace heuristics first.

---

## 5. Recommended Execution Order for Cursor

1. **`MC-026` (P0 Security):** Gate `mirthcraft push --apply` by policy + audit log + PROD password isolation + `MirthClient` `DEV`-only write guard; enforce workspace path containment and MLLP host allowlist in `testing.py` and `authoring.py`.
2. **`MC-027` (P0 OIE API & Runtime):** Fix multi-channel `_deploy`/`_undeploy` XML `<set><string>...</string></set>`, fix `list_code_templates` XStream unwrapping, add code-template pull + single-`<codeTemplate>` patching in `push_code_template`, loop `mllp.sock.recv()` until `\x1c\x0d`, wire `MCPServer` lifespan + `MirthClient` login lock.
3. **`MC-028` (P0 Linter & XML Engine):** Exclude convenience `.js` files from lint (or drop them), make brace/paren balancing comment/string-aware, fix `is_transformer` path match + `code_templates/` early return, fix empty `<script/>` extraction & stale destination/step cleanup in `xml_engine.py`.
4. **`MC-029` (P1 Surface, Schemas, Tests & Docs):** Implement `diff_channel`, return structured error models on `MirthApiError` in Phase 2 tools, fix `config.py:133` / `server.py:105` / `smoke_oielab.py` / `mypy src tests` (7 errors), expand unit tests, and align `SPEC.md` + `environments.yaml`.
5. **Live `oielab` Phase 2 E2E check:** Pull → lint → diff → dry-run push → MLLP `run_test_scenario` against running `oielab`, then decide on `MC-025` and open Phase 3 (`MC-030`+).

---
Updated: 2026-12-05T16:30:00Z  
AI: Composer (Cursor)  
Change: Locked §4 open questions via ADR-0008 (recommended options).
