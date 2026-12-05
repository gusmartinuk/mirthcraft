# Phase 1 End-to-End Peer Review & Audit Feedback

- **Reviewer:** `Antigravity`
- **Target audience:** `Composer (Cursor)` (implementer) and Gus (project owner)
- **UTC timestamp:** `2026-12-05T15:56:31Z`
- **Scope:** Full Phase 1 source tree (`src/mirthcraft/`), tests (`tests/`), configs (`config/`), Docker/build setup (`Dockerfile`, `docker-compose.yml`, `Makefile`, `pyproject.toml`), and governance/planning docs (`docs/`, `AGENTS.md`, `README.md`, `.cursor/rules/`), cross-checked against sibling OIE 4.7.0 sources (`../OpenIntegration/src/engine/` and `../OpenIntegration/samples/channels/oielab-hl7-adt-mllp.xml`).

---

## 1. Executive Verdict

**Verdict: Phase 1 is NOT ready to close, and Phase 2 (`MC-020`+) must NOT start until the P0/P1 findings below are resolved.**

While `MC-001`–`MC-008` gave MirthCraft a clean initial scaffold and modular layout, cross-checking the implementation against real OIE 4.7.0 Java servlet/model sources and running strict static checks uncovered **critical PHI redaction bypasses**, **broken XStream REST JSON parsing**, a **path traversal / crash bug in `export_backup`**, **silent security/policy footguns**, and **28 strict `mypy` errors** masked by `Makefile`. In addition, Phase 1 backlog items `MC-009`–`MC-012` and `MC-050` are still `todo`, and no live smoke check has been run against `oielab`.

### Verification Snapshot (observed at `2026-12-05T15:56:31Z`)

| Check | Command | Result |
| --- | --- | --- |
| Unit tests | `pytest -v` | **15 passed** in `0.32s` (offline mocks + synthetic fixtures only) |
| Linter | `ruff check src tests` | **Passed** (0 errors) |
| Type check | `mypy src tests` (`strict = true` in `pyproject.toml`) | **FAILED — 28 errors in 5 files** (masked by `\|\| true` in `Makefile`) |
| CLI info | `mirthcraft info --json` | Runs, but lists unimplemented Phase 2/3 tools as allowed (`18` tools) |
| Git repo | `git status -sb` | **Not initialized** (`fatal: not a git repository`) |
| Live `oielab` smoke | `MC-009` | **Not implemented / not run yet** |

---

## 2. Critical / P0 Findings (Fix Before Closing Phase 1)

### F-01 (`MC-013`) — Critical PHI/PII Redaction Bypass on Real OIE/Mirth `Message` Payloads

- **Locations:**
  - `src/mirthcraft/tools/diagnostics.py:36-61` (`_redact_message`)
  - `src/mirthcraft/core/redactor.py:87-100` (`redact_json`)
- **Evidence from OIE 4.7.0 source (`../OpenIntegration/src/engine/`):**
  - `ObjectJSONSerializer.java` serializes objects via `ObjectXMLSerializer -> JsonXmlUtil.xmlToJson`.
  - `GET /api/channels/{channelId}/messages/{messageId}` (`MessageServletInterface.java:113-125`) returns a `Message` wrapped under `{"message": {...}}` (`@XStreamAlias("message")` on `Message.java:25`).
  - `Message.connectorMessages` is a `Map<Integer, ConnectorMessage>` (`Message.java:37`), which XStream + `JsonXmlUtil` serializes as:
    `{"connectorMessages": {"entry": {"int": 0, "connectorMessage": {...}}}}` (when there is 1 entry) or `{"connectorMessages": {"entry": [{"int": 0, "connectorMessage": {...}}, ...]}}` (when there are multiple).
  - `ConnectorMessage.java:30-45` uses these exact field names:
    - Message content (`MessageContent` with `content` and `dataType`): `raw`, `processedRaw`, `transformed`, `encoded`, `sent`, `response`, `responseTransformed`, `processedResponse`.
    - Map content (`MapContent`): `sourceMapContent`, `connectorMapContent`, `channelMapContent`, `responseMapContent`, `metaDataMap`.
    - Error content (`ErrorContent`): `processingErrorContent`, `postProcessorErrorContent`, `responseErrorContent`.
    - Attachments: `attachments` on `Message`.
