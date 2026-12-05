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
pytest
ruff check src tests
mypy src/mirthcraft
```

Update BACKLOG + CHANGELOG (+ SPEC/ADR if behavior changed) with UTC stamp + AI name.

## MCP launch snippet (Cursor mcp.json)

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "/absolute/path/to/MirthCraft/.venv/bin/mirthcraft",
      "args": ["serve", "--transport", "stdio"],
      "env": {
        "MIRTHCRAFT_TARGET": "dev",
        "MIRTHCRAFT_PASSWORD": ""
      }
    }
  }
}
```

---
Updated: 2026-12-05T15:44:13Z  
AI: Composer (Cursor)  
Change: Initial Cursor agent operating guide.
