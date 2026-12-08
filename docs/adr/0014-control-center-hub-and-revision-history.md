# ADR-0014: Unified Control Center Hub, Master Vault, Live Governance & Semantic Revision History (`v0.5.0`)

- **Status:** Accepted
- **Date:** 2026-12-08
- **Supersedes (UX layer):** Split `ui` + per-profile `unlock` workflow from [ADR-0013](0013-encrypted-profile-vault-and-local-ui.md) (retains all cryptographic and security invariants of ADR-0013)
- **Backlog:** `MC-140`, `MC-141`, `MC-142`, `MC-143`, `MC-144`, `OPS-027`

## 1. Context & Problem Statement

`v0.4.0` / `v0.4.1` ([ADR-0013](0013-encrypted-profile-vault-and-local-ui.md)) closed the critical credential-isolation gap by encrypting Mirth/OIE credentials at rest (`scrypt` + `AES-256-GCM`) and isolating HTTP MCP with per-session Bearer tokens. However, real-world desktop usage in VS Code, Cursor, Antigravity, and terminal sessions surfaced six major friction points:

1. **Split-brain architecture (`ui` vs `unlock` vs `serve`):** Unlocking a profile in `mirthcraft ui` only unlocked it inside the UI process's RAM (for `Test Connection`). Exposing it to MCP required separate `mirthcraft unlock <profile> --port ...` terminals and manual `MIRTHCRAFT_WORKSPACE=...` isolation for each server.
2. **Per-profile passphrases and destructive editing:** Remembering a separate passphrase per server and re-entering Base URL, username, Mirth password, and passphrase just to correct one typo in a profile created heavy friction.
3. **Silent black-screen hangs in IDEs:** When an IDE auto-launches a `stdio` MCP server in a hidden subprocess, there is no visible status indicator, and any interactive passphrase prompt silently hangs without user feedback.
4. **Port and token churn:** Every new `unlock` session generated a fresh port/token combination requiring repeated edits to `mcp.json`.
5. **Channel revision sync gap on consecutive AI edits:** While Mirth/OIE increments `<revision>` on `PUT /api/channels/{id}`, `push_channel` discarded the read-back XML instead of syncing local `.mirth_base.xml` and `channel.meta.json`. Consecutive AI pushes without an intermediate `pull_channels` therefore hit stale-revision rejections unless `override=true` was forced, and `PushResult` did not surface `previous_revision` -> `new_revision`.
6. **Missing readable revision history and semantic diff:** NextGen Mirth's Channel History plugin is commercial (absent on open-source Mirth Connect 4.5.2 and standard OIE 4.7.0), and native raw-XML diffs are difficult to review. Operators need revision tracking, clean script/property diffs between any two revisions, and safe dry-run rollback.

## 2. Decision

Release **`v0.5.0`** around five cohesive pillars while preserving every zero-trust invariant from `ADR-0013`:

### Pillar 1 (`MC-140`): Unified Master Vault (`~/.mirthcraft/vault.enc`)
- Replace per-profile passphrases with a **single Master Passphrase** protecting one AES-256-GCM encrypted vault file (`~/.mirthcraft/vault.enc`, `scrypt` KDF, `0600` POSIX permissions, atomic writes).
- One unlock action in the browser decrypts the entire vault into Hub RAM with a selectable TTL (`1h`, `4h`, `8h`).
- **Non-destructive partial editing:** Authenticated browser sessions can edit `display_name`, `base_url`, `username`, `policy`, `verify_ssl`, `workspace`, and live capability toggles without re-typing the Mirth password or master passphrase. Leaving the password field blank preserves the existing secret in RAM; existing passwords are **never** sent back to the browser DOM (strictly write-only).
- **Auto-isolated workspaces:** Each profile defaults to `~/.mirthcraft/workspaces/<profile_key>/`, removing manual `MIRTHCRAFT_WORKSPACE` wiring during multi-server operations.
- **One-click legacy migration:** Detect existing `~/.mirthcraft/environments.yaml` or `v0.4.x` `~/.mirthcraft/vault/*.enc` profiles and offer one-click import inside the Control Center (while keeping legacy `mirthcraft serve` / `init` intact for headless CI scripts).

