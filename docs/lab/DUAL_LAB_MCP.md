# Dual-lab MCP ergonomics

Run **oielab** and **mirthoss** side-by-side in Cursor / Antigravity without a multiplexed MirthCraft process.

## Design choice

| Approach | Status |
| --- | --- |
| Two MCP server entries (separate `env` / workspace) | **Supported** (v0.2) |
| Single `mirthcraft serve` hosting multiple profiles | **Not implemented** — would blur policy/password isolation |

Each `mcpServers` child is one MirthCraft process with one `MIRTHCRAFT_TARGET`. Prefer that over inventing a multi-profile serve mode.

## Combined Cursor `mcp.json`

```json
{
  "mcpServers": {
    "mirthcraft-oielab": {
      "command": "/home/YOU/.venvs/mirthcraft/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "dev",
        "MIRTHCRAFT_PASSWORD_FILE": "/absolute/path/to/OpenIntegration/secrets/admin_password",
        "MIRTHCRAFT_WORKSPACE": "/absolute/path/to/workspace-oielab"
      }
    },
    "mirthcraft-mirthoss": {
      "command": "/home/YOU/.venvs/mirthcraft/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "mirth_oss",
        "MIRTHCRAFT_MIRTH_PASSWORD_FILE": "/absolute/path/to/mirthcraft/labs/mirthoss/secrets/admin_password",
        "MIRTHCRAFT_WORKSPACE": "/absolute/path/to/workspace-mirthoss"
      }
    }
  }
}
```

### Rules of thumb

1. **Separate workspaces** — never share one `MIRTHCRAFT_WORKSPACE` across labs (slug collisions / wrong push target).
2. **Scoped passwords** — oielab uses `MIRTHCRAFT_PASSWORD_FILE`; mirthoss uses `MIRTHCRAFT_MIRTH_PASSWORD_FILE` (no bleed).
3. **Distinct MCP names** — agents pick `mirthcraft-oielab` vs `mirthcraft-mirthoss` explicitly.
4. **Absolute paths** — IDE cwd is unreliable for `command` and password files.

Base snippets: [MCP.md](../MCP.md). Labs: [OIELAB.md](OIELAB.md), [MIRTH_OSS.md](MIRTH_OSS.md).

## CLI dual-lab (same machine)

Override target per command without editing `.env`:

```bash
mirthcraft --target dev info --json
mirthcraft --target mirth_oss info --json
mirthcraft --target mirth_oss pull --global-scripts-only
```

`make smoke-labs` exercises both engines (+ optional `smoke-oielab-db`).

## Agent tip

When both MCP servers are connected, say which lab you mean (“on mirthoss…”) so the host picks the matching tool namespace. Do not assume a single default `mirthcraft` server when dual entries are present.

---
Updated: 2026-12-05T17:44:00Z  
AI: Composer (Cursor)  
Change: Dual-lab MCP recipe + CLI --target (MC-079).
