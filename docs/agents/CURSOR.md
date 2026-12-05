# Cursor agent guide

Stamp identity: `Composer (Cursor)` or `<Model> (Cursor)`.

## Before coding

1. Read [`../../AGENTS.md`](../../AGENTS.md), [`../SPEC.md`](../SPEC.md), [`../BACKLOG.md`](../BACKLOG.md).
2. Prefer `.cursor/rules/*.mdc`: they encode non-negotiables.
3. Take the highest `P0`/`P1` backlog item that is `todo` or continue `doing`.

## While coding

- Implement autonomously; do not ask for per-file approval.
- Keep changes scoped to the backlog item.
- Never register write tools under `PROD`.
- Never bypass `Redactor` on message content.
- English only in committed files.
- No em dash characters (U+2014) in committed files or user-facing output ([ADR-0011](../adr/0011-no-em-dash-writing-style.md)).

## After coding

```bash
source .venv/bin/activate
make check   # ruff + mypy + pytest
```

Update BACKLOG + CHANGELOG (+ SPEC/ADR if behavior changed) with UTC stamp + AI name.  
Do **not** public-push without Gus approval ([PUBLISH_CHECKLIST.md](../PUBLISH_CHECKLIST.md)).

## MCP launch (PyPI first)

Canonical snippets: [MCP.md](../MCP.md).

```bash
pip install -U "mirthcraft==0.2.0"
# mcp.json → absolute …/bin/mirthcraft  OR  …/bin/python -m mirthcraft
# env → MIRTHCRAFT_PASSWORD_FILE (oielab) / MIRTHCRAFT_MIRTH_PASSWORD_FILE (mirthoss)
```

Editable clone is for hacking this repo only (`pip install -e ".[dev]"` → `.venv/bin/mirthcraft`).

---
Updated: 2026-12-05T19:01:52Z  
AI: Antigravity  
Change: Added ADR-0011 no-em-dash rule under While coding.
