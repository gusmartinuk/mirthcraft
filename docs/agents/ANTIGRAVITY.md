# Antigravity agent guide

Stamp identity: `Antigravity`.

## Mission

Same codebase standards as Cursor. Use this repo’s English docs as source of truth. You may implement or peer-review.

## Required reads

- [`../../AGENTS.md`](../../AGENTS.md)
- [`../AI_ORCHESTRATION.md`](../AI_ORCHESTRATION.md)
- [`../BACKLOG.md`](../BACKLOG.md)
- [`../SPEC.md`](../SPEC.md)

## Rules of engagement

1. Do not wait for human micro-approvals inside a backlog item.
2. After each item: `pytest`, docs update, stamp `Updated` footer / CHANGELOG.
3. If reviewing Cursor/OpenHands work, file findings as new `MC-xxx` backlog rows.
4. Do not commit secrets; do not use real PHI in fixtures.
5. Prefer extending existing modules over new parallel frameworks.

## Environment

**Operators / MCP clients (PyPI):**

```bash
pip install -U "mirthcraft==0.2.0"
mirthcraft info --json
# or: python -m mirthcraft info --json
```

Wire MCP with absolute `mirthcraft` / `python -m mirthcraft` + `PASSWORD_FILE` — see [MCP.md](../MCP.md).

**Contributors (editable clone):**

```bash
cd /path/to/MirthCraft
source .venv/bin/activate
pip install -e ".[dev]"
make check
mirthcraft info --json
```

Live labs: sibling oielab (`../OpenIntegration` → `make up`) and/or `labs/mirthoss` (`docker compose up -d`).  
Do not public-push without Gus ([PUBLISH_CHECKLIST.md](../PUBLISH_CHECKLIST.md)).

## Full check (v0.2.0 pre-tag)

When Gus requests a full check, follow [reviews/2026-12-05-v0.2.0-antigravity-brief.md](../reviews/2026-12-05-v0.2.0-antigravity-brief.md). File findings as backlog IDs; do not cut the release tag yourself.

---
Updated: 2026-12-05T17:45:00Z  
AI: Composer (Cursor)  
Change: v0.2.0 pin + full-check brief link.
