# Cursor agent guide

Stamp identity: `Composer (Cursor)` or `<Model> (Cursor)`.

## Before coding

1. Read [`../../AGENTS.md`](../../AGENTS.md), [`../SPEC.md`](../SPEC.md), [`../BACKLOG.md`](../BACKLOG.md).
2. Prefer `.cursor/rules/*.mdc` — they encode non-negotiables.
3. Take the highest `P0`/`P1` backlog item that is `todo` or continue `doing`.

## While coding

- Implement autonomously; do not ask for per-file approval.
- Keep changes scoped to the backlog item.
- Never register write tools under `PROD`.
- Never bypass `Redactor` on message content.
- English only in committed files.

## After coding

```bash
source .venv/bin/activate
make check   # ruff + mypy + pytest
```

Update BACKLOG + CHANGELOG (+ SPEC/ADR if behavior changed) with UTC stamp + AI name.  
Do **not** public-push without Gus approval ([PUBLISH_CHECKLIST.md](../PUBLISH_CHECKLIST.md)).

## MCP launch snippet (Cursor mcp.json)

Clone: `git clone https://github.com/gusmartinuk/mirthcraft.git` then `pip install -e ".[dev]"`.

### oielab (default DEV)

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "/absolute/path/to/mirthcraft/.venv/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "dev",
        "MIRTHCRAFT_PASSWORD_FILE": "/absolute/path/to/OpenIntegration/secrets/admin_password"
      }
    }
  }
}
```

### mirthoss (second lab)

```json
{
  "mcpServers": {
    "mirthcraft-mirthoss": {
      "command": "/absolute/path/to/mirthcraft/.venv/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "mirth_oss",
        "MIRTHCRAFT_MIRTH_PASSWORD_FILE": "/absolute/path/to/mirthcraft/labs/mirthoss/secrets/admin_password"
      }
    }
  }
}
```

Prefer `PASSWORD_FILE` over inline passwords. See [lab/MIRTH_OSS.md](../lab/MIRTH_OSS.md).

---
Updated: 2026-12-05T16:56:00Z  
AI: Composer (Cursor)  
Change: Public clone URL + oielab/mirthoss MCP snippets.
