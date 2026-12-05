# MCP client setup (Cursor / Antigravity / OpenHands)

Day-to-day IDE wiring uses the **PyPI** package. Clone + editable install is only needed when hacking MirthCraft itself.

## Install (PyPI)

```bash
python3 -m venv ~/.venvs/mirthcraft
source ~/.venvs/mirthcraft/bin/activate
pip install -U "mirthcraft==0.1.2"

which mirthcraft          # console script on PATH
python -m mirthcraft --version   # same entry via module
```

Prefer `MIRTHCRAFT_*_PASSWORD_FILE` over inline passwords. See [lab/PASSWORD_WIRING.md](lab/PASSWORD_WIRING.md).

## Cursor `mcp.json` — oielab (default DEV)

Use an **absolute** path to the console script (or interpreter). Relative `command` values break when the IDE cwd differs.

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "/home/YOU/.venvs/mirthcraft/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "dev",
        "MIRTHCRAFT_PASSWORD_FILE": "/absolute/path/to/OpenIntegration/secrets/admin_password",
        "MIRTHCRAFT_WORKSPACE": "/absolute/path/to/your/workspace"
      }
    }
  }
}
```

### Same launch via `python -m mirthcraft`

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "/home/YOU/.venvs/mirthcraft/bin/python",
      "args": ["-m", "mirthcraft", "serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "dev",
        "MIRTHCRAFT_PASSWORD_FILE": "/absolute/path/to/OpenIntegration/secrets/admin_password",
        "MIRTHCRAFT_WORKSPACE": "/absolute/path/to/your/workspace"
      }
    }
  }
}
```

## Cursor `mcp.json` — mirthoss (second lab)

```json
{
  "mcpServers": {
    "mirthcraft-mirthoss": {
      "command": "/home/YOU/.venvs/mirthcraft/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "mirth_oss",
        "MIRTHCRAFT_MIRTH_PASSWORD_FILE": "/absolute/path/to/mirthcraft/labs/mirthoss/secrets/admin_password",
        "MIRTHCRAFT_WORKSPACE": "/absolute/path/to/your/workspace-mirthoss"
      }
    }
  }
}
```

Run both server entries together for dual-lab sessions. Combined recipe + CLI `--target`: [lab/DUAL_LAB_MCP.md](lab/DUAL_LAB_MCP.md). Labs: [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md), [lab/OIELAB.md](lab/OIELAB.md).

### Combined dual-lab (copy both into one `mcp.json`)

Use **separate workspaces** and scoped password env vars. Full example: [lab/DUAL_LAB_MCP.md](lab/DUAL_LAB_MCP.md).

Single-process multi-profile `serve` is intentionally unsupported — two MCP entries keep policy and credentials isolated.

## Antigravity / OpenHands

Same `command` / `args` / `env` shape as Cursor. Point the MCP host at the PyPI venv binary (or `python -m mirthcraft`). Do not embed passwords in the snippet.

## Editable clone (contributors only)

```bash
git clone https://github.com/gusmartinuk/mirthcraft.git
cd mirthcraft
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
# mcp.json command → /absolute/path/to/mirthcraft/.venv/bin/mirthcraft
```

## Smoke after wiring

```bash
mirthcraft info --json
# or: python -m mirthcraft info --json
```

Expect `registered_tools` and the active `target` / `base_url`. If login fails, check the password **file** path for that target (oielab vs `MIRTHCRAFT_MIRTH_PASSWORD_FILE`).

---
Updated: 2026-12-05T17:44:00Z  
AI: Composer (Cursor)  
Change: Dual-lab recipe link (MC-079).
