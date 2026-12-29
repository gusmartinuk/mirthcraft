# Changelog

All notable changes to this project are recorded here.  
Format: UTC timestamp · actor · summary.

## Unreleased

## [0.7.1] - 2026-12-29

### 2026-12-29T14:19:29Z · Antigravity

- **Version:** Patch bump to `0.7.1` so the live PyPI project page reflects current status and links.
- **MC-163 (PyPI README, Package Metadata & Docs Refresh):**
  - Updated `README.md` (replaced stale `mirthcraft==0.5.1` status line with `0.7.1`, added top quick links to Reference Book / Showcase / PyPI / Changelog, added BridgeLink + v0.7.x SSL governance / search / incremental sync highlights, bumped install pin to `0.7.1`).
  - Updated `pyproject.toml` description and `[project.urls]` (`Documentation` -> GitHub Pages Reference Book, plus `Showcase` and `Changelog`).
  - Updated `docs/PYPI.md` (replaced stale `0.3.11` with `0.7.1`), `docs/ROADMAP.md` (completed Phase 9, added Phase 10 `v0.6.0` and Phase 11 `v0.7.x`, added BridgeLink lab), `docs/STATUS.md`, `docs/index.md`, and `docker-compose.yml`.

## [0.7.0] - 2026-12-29

### 2026-12-29T14:12:40Z · Antigravity

- **Version:** Minor bump to `0.7.0` (**40 MCP tools**, **21 guided workflows**, **317 passed**).
- **MC-156 (BridgeLink OSS lab, by Composer/Cursor):** Added `labs/bridgelink` Compose pin
  (`innovarhealthcare/bridgelink:26.9.0`, Derby), host HTTPS `127.0.0.1:20443`,
  sample MLLP `18661`, open MLLP range `6681-6690` (avoids oielab/mirthoss),
  `custom-extensions/` for free ZIPs (Lookup Manager + Version History ship in
  core; commercial plugins not vendored), optional WebAdmin profile on `:20444`,
  profile `bridgelink` + `MIRTHCRAFT_BRIDGELINK_PASSWORD*`, init preset,
  `scripts/smoke_bridgelink.py`, ADR-0015, [docs/lab/BRIDGELINK.md](lab/BRIDGELINK.md).
- **MC-157 (Control Center Pairing & Polling DOM Refresh Fix):** Reconciled `#pairingsContainer` in place by `request_id` (`pairingDrafts` + Enter-to-approve) so the 3-second poll never wipes typing or focus in `Confirm code`; added JSON diff guards for `renderServers`, `renderClients`, `renderLegacy`, `renderActivity`, and `renderIdeSnippet`, resetting caches on lock (`src/mirthcraft/data/control_center.html`, `tests/test_control_center.py`).
- **MC-158 (Incremental Sync, Concurrency, Compact `pull_channels` & Filtered `list_channels`):** Made `pull_channels` revision-aware and concurrent (per-channel failure isolation, compact summary default with full list in `manifest.json`, `verbose=true` opt-in) and added `name_contains`, `state`, `limit`, `offset` filtering/pagination to `list_channels`.
- **MC-159 (Shared Secret Scrubber & `search_workspace`):** Added `src/mirthcraft/core/secrets_scrub.py` scrubbing PEM private keys, XML credential tags (preserving pure `${ConfigMap}` placeholders), `Authorization` headers, Bearer tokens, JS secret literals, inline URL/JDBC creds, and PHI across `search_workspace` and semantic diffs; added read-only `search_workspace` (`src/mirthcraft/core/workspace_search.py`) with scopes (`all`, `channels`, `ssl`, `connectors`, `scripts`, `code_templates`, `global_scripts`, `config_map`), regex, `state`, and `enabled_only`.
- **MC-160 (SSL Certificate Inventory & TLS/Secret Posture Audit):** Added best-effort `MirthClient.get_ssl_certificates()` probing SSL Manager paths (graceful fallback on 403/404/405), `audit_certificates` (`CRITICAL`/`DORMANT`/`ORPHAN`, `local_certificate` vs `trusted_certificate`, `known_aliases`), and `audit_ssl_posture` (expired/expiring certs, deprecated TLS/SSL protocols, weak ciphers, `trustAllCertificates`, `allowExpiredCertificates`, hostname verification disabled, and hardcoded secrets without echoing secret values).
- **MC-161 (Multi-Target Parallel Sweeps & Safe Bulk Certificate Rotation):** Added Hub MCP `_execute_multi_target` (`targets=[...]` / `targets=["*"]`, pin-isolated) on `search_workspace`, `audit_certificates`, `audit_ssl_posture`, and `plan_certificate_rotation`; added DEV-only `apply_certificate_rotation` with in-place XML patching, duplicate-free `<trustedCertificates>` updates, optimistic revision locks, pre/post snapshots, batch manifest under `.history/rotations/`, and `rollback_batch_id` rollback (`src/mirthcraft/core/cert_rotation.py`).
- **MC-162 (Docs, Workflows & Tests):** Added workflows `1G`, `4F`, `4G` (21 total), updated reference book pages (40 tools), regenerated `docs/llms.txt` and `docs/llms-full.txt`, extended policy-gate tests, and added `tests/test_v070_ssl_search_sync.py`.

### 2026-12-10T22:50:00Z · Antigravity

- **MC-155 (Diataxis Reference Book, MkDocs Material Site & `llms.txt`):**
  - Added complete reference chapters under `docs/reference/` covering all **35 MCP tools** (with policy gates, parameter tables, and realistic synthetic JSON outputs), all **18 guided workflows** (`1A`..`4E`), and the CLI, plus `docs/guides/cookbooks.md`.
  - Added `mkdocs.yml`, `[project.optional-dependencies].docs` (`mkdocs-material`), and `.github/workflows/docs.yml` for automatic GitHub Pages publishing (`https://gusmartinuk.github.io/mirthcraft/`).
  - Added `scripts/generate_llms_docs.py` generating `docs/llms.txt` and `docs/llms-full.txt` for AI agents, plus `tests/test_docs_tool_coverage.py` enforcing 100% tool and workflow doc coverage (`make check`: **305 passed**).

## [0.6.0] - 2026-12-10

### 2026-12-10T22:36:30Z · Antigravity

- **Version:** Minor bump to `0.6.0` (tag + GitHub Release -> PyPI Trusted Publish; **302 passed**, **35 MCP tools**, **18 guided workflows**).
- **MC-152 (`synthesize_test_message` Synthetic HL7v2 / FHIR Test Generator):**
  - Added `src/mirthcraft/core/synthetic.py` and read-only MCP tool `synthesize_test_message` generating PHI-free synthetic HL7v2/FHIR test payloads with Modulus-11 valid `999`-range test NHS numbers from redacted PROD/TEST messages (always pre-redacted via `Redactor` so raw PHI can never pass through; preserves Z-segments and field positions) or built-in templates (`hl7_adt_a01`, `hl7_adt_a08`, `hl7_oru_r01`, `hl7_orm_o01`, `fhir_patient`, `fhir_observation`), with optional safe save to `workspace/tests/` (disabled on `PROD`).
- **MC-153 (`analyze_impact` Reverse Dependency & Blast-Radius Analysis):**
  - Added `src/mirthcraft/core/impact.py` and read-only MCP tool `analyze_impact` (`DEV`/`TEST`/`PROD`) reporting transitive downstream/upstream channel chains (Channel Writer + JS `routeMessage*`), Code Template call sites, ConfigMap key references (connectors + JS), and `globalMap` / `globalChannelMap` writers vs readers.
- **MC-154 (Java 17 / OIE 4.7 Migration Linter Profile & 18-Workflow Menu):**
  - Added opt-in `profile="java17_migration"` to `WorkspaceLinter` and `validate_workspace` detecting removed `javax.xml.bind`, `sun.*`/`com.sun.*`, removed Java EE modules, deprecated `importPackage()`, legacy jTDS drivers, and Commons Lang 2.
  - Expanded built-in workflow menu to **18 guided playbooks** (added `1F` Impact Analysis, `2D` Synthetic Replay, `4E` Java 17 / OIE Upgrade Audit).
  - Updated `README.md` and `docs/MCP.md` (**35 MCP tools**); verified with `tests/test_v060_pillars.py` (`make check`: **301 passed**).

## [0.5.4] - 2026-12-10

### 2026-12-10T22:10:00Z · Antigravity