### Pillar 2 (`MC-141`): Unified Control Center Hub (`mirthcraft` / `mirthcraft start` / `mirthcraft ui`)
- One local loopback process (`127.0.0.1:8765` by default) serves **both**:
  1. The hardened **Admin Web UI** (`/` + `/api/admin/*`) protected by Master Passphrase, `HttpOnly; SameSite=Strict` session cookie, CSRF header, strict `Host`/`Origin` validation, CSP `frame-ancestors 'none'`, and pure DOM rendering (zero `innerHTML`/`onclick=`).
  2. The live **MCP Gateway** on the exact same port:
     - **Unified multi-target endpoint (`/mcp`):** One IDE configuration talks to all currently enabled (`ON`) servers simultaneously (tools accept an optional `target` profile key, defaulting automatically when exactly one server is active, plus a `list_targets` discovery tool).
     - **Pinned per-target endpoints (`/mcp/<profile_key>`):** Available automatically on the same port when an operator wants to restrict an agent strictly to one profile.
- **Grid / Table Management & Live Governance:**
  - Every server appears as a table row with an instant **MCP ON/OFF** toggle (no restart, no `mcp.json` edit).
  - Per-server live **Capability Toggles**: `Read` (always on when enabled), `Write` (`push_*`), `Deploy/Control` (`deploy_channels`, `control_channel`), `Test` (`run_test_scenario`), and `Server Logs` (`search_server_logs`).
  - **Hard PROD invariant:** On `PROD` profiles, `Write`, `Deploy/Control`, and `Test` are immutably locked `OFF` in both backend policy enforcement and UI controls.
  - **Live Activity Feed:** Real-time ring buffer of MCP calls (timestamp, target, tool, status `OK`/`BLOCKED`/`ERROR`, latency) so the operator always sees what AI agents are doing, alongside a persistent **[Lock Vault]** button.

### Pillar 3 (`MC-142`): Dual-Mode AI Authentication & Zero Black-Screen Pairing
- **Option A (Session Key + 1-Click Pairing with Code Confirmation):**
  1. **Top-bar Session Key (`mc_sess_...`):** Shown when unlocked with 1-click Copy and Rotate/Revoke buttons for immediate HTTP MCP configuration (OpenHands, Cursor, VS Code, Antigravity).
  2. **Browser Pairing (`POST /api/pair/request` + `mirthcraft connect`):** New clients request pairing and receive a short 6-character human verification code (for example `482-K9P`). A prominent banner appears in the Control Center requiring the operator to confirm the 6-character code before clicking Approve (`[Approve 8h] [Deny]`); once confirmed, the client receives a scoped token once.
- **Zero Black-Screen Flow (`mirthcraft connect` + `423 Locked`):**
  - `mirthcraft connect` never hangs silently on stdin; if the Control Center Hub is not running it prints the start command and exits cleanly.
  - When the Master Vault is locked, `/mcp` returns `HTTP 423 Locked` with `control_center_url` so AI clients immediately ask the human to unlock in the browser. (Standalone `mirthcraft serve` remains unchanged for legacy/headless stdio and CI workflows.)

### Pillar 4 (`MC-143`): Channel Revision Integrity + Semantic Revision History & Diff
- **Preserve default Mirth/OIE revision increments on `push_channel`:**
  - Read pre-push `<revision>` and post-push `<revision>` from the server; report `previous_revision` and `new_revision` in `PushResult`.
  - After every successful push (and verified read-back), automatically refresh local `.mirth_base.xml` and `channel.meta.json` with the server's updated XML and `<revision>`. Consecutive AI edits now naturally increment `rev 1 -> 2 -> 3` without requiring `override=true`.
- **Automatic Local Revision Snapshot Store (`workspace/.history/<channel_id>/`):**
  - On `pull_channels` and before/after every `push_channel`, store an immutable XML snapshot plus metadata (`revision`, `captured_at`, `source`, `actor`, `comment`, `sha256`).
  - Works identically on open-source Mirth Connect 4.5.2 and OIE 4.7.0 without requiring the commercial Channel History plugin.
