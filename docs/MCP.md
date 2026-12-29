# MCP client setup (Cursor / Antigravity / OpenHands)

Day-to-day IDE wiring uses **`uvx mirthcraft serve`** after `mirthcraft init` ([QUICKSTART.md](QUICKSTART.md), [ADR-0010](adr/0010-zero-friction-onboarding.md)). Clone + editable install is only needed when hacking MirthCraft itself.

## Recommended: `uvx` (zero secrets in JSON)

```bash
# once
curl -LsSf https://astral.sh/uv/install.sh | sh
uvx mirthcraft init
uvx mirthcraft doctor
```

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "uvx",
      "args": ["mirthcraft", "serve"]
    }
  }
}
```

Non-`dev` profile:

```json
{
  "command": "uvx",
  "args": ["mirthcraft", "--target", "mirth_oss", "serve"]
}
```

Cursor one-click (still run `init` first):

[Add MirthCraft to Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=mirthcraft&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtaXJ0aGNyYWZ0Iiwic2VydmUiXX0=)

`~/.mirthcraft/environments.yaml` + `secrets/<profile>.pass` supply URL and credentials. IDE CWD no longer matters for workspace paths after `init`.

## Fallback: PyPI venv / pipx

```bash
python3 -m venv ~/.venvs/mirthcraft
source ~/.venvs/mirthcraft/bin/activate
pip install -U mirthcraft

which mirthcraft
python -m mirthcraft --version
```

Prefer `MIRTHCRAFT_*_PASSWORD_FILE` over inline passwords when not using `~/.mirthcraft`. See [lab/PASSWORD_WIRING.md](lab/PASSWORD_WIRING.md).

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "/absolute/path/to/venv/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"]
    }
  }
}
```

### Same launch via `python -m mirthcraft`

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "/absolute/path/to/venv/bin/python",
      "args": ["-m", "mirthcraft", "serve", "--transport", "stdio"]
    }
  }
}
```

## Unified Control Center Hub (Recommended, ADR-0014)

Launch one local Control Center (`uvx mirthcraft`) on `127.0.0.1:8765` to manage all encrypted server profiles, live permissions, and MCP access from one browser tab:

```bash
# Start Control Center UI + live MCP Gateway (/mcp and /mcp/<profile>)
uvx mirthcraft

# Or pair a client via 6-character browser approval
uvx mirthcraft connect --name "Cursor"
```

- **Unified multi-target endpoint:** `http://127.0.0.1:8765/mcp` (accesses all servers toggled `ON`; tools accept `target="<profile>"`, or default automatically when one server is enabled).
- **Pinned single-target endpoint:** `http://127.0.0.1:8765/mcp/<profile_key>` (strictly pins an agent to one server).
- **Authentication:** `Authorization: Bearer <session_key>` (copied from the Control Center top bar, or minted via 1-click browser pairing). When the Master Vault is locked, `/mcp` fails closed with `HTTP 423 Locked` and returns the Control Center unlock URL.
- **Legacy / headless HTTP mode:** `mirthcraft unlock <profile>` (per-profile RAM process) and `mirthcraft serve --transport http` with `MIRTHCRAFT_MCP_BEARER_TOKEN[_FILE]` remain supported ([lab/ISOLATED_HTTP_MCP.md](lab/ISOLATED_HTTP_MCP.md), [adr/0013-encrypted-profile-vault-and-local-ui.md](adr/0013-encrypted-profile-vault-and-local-ui.md)).

## Multi-lab (oielab + mirthoss + bridgelink)

Use **separate MCP entries** (separate `MIRTHCRAFT_HOME` workspaces or `--target`). Combined recipe: [lab/DUAL_LAB_MCP.md](lab/DUAL_LAB_MCP.md). Cross-server channel migration guide & case study (Mirth 4.5.2 -> OIE 4.7.0): [lab/CROSS_SERVER_MIGRATION.md](lab/CROSS_SERVER_MIGRATION.md). Labs: [lab/OIELAB.md](lab/OIELAB.md), [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md), [lab/BRIDGELINK.md](lab/BRIDGELINK.md).