- **Version:** Patch bump to `0.5.4` (tag + GitHub Release -> PyPI Trusted Publish).
- **MC-149 (Unified Workflow & Customizable Prompt System, A + B + C):**
  - Added `src/mirthcraft/core/workflows.py` (`WorkflowStore`, 15 built-in playbooks `1A`..`4D` including Channel/Integration Documentation `1E` and Deep Error Triage `2A`, plus user custom/override persistence in `~/.mirthcraft/workflows.json`, `0600`).
  - Added read-only **`mirthcraft_menu(code=None)`** MCP tool (Lotus 1-2-3 / T-code menu tree + guided Q&A) to Hub MCP and standalone MCP.
  - Registered native **MCP Prompts** (`/mirth-connection-map`, `/mirth-debug-errors`, `/mirth-migrate-channel`, etc.) on the Hub MCP server.
  - Added CSRF-protected `/api/admin/workflows` endpoints and the DOM-only **Prompts & Tasks** workflow builder + custom prompt editor in `src/mirthcraft/data/control_center.html`.
- **MC-150 (Cursor v0.5.3 Audit Hardening + Optimistic Revision Lock):**
  - Expanded `_CONFIG_SECRET_SUBSTRINGS` (`sign`, `hmac`, `webhook`, `salt`, `oauth`, `jwt`, `sas`, `pem`, `pfx`, `jks`, `pgp`, `cipher`, `encrypt`, `ssh`, `dsn`) in `src/mirthcraft/core/connections.py`.
  - Added `_scrub_diff_text()` in `src/mirthcraft/core/revisions.py` to scrub embedded passwords, API keys, Bearer tokens, and inline URL/JDBC credentials from semantic JS/JSON diffs (`compare_channels` / `diff_channel_revisions`).
  - Added optimistic revision locking to `push_channel` in `src/mirthcraft/tools/authoring.py` (refuses overwriting a channel whose server revision changed since pull unless `override=True`).
- **MC-151 (Vault-Encrypted Persistent Session Key & Direct Docker MCP Support):**
  - Persisted the MCP `mc_sess_...` key encrypted inside `~/.mirthcraft/vault.enc` (`src/mirthcraft/core/master_vault.py`, `src/mirthcraft/core/control_center.py`) so VS Code, Cursor, and OpenHands configs survive MirthCraft restarts and upgrades without re-pasting keys (still `423 Locked` when locked; explicit **Rotate** persists a new key).
  - Allowed `Host: host.docker.internal` strictly on Bearer-gated `/mcp` (Admin UI stays loopback-only) and added OpenHands Docker instructions to Control Center's **Connect AI / IDE** panel.
  - Synced `docs/STATUS.md`, `README.md`, and `docs/MCP.md` (33 tools); verified with `make check` (**295 passed**).

## [0.5.3] - 2026-12-09

### 2026-12-09T18:33:00Z · Antigravity

- **Version:** Patch bump to `0.5.3` (tag + GitHub Release -> PyPI Trusted Publish).
- **MC-148 (`get_connection_map` Full Connector Inventory, Safe ConfigMap Resolution, and JS Routing Topology):**
  - Added `src/mirthcraft/core/connections.py` (`ConnectionMapBuilder`, `filter_connections`, `resolve_safe_config_map`, `extract_js_routes`) covering all Mirth/OIE connector types (`TCP`/`MLLP`, `HTTP`/`HTTPS`, `Web Service`/`SOAP`, `File`/`FTP`/`FTPS`/`SFTP`/`SMB`/`S3`/`WEBDAV`/`Document`, `Database`/`JDBC`, `JMS`/`JNDI`, `SMTP`/`SMTPS`, `DICOM`, `Channel Writer`, `JavaScript`).
  - Added read-only MCP tool `get_connection_map` (DEV/TEST/PROD, Hub + standalone) with filters for `role`, `category`, `scheme`, `transport`, `state`, `enabled_only`, `uses_config_map`, and free-text `query`, plus per-channel error isolation if a single channel XML fails to fetch.
  - Resolved non-secret Configuration Map values (channel IDs, file paths, hosts, ports) while always redacting credential/username keys and stripping inline URL/JDBC credentials.
  - Enhanced `TopologyBuilder` (`get_channel_topology`) to detect JS `router.routeMessage(...)` and `router.routeMessageByChannelId(...)` calls (including `$cfg(...)`, `configurationMap.get(...)`, and local variables) as first-class routing edges.
  - Verified with `tests/test_connection_map.py` (`make check`: 288 passed); updated `README.md` and `docs/MCP.md` tool catalog (32 tools).

### 2026-12-09T15:27:00Z · Antigravity