- **What is broken today:**
  1. `_redact_message` in `diagnostics.py:39-60` only checks top-level keys `("raw", "processed", "transformed", "encoded", "sent", "response", "error")` and top-level `"connectorMessages"`.
  2. On `get_message_trace`, the entire payload is nested inside `"message": {...}`, so `_redact_message` misses **all** content fields at the top level.
  3. On `connectorMessages`, OIE uses `"entry"` (a `dict` or `list` of `{"int": ..., "connectorMessage": ...}`). When `"entry"` is a `list`, `isinstance(v, dict)` is `False`; when `"entry"` is a `dict`, `"connectorMessage"` sits one level deeper. Neither is traversed by `_redact_message`.
  4. Real OIE field names `processedRaw`, `responseTransformed`, `processedResponse`, `processingErrorContent`, `postProcessorErrorContent`, `responseErrorContent`, `sourceMapContent`, `connectorMapContent`, `channelMapContent`, `responseMapContent`, `metaDataMap`, and `attachments` are not matched at all.
  5. Unmatched strings fall through to `redactor.redact_json(cloned)` (`diagnostics.py:61`), which only runs `redact_text` (email and dashed-SSN regexes). All HL7 `PID` fields (`PID-3` MRN, `PID-5` patient name, `PID-7` DOB, `PID-11` address, `PID-13` phone) and XML PHI leak **completely unredacted**!
- **Required fix:**
  - Refactor `_redact_message` to recursively walk arbitrary nested `dict`/`list` structures (regardless of `"message"`, `"entry"`, or `"connectorMessage"` XStream wrappers).
  - Redact all `ConnectorMessage` content containers (`raw`, `processedRaw`, `transformed`, `encoded`, `sent`, `response`, `responseTransformed`, `processedResponse`), error containers (`error`, `processingErrorContent`, `postProcessorErrorContent`, `responseErrorContent`), map containers (`*MapContent`, `metaDataMap`), and `attachments` (pass `dataType` to `redact_message_content(..., content_type=...)` when available).
  - Defense in depth: in `Redactor.redact_json`, detect HL7/XML payloads inside arbitrary string values (e.g., strings starting with `MSH|`, `\x0bMSH|`, `FHS|`, `BHS|`, or `<` when well-formed XML) instead of only running 2 regexes.
  - Add regression tests using real OIE XStream JSON/XML `Message` payloads (single connector `entry` dict AND multi-connector `entry` list).

---

### F-02 (`MC-013`) — Additional Redactor, XML Parser, and Audit-Log Safety Gaps

- **Locations:**
  - `src/mirthcraft/core/redactor.py:60-79` (`redact_hl7`)
  - `src/mirthcraft/core/redactor.py:102-122` (`redact_xml`, `redact_message_content`)
  - `src/mirthcraft/core/redactor.py:148-160` (`_redact_xml_element`)
  - `config/redaction_rules.yaml:4-27`
  - `src/mirthcraft/server.py:68-75` and `src/mirthcraft/core/audit.py:19-43`
  - Also XML parsing in `src/mirthcraft/client/mirth_api.py:218`, `src/mirthcraft/core/xml_engine.py:53`, `src/mirthcraft/core/topology.py:40,62,108`
