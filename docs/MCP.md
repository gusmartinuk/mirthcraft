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

## Encrypted Vault + Isolated HTTP MCP (ADR-0013)

When a shell-capable AI agent (such as OpenHands or a local coding agent) should never be able to read Mirth credentials from disk, store profiles in the encrypted vault (`~/.mirthcraft/vault/<profile>.enc`) and unlock into RAM from a separate human terminal:

```bash
# Manage encrypted profiles in the hardened local-only (127.0.0.1) Admin UI (add/edit/delete/test)
uvx mirthcraft ui

# Or migrate an existing plaintext profile
uvx mirthcraft vault migrate

# Unlock into RAM and serve Streamable HTTP MCP on 127.0.0.1 with an ephemeral Bearer token
uvx mirthcraft unlock <profile>
```

- `mirthcraft unlock <profile>` binds to `127.0.0.1` by default and prints the MCP endpoint plus a per-session Bearer token to stderr. Pass `--allow-remote-bind` only when binding a non-loopback interface (requires Bearer auth). Press `Ctrl+C` to wipe credentials from RAM.
- For `mirthcraft serve --transport http`, enable the same `BearerAuthMiddleware` by setting `MIRTHCRAFT_MCP_BEARER_TOKEN` or `MIRTHCRAFT_MCP_BEARER_TOKEN_FILE` (min 16 characters; constant-time comparison).
- Full isolated-agent architecture and Docker/sandbox wiring: [lab/ISOLATED_HTTP_MCP.md](lab/ISOLATED_HTTP_MCP.md) and [adr/0013-encrypted-profile-vault-and-local-ui.md](adr/0013-encrypted-profile-vault-and-local-ui.md).

## Dual-lab (oielab + mirthoss)

Use **two MCP entries** (separate `MIRTHCRAFT_HOME` workspaces or `--target`). Combined recipe: [lab/DUAL_LAB_MCP.md](lab/DUAL_LAB_MCP.md). Cross-server channel migration guide & case study (Mirth 4.5.2 -> OIE 4.7.0): [lab/CROSS_SERVER_MIGRATION.md](lab/CROSS_SERVER_MIGRATION.md). Labs: [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md), [lab/OIELAB.md](lab/OIELAB.md).

Single-process multi-profile `serve` is intentionally unsupported; two MCP entries keep policy and credentials isolated.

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