- **MC-147 (Windows Long-Path / `MAX_PATH` Resilience in `pull_channels` & `XmlEngine`):**
  - Bounded deterministic slug generation (`slugify(..., max_len=...)` and `safe_filename(..., max_len=64)`) with a 6-character SHA-256 suffix when truncated, capping channel (`36`), destination (`32`), step (`40`), and code template slugs so workspace paths stay well under the Windows 260-character `MAX_PATH` limit (`src/mirthcraft/core/xml_engine.py`, `src/mirthcraft/tools/workspace.py`).
  - Added Windows extended-length path helper `_fs_path()` (`\\?\`) for arbitrarily deep workspace roots and wrapped step file write errors with clear context (section, step index/name, and path length).
  - Verified with new long-name roundtrip and Windows prefix tests in `tests/test_xml_roundtrip.py` (`make check`: 285 passed).

## [0.5.2] - 2026-12-09

### 2026-12-09T13:28:00Z · Antigravity

- **Version:** Patch bump to `0.5.2` (tag + GitHub Release -> PyPI Trusted Publish).
- **MC-146 (Resilient Health Checks, `idsAndNames` Summaries, and Explicit `MirthApiError` Surfacing):**
  - Added `ApiPaths.CHANNELS_IDS_AND_NAMES` (`/api/channels/idsAndNames`) and `MirthClient.list_channel_summaries()` (supporting JSON map and XStream `map.entry` shapes), plus structured `method`, `path`, and `format_summary()` on `MirthApiError` (`src/mirthcraft/client/endpoints.py`, `src/mirthcraft/client/mirth_api.py`).
  - Decoupled `get_server_info`, `list_channels`, Control Center Test, legacy Vault UI Test, `doctor`, `pull_channels`, and `export_backup` from heavy full-XML `GET /api/channels` so a single corrupted channel XML on the Mirth server no longer breaks connectivity tests or channel listing (`get_channel_topology` stays on full `GET /api/channels`).
  - Preserved partial `about` / `status` / `system_info` in `get_server_info` with a dedicated `channel_summary` object (`ok: true/false`, `method`, `path`, `status_code`, `detail`); separated connectivity (HTTP 200 on login + `about`, with amber UI warning on summary failure) from true login/TLS/`about` failures (HTTP 502 with method, path, and status code) in Control Center and `doctor`.
  - Surfaced `MirthApiError` as MCP `ToolError` (with HTTP method, path, and status code) instead of generic `UnexpectedToolError` in `hub_mcp.py` and `server.py`.
  - Verified with `tests/test_health_summary_resilience.py` (`make check`: 282 passed).

## [0.5.1] - 2026-12-08

### 2026-12-08T19:28:00Z · Antigravity

- **Version:** Patch bump to `0.5.1` (tag + GitHub Release -> PyPI Trusted Publish).
- **Docs (`README.md`, `docs/MCP.md`):** Added the full grouped **MCP Tool Catalog (31 tools)** with policy gates and descriptions.

### 2026-12-08T19:10:00Z · Antigravity

- **MC-145 (MCP-first `compare_channels`):** Added read-only `compare_channels` MCP tool (DEV/TEST/PROD; supports same-server and cross-server comparisons in RAM without local disk pulls) returning a concise file summary (`+added/-removed`) and readable unified JS/JSON diffs (`src/mirthcraft/core/revisions.py`, `src/mirthcraft/core/hub_mcp.py`, `src/mirthcraft/server.py`); improved `list_channel_revisions` guidance when only 1 snapshot exists; kept Control Center UI strictly focused on vault and access governance.

### 2026-12-08T18:43:00Z · Antigravity

- **Control Center UI (`src/mirthcraft/data/control_center.html`):** Updated the VS Code Copilot IDE snippet to use `"mcpServers"` with `"type": "http"` matching GitHub Copilot's MCP config format.

### 2026-12-08T18:13:00Z · Antigravity

- **OPS-027 done:** Dedicated MirthCraft `v0.5.0` Product & Case-Study showcase live at `https://gusmartin.co.uk/mirthcraft/` (Control Center screenshot, cross-server migration, live governance, semantic revision diff) and architecture blog updated (`https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/`).

## [0.5.0] - 2026-12-08

### 2026-12-08T18:02:20Z · Antigravity

- **Version:** Minor bump to `0.5.0` (tag + GitHub Release -> PyPI Trusted Publish) after Cursor re-audit approval (**276 passed**, `control_center_ok: true`).

### 2026-12-08T17:50:00Z · Antigravity

- **Pre-`0.5.0` Cursor audit fixes (H1, H2, M1–M7):**
  - **H1:** Dynamically filtered Hub MCP `list_tools()` by active/pinned target policy and live capabilities so PROD-only (or Write-OFF) sessions never advertise write/deploy/control/test/rollback tools.
  - **H2:** Enforced strict path containment (`is_relative_to`, no slashes or `..`) in `RevisionHistoryStore.load_snapshot_xml` to block `index.json` path traversal.
  - **M1:** Preserved `allowed_test_hosts`, `allow_server_logs`, and `notes` across `import_legacy_yaml` and `import_v04_profile`, plus enforced a minimum scrypt parameter floor (`N>=16384, r>=8, p>=1`).
  - **M2:** Lint-gated `rollback_channel_revision` with `WorkspaceLinter` before applying a snapshot.
  - **M3:** Required explicit 6-character code confirmation on `POST /api/admin/pair/{request_id}/approve` (UI input + backend constant-time check).
  - **M5–M7:** Added `Lock Vault` + fresh launch-token `Open Control Center` callback in `tray.py`, aligned `ADR-0014` and `docs/STATUS.md`, added regression tests (Admin plane Bearer rejection, disabled target `/mcp`, PROD `list_tools` omission, path traversal, rollback lint block), and added a Control Center clean-room probe to `scripts/verify_wheel_onboarding.py`.

### 2026-12-08T17:29:13Z · Antigravity

- **Implemented `MC-140`–`MC-144` (`v0.5.0` preview, [ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):**
  - **Unified Master Vault (`MC-140`):** `src/mirthcraft/core/master_vault.py` single Master Passphrase encrypted `~/.mirthcraft/vault.enc` (`scrypt` + `AES-256-GCM`, `0600`), non-destructive partial profile editing (write-only passwords, blank keeps existing), auto-isolated per-profile workspaces, and 1-click import from legacy `environments.yaml` and `v0.4.x` per-profile vault files.
  - **Unified Control Center Hub & Live Governance (`MC-141`):** `src/mirthcraft/core/control_center.py`, `src/mirthcraft/core/hub_mcp.py`, `src/mirthcraft/data/control_center.html` (`uvx mirthcraft` / `mirthcraft start` / `mirthcraft ui`) serving both the hardened Grid/Table Web UI and live `/mcp` (multi-target) + `/mcp/<profile>` (pinned) gateways on `127.0.0.1:8765`, with live server ON/OFF switches, live `Read`/`Write`/`Deploy`/`Test`/`Logs` capability pills (`PROD` immutably read-only), and a live MCP Activity Feed.
  - **Dual-Mode AI Auth & Zero-Hang Pairing (`MC-142`):** Top-bar Session Key (copy/rotate) + 1-Click Browser Pairing (`mirthcraft connect`, 6-char verification code, Approve/Deny banner, one-time token delivery) + fail-closed `423 Locked` Control Center unlock hint.
  - **Channel Revision Integrity & Semantic History/Diff (`MC-143`):** `src/mirthcraft/core/revisions.py` auto-syncs `.mirth_base.xml` and `channel.meta.json` revision from verified read-back on `push_channel` (reporting `previous_revision` -> `new_revision`), captures immutable local revision snapshots under `workspace/.history/<channel_id>/`, and adds `list_channel_revisions`, `diff_channel_revisions` (unified JS/JSON diffs), and DEV-only `rollback_channel_revision`.
  - **Optional Desktop Tray (`MC-144`):** `src/mirthcraft/core/tray.py` + `mirthcraft[tray]` optional extra (`--tray`, gracefully skipped when headless).
  - **Verification:** `make check` **273 passed** (`ruff` + `mypy --strict` clean across 94 source files), including live Streamable HTTP MCP Hub tests and zero-`innerHTML` DOM XSS sink checks.

### 2026-12-08T17:17:37Z · Antigravity

- **ADR-0014 (`v0.5.0` plan, `MC-140`–`MC-144`, `OPS-027`):** Documented the Unified Control Center Hub, single Master Vault (`~/.mirthcraft/vault.enc`), live per-server ON/OFF and capability governance (`Read`/`Write`/`Deploy`/`Test`/`Logs`), dual-mode AI auth (Session Key + 1-Click Browser Pairing), zero-hang IDE bridge, channel revision auto-sync + semantic JS/JSON revision history/diff/rollback, optional desktop tray extra, and `gusmartin.co.uk` showcase plan in [docs/adr/0014-control-center-hub-and-revision-history.md](adr/0014-control-center-hub-and-revision-history.md); updated `DECISIONS.md`, `ROADMAP.md`, and `BACKLOG.md`.

### 2026-12-07T21:59:10Z · Antigravity

- **Docs hygiene:** Moved marketing/outreach drafts (`docs/outreach/`) out of the public repo into gitignored `scratch/outreach/`, cleaned dangling links in `docs/README.md`, `docs/BACKLOG.md`, and `docs/ROADMAP.md`, and generalized the local-chat line in `docs/AI_ORCHESTRATION.md`.

### 2026-12-07T21:54:00Z · Antigravity

- **Docs hygiene (`README.md`, `docs/README.md`, `docs/SPEC.md`):** Removed internal/draft language notes ("public-repo ready", Turkish/scratch references) from public-facing front-door docs.

### 2026-12-07T21:36:13Z · Antigravity

- **Docs (`docs/lab/CROSS_SERVER_MIGRATION.md`):** Added cross-server channel migration setup guide (dual-MCP with encrypted vault, separate ports/workspaces, `PROD -> DEV` safety, older/newer engine version mismatch handling) and verified Mirth Connect 4.5.2 -> OIE 4.7.0 `NHS Validators` migration case study; linked from `docs/QUICKSTART.md` and `docs/MCP.md`.

## [0.4.1] - 2026-12-07

### 2026-12-07T20:55:21Z · Antigravity

- **Version:** Patch bump to `0.4.1` (tag + GitHub Release -> PyPI Trusted Publish).
- **Vault UI (`src/mirthcraft/data/vault_ui.html`):** Added an **Edit** button to each profile card (`startEditProfile`) that pre-fills `key`, `display_name`, and `policy` in the form while keeping secrets write-only (pure DOM `addEventListener`, zero `innerHTML`/`onclick=`).
- **Docs (`README.md`, `docs/QUICKSTART.md`, `docs/MCP.md`, `docs/SPEC.md`):** Documented `v0.4.0` encrypted multi-profile vault (`mirthcraft vault list|migrate`), hardened local Admin UI (`mirthcraft ui` / `mirthcraft unlock --web`), RAM-only `mirthcraft unlock <profile>`, HTTP `BearerAuthMiddleware` (`MIRTHCRAFT_MCP_BEARER_TOKEN[_FILE]`), and `doctor` `credential_isolation` warning; updated stale `0.3.0` pip snippet in `docs/MCP.md` and kept all `README.md` links absolute for PyPI.

## [0.4.0] - 2026-12-07

### 2026-12-07T19:50:15Z · Antigravity

- **Version:** Minor bump to `0.4.0` (**OPS-026**: tag + GitHub Release -> PyPI Trusted Publish) for Encrypted Multi-Profile Vault, Hardened Local Admin UI (`mirthcraft ui`), RAM-only `mirthcraft unlock`, and HTTP MCP `BearerAuthMiddleware` ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)).

### 2026-12-07T19:45:00Z · Antigravity

- **Cursor audit fixes (ADR-0013 / `MC-131a`–`MC-131f`):** Replaced all `innerHTML`/`onclick` in `vault_ui.html` with pure `textContent` + `addEventListener` (zero DOM XSS), validated `envelope.profile == path.stem` in `ProfileVault.list_profiles()`, made launch nonce strictly one-time, restricted `unlock --host` to loopback unless `--allow-remote-bind` (with mandatory Bearer auth), added `unlock --web`, promoted `uvicorn` to core dependencies, sanitized test-connection error detail, and split deferred background Unix-socket daemon into `MC-131f` (`todo`).

### 2026-12-07T17:29:45Z · Antigravity

- **MC-131a–MC-131e implemented ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)):**
  - Encrypted per-profile vault (`src/mirthcraft/core/vault.py`, `scrypt` + `AES-256-GCM`, AAD-bound, `0600`, `VaultSessionStore` RAM TTL).
  - Hardened local Vault & Profile Admin UI (`src/mirthcraft/core/vault_ui.py`, `src/mirthcraft/data/vault_ui.html`, `mirthcraft ui`: `127.0.0.1`-only, strict `Host`/`Origin`/CSRF/CSP/launch-nonce, write-only secrets, live connection test).
  - CLI `mirthcraft vault list|migrate`, `mirthcraft unlock <profile>` (RAM-only MCP server with per-session Bearer auth), `BearerAuthMiddleware` on `mirthcraft serve --transport http`, `doctor` `credential_isolation` warning for plaintext `PROD`, and [docs/lab/ISOLATED_HTTP_MCP.md](lab/ISOLATED_HTTP_MCP.md).

