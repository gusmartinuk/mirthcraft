# Project status snapshot

Captured: 2026-12-05T16:49:37Z · AI: Composer (Cursor)

## Code / backlog

- All `MC-001`–`MC-052` (including Phase 1–4 + labs) marked **done** on `main`.
- HEAD tip (at snapshot): see `git log -1 --oneline`.
- Offline gates: `make check` → **92** pytest, ruff, mypy clean.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Phase 2 E2E (`make e2e-phase2`) passed (MLLP ACK) |
| mirthoss | Up | Seeded `mirthoss-sample-adt`; `make e2e-mirthoss` passed |

## Waiting on Gus

| ID | Item |
| --- | --- |
| OPS-001 | First public `git push` after [PUBLISH_CHECKLIST.md](PUBLISH_CHECKLIST.md) |
| OPS-002 | Rotate mirthoss admin password from first-boot `admin` |

Agents must **not** public-push without explicit approval (`AGENTS.md`).

## Useful commands

```bash
make check
make smoke-labs
make e2e-phase2
make e2e-mirthoss
```

---
Updated: 2026-12-05T16:49:37Z  
AI: Composer (Cursor)  
Change: Status snapshot for handoff while Gus rests.
