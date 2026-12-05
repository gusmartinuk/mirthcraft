# MirthCraft Quickstart

Two paths: **offline demo in ~30 seconds**, or **live Mirth/OIE setup in ~2 minutes**.

Requires [uv](https://docs.astral.sh/uv/) (`uvx`) **or** Python 3.12+ with `pipx` / `pip`.

```bash
# Install uv (once) — Linux / macOS
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows PowerShell:

```powershell
irm https://astral.sh/uv/install.ps1 | iex
```

Fallbacks without uv:

```bash
pipx install mirthcraft
# or: python3 -m venv ~/.venvs/mirthcraft && ~/.venvs/mirthcraft/bin/pip install mirthcraft
```

---

## 30 seconds — no Mirth server

```bash
uvx mirthcraft demo
# pipx/pip: mirthcraft demo
```

This unpacks a synthetic channel + HL7 fixture, then runs decompile → validate → topology → diff → compile. No network, no credentials.

---

## 2 minutes — connect your Mirth / OIE server

```bash
uvx mirthcraft init
uvx mirthcraft doctor
```

Non-interactive example:

```bash
uvx mirthcraft init --non-interactive --preset standard \
  --url https://localhost:8443 --username admin \
  --password-file /secure/path/admin.pass
```

Presets:

| Preset | Default URL |
| --- | --- |
| `standard` | `https://localhost:8443` |
| `oielab` | `https://127.0.0.1:18443` |
| `mirth_oss` | `https://127.0.0.1:19443` |

`init` writes:

- `~/.mirthcraft/environments.yaml` (no plaintext passwords)
- `~/.mirthcraft/secrets/<profile>.pass` (`0600` on POSIX)
- `~/.mirthcraft/workspace/` and `~/.mirthcraft/audit/`

### Cursor / Antigravity / Claude Desktop

After `init`, paste this MCP server (zero secrets, works from any IDE CWD):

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

Or one-click Cursor install (still run `mirthcraft init` first):

[Add MirthCraft to Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=mirthcraft&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtaXJ0aGNyYWZ0Iiwic2VydmUiXX0=)

`init --write-cursor` can merge the same entry into `~/.cursor/mcp.json` (creates a timestamped `.bak`).

**Windows / macOS / Linux:** same `uvx` command. Prefer `--password-file` or the interactive prompt — never put passwords in `mcp.json`.

Fallbacks if `uvx` is unavailable:

```json
{
  "command": "mirthcraft",
  "args": ["serve"]
}
```

or `python -m mirthcraft serve` with an absolute interpreter path.

---

## Optional — local Mirth sandbox (no existing server)

Docker is **not** required for MirthCraft itself. If you need a throwaway Mirth Connect:

```bash
cd labs/mirthoss && docker compose up -d
uvx mirthcraft init --non-interactive --preset mirth_oss \
  --password-file labs/mirthoss/secrets/admin_password
```

See [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md). For HTTP team servers / CI, see Docker Compose `http` profile — not the primary desktop MCP path ([ADR-0010](adr/0010-zero-friction-onboarding.md)).

---

## Smoke commands

```bash
uvx mirthcraft info --json
uvx mirthcraft doctor --offline --json
uvx mirthcraft list-channels
uvx mirthcraft pull
```

---
Updated: 2026-12-05T18:55:00Z  
AI: Composer (Cursor)  
Change: Windows PowerShell uv install (MC-102).
