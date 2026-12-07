# MirthCraft

MCP bridge for **Mirth Connect** and **Open Integration Engine (OIE)**. Safe discovery, diagnostics, workspace sync, and authoring, with environment policy gates and PHI/PII redaction.

**License:** Apache-2.0  
**Status:** Alpha, Phases 1–6 complete; **`mirthcraft==0.4.1`** on PyPI  
**Python:** 3.12+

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

### Encrypted Multi-Profile Vault & Local Admin UI (`v0.4.0`)

For shell-capable AI agents or `PROD` targets where plaintext `~/.mirthcraft/secrets/` files are not enough ([ADR-0013](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/adr/0013-encrypted-profile-vault-and-local-ui.md)):

```bash
# Hardened local-only (127.0.0.1) Vault & Profile Manager UI (add/edit/delete, unlock/lock, live connection test)
uvx mirthcraft ui

# Or migrate an existing profile from environments.yaml into ~/.mirthcraft/vault/<profile>.enc
uvx mirthcraft vault migrate
uvx mirthcraft vault list

# Unlock a profile into RAM and serve Streamable HTTP MCP with per-session Bearer auth (Ctrl+C to lock)
uvx mirthcraft unlock <profile>
```

Full isolated-MCP architecture guide: [docs/lab/ISOLATED_HTTP_MCP.md](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/lab/ISOLATED_HTTP_MCP.md).

## Why MirthCraft

This is not a 1:1 REST wrapper. Design principles:

1. **Token economy + deterministic XML**: LLMs edit `.js` / `.json`; MirthCraft patches `.mirth_base.xml`.
2. **Zero-trust by environment**: `PROD` never registers write/deploy tools.
3. **Privacy by design**: message content is redacted before it reaches the model.
4. **Git-friendly workspace**: develop locally; MCP syncs, validates, and prepares releases.

## Install

```bash
# Preferred desktop path
uvx mirthcraft --version

# Classic
pip install mirthcraft
# pin: pip install mirthcraft==0.4.1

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

All project records live under [`docs/`](https://github.com/gusmartinuk/mirthcraft/blob/main/docs/README.md) and are written in **English** (public-repo ready). Local spoken/command language may be Turkish; committed artifacts stay English.

| Doc | Purpose |
| --- | --- |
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