Single-process multi-profile `serve` is intentionally unsupported; separate MCP entries keep policy and credentials isolated.

## Antigravity / OpenHands

Same `command` / `args` shape as Cursor. Prefer `uvx`. Do not embed passwords in the snippet.

## Editable clone (contributors only)

```bash
git clone https://github.com/gusmartinuk/mirthcraft.git
cd mirthcraft
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
# mcp.json command → absolute path to .venv/bin/mirthcraft  OR use uvx against a published build
```

## MCP Tool Catalog (40 tools)

Every tool enforces strict argument allowlists (`extra=forbid`) and live policy/capability checks. Under `PROD`, write/deploy/control/test/rollback tools are omitted from `list_tools()`.

| Category | Tools | Policy | Purpose |
| --- | --- | --- | --- |
| **Gateway & Menu** | `list_targets`, `mirthcraft_menu` | All | List currently enabled Mirth/OIE servers and launch 21 guided workflows by short code (`1A`..`4G` + custom prompts). |
| **Discovery & Impact** | `get_server_info`, `list_channels`, `get_channel_topology`, `get_connection_map`, `analyze_impact`, `list_code_templates`, `get_config_map_keys`, `search_workspace`, `audit_certificates`, `audit_ssl_posture`, `plan_certificate_rotation` | DEV / TEST / PROD | Inspect engine version, filtered channel lists, routing topology (including JS `routeMessage*`), connector inventory, reverse impact analysis, templates, masked config map keys, secret-scrubbed workspace search, SSL certificate blast-radius matrix, TLS/secret posture audit, and dry-run cert rotation plans (with Hub multi-target `targets=[...]` sweeps). |
| **Diagnostics & Synthetic** | `get_channel_stats`, `count_messages`, `list_messages`, `search_error_messages`, `get_message_trace`, `synthesize_test_message`, `search_server_events`, `search_server_logs` | DEV / TEST / PROD* | Fail-closed filtered message queries, traces, PHI-free Mod-11 synthetic HL7v2/FHIR payload synthesis, events, and server logs with mandatory redaction. |
| **Diff & History** | `compare_channels`, `diff_channel`, `list_channel_revisions`, `diff_channel_revisions` | DEV / TEST / PROD | Live in-RAM cross-server or same-server channel comparison, workspace diff, and readable JS/JSON revision history diffs. |
| **Workspace** | `pull_channels`, `pull_code_templates`, `pull_global_scripts`, `validate_workspace`, `scaffold_channel` | DEV / TEST / PROD | Incremental concurrent channel sync (compact summary by default), XML decompilation to `.js`/`.json`, Rhino E4X-aware linting, and scaffolding from verified bases. |
| **Write & Rollback** | `push_channel`, `push_code_template`, `push_global_scripts`, `rollback_channel_revision`, `apply_certificate_rotation` | DEV only | Lint-gated dry-run-by-default uploads with read-back verification, revision auto-sync, safe rollback, and bulk SSL alias rotation with batch rollback. |
| **Lifecycle & Test** | `deploy_channels`, `control_channel`, `run_test_scenario` | DEV / DEV+TEST | Deploy/undeploy, start/stop/pause/resume/halt, and synthetic MLLP/HTTP test runner. |
| **Release & Backup** | `export_backup`, `prepare_prod_release` | DEV / TEST / PROD | Timestamped XML/template/global-script backups and offline DEV-vs-PROD release comparison. |

## Smoke after wiring

```bash
uvx mirthcraft info --json
uvx mirthcraft doctor --json
```

Expect `registered_tools` and the active `target` / `base_url`. If login fails, run `mirthcraft doctor` for TLS/port/credential hints.

---
Updated: 2026-12-07T20:53:52Z  
AI: Antigravity  
Change: Documented encrypted vault (`mirthcraft ui`, `mirthcraft unlock`, `BearerAuthMiddleware`, ADR-0013) and updated pip install snippet.
