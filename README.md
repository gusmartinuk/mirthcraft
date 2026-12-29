# MirthCraft

Zero-trust MCP bridge and Control Center Hub for **Mirth Connect**, **Open Integration Engine (OIE)**, and **BridgeLink**. SSL/certificate governance, secret-scrubbed workspace search, incremental sync, safe XML patching, environment policy gates, and fail-closed PHI/PII redaction.

**License:** Apache-2.0  
**Status:** Active (`mirthcraft==0.7.1` on PyPI · 40 MCP tools · 21 guided workflows · 317+ tests)  
**Python:** 3.12+  
**Links:** [Reference Book (Docs)](https://gusmartinuk.github.io/mirthcraft/) · [Product Showcase](https://gusmartin.co.uk/mirthcraft/) · [PyPI](https://pypi.org/project/mirthcraft/) · [Changelog](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/CHANGELOG.md)

![MirthCraft offline CLI demo](https://raw.githubusercontent.com/gusmartinuk/mirthcraft/main/docs/assets/mirthcraft-demo.gif)

*Offline walkthrough: `demo` → `doctor` → `validate` → `diff` → `PROD` tool gate. Regenerate with `make record-demo`.*

Live video demos (OpenHands + OIE 4.7.0 Web Admin): [Part 1: Safe AI, NHS ODS API & PHI Redaction](https://youtu.be/sIrRH7nsMc8) · [Part 2: TCP, MSSQL & Team Standards](https://youtu.be/DGy5m_0Fyns)

## Quick start

Full guide: **[docs/QUICKSTART.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/QUICKSTART.md)** ([ADR-0010](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/adr/0010-zero-friction-onboarding.md)).

```bash
# 30s offline demo (no Mirth server)
uvx mirthcraft demo

# 2 min live setup → ~/.mirthcraft/ (no secrets in mcp.json)
uvx mirthcraft init
uvx mirthcraft doctor
```

Antigravity & Cursor MCP (default setup after `init`; zero secrets, CWD-safe):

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

[Add MirthCraft MCP to Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=mirthcraft&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtaXJ0aGNyYWZ0Iiwic2VydmUiXX0=)

- **Dedicated Mirth / OIE user:** Create a dedicated service account (e.g. `mirthcraft_dev` or `mirthcraft_ro`) instead of using `admin` so every AI action is attributable in Mirth/OIE Events.
- **Other MCP clients:** Works with **OpenHands** (one-prompt PyPI install), **VS Code** (GitHub Copilot, Cline, Kilo Code), **Codex**, **Gemini CLI**, and **Claude Code**. Recipes in [docs/QUICKSTART.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/QUICKSTART.md) and [docs/MCP.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/MCP.md).
- **Fallbacks:** `pipx install mirthcraft` or `pip install mirthcraft`.

### Control Center Hub & Single Master Vault (Recommended)

Launch one local-only (`127.0.0.1:8765`) Control Center that serves **both** the encrypted Master Vault Web UI and the live MCP Gateway ([ADR-0014](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/adr/0014-control-center-hub-and-revision-history.md)):

```bash
# Launch Control Center (Master Vault UI + live /mcp & /mcp/<profile> gateway)
uvx mirthcraft
# Optional desktop system tray icon (pip install 'mirthcraft[tray]'):
# uvx mirthcraft start --tray

# Pair a CLI or AI client via 6-character browser approval
uvx mirthcraft connect --name "VS Code"
```

- **One Master Passphrase:** Encrypts all Mirth/OIE server credentials locally (`~/.mirthcraft/vault.enc`, `scrypt` + `AES-256-GCM`, `0600`). Edit URLs or usernames without re-typing passwords; stored passwords are never sent back to the browser.
- **Live Grid & Governance:** Toggle servers **ON/OFF** and flip **Read / Write / Deploy / Test / Logs** permissions live without restarting your IDE (`PROD` stays immutably read-only).
- **One IDE setup, multi-server ready:** Connect once to `http://127.0.0.1:8765/mcp` (all enabled servers) or `/mcp/<profile>` (pinned) using the top-bar Session Key or 1-click browser pairing. Watch every AI tool call in the **Live MCP Activity** feed.
- **Channel Revision History & Semantic Diff:** Every `push_channel` preserves Mirth/OIE's revision increment, auto-syncs local `.mirth_base.xml`, captures snapshots, and unlocks readable JS/JSON `diff_channel_revisions` and dry-run `rollback_channel_revision`.
- **SSL Governance, Search & Incremental Sync (v0.7.x):** `search_workspace` scrubs secrets before matching (no raw disk access or secret oracles), `audit_certificates` classifies aliases as `CRITICAL`/`DORMANT`/`ORPHAN`, `audit_ssl_posture` flags weak TLS protocols/ciphers, trust bypasses, and hardcoded secrets, `targets=[...]` runs parallel multi-target sweeps across enabled servers, `plan_certificate_rotation` / DEV-only `apply_certificate_rotation` patch XML safely with batch rollback, `pull_channels` performs revision-aware concurrent incremental sync (compact summary by default), and `list_channels` supports filtering/pagination.

Cross-server migration guide: [docs/lab/CROSS_SERVER_MIGRATION.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/lab/CROSS_SERVER_MIGRATION.md) · Isolated HTTP MCP guide: [docs/lab/ISOLATED_HTTP_MCP.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/lab/ISOLATED_HTTP_MCP.md).

## Why MirthCraft

This is not a 1:1 REST wrapper. Design principles:

1. **Token economy + deterministic XML**: LLMs edit `.js` / `.json`; MirthCraft patches `.mirth_base.xml`.
2. **Zero-trust by environment**: `PROD` never registers write/deploy tools.
3. **Privacy by design**: message content is redacted before it reaches the model.
4. **Git-friendly workspace**: develop locally; MCP syncs, validates, and prepares releases.

## MCP Tool Catalog (40 tools)

All tools enforce strict argument allowlists (`extra=forbid`), mandatory PHI/secret redaction on diagnostics, and live Control Center permissions (`PROD` omits write/deploy/control/test/rollback tools from `list_tools()`).

| Category | Tools | Policy | Description |
| --- | --- | --- | --- |
| **Control Center & Menu** | `list_targets`, `mirthcraft_menu` | All | List currently enabled Mirth/OIE servers (no secrets) and launch Lotus 1-2-3 / T-code guided workflows (21 built-in `1A`..`4G` + user custom prompts). |
| **Discovery & Impact** | `get_server_info`, `list_channels`, `get_channel_topology`, `get_connection_map`, `analyze_impact`, `list_code_templates`, `get_config_map_keys`, `search_workspace`, `audit_certificates`, `audit_ssl_posture`, `plan_certificate_rotation` | DEV / TEST / PROD | Inspect engine version, filtered channel states, routing graphs (including JS `routeMessage*`), connector/port/FTP/SFTP/DB/disk maps, reverse blast-radius impact analysis, templates, masked config map keys, secret-scrubbed workspace search, SSL certificate matrix (`CRITICAL`/`DORMANT`/`ORPHAN`), TLS/secret posture audits, and read-only cert rotation diffs (plus Hub multi-target `targets=[...]` sweeps). |
| **Diagnostics & Synthetic Test** | `get_channel_stats`, `count_messages`, `list_messages`, `search_error_messages`, `get_message_trace`, `synthesize_test_message`, `search_server_events`, `search_server_logs` | DEV / TEST / PROD* | Fail-closed filtered message counts/summaries/traces, PHI-free synthetic HL7v2/FHIR payload synthesis (Mod-11 valid `999` NHS range), server events, and Server Log lines with mandatory redaction. (*`search_server_logs` requires `Logs` enabled + `channel_id` on PROD.) |
| **Comparison & Revision History** | `compare_channels`, `diff_channel`, `list_channel_revisions`, `diff_channel_revisions` | DEV / TEST / PROD | Compare two live channels in RAM (same server or cross-server, zero disk pulls), diff workspace vs server, inspect captured revision snapshots, and view readable JS/JSON unified diffs. |
| **Workspace & Authoring** | `pull_channels`, `pull_code_templates`, `pull_global_scripts`, `validate_workspace`, `scaffold_channel` | DEV / TEST / PROD | Incremental concurrent channel sync (compact summary by default), XML decompilation into clean `.js`/`.json` files, Rhino E4X-aware tree-sitter gates, and channel scaffolding from verified bases (no invented XStream). |
| **Write & Rollback** | `push_channel`, `push_code_template`, `push_global_scripts`, `rollback_channel_revision`, `apply_certificate_rotation` | DEV only (`Write`) | Lint-gated, dry-run-by-default uploads with post-push read-back verification, automatic `<revision>` sync, safe forward-bumping revision rollback, and bulk SSL certificate alias rotation with batch rollback. |
| **Lifecycle & Testing** | `deploy_channels`, `control_channel`, `run_test_scenario` | DEV (`Deploy`) / DEV+TEST (`Test`) | Dry-run-by-default deploy/undeploy and start/stop/pause/resume/halt controls; synthetic MLLP/HTTP test scenario runner with redacted ACK checks. |
| **Backup & Release Prep** | `export_backup`, `prepare_prod_release` | DEV / TEST / PROD | Export timestamped XML + code template + global script backups and run offline DEV-vs-PROD release diffs. |

## Install

```bash
# Preferred desktop path
uvx mirthcraft --version

# Classic
pip install mirthcraft
# pin: pip install mirthcraft==0.7.1

mirthcraft info
mirthcraft doctor --offline
```

Operator config lives under `~/.mirthcraft/` after `mirthcraft init` (override with `MIRTHCRAFT_HOME`). Advanced env wiring: [docs/lab/PASSWORD_WIRING.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/lab/PASSWORD_WIRING.md).

## Develop from source

```bash
git clone https://github.com/gusmartinuk/mirthcraft.git
cd mirthcraft

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# Prefer MIRTHCRAFT_PASSWORD_FILE for oielab (see docs/lab/PASSWORD_WIRING.md)

make check          # ruff + mypy + pytest
make verify-onboarding  # clean-room wheel + foreign CWD (MC-095)
mirthcraft info
```

### MCP (stdio) for IDEs

```bash
uvx mirthcraft serve
# or: mirthcraft serve --transport stdio
# or: python -m mirthcraft serve --transport stdio
```

Streamable HTTP (loopback / isolated-agent / team server; set `MIRTHCRAFT_MCP_BEARER_TOKEN` or `MIRTHCRAFT_MCP_BEARER_TOKEN_FILE` for Bearer auth, or use `mirthcraft unlock <profile>` for automatic per-session Bearer auth):

```bash
mirthcraft serve --transport http --host 127.0.0.1 --port 8080
# or: mirthcraft unlock <profile>
# or: docker compose --profile http up mirthcraft-http
```

Snippets: [docs/MCP.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/MCP.md). Agent loop: [docs/AI_ORCHESTRATION.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/AI_ORCHESTRATION.md).

### Docker

```bash
docker compose build
docker compose run --rm mirthcraft info --json
```

## Local labs

| Lab | Role | Docs |
| --- | --- | --- |
| Sibling **OpenIntegration** (`oielab`) | Primary DEV (`dev`), OIE 4.7.0 | [docs/lab/OIELAB.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/lab/OIELAB.md) |
| **mirthoss** (`labs/mirthoss`) | Second DEV (`mirth_oss`), Connect 4.5.2 | [docs/lab/MIRTH_OSS.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/lab/MIRTH_OSS.md) |
| **bridgelink** (`labs/bridgelink`) | Third DEV (`bridgelink`), BridgeLink 26.9.0 | [docs/lab/BRIDGELINK.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/lab/BRIDGELINK.md) |

```bash
make smoke-labs                 # skip-friendly if a lab is down
make e2e-phase2                 # oielab pull→lint→diff→dry-run→MLLP
make e2e-mirthoss-mllp          # mirthoss ADT ACK

# CLI parity (also available as MCP tools)
mirthcraft list-channels
mirthcraft pull
mirthcraft backup
mirthcraft topology --channel-dir workspace/channels/<slug>
mirthcraft deploy <channel-uuid>          # dry-run; add --apply for real
mirthcraft control <channel-uuid> start   # dry-run; add --apply for real
```

## Documentation

Project documentation lives under [`docs/`](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/README.md):

| Doc | Purpose |
| --- | --- |
| **[Reference Book (Web)](https://gusmartinuk.github.io/mirthcraft/)** | Searchable MkDocs Material site: all 40 MCP tools, 21 workflows, cookbooks, and `llms.txt` |
| [docs/QUICKSTART.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/QUICKSTART.md) | 30s demo + 2min init (start here) |
| [docs/SPEC.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/SPEC.md) | Normative product/technical specification |
| [docs/BACKLOG.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/BACKLOG.md) | Prioritized work items |
| [docs/PYPI.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/PYPI.md) | Trusted Publishing / install |
| [docs/DECISIONS.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/DECISIONS.md) | Architecture Decision Records index |
| [docs/AI_ORCHESTRATION.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/AI_ORCHESTRATION.md) | Multi-AI workflow |
| [docs/CHANGELOG.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/CHANGELOG.md) | Release / session change log |

## Naming

| Component | Value |
| --- | --- |
| Repo / product | `mirthcraft` |
| Python package | `mirthcraft` |
| MCP server name | `mirthcraft` |
| CLI | `mirthcraft` |
| Resource URI scheme | `mirthcraft://…` |
| Env prefix | `MIRTHCRAFT_` |
| User home | `~/.mirthcraft` (`MIRTHCRAFT_HOME`) |

## Trademarks

Mirth® and Mirth Connect® are registered trademarks of NextGen Healthcare. MirthCraft is an independent Apache-2.0 open-source project and is not affiliated with, endorsed by, or sponsored by NextGen Healthcare or the Eclipse Foundation. Open Integration Engine (OIE) and BridgeLink names are used solely to describe compatibility.

## Safety

- Never commit real PHI, passwords, or production URLs.
- Fixtures must be synthetic.
- `PROD` policy is read-only by construction (see `tests/test_policy_gate.py`).