### 2026-12-07T17:20:21Z · Antigravity

- **ADR-0013 (`MC-131a`–`MC-131e`):** Designed encrypted multi-profile vault (`scrypt` + `AES-256-GCM`), human-unlocked RAM daemon (`mirthcraft unlock`), and hardened offline local admin UI (`mirthcraft ui` with strict `Host`/`Origin`/CSRF/CSP/nonce guards, write-only secrets, and live connection test) in [docs/adr/0013-encrypted-profile-vault-and-local-ui.md](adr/0013-encrypted-profile-vault-and-local-ui.md); updated [DECISIONS.md](DECISIONS.md) and split `MC-131` in [BACKLOG.md](BACKLOG.md).

### 2026-12-07T11:22:15Z · Antigravity

- **MC-131 (P0 security, todo):** Filed credential-isolation & MCP-bypass threat in [BACKLOG.md](BACKLOG.md) after observing a shell-capable AI agent read Mirth credentials from local config/secret files and call Mirth REST API directly when MCP did not return the desired result.

## [0.3.12] - 2026-12-06

### 2026-12-06T22:38:02Z · Antigravity

- **Version:** Bump to `0.3.12` (**OPS-025**: tag + GitHub Release -> PyPI Trusted Publish).
- **PyPI README links fix:** Converted all 16 relative `docs/...` links in `README.md` to absolute GitHub URLs (`https://github.com/gusmartinuk/mirthcraft/blob/main/docs/...`) so every link works cleanly on PyPI.

## [0.3.11] - 2026-12-06

### 2026-12-06T15:19:52Z · Composer (Cursor)

- **OPS-024:** Tag + GitHub Release `v0.3.11` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47666145895)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.11/` live.

### 2026-12-06T15:18:33Z · Composer (Cursor)

- **Version:** Bump to `0.3.11` (**OPS-024**: tag + GitHub Release → PyPI Trusted Publish).
- **MC-128:** `limit<=0` and `offset<0` now fail closed (`ok:false`); no silent clamp to 1/0.
- **MC-129:** `until < since` rejected before Mirth (`MessageFilterError` / `ok:false`).
- **MC-130:** `install_tool_allowlist` applies ArgModel `extra=forbid` + `call_tool` unknown-key rejection to every registered MCP tool (not only message-query).

### 2026-12-06T15:01:06Z · Composer (Cursor)

- **Live soak (0.3.10 / OIE 4.7.0):** 29/29; MC-127 protocol crash gone; `is_error` + Field descriptions confirmed. Filed non-blocking **MC-128** (`limit`/`offset` clamp), **MC-129** (`until < since`), **MC-130** (allowlist scope).

## [0.3.10] - 2026-12-06

### 2026-12-06T14:57:48Z · Composer (Cursor)

- **OPS-023:** Tag + GitHub Release `v0.3.10` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47663875352)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.10/` live.

### 2026-12-06T14:56:35Z · Composer (Cursor)

- **Version:** Bump to `0.3.10` (**OPS-023**: tag + GitHub Release → PyPI Trusted Publish).
- **MC-127:** `search_error_messages` returns the same dict shape as `list_messages` so allowlist rejections (`ok:false`) validate against MCP `output_schema` (live 0.3.9 soak: clients crashed on required `result`).
- **Allowlist:** Unknown-key rejections set `is_error=true` and build schema-safe structured content; `mcp_types` import is guarded; dependency pin `mcp>=2.3.0,<3`.
- **Schemas:** Message-query tools expose Field `description` for `since`/`until`/`status`/… after allowlist ArgModel rebuild.
- **Tests:** Rejection paths assert `structured_content` against each tool's `output_schema` (jsonschema).

## [0.3.9] - 2026-12-06

### 2026-12-06T14:50:40Z · Composer (Cursor)

- **OPS-022:** Tag + GitHub Release `v0.3.9` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47663138890)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.9/` live.

### 2026-12-06T14:48:58Z · Composer (Cursor)

- **Version:** Bump to `0.3.9` (**OPS-022**: tag + GitHub Release → PyPI Trusted Publish).
- **MC-124 (real allowlist):** Message-query tools no longer rely on a denylist of trap aliases. `install_message_query_allowlist` rebuilds ArgModels with `extra=forbid` and rejects any undeclared key (`from_date`, `till`, `beginDate`, …) with structured `ok:false` before Mirth is called.
- **Shim:** `search_error_messages` accepts `since`/`until`/`text`/`control_id` (same filters as `list_messages`) and rejects unknown keys via the same allowlist.

### 2026-12-06T14:50:00Z · Composer (Cursor)

- **OPS-013:** Personal site case study live at https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/ ; LinkedIn drafts (`OPS-014`) now include that URL; backlog/status/launch plan updated.

## [0.3.8] - 2026-12-06

### 2026-12-06T14:41:13Z · Composer (Cursor)

- **OPS-021:** Tag + GitHub Release `v0.3.8` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47662199114)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.8/` live.

### 2026-12-06T14:39:42Z · Composer (Cursor)

- **Version:** Bump to `0.3.8` (**OPS-021**: tag + GitHub Release → PyPI Trusted Publish).
- **MC-124:** `list_messages` / `count_messages` declare trap aliases (`start_date`, `startDate`, `maxResults`, …) so MCP cannot strip them; reject with `since`/`until`/`limit` hints (ADR-0012).
- **MC-125:** `truncated` only for client limit-cap or content byte budget; exact full pages set `window_full` without false `truncated`.
- **MC-122:** Content-mode 256 KiB byte budget; `search_error_messages` delegates to `list_messages`.
- **MC-126:** Timezone config for `today`/`yesterday` remains todo (still `Etc/UTC`).

## [0.3.7] - 2026-12-06

### 2026-12-06T13:54:18Z · Antigravity

- **Version:** Bump to `0.3.7` (**OPS-020**: tag + GitHub Release -> PyPI Trusted Publish).
- **PyPI README fix:** Switched demo GIF to absolute GitHub raw URL so PyPI renders it cleanly, alongside live YouTube Part 1 & Part 2 links and `MC-123` (`Mirth Standards`).

### 2026-12-06T13:50:19Z · Antigravity

- **OPS-012:** Linked live YouTube walkthroughs (Part 1 `https://youtu.be/sIrRH7nsMc8`, Part 2 `https://youtu.be/DGy5m_0Fyns`) in `README.md`, `docs/outreach/case-study.md`, `docs/outreach/linkedin-posts.md`, `docs/outreach/LAUNCH_PLAN.md`, and closed `OPS-012` in `docs/BACKLOG.md`.

### 2026-12-06T11:23:41Z · Antigravity

- **MC-123 (Mirth Standards):** Added workspace `mirth_standards.yaml` + `MIRTHCRAFT_STANDARDS_FILE` override in `Settings.coding_standards_path()`, non-blocking `require_channel_description` and `require_script_header_comment` warnings in `WorkspaceLinter`, and `team_guidelines` in `coding_standards.yaml` (exposed via `mirthcraft://standards/coding-rules`).
- **Phase 7 outreach refresh (`v0.3.6`):** Updated [case-study.md](outreach/case-study.md), [linkedin-posts.md](outreach/linkedin-posts.md), and [youtube-script.md](outreach/youtube-script.md) for the 2-video plan (OpenHands + OIE Web Admin, NHS ODS ORD API, Modulus-11 NHS redaction, `mirthcraft_dev` Events, OpenAI `marin` voiceover).

## [0.3.6] - 2026-12-06

### 2026-12-06T11:02:26Z · Composer (Cursor)

- **OPS-019:** Tag + GitHub Release `v0.3.6` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47641530806)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.6/` live.

### 2026-12-06T11:00:52Z · Composer (Cursor)

- **Version:** Bump to `0.3.6` (**OPS-019**: tag + GitHub Release → PyPI Trusted Publish).
- **MC-118:** `search_server_logs` splits `truncated` (matched limit / byte budget) from `window_full` (Mirth fetch page was full).
- **MC-119 / MC-120:** Add fail-closed `count_messages` and `list_messages` (summary default, client date/status mapping, PROD `since` required). ADR-0012 + [design/message-query.md](design/message-query.md).
- **MC-121:** `get_channel_stats` marks lifetime counters and points agents to `count_messages` for time windows.
- **MC-122:** Content mode for `list_messages` remains todo.
- **MC-117:** Dedicated Mirth/OIE service user guidance and multi-client MCP recipes; `scripts/record_split_demo.py`.

## [0.3.5] - 2026-12-06

### 2026-12-06T10:37:00Z · Composer (Cursor)

- **OPS-018:** Tag + GitHub Release `v0.3.5` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47639334471)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.5/` live.

