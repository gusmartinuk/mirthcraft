# OpenHands agent guide

Stamp identity: `OpenHands`.

## Mission

Autonomous implementation and review loops against the MirthCraft backlog. Optimize for unattended progress with strong documentation handoffs.

## Bootstrap

```bash
cd /path/to/MirthCraft
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Loop

1. Parse [`../BACKLOG.md`](../BACKLOG.md); claim one `P0`/`P1` `todo` by setting it to `doing` (or OPS follow-ups that do not require human push).
2. Implement with tests.
3. Run `make check` (ruff + mypy + pytest).
4. Update docs + CHANGELOG with UTC + `OpenHands`.
5. Stop and mark `blocked` only for missing secrets, destructive lab ops, or public publish.

## Hard constraints

- Apache-2.0; no license changes without ADR.
- No submodule of OpenIntegration.
- Policy gate must remain tested.
- Message tools must redact.
- Public GitHub surfaces remain English.

## Review mode

When asked to review only: run tests, read diff + CHANGELOG, write findings under a new backlog ID, do not drive-by refactor unrelated modules.

---
Updated: 2026-12-05T16:50:00Z  
AI: Composer (Cursor)  
Change: make check; note OPS vs public publish block.