- **Defects found:**
  1. `redact_hl7` only replaces configured segments (`PID`, `NK1`, `GT1`, `IN1`) and never runs `self.redact_text()` over other segments (`OBX`, `NTE`, `PV1`, `AL1`, `Z*`) — emails or SSNs in free-text `OBX`/`NTE` leak. Also hardcodes `|` as the field separator instead of reading `MSH[3]` (`MSH-1`).
  2. `redact_message_content` only checks `stripped.startswith("MSH|")`. Messages framed with MLLP `\x0b` (`VT`) or HL7 batch headers (`FHS|`, `BHS|`) miss HL7 redaction.
  3. `_redact_xml_element` never redacts `elem.tail`. Additionally, if a sensitive tag contains nested child elements (e.g. `<patientName><first>John</first><last>Doe</last></patientName>`), `elem.text` is only whitespace/empty, so child elements leak unredacted. Clear/replace subtree text recursively when a parent tag is sensitive.
  4. `etree.fromstring` is called with the default `lxml` parser across `redactor.py`, `mirth_api.py`, `xml_engine.py`, and `topology.py`. Configure a shared hardened parser (`etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)`) to block XXE/SSRF and XML bombs.
  5. `config/redaction_rules.yaml` omits `PID-2` (external patient ID), `PID-4` (alternate ID), `PID-6` (mother's maiden name), `PID-9` (patient alias), `NK1-4` (next-of-kin address), `GT1-12` (guarantor SSN), and `MRG` (merge patient identifiers).
  6. `server.py:68-75` logs `detail=str(exc)` and `params_summary=params` directly to `AuditLogger` without passing them through `Redactor` (`httpx` / Mirth exceptions can embed payloads or URLs/credentials). Run audit strings/params through `Redactor` before writing `audit.jsonl`.

---

### F-03 (`MC-014`) — Real OIE / Mirth REST API & XStream Payload Mismatches

- **Locations:**
  - `src/mirthcraft/client/mirth_api.py` (`login`, `request`, `get_server_about`, `get_server_status`, `get_channel_statuses`, `get_channel_statistics`, `get_message`, `list_code_templates`, `get_configuration_map`, `_as_json`)
  - `src/mirthcraft/client/endpoints.py`
  - `src/mirthcraft/tools/discovery.py`
  - `src/mirthcraft/core/redactor.py:124-140` (`mask_config_map`)
  - `src/mirthcraft/server.py:41-43, 108-214`
- **Verified against OIE 4.7.0 Java servlets (`../OpenIntegration/src/engine/server/src/main/java/com/mirth/connect/...`):**
  1. **`get_channel_statuses` (`mirth_api.py:151-156`) always returns `[]`:** It calls `_normalize_list(data, "channelStatus")`, whereas `DashboardStatus.java:30` uses `@XStreamAlias("dashboardStatus")`. As a result, `list_channels()` (`discovery.py:33-50`) always reports `state: None`! Also consider `includeUndeployed=true` (or documenting `UNDEPLOYED` vs deployed channels) in `GET /api/channels/statuses`.
  2. **`get_config_map_keys` (`discovery.py:75-83`) & `mask_config_map` (`redactor.py:124-140`) fail on real XStream map format:** `GET /api/server/configurationMap` (`ConfigurationServletInterface.java:297`) returns `Map<String, ConfigurationProperty>`. XStream serializes Java maps as `{"map": {"entry": [{"string": "MY_KEY", "com.mirth.connect.util.ConfigurationProperty": {"value": "...", "comment": "..."}}]}}` (or a single `dict` when 1 entry, or empty when 0 entries). Current code passes `raw["map"]` directly, so `mask_config_map` sees `"entry"` as the sole key! Also mask/redact `comment` if the key is sensitive or `comment` contains secrets/regex matches.
  3. **`list_code_templates` (`mirth_api.py:195-200`) & `get_channel_topology` (`discovery.py:66-71`) extract zero template names:** `GET /api/codeTemplateLibraries` (`CodeTemplateServletInterface.java:65-67`) defaults `includeCodeTemplates` to `false`, so no templates are returned unless `params={"includeCodeTemplates": "true"}` is sent. Even when included, XStream serializes `List<CodeTemplate> codeTemplates` (`CodeTemplateLibrary.java:45`) as `{"codeTemplate": [...]}` (or single dict), so `for tmpl in library.get("codeTemplates"):` iterates over the `"codeTemplate"` string key and skips all templates! Also `library.get("codeTemplates") or library.get("codeTemplate")` fails when `"codeTemplates"` is an empty dict `{}` or `None` vs non-empty dict.
  4. **`get_server_about` & `get_server_status` (`mirth_api.py:130-136`):**
     - `GET /api/server/about` returns `Map<String, Object>` (XStream `<map><entry>` structure — needs map normalization).
     - `GET /api/server/status` returns `int` (`ConfigurationServletInterface.java:96`), which serializes as `{"int": 0}` or `<int>0</int>` -> `"0"` string in `_element_to_plain`, violating the `dict[str, Any]` return contract. Wrap non-dict scalar responses (e.g., `{"status_code": ...}`) and map numeric OIE status codes (`0` = running).
  5. **`get_channel_statistics` (`mirth_api.py:158-164`):** `ChannelStatistics` (`@XStreamAlias("channelStatistics")`) arrives wrapped as `{"channelStatistics": {...}}`; unwrap consistently.
  6. **`get_message` (`mirth_api.py:186-193`):** Passes `params={"includeContent": "true"}`, which is not a parameter of `GET /api/channels/{channelId}/messages/{messageId}` (`MessageServletInterface.java:122-125`). Remove the bogus query parameter.
  7. **`_as_json` (`mirth_api.py:211-220`):** Empty responses (`204 No Content` / empty `200`) or `text/plain` responses crash `response.json()`. Handle empty bodies and non-JSON/XML `text/plain` safely.
  8. **Path parameter escaping (`endpoints.py:24-37`):** `channel_path`, `messages_path`, etc. use raw `.format(...)` without `urllib.parse.quote(..., safe="")`. Malicious or unusual IDs could traverse API paths.
  9. **Session leak on every tool call (`server.py:41-43, 108-214`, `mirth_api.py:58-83`):** Every single MCP tool call instantiates a brand-new `MirthClient`, calls `POST /api/users/_login`, runs 1–N requests, and closes the HTTP transport **without calling `POST /api/users/_logout`**. OIE creates a 72-hour `HttpSession` + `UserSessionCache` entry + ServerEvent login audit record on every call (`UserServlet.java:98-141`). Reuse a shared session via `MCPServer` lifespan (with an `asyncio.Lock` around login/re-login) and attempt `POST /api/users/_logout` on shutdown.
  10. **Blind retry on RBAC `403` (`mirth_api.py:111-121`):** Retries login on all `401` and `403` responses. In OIE with RBAC enabled (like `oielab`), missing permissions return `HTTP 403` (e.g. `Missing permission: ...`), causing an unnecessary re-login + duplicate forbidden request. Only retry on `401` (or `403` when the body indicates CSRF/session failure, not RBAC permission denial).
  11. **Missing `SYSTEM_INFO` wiring (`endpoints.py:21`, `discovery.py:12-30`):** `ApiPaths.SYSTEM_INFO` (`/api/system/info`) is defined but never called; `get_server_info` also omits `/api/system/stats` and deployed/running channel counts promised in `spec1.md §6.1`.

---

### F-04 (`MC-015`) — Path Traversal & Crash Bug in `export_backup`

- **Location:** `src/mirthcraft/tools/workspace.py:69-72`
- **Code:**
  ```python
  name = str(channel.get("name") or channel_id)
  xml = await client.get_channel_xml(channel_id)
  path = channels_dir / f"{name}-{channel_id}.xml"
  path.write_text(xml, encoding="utf-8")
  ```
- **Risk:**
  - Any Mirth channel name containing `/` (very common, e.g. `"Inbound / ADT A01"`) causes `FileNotFoundError` because the subdirectory doesn't exist.
  - A crafted channel `name` or `channel_id` containing `../` (or an OS-unsafe filename) allows writing outside `backup_root`.
- **Required fix:** Sanitize/slugify both `name` and `channel_id` via `slugify(...)` (or strict allowlist `[a-zA-Z0-9_-]`) and assert `path.resolve().is_relative_to(channels_dir.resolve())` before writing.

---

### F-05 (`MC-015`) — Security & Configuration Footguns

- **Locations:**
  - `src/mirthcraft/config.py:67-68, 91-92, 130-152`
  - `src/mirthcraft/server.py:38, 42, 93`
  - `src/mirthcraft/cli.py:35-43`
  - `.env.example:2, 8`
  - `docker/Dockerfile:7` and `docker-compose.yml:13-16`
  - `docs/lab/OIELAB.md:37`
- **Issues found:**
  1. **`MIRTHCRAFT_ENV` is dead and dangerously misleading:** `Settings.env` is populated from `.env.example`, `Dockerfile`, and `docker-compose.yml`, yet `resolve_active_profile()` only reads `settings.target` (default `"dev"`). An operator running `MIRTHCRAFT_ENV=prod mirthcraft serve` silently starts in **`DEV` policy** with all write tools enabled! Either remove `MIRTHCRAFT_ENV` completely or make `Settings.env` resolve/validate against `target` and **fail closed** if they conflict.
  2. **Credential cross-contamination into `PROD` (`config.py:68`):** `EnvironmentProfile.resolve_password()` does `os.environ.get(self.password_env) or os.environ.get("MIRTHCRAFT_PASSWORD")`. Since `Settings` loads `.env` (`MIRTHCRAFT_PASSWORD=...` for DEV) or operators export `MIRTHCRAFT_PASSWORD`, `target=prod` (`password_env: MIRTHCRAFT_PROD_PASSWORD`) silently falls back to the DEV password instead of failing fast — and `server.py:42` also passes `settings.password` regardless of target. Only fall back to `MIRTHCRAFT_PASSWORD` when `self.password_env == "MIRTHCRAFT_PASSWORD"` (or explicitly disallow fallback on `PROD`).
  3. **TLS verification bypass on `PROD` (`docker-compose.yml:16`, `config.py:147-148`):** `docker-compose.yml` sets `MIRTHCRAFT_VERIFY_SSL: ${MIRTHCRAFT_VERIFY_SSL:-false}`, overriding `prod`'s `verify_ssl: true`. Worse, `resolve_active_profile()` allows disabling TLS verification even when `profile.policy == PolicyProfile.PROD`. Enforce `verify_ssl=True` (fail startup if overridden to `false`) on `PolicyProfile.PROD`, and remove `MIRTHCRAFT_VERIFY_SSL:-false` from `docker-compose.yml` (let `environments.yaml` decide unless explicitly set).
  4. **IDE launch crashes when CWD != repo root (`server.py:38, 93`):** `Path("config/redaction_rules.yaml")` and `Path("config/coding_standards.yaml")` are CWD-relative. Launching via Cursor `mcp.json` (`docs/agents/CURSOR.md:31-44`, where IDE CWD is `/` or another project) throws `FileNotFoundError` immediately on server boot! Resolve `redaction_rules.yaml` and `coding_standards.yaml` relative to `settings.config.resolve().parent` (with optional settings overrides and packaged fallback).
  5. **Broken `.env` password snippet in `docs/lab/OIELAB.md:37`:** Docs suggest putting `MIRTHCRAFT_PASSWORD="$(cat ../OpenIntegration/secrets/admin_password)"` in `.env`. `pydantic-settings` reads `.env` literally (no shell command substitution), sending `$(cat ...)` as the password! Add `password_file` / `MIRTHCRAFT_PASSWORD_FILE` support (`MC-050`) and update `OIELAB.md`.
  6. **Misleading `allowed_tools` output (`cli.py:42`, `server.py:86`):** `mirthcraft info` and `mirthcraft://env/active-profile` dump all 18 entries in `TOOL_POLICY` for `DEV` (including 8 unimplemented Phase 2/3 tools like `push_channel`, `deploy_channels`). Separate `policy_allowed_tools` from `registered_tools` (the tools actually wired in `server.py`).

---

## 3. High / P1 Code & Structural Findings

### F-06 (`MC-016`) — `xml_engine.py` Bugs & Phase 2 Patch-Compile Gaps

- **Locations:** `src/mirthcraft/core/xml_engine.py`, `tests/fixtures/sample_channel.xml`
- **Defects found:**
  1. **Lossy script flattening (`_extract_scripts`, lines 192-200):** Concatenates every `<script>`/`<code>` inside `<filter>`, `<transformer>`, and `<responseTransformer>` with `"\n\n".join(scripts)`. Real Mirth channels have multiple ordered steps (`JavaScriptStep`, `MapperStep`, `MessageBuilderStep`, `RuleBuilderRule`, `ExternalScriptRule`, disabled `<enabled>false</enabled>` steps), plus `<properties><script>` (JavaScript Reader/Writer) and `<batchProperties><batchScript>`. Flattening erases step boundaries and makes deterministic Phase 2 patch-compile (`MC-020`) impossible. Decide and document a lossless disk representation (e.g., per-step files or deterministic `@mirthcraft-step` markers) before implementing `MC-020`.
  2. **Slug collision & stale files (`decompile_channel`, lines 69-70, 99-108):** Two channels whose names normalize to the same slug (e.g., `"ADT Inbound"` and `"ADT: Inbound"`) overwrite each other silently in `workspace/channels/<slug>/`. Re-pulling a channel after removing or reordering a destination also leaves orphaned `scripts/destinations/0N_*` folders on disk.
  3. **Descendant match precedes direct child (`lines 83-88`):** `root.find(f".//{tag}")` runs **before** `_find_child(root, tag)`. Reverse the order so direct `<channel>` children always win.
  4. **Encoding / line-ending normalization (`lines 78, 143-147`):** `.write_text(xml_text, encoding="utf-8")` / `.read_text(...)` silently rewrites `\r\n` line endings. Use `write_bytes` / `read_bytes` on the raw server XML bytes for `.mirth_base.xml`. Also rename or clarify `roundtrip_identical()` — currently it only verifies `.mirth_base.xml` equals input, NOT a true `decompile -> compile` round-trip.
  5. **Incomplete `connector.json` (`lines 160-187`):** Only saves tag *names* (`property_tags`), omits property *values* (host, port, URL, queue settings), and is not generated at all for `sourceConnector`.
  6. **Unrealistic `sample_channel.xml` fixture:** `tests/fixtures/sample_channel.xml` uses non-existent tags/classes: `<transporterName>` (lines 18, 47), `com.mirth.connect.model.filters.JavaScriptFilter` (line 24), `com.mirth.connect.model.transformers.JavaScriptStep` (line 32), and `class="com.mirth.connect.model.ChannelProperties"` (line 71). Real OIE 4.7.0 (`../OpenIntegration/samples/channels/oielab-hl7-adt-mllp.xml` and `JavaScriptRule.java` / `JavaScriptStep.java`) uses `com.mirth.connect.plugins.javascriptrule.JavaScriptRule` and `com.mirth.connect.plugins.javascriptstep.JavaScriptStep`, and has no `<transporterName>`. Complete `MC-010` using an anonymized export from `oielab`.

---

### F-07 (`MC-016`) — `topology.py` & `discovery.py` Bugs

- **Locations:** `src/mirthcraft/core/topology.py`, `src/mirthcraft/tools/discovery.py`
- **Defects found:**
  1. **Cross-destination corruption in Channel Writer detection (`topology.py:73-97`):** `transport` is a direct child of `<connector>`. Therefore `props = transport.getparent()` is actually `<connector>` (not `<properties>`), and `container = props.getparent()` is `<destinationConnectors>` (all destinations!). Iterating `search_root.iter()` over `container` scans **all** sibling destinations, attributing every other destination's `channelId`/`channelName` to the Channel Writer! It also fails to filter out Mirth's sentinel `"none"` (`VmDispatcherProperties.java:34`). Fix: walk ONLY the current `<connector>`'s `<properties>` child (`_find_child(connector, "properties")`) and ignore `"none"` / empty IDs.
  2. **False positives & misses in `CONFIG_MAP_RE` (`topology.py:13-16`):** `\$\{([^}]+)\}` matches Velocity/Mirth runtime tokens (`${message.rawData}`, `${UUID}`, `${SYSDATE}`) and JS template literals, while missing `$cfg('key')` and config variables inside `<properties>` XML tags (like `<host>${cfg_host}</host>` or `<port>`).
  3. **Broken code template matching (`topology.py:17, 56-59`):** `CODE_TEMPLATE_RE` is dead code; `if tmpl in script:` matches substrings arbitrarily (e.g., template `"log"` matches `logger.info(...)`) and breaks when template display names differ from JS function names.
  4. **Missing spec features in `topology.py`:** `spec1.md §5.4` calls for `globalMap` keys, dynamic `router.routeMessage(...)` references, and external endpoints (HTTP URLs, MLLP host:port, JDBC URLs, File/SFTP paths) — none are extracted yet.
  5. **Crash & RBAC fragility in `discovery.py:35, 66`:**
     - `item.get("channel", {}).get("id")` raises `AttributeError` if `"channel": None` is present in JSON.
     - `get_channel_topology` fails completely if `list_code_templates()` returns `403` under a restricted RBAC user instead of degrading gracefully.

---

### F-08 (`MC-017`) — 28 `mypy --strict` Errors Hidden by `Makefile`

- **Locations:** `Makefile:13`, `pyproject.toml:74-78`, and 5 source files
- **Observed errors (`mypy src tests`):**
  - `src/mirthcraft/core/xml_engine.py`: 5 `arg-type` errors (`_local(elem.tag)` receives `str | bytes | bytearray | QName`, expected `str`)
  - `src/mirthcraft/core/topology.py`: 4 `arg-type` errors (same `_local` issue)
  - `src/mirthcraft/client/mirth_api.py`: 5 `no-any-return` errors (`_as_json` returns `Any`), 2 `QName`/`tag` errors at line 249, 1 `arg-type` error at line 250
  - `src/mirthcraft/tools/diagnostics.py`: 1 `no-any-return` error at line 61
  - `src/mirthcraft/server.py`: 10 `no-any-return` errors (`await _run(...)` returns `Any`)
- **Action:** Remove `|| true` from `Makefile:13` (and `docs/agents/CURSOR.md:24`) and fix all 28 errors before wiring GitHub CI (`MC-012`).

---

### F-09 (`MC-018`) — Test Suite Coverage Gaps & Workspace Side Effects

- **Locations:** `tests/`
- **Gaps found:**
  1. **Untested modules:** Zero tests exist for `tools/discovery.py`, `tools/diagnostics.py`, `tools/workspace.py`, `core/audit.py` (`MC-011`), `cli.py`, `config.py` (`resolve_active_profile`, YAML loading, env overrides), and MCP resources (`mirthcraft://...`).
  2. **Untested critical paths in tested modules:**
     - `Redactor`: no tests for `redact_xml`, `redact_message_content`, `redact_text`, `NK1`/`GT1`/`IN1`, XML attributes/nested elements, or malformed XML fallback.
     - `MirthClient`: no tests for XML-to-dict fallback (`_as_json`), single-item vs list XStream normalization, `401` session refresh + retry, `403` non-retry, or `profile.resolve_password()` (tests pass `password="secret"` explicitly).
     - `TopologyBuilder`: no tests for Channel Writer edges, multiple destinations, or code template extraction.
  3. **Test side effects & vacuous assertion (`tests/test_server_policy_registration.py`):**
     - `create_mcp_server(Settings(target="prod"))` creates real `./workspace` and `./audit` directories in the repo root instead of using `tmp_path`.
     - Missing test for `PolicyProfile.TEST` tool registration on `MCPServer`.
     - Asserting `"push_channel" not in names` currently passes vacuously because `push_channel` is not implemented yet; once Phase 2 tools are registered, keep an explicit assertion that `DEV` *does* register them while `PROD`/`TEST` *do not*.

---

### F-10 (`MC-015`) — Docker Packaging Gaps

- **Locations:** `docker/Dockerfile`, `docker-compose.yml`, root directory
- **Issues found:**
  1. **No `.dockerignore`:** `docker compose build` sends `.venv/`, `.env`, `.pytest_cache/`, `.ruff_cache/`, `audit/`, `workspace/`, etc. into the Docker build context.
  2. **Host-to-`oielab` networking in Compose:** `docker-compose.yml` configures `extra_hosts: host.docker.internal:host-gateway`, yet does not map `MIRTHCRAFT_BASE_URL` cleanly for containerized runs against host-loopback `oielab` (`127.0.0.1:18443` inside the container points to the container itself, not the host; Docker Desktop vs Linux Docker Engine behavior needs clear docs).

---

## 4. Project Plan, Governance & Documentation Review (`MC-019`)

1. **Premature Phase 1 Completion Claim vs Exit Criteria:**
   - `docs/ROADMAP.md:7-12` requires: *"Live smoke against sibling oielab documented"* and *"Docs + backlog kept current"*. Currently `MC-009` (`scripts/smoke_oielab.py`), `MC-010` (anonymized oielab fixture), `MC-011` (audit tests), `MC-012` (GitHub CI), and `MC-050` (oielab password wiring) are still `todo`.
2. **Git Repository Not Initialized:**
   - `git status` fails (`not a git repository`). No local commit history exists yet to track peer diffs as assumed by `docs/AI_ORCHESTRATION.md`.
3. **Stale `FastMCP` Terminology Contradicting `ADR-0006`:**
   - `ADR-0006` locks `MCPServer` (`mcp>=2.3.0`), yet stale `FastMCP` references remain in `src/mirthcraft/server.py:1`, `docs/ARCHITECTURE.md:31`, `.cursor/rules/mirthcraft.mdc:17`, `docs/CONTRIBUTING.md:18`, and `docs/adr/0001-python-fastmcp-stack.md` (no superseded note pointing to ADR-0006).
4. **Public-Repo Privacy Leak in `docs/lab/OIELAB.md:3`:**
   - Hardcodes the personal filesystem path `/home/gusmartin/GUSDEV/2026/OpenIntegration`. Replace with `../OpenIntegration` before publishing.
5. **Language Policy Contradiction (`docs/spec1.md`):**
   - `AGENTS.md` Rule #1 states *"English for all committed docs"*, yet `docs/spec1.md` is 287 lines of Turkish inside `docs/`. Decide whether to move it to gitignored `scratch/` or remove it once all normative details are captured in `SPEC.md`.
6. **Normative Details Lost Between `spec1.md` and `SPEC.md`:**
   - `SPEC.md` is concise, but omitted several load-bearing Phase 1/2/3 contracts from `spec1.md`:
     - Strict Pydantic v2 tool input/output & structured error schemas (`spec1.md §9.4`).
     - Workspace layout for Code Templates pulled by `pull_channels` (`spec1.md §6.1`) — needed before Phase 2 `push_code_template`.
     - Exact schema for `connector.json` and multi-step Filter/Transformer scripts (`SPEC.md §7`).
     - `search_error_messages` filter parameters (date range, connector filter) (`spec1.md §6.1`).
     - `export_backup` scope: channels + code templates + global scripts (`spec1.md §6.1`); currently only channels are backed up.
     - `DEV` delete allowlist rules referenced in `SPEC.md §5`.
     - Dual-target read-only comparison design for Phase 3 `prepare_prod_release` (`DEV + PROD (RO)`).
7. **Phase 2 Linter Prep (`config/coding_standards.yaml:23`):**
   - Pattern `https?://(?!localhost|127\.0\.0\.1)[^\s'"]+` will false-positive on XML namespaces (`http://www.w3.org/2001/XMLSchema`, `http://hl7.org/fhir`) and comment URLs. When building `MC-021` (`linter.py`), strip comments and allowlist standard XML/HL7/FHIR namespace URIs.
8. **Empty Placeholder Packages:**
   - `src/mirthcraft/resources/__init__.py` is empty while resources are registered inline in `src/mirthcraft/server.py`. Move resource builders into `resources/` (and keep `prompts/` documented as Phase 3).

---

## 5. Open Questions for Gus & Cursor

Please resolve these design/process questions before Cursor starts Phase 2 (`MC-020`):

1. **Phase 1 Gate:** Do you agree that Cursor should fix all P0/P1 audit items (`MC-013`–`MC-019`) plus remaining Phase 1 tasks (`MC-009`–`MC-012`, `MC-050`) and pass a live `oielab` smoke test **before** starting Phase 2 (`MC-020`)? *(Recommended: Yes.)*
2. **Multi-Step Filter / Transformer Workspace Format (`MC-020`):** Real Mirth channels often contain multiple ordered JavaScript, Mapper, MessageBuilder, or RuleBuilder steps (some disabled). Which on-disk layout should `xml_engine.py` use so patch-compile is lossless?
   - *Option A:* Subdirectory per section (`scripts/source_transformer/01_step_name.js`, `02_mapper.json`, plus `steps.json` preserving class/type/enabled flags).
   - *Option B:* Single `.js` file with deterministic markers (`// @mirthcraft-step id=...`) plus sidecar JSON for non-JS steps.
3. **Code Template Workspace Layout (`pull_channels` / `push_code_template`):** Where should decompiled Code Template libraries live under `workspace/` (e.g., `workspace/code_templates/<library_slug>/.mirth_base.xml`, `library.meta.json`, `<template_slug>.js`)?
4. **Phase 3 `prepare_prod_release` Isolation (`DEV` vs `PROD`):** Because zero-trust locks each MCP server process to one profile, how should `prepare_prod_release` inspect `PROD`?
   - *Option A:* An offline diff comparing local `DEV` workspace against a `PROD` pull/backup directory exported by a separate `PROD`-locked server instance *(strongest zero-trust boundary)*.
   - *Option B:* An optional read-only secondary `PROD` connection configuration inside `prepare_prod_release`.
5. **Redaction Behavior in `DEV`:** Keep `Redactor` strictly non-disableable across **all** environments (`DEV`, `TEST`, `PROD` — current implementation, safest), or allow an explicit opt-in disable flag in `DEV` as mentioned in `spec1.md §5.1`?
6. **Public Repo Hygiene:**
   - Should `docs/spec1.md` (Turkish draft) be moved to gitignored `scratch/` or deleted prior to publishing?
   - Is `https://github.com/gusmartin/mirthcraft` (in `pyproject.toml`) the final public repository URL?
   - Should Cursor run `git init` and create the baseline local commit now?
7. **Tool Response Schemas:** Should Phase 1/2 MCP tools adopt strict Pydantic v2 response and structured error models (per `spec1.md §9.4`), or keep plain dicts for Phase 1 and adopt Pydantic models starting in Phase 2?

---

## 6. Recommended Execution Order for Cursor

1. **`MC-013` (P0):** Fix `_redact_message` XStream traversal + `Redactor` HL7/XML/audit gaps + XXE-safe `XMLParser`.
2. **`MC-014` (P0):** Fix OIE 4.7.0 REST API & XStream JSON parsing (`dashboardStatus`, `configurationMap`, `codeTemplateLibraries`, `about`/`status`, session lifecycle + `/_logout`, `401` vs `403` RBAC handling, `quote` path params).
3. **`MC-015` (P0):** Fix `export_backup` path sanitization, remove/enforce `MIRTHCRAFT_ENV` vs `TARGET`, isolate `PROD` passwords & TLS, fix relative config paths, add `MIRTHCRAFT_PASSWORD_FILE` (`MC-050`), separate `registered_tools` in `info`, add `.dockerignore`.
4. **`MC-017` (P1):** Fix all 28 `mypy --strict` errors and remove `|| true` from `Makefile`.
5. **`MC-018` + `MC-011` (P1):** Add comprehensive unit tests (tools, `AuditLogger`, `cli`, `config`, full `Redactor` paths, XStream parsing, `TEST` policy server registration, `tmp_path` isolation).
6. **`MC-010` + `MC-009` + `MC-050` (P1):** Add anonymized `oielab` channel fixture + live `scripts/smoke_oielab.py` and run against `../OpenIntegration` (`oielab`) to verify every Phase 1 tool against real OIE 4.7.0!
7. **`MC-016` (P1):** Fix `topology.py` Channel Writer scoping & config/template extraction, and fix `xml_engine.py` direct-child precedence, byte preservation, and slug collision handling.
8. **`MC-012` + `MC-019` (P1):** Add GitHub Actions workflow (`ruff`, `mypy`, `pytest`) and update `SPEC.md` / `ARCHITECTURE.md` / `OIELAB.md` / `ADR-0001` / `spec1.md` disposition.
9. After Gus answers Open Questions #2–#4, proceed to **Phase 2 (`MC-020`+)**.

---
Updated: 2026-12-05T15:56:31Z  
AI: Antigravity  
Change: Completed end-to-end Phase 1 code, security, OIE API, test, and documentation audit.