### 2026-12-06T10:36:00Z · Composer (Cursor)

- **Fix:** Sync `mirthcraft.__version__` to `0.3.5` (publish gate failed: pyproject vs `__init__` mismatch); add `tests/test_version.py`.

### 2026-12-06T10:34:00Z · Composer (Cursor)

- **Version:** Bump to `0.3.5` (**OPS-018**: tag + GitHub Release → PyPI Trusted Publish).
- **MC-116:** `search_server_logs` wide-scans Mirth's ~100-line buffer when level/channel/`before_log_id` filters apply so `limit` means matched rows; response adds `scanned`/`matched`/`fetch_size`/`newest_id`/`oldest_id` (`next_log_id` aliases newest); empty matches with a non-empty window set an explanatory `detail`; MCP exposes `before_log_id` for older pages.

## [0.3.4] - 2026-12-06

### 2026-12-06T10:17:00Z · Composer (Cursor)

- **OPS-017:** Tag + GitHub Release `v0.3.4` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47637471870)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.4/` live.

### 2026-12-06T10:16:00Z · Composer (Cursor)

- **Version:** Bump to `0.3.4` (**OPS-017**: tag + GitHub Release → PyPI Trusted Publish).
- **MC-115:** Unwrap Mirth 4.5.2 Server Log JSON `list.<FQCN ServerLogItem>`; unknown envelopes return `ok:false`; exception body is shape-only (no raw log JSON); ignore local `uv.lock`.

## [0.3.3] - 2026-12-06

### 2026-12-06T10:08:00Z · Composer (Cursor)

- **OPS-016:** Tag + GitHub Release `v0.3.3` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47636618354)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.3/` live.

### 2026-12-06T10:06:00Z · Composer (Cursor)

- **Version:** Bump to `0.3.3` (**OPS-016**: tag + GitHub Release → PyPI Trusted Publish).
- **Contents:** `MC-112`–`MC-114` (events `limit`, redaction hardening, `search_server_logs`) + Antigravity pre-commit fixes.

### 2026-12-06T10:06:00Z · Composer (Cursor)

- **Pre-commit review (Antigravity):** ANSI strip regex order fixed; `search_server_logs` `next_log_id` advances over filtered rows; PROD `channel_id` rejects whitespace-only; tests for ANSI/secrets, require-channel, and cursor advance.

### 2026-12-06T10:02:00Z · Composer (Cursor)

- **MC-113 / MC-114:** Fail-closed redaction upgrades (`nhs[_-]?number`, embedded JSON, Modulus-11 NHS, secret patterns) plus read-only MCP `search_server_logs` (`GET /api/extensions/serverlog/`, `fetchSize`/`lastLogId`, channel scope, PROD `allow_server_logs` opt-in). Never reads `mirth.log` files.

### 2026-12-06T09:57:00Z · Composer (Cursor)

- **MC-112:** `list_events` / `search_server_events` now send Mirth/OIE `limit` (not `maxResults`); client-slice oversized responses; tests assert the correct query param.

## [0.3.2] - 2026-12-06

### 2026-12-06T08:50:00Z · Composer (Cursor)

- **OPS-015:** Tag + GitHub Release `v0.3.2` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47629741237)).
- **Verification:** Publish job success; `https://pypi.org/project/mirthcraft/0.3.2/` live.

### 2026-12-06T08:48:00Z · Composer (Cursor)

- **Version:** Bump to `0.3.2` (**OPS-015**: tag + GitHub Release → PyPI Trusted Publish).
- **Contents:** `MC-107`–`MC-111` dual-lab Mirth 4.5.2 soak hardening + mirthoss Admin/MLLP lab wiring (see prior Unreleased entries folded into this tag).

### 2026-12-06T08:50:00Z · Composer (Cursor)

- **Pre-commit review (Antigravity):** Ignore `.cursor/mcp.json`; tighten `search_server_events` redaction assert; FQCN lint independent of destination rule; `next_step` only on revision conflicts; add `server_accepted`+invalid read-back unit test; note MLLP all-interfaces exception in MIRTH_OSS.

### 2026-12-06T08:45:00Z · Composer (Cursor)

- **MC-107–MC-111 done:** Rebuilt bundled/demo `sample_channel.xml` from **4.5.2** mirthoss shape with `plugins.javascriptstep.JavaScriptStep`. Push/validate refuse zero destinations, legacy JS FQCNs, and templates newer than the server; post-push read-back (`readback_ok`) rejects invalid fallbacks. `action=rejected` + `next_step` when not accepted. New read-only MCP `search_server_events` (`GET /api/events`, redacted). Documented Raw Postprocessor ACK + Admin cache / update-in-place notes.

### 2026-12-06T08:28:00Z · Composer (Cursor)

- **OpenHands Mirth 4.5.2 soak report → backlog:** Expanded **MC-107** (template version/FQCN + refuse-before-apply + post-push re-read validity separate from `server_accepted`). Filed **MC-110** (reject zero destinations in validate/push; document no-op JS Writer). Filed **MC-111** (`action=rejected` when not accepted; document update-in-place vs DELETE/recreate and Admin `_getSummary` cache).

### 2026-12-06T07:24:00Z · Composer (Cursor)

- **Soak findings → backlog:** Expanded **MC-107** (demo XML version **and** wrong `JavaScriptStep` FQCN). Filed **MC-108** (optional `GET /api/events` MCP wrapper; message tools already exist). Filed **MC-109** (document/fix `responseVariable=Postprocessor` ACK recipe vs empty Auto-generate+Raw).

### 2026-12-05T23:15:00Z · Composer (Cursor)

- **MC-107 (todo):** Bundled demo `sample_channel.xml` is version **4.7.0**; scaffold+push onto Mirth Connect **4.5.2** produces an invalid empty connector channel. Tracked in backlog (OpenHands dual-lab soak finding).

### 2026-12-05T21:45:00Z · Composer (Cursor)

- **Status:** Human product soak: Gus using MirthCraft on oielab; Mirth Connect next (`mirth_oss` and/or existing server). **OPS-012** video deferred (OBS friction; scripts ready).
- **Docs:** Updated `STATUS.md`, `LAUNCH_PLAN.md`, `BACKLOG.md`, and Quickstart notes for existing Mirth Connect wiring.

### 2026-12-05T19:42:00Z · Composer (Cursor)

- **MC-105:** Offline README GIF via `make record-demo` (`scripts/record_demo.sh`, vhs/ttyd under `.tools/`, `docs/assets/mirthcraft-demo.gif`).
- **OPS-012 prep:** `make seed-demo` (`scripts/seed_demo.py`); YouTube Scene 2 simplified to edit `preprocessor.js` (no OIE Admin JS shell clicks).

### 2026-12-05T19:28:00Z · Composer (Cursor)

- **OPS-012 prep:** Expanded [outreach/youtube-script.md](outreach/youtube-script.md) with OIE JS-step shell requirement, demo workspace MCP env, Scene 2/3/5 realism, and MC-105 GIF cut notes. Live oielab ADT restored + MLLP `MSA|AA` verified.

### 2026-12-05T19:25:00Z · Composer (Cursor)

- **Review:** Accepted Antigravity `MC-106` + Phase 7 outreach drafts; `make check` **176** passed. Commit on `main` held for Gus push confirmation.

### 2026-12-05T19:22:21Z · Antigravity

- **OPS-013 & OPS-014 (outreach drafts):** Created English engineering case study draft in [docs/outreach/case-study.md](outreach/case-study.md) and LinkedIn two-post series draft in [docs/outreach/linkedin-posts.md](outreach/linkedin-posts.md); linked both in [docs/outreach/LAUNCH_PLAN.md](outreach/LAUNCH_PLAN.md).

### 2026-12-05T19:16:49Z · Antigravity

- **MC-106:** Added built-in read-only `document_channel` MCP prompt (`src/mirthcraft/prompts/__init__.py`, `tests/test_prompts.py`, `docs/SPEC.md`) to generate Markdown + Mermaid channel documentation on `DEV`, `TEST`, and `PROD`.
- **OPS-012 (script draft):** Drafted split-screen OIE + Cursor YouTube demo script and 45 to 60s LinkedIn clip markers in [docs/outreach/youtube-script.md](outreach/youtube-script.md); updated [docs/outreach/LAUNCH_PLAN.md](outreach/LAUNCH_PLAN.md).

