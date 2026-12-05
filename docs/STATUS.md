# Project status snapshot

Captured: 2026-12-05T16:50:58Z · AI: Composer (Cursor)

## Code / backlog

- All `MC-001`–`MC-052` (including Phase 1–4 + labs) marked **done** on `main`.
- HEAD tip (at snapshot): see `git log -1 --oneline`.
- Offline gates: `make check` → **92** pytest, ruff, mypy clean.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Phase 2 E2E (`make e2e-phase2`) passed (MLLP ACK) |
| mirthoss | Up | Seeded `mirthoss-sample-adt`; `make e2e-mirthoss` passed |

## Ops

| ID | Status | Item |
| --- | --- | --- |
| OPS-001 | done | Public repo `https://github.com/gusmartinuk/mirthcraft` |
| OPS-002 | done | mirthoss test password remains `admin` (gitignored file) |
| OPS-003 | done | Synthetic sample channel seeded |

Further pushes: allowed once remote exists; still avoid force-push to main.

## Useful commands

```bash
make check
make smoke-labs
make e2e-phase2
make e2e-mirthoss
```

---
Updated: 2026-12-05T16:50:58Z  
AI: Composer (Cursor)  
Change: Public repo live; OPS follow-ups cleared.
