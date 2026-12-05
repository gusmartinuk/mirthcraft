# Project status snapshot

Captured: 2026-12-05T17:41:53Z · AI: Composer (Cursor)

## Code / backlog

- Phases 1–4 + post-PyPI hardening `MC-060`–`MC-063` **done**; **`v0.1.2`** on GitHub + PyPI.
- Phase 5 / **v0.2.0**: `MC-070`–`MC-077` done; next **MC-078** (db-mcp lab wiring notes).
- Offline gates: `make check` → **126** pytest passed.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Smoke + API pull/validate/backup OK; MLLP E2E hotfix applied |
| mirthoss | Up | Smoke + `e2e-mirthoss` + `e2e-mirthoss-mllp` ACK AA; global scripts pull OK |

Tour notes: [reviews/2026-12-05-live-dual-lab-tour.md](reviews/2026-12-05-live-dual-lab-tour.md)

## Next

Highest open: **MC-078** (optional live `db-mcp` lab wiring + smoke).

---
Updated: 2026-12-05T17:41:53Z  
AI: Composer (Cursor)  
Change: MC-077 channel scaffold shipped.