## [0.3.1] - 2026-12-05

### 2026-12-05T19:12:00Z · Composer (Cursor)

- **OPS-011:** Tag + GitHub Release `v0.3.1` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47557984172)).
- **Verification:** `make check` 175 passed; `pip install mirthcraft==0.3.1` → `mirthcraft 0.3.1`.

### 2026-12-05T19:01:52Z · Antigravity

- **MC-104 (`ADR-0011`):** Removed all 290 em dashes (U+2014) across 56 tracked files and user-facing CLI strings; locked rule in [ADR-0011](adr/0011-no-em-dash-writing-style.md), `AGENTS.md`, `.cursor/rules/mirthcraft.mdc`, `CONTRIBUTING.md`, `docs/README.md`, `docs/agents/CURSOR.md`, and `tests/test_style_no_em_dash.py`.
- **MC-103:** Added NextGen / Eclipse trademark non-affiliation section to `README.md`.
- **Phase 7 launch plan:** Created [docs/outreach/LAUNCH_PLAN.md](outreach/LAUNCH_PLAN.md) and added `MC-105`, `OPS-012`–`OPS-014` to `BACKLOG.md`, `ROADMAP.md`, and `STATUS.md`.

### 2026-12-05T18:55:00Z · Composer (Cursor)

- **MC-100–MC-102:** Onboarding polish: non-interactive oielab/mirth_oss keep `verify_ssl: false`; MCP snippet absolute `uvx` / `mirthcraft` / `python -m` fallback; interactive Cursor write prompt; TLS `(Y/n)`/`(y/N)`; Standard+Custom before labs; doctor engine/channel lines; Windows PowerShell `uv` in Quickstart.
- **Version:** Bump to `0.3.1` (tag/PyPI via **OPS-011** after Gus approval).
- **Verification:** `make check` **174** passed; `make verify-onboarding` OK (`mirthcraft-0.3.1` wheel).

### 2026-12-05T18:49:15Z · Antigravity

- **Live outside-user trial (`mirthcraft==0.3.0`):** Verified end-to-end foreign-`/tmp` onboarding (`demo`, interactive TTY `init`, `doctor`, `list-channels`, `pull`, `validate`, `diff`, `push --dry-run`, `scaffold`, `backup`, `prepare-prod-release`, and live MCP `stdio` handshake against both Mirth 4.5.2 and OIE 4.7.0).
- **Backlog (`v0.3.1` queued):** Filed `MC-101` (`P1` `build_mcp_snippet()` fallback when `uvx` absent + GUI full path), `MC-102` (`P2` interactive `--write-cursor` prompt, TLS prompt casing, preset ordering, `doctor` version/channel output, Windows PowerShell `uv` command in `QUICKSTART.md`), and `OPS-011`.

### 2026-12-05T18:37:45Z · Antigravity

- **MC-100 (`v0.3.1` queued):** Filed minor `init_wizard.py:279` (`tls_answer`) follow-up so `--non-interactive --preset oielab|mirth_oss` (without `--insecure`) preserves preset `verify_ssl: false` default (`docs/QUICKSTART.md`).

## [0.3.0] - 2026-12-05

### 2026-12-05T18:35:00Z · Composer (Cursor)

- **OPS-009:** Tag + GitHub Release `v0.3.0` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47554327870)).
- **Verification:** `make check` 168 passed; `pip install mirthcraft==0.3.0` → `0.3.0`.

### 2026-12-05T18:40:00Z · Composer (Cursor)

- **MC-096–MC-099:** Pre-tag audit fixes: `init` profile sanitize/`ensure_under`/atomic `0600` + `0700` secrets dir; post-init `doctor` uses written config; `format_init_text` wraps `mcpServers` + profile args; interactive TLS skip for PROD; `doctor` unwraps TLS in `ConnectError`, no CWD mkdir, file-mode only for resolved secret; `demo` uses bundled coding standards; docker/PYPI/`releases/v0.3.0.md` + verify assertions.
- **Verification:** `make check` **168** passed; `make verify-onboarding` OK.

### 2026-12-05T18:28:52Z · Antigravity

- **v0.3.0 pre-tag audit:** Reviewed Phase 6 (`MC-090`–`MC-095`, [audit report](reviews/2026-12-05-v0.3.0-pretag-audit.md)); filed `MC-096` (`P0` `init --profile` path traversal + case mismatch + secret mode), `MC-097`–`MC-098` (`P1` `init`/`doctor`/`demo` fixes), and `MC-099` (`P2` release/verify hygiene); hold `OPS-009` until resolved + committed.
- **Verification:** `make check` **157** passed (`ruff` + `mypy` 69 files clean); `make verify-onboarding` OK; foreign-CWD `PROD` isolation verified.

### 2026-12-05T18:20:00Z · Composer (Cursor)

- **MC-090–MC-095 (Phase 6):** Zero-friction onboarding: `~/.mirthcraft/` discovery + YAML `password_file`/`workspace`; `mirthcraft doctor` / `init` / `demo`; bundled wheel demo fixtures; `docs/QUICKSTART.md` + Cursor `uvx` deep-link; `scripts/verify_wheel_onboarding.py` / `make verify-onboarding`.
- **Version:** Bump package to `0.3.0` (tag/PyPI held for Antigravity audit → **OPS-009**).
- **Invariants:** `PROD` TLS/tool omission + no plaintext passwords in YAML/`mcp.json` unchanged.
- **Verification:** `make check` **157** passed; `make verify-onboarding` OK (`mirthcraft-0.3.0` wheel clean-room).
- **Handoff:** [reviews/2026-12-05-v0.3.0-implementation-complete.md](reviews/2026-12-05-v0.3.0-implementation-complete.md).

### 2026-12-05T18:11:37Z · Antigravity

- **Phase 6 / v0.3.0 plan:** Accepted [ADR-0010](adr/0010-zero-friction-onboarding.md) locking `uvx`, `~/.mirthcraft/` (`MIRTHCRAFT_HOME`), CWD-safe YAML path/secret precedence, `init`/`doctor`/`demo`, and Docker scope (HTTP server/CI + optional sandbox only; not desktop stdio).
- **Backlog & handoff:** Opened `MC-090`–`MC-095` and `OPS-009`–`OPS-010` in [BACKLOG.md](BACKLOG.md) + [ROADMAP.md](ROADMAP.md) with Cursor implementation brief ([2026-12-05-v0.3.0-onboarding-handoff.md](reviews/2026-12-05-v0.3.0-onboarding-handoff.md)).

## [0.2.0] - 2026-12-05

### 2026-12-05T17:58:00Z · Composer (Cursor)

- **OPS-008:** Tag + GitHub Release `v0.2.0` → Trusted Publish to PyPI ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47550771211)).
- **Verification:** `make check` 138 passed; `pip install mirthcraft==0.2.0` → `mirthcraft 0.2.0`.

### 2026-12-05T17:55:52Z · Composer (Cursor)

- **MC-081–MC-085:** Pre-tag audit fixes: Settings ENV/TARGET + CLI `--target` without env mutation; CLI audit for deploy/control/push-global-scripts; scaffold overwrite guard; global scripts in `prepare_prod_release` + MCP `export_backup` toggle; E4X normalizer hardening; CHANGELOG `0.1.2` header; unconditional publish version check; bulk_update re-login retry.
- **Verification:** `make check` 138 passed.

### 2026-12-05T17:51:50Z · Antigravity

- **v0.2.0 pre-tag audit:** Completed peer review against `HEAD` `1117c00` ([`docs/reviews/2026-12-05-v0.2.0-pretag-audit.md`](reviews/2026-12-05-v0.2.0-pretag-audit.md)); filed `MC-081` (`P0`), `MC-082`–`MC-083` (`P1`), and `MC-084`–`MC-085` (`P2`); recommended holding `OPS-008` until `MC-081`–`MC-083` are resolved.
- **Verification:** `make check` 129 passed (`ruff` + `mypy` clean); `make smoke-labs` OK (`oielab`, `oielab-db`, `mirth_oss`); `--target prod` tool omission, XML patching, redaction, and packaging verified.

### 2026-12-05T17:45:21Z · Composer (Cursor)

- **v0.2.0 prep:** Bump `pyproject` / `__version__` / Compose image to `0.2.0`; release notes + Antigravity brief. Do not tag until Antigravity full check + Gus (OPS-008).
- **Verification:** `make check` 129 passed; `make smoke-labs` OK (oielab + db + mirthoss).

### 2026-12-05T17:43:16Z · Composer (Cursor)