- **Semantic Revision History, Diff & Rollback (MCP + UI):**
  - `list_channel_revisions(channel_id)`: lists captured revisions (and current live server revision).
  - `diff_channel_revisions(channel_id, from_revision, to_revision)`: decompiles both snapshots with `XmlEngine` and returns **readable unified diffs** per `.js` script and connector `.json` property (eliminating unreadable raw-XML diffs).
  - `rollback_channel_revision(channel_id, to_revision, dry_run=True)`: DEV-only, lint-gated restoration that patches the target snapshot's `<revision>` to the server's current revision before `PUT`, so Mirth/OIE creates a clean forward revision `N -> N+1` instead of overwriting history.

### Pillar 5 (`MC-144` & `OPS-027`): Optional Desktop Tray Companion & Product Showcase
- **`MC-144` (Optional System Tray):** Add an optional extra (`pip install mirthcraft[tray]`, cross-platform Linux/Windows/macOS via `pystray` + `Pillow` where supported, gracefully skipped on headless Linux) providing a menu-bar/tray icon with `Open Control Center` (mints a fresh one-time launch URL), `Lock Vault`, and `Quit MirthCraft`. Core `uvx mirthcraft` remains 100% free of GUI toolkit dependencies.
- **`OPS-027` (Docs, PyPI & Product Showcase):** Update GitHub `README.md`, `QUICKSTART.md`, `MCP.md`, PyPI landing page, blog post, and build a dedicated MirthCraft Product & Case-Study showcase section on `gusmartin.co.uk` with visuals (Control Center screenshots, Cross-Server Migration, and Semantic Revision Diff walkthroughs).

## 3. Security Invariants (Unchanged / Strengthened)

1. **Zero plaintext Mirth passwords on disk** in Master Vault mode (`~/.mirthcraft/vault.enc`, `scrypt` with enforced parameter floor `N>=16384, r>=8, p>=1` + `AES-256-GCM`, `0600`). Master passphrase stays in RAM only for the chosen TTL and is wiped immediately on Lock/exit.
2. **Write-only secrets over HTTP:** Admin UI endpoints never return stored Mirth passwords to the browser DOM.
3. **Strict Admin vs MCP plane separation:** AI clients hold MCP session/paired tokens only; they cannot call `/api/admin/*` to unlock the vault, change capabilities, enable disabled profiles, or approve pairing requests.
4. **Loopback-only Control Center:** Both Control Center UI and Hub MCP Gateway bind strictly to `127.0.0.1` (non-loopback hosts are refused; remote/container deployments continue to use `mirthcraft unlock --allow-remote-bind` or `mirthcraft serve --transport http` with Bearer auth).
5. **PROD immutability & dynamic tool omission:** `PROD` profiles remain read-only by construction across **both** dynamic `list_tools()` filtering (write/deploy/control/test/rollback tools are omitted when only PROD targets are active or pinned) and runtime capability checks.
6. **History snapshot containment:** `RevisionHistoryStore.load_snapshot_xml` enforces strict path containment under `.history/<channel_id>/` and rejects traversal filenames (`..`, slashes, absolute paths).

## 4. Implementation Order

1. **`MC-143` (Revision Sync + Local Snapshot History + Semantic Diff/Rollback):** fast, self-contained, directly fixes revision tracking and adds high-value diff/history tools.
2. **`MC-140` (Unified Master Vault core + v0.4/YAML migration):** rock-solid crypto and partial-edit model with full unit tests.
3. **`MC-141` + `MC-142` (Unified Control Center Hub + Grid UI + Live Governance + Dual Auth + Zero-Hang Bridge):** single `uvx mirthcraft` hub serving Web UI + `/mcp` + `/mcp/<profile>` + Activity Feed + Pairing.
4. **`MC-144` (Optional Tray Companion):** lightweight optional extra.
5. **Cursor Security Audit + Docs / PyPI / Showcase (`OPS-027`):** full verification before `v0.5.0` release.

---
Updated: 2026-12-08T18:02:20Z  
AI: Antigravity  
Change: Aligned loopback-only Control Center, pairing code confirmation, tray Lock Vault + fresh launch URL, scrypt floor, snapshot path containment, and dynamic PROD list_tools omission after Cursor re-audit.
