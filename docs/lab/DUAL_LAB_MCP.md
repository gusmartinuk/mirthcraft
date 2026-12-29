# Multi-lab MCP ergonomics

Run **oielab**, **mirthoss**, and/or **bridgelink** side-by-side in Cursor /
Antigravity without a multiplexed MirthCraft process.

## Design choice

| Approach | Status |
| --- | --- |
| Separate MCP server entries (one `env` / workspace each) | **Supported** (v0.2+) |
| Single `mirthcraft serve` hosting multiple profiles | **Not implemented** (would blur policy/password isolation) |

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
    },
    "mirthcraft-bridgelink": {
      "command": "/home/YOU/.venvs/mirthcraft/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "bridgelink",
        "MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE": "/absolute/path/to/mirthcraft/labs/bridgelink/secrets/admin_password",
        "MIRTHCRAFT_WORKSPACE": "/absolute/path/to/workspace-bridgelink"
      }
    }
  }
}
```

### Rules of thumb

1. **Separate workspaces**: never share one `MIRTHCRAFT_WORKSPACE` across labs (slug collisions / wrong push target).
2. **Scoped passwords**: oielab uses `MIRTHCRAFT_PASSWORD_FILE`; mirthoss uses `MIRTHCRAFT_MIRTH_PASSWORD_FILE`; bridgelink uses `MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE` (no bleed).
3. **Distinct MCP names**: agents pick `mirthcraft-oielab` / `mirthcraft-mirthoss` / `mirthcraft-bridgelink` explicitly.
4. **Absolute paths**: IDE cwd is unreliable for `command` and password files.

Base snippets: [MCP.md](../MCP.md). Labs: [OIELAB.md](OIELAB.md), [MIRTH_OSS.md](MIRTH_OSS.md), [BRIDGELINK.md](BRIDGELINK.md).

## CLI multi-lab (same machine)

Override target per command without editing `.env`:

```bash
mirthcraft --target dev info --json
mirthcraft --target mirth_oss info --json
mirthcraft --target bridgelink info --json
mirthcraft --target mirth_oss pull --global-scripts-only
```

`make smoke-labs` exercises oielab (+ optional db), mirthoss, and bridgelink.

## Agent tip

When multiple MCP servers are connected, say which lab you mean (“on mirthoss…”,
“on bridgelink…”) so the host picks the matching tool namespace. Do not assume a
single default `mirthcraft` server when dual/triple entries are present.

---
Updated: 2026-12-11T13:40:00Z
AI: Composer (Cursor)
Change: Added bridgelink MCP entry and scoped password (MC-156).