- **MC-080:** `prepare-prod-release --prod-tree` alias; `notes[]` + clearer empty/skipped-template messaging (empty compare is not ok).
- **Phase 5:** `MC-070`–`MC-080` closed for v0.2.0 prep.
- **Verification:** `make check` 129 passed.

### 2026-12-05T17:42:47Z · Composer (Cursor)

- **MC-079:** Dual-lab MCP recipe (`docs/lab/DUAL_LAB_MCP.md`); CLI `--target` override; multi-profile single `serve` deferred by design.
- **Verification:** `make check` 127 passed.

### 2026-12-05T17:42:22Z · Composer (Cursor)

- **MC-078:** Live oielab `db-mcp` wiring (`docs/lab/DB_MCP.md`) + skip-friendly `make smoke-oielab-db` (`d_channels` → map-channel-ids).
- **Verification:** `make check` 126 passed; live smoke OK against `oielab-db`.

### 2026-12-05T17:41:53Z · Composer (Cursor)

- **MC-077:** `scaffold_channel` / CLI `scaffold` clones a pulled `.mirth_base.xml` or fixture (retarget id/name only; no invented XStream).
- **Verification:** `make check` 126 passed.

### 2026-12-05T17:41:17Z · Composer (Cursor)

- **MC-076:** Server global scripts via `GET`/`PUT /api/server/globalScripts`; workspace `global_scripts/` layout; MCP/CLI pull + push (dry-run default); export_backup + lint coverage.
- **Verification:** `make check` 122 passed; mirthoss pull + dry-run push OK.

### 2026-12-05T17:39:16Z · Composer (Cursor)

- **MC-075:** `docs/MCP.md` PyPI-first Cursor/Antigravity snippets; `python -m mirthcraft` via `__main__.py`; agent/README/PYPI links.
- **Verification:** `make check` 117 passed.

### 2026-12-05T17:38:40Z · Composer (Cursor)

- **MC-074:** Empty workspace `validate` now returns `ok=False` + `no_scripts_scanned` warning (CLI exit 1 + hint).
- **Verification:** `make check` 116 passed.

### 2026-12-05T17:37:10Z · Composer (Cursor)

- **MC-073:** Seed synthetic `mirthcraft-sample-helpers` / `mcSampleHelper` on oielab + mirthoss; `MirthClient` create/bulk template APIs; `make seed-code-templates` / `make e2e-code-templates`.
- **Verification:** `make check` 114 passed; dual-lab E2E pull→edit→dry-run push OK.

### 2026-12-05T17:34:41Z · Composer (Cursor)

- **MC-072:** `export_backup` writes pull-shaped `code_templates/` (+ meta); `prepare_prod_release` materializes them from backup trees; CLI `--channels-only` / `--library-id`.
- **Verification:** `make check` 112 passed.

### 2026-12-05T17:33:59Z · Composer (Cursor)

- **MC-071:** CLI parity: `list-channels`, `pull`, `backup`, `topology`, `deploy`, `control` (PROD-safe; deploy/control default dry-run / `--apply`).
- **Verification:** `make check` 109 passed; live oielab `list-channels`/`pull`/`backup`/`topology` OK.

### 2026-12-05T17:27:38Z · Composer (Cursor)

- **Live dual-lab tour** (oielab + mirthoss): recorded in `docs/reviews/2026-12-05-live-dual-lab-tour.md`.
- **v0.2.0 backlog:** opened Phase 5 items `MC-070`–`MC-080` (CLI parity, complete backup, template fixtures, PyPI MCP, db-mcp wiring, …).
- **MC-070:** Fix `run_test_scenario` fixture allowlist for relative escapes; E2E copies HL7 beside scenarios; scoped login password-file error text; PyPI-first Cursor snippets draft.
- **Verification:** `make check` 103 passed; `make e2e-phase2` MLLP ACK AA; `make e2e-mirthoss-mllp` ACK AA.

## [0.1.2] - 2026-12-05

### 2026-12-05T17:14:38Z · Composer (Cursor)

- **MC-060–MC-063 / v0.1.2:** Bundled sidecar YAML fallback; Rhino E4X-aware `js_syntax`; backup template compare skip; atomic Mirth re-login; MLLP deadline/cap; safer `paths.py`; code-template pull/push edges; README + gated `publish.yml`; doc/version align.
- **Verification:** `make check`: pytest **102** passed; ruff/mypy clean.

### 2026-12-05T17:12:08Z · Antigravity

- Completed post-PyPI (`v0.1.1`) end-to-end release audit (`docs/reviews/2026-12-05-v0.1.1-release-audit.md`); filed `MC-060`–`MC-063`.

## [0.1.1] - 2026-12-05

### 2026-12-05T17:06:53Z · Composer (Cursor)

- **OPS-006:** `mirthcraft==0.1.1` published to PyPI via Trusted Publishing ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47545840660)).
- **Verification:** `pip install mirthcraft==0.1.1` → `mirthcraft info` OK.

### 2026-12-05T16:57:35Z · Composer (Cursor)

- **v0.1.1:** Ship default YAML under `mirthcraft/data/` so installed wheels resolve `mirthcraft info` without a checkout.
- **Verification:** local wheel build + `mirthcraft info` OK from `/tmp`.

## [0.1.0] - 2026-12-05

### 2026-12-05T16:56:23Z · Composer (Cursor)

- **v0.1.0 release prep:** GitHub Release notes (`docs/releases/v0.1.0.md`), PyPI Trusted Publishing workflow + `docs/PYPI.md`.
- **mirthoss MLLP:** fixture `mirthoss-hl7-adt-mllp.xml`, `make e2e-mirthoss-mllp` (deploy + synthetic ADT ACK AA on `:17661`).
- **Cursor MCP snippets:** public clone URL + oielab / mirth_oss password-file examples.
- **Verification:** `pytest` 92 passed; mirthoss MLLP E2E OK.

### 2026-12-05T16:51:50Z · Composer (Cursor)

- Public repo follow-up: Dependabot (pip + Actions), bug/PR templates; publish checklist marked complete.
- **OPS-001/002:** Closed: https://github.com/gusmartinuk/mirthcraft is public; mirthoss test password remains `admin`.

### 2026-12-05T16:50:58Z · Composer (Cursor)

- **OPS-001:** Public GitHub publish to `gusmartinuk/mirthcraft` (URLs updated from provisional `gusmartin/…`).
- **OPS-002:** mirthoss local test password kept as `admin` (gitignored secrets file); no rotation required for lab.
- **Verification:** `pytest` 92 passed before push.

### 2026-12-05T16:49:37Z · Composer (Cursor)

- Dual-lab E2E: `make e2e-mirthoss` (seed → pull → validate → diff --base).
- Agent guides (Antigravity/OpenHands) aligned to `make check` + publish gate.
- **OPS-003** seed script; OPS-001/002 remain human-gated.
- **Verification:** `pytest` 92 passed; oielab + mirthoss live E2E OK.

### 2026-12-05T16:44:45Z · Composer (Cursor)

- Brought up **mirthoss** (`nextgenhealthcare/connect:4.5.2` on `127.0.0.1:19443`); enabled `mirth_oss` profile; scoped password resolution so OIE `MIRTHCRAFT_PASSWORD` does not bleed into mirth_oss.
- **Phase 2 live E2E** script `scripts/e2e_phase2_oielab.py`: pull → validate → diff → dry-run push → MLLP ACK (passed against oielab).
- Dual-lab smokes: oielab + mirthoss both OK.
- **Verification:** `pytest` 91 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:42:16Z · Composer (Cursor)

- **MC-025:** Tree-sitter JavaScript syntax gate (`js_syntax` errors) via `tree-sitter` + `tree-sitter-javascript`.
- **MC-051:** Mirth OSS lab scaffold (`labs/mirthoss`, ADR-0009, ports `19443`/`17661`) + `scripts/smoke_mirth_oss.py` (skip if disabled/down).
- **MC-052:** Public publish checklist (`docs/PUBLISH_CHECKLIST.md`).
- **Verification:** `pytest` 90 passed; `ruff`/`mypy` clean; oielab live smoke OK; mirthoss smoke SKIP (disabled).

### 2026-12-05T16:38:36Z · Composer (Cursor)

- **MC-040:** Documented out-of-process `db-mcp` contract + agent workflow (`docs/db-mcp.md`).
- **MC-041:** Offline `channel_id` ↔ `local_channel_id` map helper + `mirthcraft map-channel-ids` CLI.
- **Verification:** `pytest` 87 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:37:46Z · Composer (Cursor)

- **MC-032:** `mirthcraft serve --transport http|streamable-http` (host/port/path); Compose `mirthcraft-http` profile publishes `127.0.0.1:18090:8080`.
- **Verification:** `pytest` 83 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:37:20Z · Composer (Cursor)

- **MC-031:** MCP prompts: `full_flow_code_review`, `investigate_channel_errors`, `safe_channel_change`, `prepare_release_review` (all profiles).
- **Verification:** `pytest` 81 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:36:47Z · Composer (Cursor)

- **MC-030:** `prepare_prod_release` offline DEV↔PROD compare (pull tree or `export_backup` XML); MCP (DEV/PROD) + `mirthcraft prepare-prod-release`; reuses script-diff primitives; no second live Mirth session.
- **Verification:** `pytest` 79 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:35:05Z · Composer (Cursor)

- **MC-029:** `diff_channel` (MCP + CLI) comparing local scripts to server or `.mirth_base.xml`; structured `MirthApiError` results on authoring/lifecycle; constructor `target=` wins over `MIRTHCRAFT_ENV`; `TestSettings` + `mypy` packages include `tests`; smoke/SPEC alignment; `deploy_channels` library default `dry_run=True`.
- **Verification:** `pytest` 71 passed; `ruff`/`mypy` clean (`src` + `tests`).

### 2026-12-05T16:32:28Z · Composer (Cursor)

- Locked Phase 2 audit questions in **ADR-0008** (`diff_channel` in MC-029; drop convenience `.js`; all mutations `dry_run=True`; separate `pull_code_templates`; defer `MC-025`).
- **MC-026:** CLI `push --apply` policy gate + audit + `resolve_runtime_password`; `MirthClient` DEV-only mutation guard; workspace path containment; MLLP host allowlist; deploy/control default `dry_run=True`.
- **MC-027:** XStream `<set><string>` multi-deploy; `list_code_templates` unwrap; `pull_code_templates`; single-`<codeTemplate>` push patch; MLLP recv loop; MCP lifespan `aclose` + login lock.
- **MC-028:** Stop convenience `.js` generation; skip legacy views in linter; comment/string-aware brace warnings; transformer path match; empty `<script/>` + stale step cleanup.
- **Verification:** `pytest` 67 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:27:39Z · Antigravity

- Audited Phase 1 fixes (`f87b2bb`, `7138de7`) and Phase 2 core (`4a05390` `MC-021`, `c228c58` `MC-022`, `5d7a452` `MC-023`, `9232d43` `MC-024`) against OIE 4.7.0 Java servlets.
- Recorded full findings and open design questions for Cursor and Gus in `docs/reviews/2026-12-05-phase2-audit.md`.
- Filed peer-review backlog items `MC-026`–`MC-029` (`P0` CLI PROD push bypass & MLLP/path containment, OIE multi-deploy XML & code template pull/push/list, MLLP recv loop & lifespan, linter stale-file trap & brace false positives; `P1` missing `diff_channel`, `xml_engine` empty `<script/>`, structured errors, `mypy src tests` 7 errors, `SPEC.md` alignment).
- **Verification:** `pytest` 57 passed; `ruff check src tests` clean; `mypy src/mirthcraft` clean; `mypy src tests` failed with 7 errors in 3 test files (`_env_file=None`).

### 2026-12-05T16:23:13Z · Composer (Cursor)

- **MC-024:** MLLP client + `run_test_scenario` (DEV/TEST) reading `tests/scenarios.yaml`; optional channel stats before/after; ACK AA/CA check.
- **Verification:** `pytest` 57 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:22:28Z · Composer (Cursor)

- **MC-023:** `deploy_channels` / `control_channel` (start/stop/pause/resume/halt) via Mirth engine/status APIs; DEV MCP registration + dry-run.
- **Verification:** `pytest` 53 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:21:50Z · Composer (Cursor)

- **MC-022:** `push_channel` / `push_code_template` with lint gate, default `dry_run=true`, Mirth PUT/create client methods, `mirthcraft push` CLI.
- DEV registers authoring tools; PROD/TEST still omit them.
- **Verification:** `pytest` 51 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:20:10Z · Composer (Cursor)

- **MC-021:** `core/linter.py` enforces `coding_standards.yaml` (forbidden patterns, channelMap keys, naming, brace balance; URL namespace allowlist + comment strip).
- Registered `validate_workspace` MCP tool (DEV/TEST/PROD); added `mirthcraft validate` CLI.
- **Verification:** `pytest` + `ruff`/`mypy` on touched paths.

### 2026-12-05T16:10:00Z · Composer (Cursor)

- Started sibling oielab; live smoke passed (`channels=2`, redacted error search OK).
- **MC-020:** Patch-based `compile_channel` (channel scripts + per-step JS), semantic round-trip tests, `mirthcraft compile` CLI.
- Tightened PROD credential isolation (no DEV `PASSWORD_FILE` bleed); prod uses `MIRTHCRAFT_PROD_PASSWORD_FILE`.
- **Verification:** `pytest` 38 passed; `ruff`/`mypy` clean.

### 2026-12-05T16:06:12Z · Composer (Cursor)

- **MC-016:** Per-step decompile (`steps.json` + `NN_*.js|json`), richer `connector.json`, topology external endpoints / `sourceConnector`.
- **MC-017:** `mypy src/mirthcraft` clean; Makefile lint no longer ignores mypy.
- **MC-018/011:** Tests for audit, CLI, oielab fixture decompile/topology, config security (33 passed).
- **MC-010:** Added `tests/fixtures/oielab-hl7-adt-mllp.xml` + `oielab_adt_a01.hl7`.
- **MC-012:** GitHub Actions CI (`ruff`, `mypy`, `pytest`) for Python 3.12/3.13.
- **MC-009/050:** `scripts/smoke_oielab.py` + `docs/lab/PASSWORD_WIRING.md`.
- **MC-019:** SPEC contracts expanded; FastMCP wording cleaned; Phase 1 gate items closed.
- **Verification:** `pytest` 33 passed; `ruff` clean; `mypy` clean.

### 2026-12-05T16:03:16Z · Composer (Cursor)

- Accepted Antigravity Phase 1 audit; locked ADR-0007 (Phase 1 gate, step format A, dual-lab Mirth OSS, redaction always-on).
- **MC-013:** Deep OIE message redaction, MLLP/HL7/XML hardening, XXE-safe parser, audit scrubbing.
- **MC-014:** `dashboardStatus`, XStream config map, `includeCodeTemplates`, logout, RBAC 403 no-relogin, URL quoting, system info.
- **MC-015:** Backup path sanitize, ENV/TARGET fail-closed, PROD password/TLS isolation, `PASSWORD_FILE`, registered vs allowed tools, `.dockerignore`.
- `git init` on `main`; moved Turkish `spec1.md` to gitignored `scratch/`.
- **Verification:** `pytest` 28 passed; `ruff` clean.

### 2026-12-05T15:56:31Z · Antigravity

- Completed full end-to-end Phase 1 peer review cross-checked against sibling OIE 4.7.0 Java models (`../OpenIntegration/src/engine`).
- Recorded detailed findings and open design questions for Cursor and Gus in `docs/reviews/2026-12-05-phase1-audit.md`.
- Filed peer-review backlog items `MC-013`–`MC-019` (`P0` redaction bypass, XStream API parsing, path traversal/security footguns; `P1` `mypy --strict` errors, topology/XML bugs, test coverage, governance/spec gaps).
- **Verification:** `pytest` 15 passed; `ruff check src tests` clean; `mypy src tests` failed with 28 strict-mode errors in 5 files (currently masked by `|| true` in `Makefile`).

### 2026-12-05T15:46:14Z · Composer (Cursor)

- Migrated MCP integration to official SDK **mcp≥2.3** (`MCPServer`; FastMCP rename).
- Added PROD/DEV tool-registration tests; Mirth client `respx` tests.
- Docker image `mirthcraft:0.1.0` builds; `docker compose run … info --json` works.
- Marked backlog MC-001–MC-008 done; `docs/spec1.md` marked superseded by SPEC.md.
- **Verification:** `pytest` 15 passed; `ruff check` clean.

### 2026-12-05T15:44:13Z · Composer (Cursor)

- Initialized MirthCraft repository scaffold (Apache-2.0, pyproject, venv, Docker).
- Wrote English governance docs: SPEC, ARCHITECTURE, ROADMAP, BACKLOG, ADRs, AI orchestration, agent guides, lab notes.
- Implemented Phase 1 core: config/policy gate, redactor, XML decompile, topology, audit logger, Mirth API client, MCP server + CLI.
- Added unit tests for redactor, XML pull, policy gate, topology.

---
Updated: 2026-12-05T21:45:00Z  
AI: Composer (Cursor)  
Change: Human soak pause; OPS-012 deferred; Mirth Connect usage docs.
