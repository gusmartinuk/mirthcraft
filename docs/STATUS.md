# Project status snapshot

Captured: 2026-12-05T17:27:38Z · AI: Composer (Cursor)

## Code / backlog

- Phases 1–4 + post-PyPI hardening `MC-060`–`MC-063` **done**; **`v0.1.2`** on GitHub + PyPI.
- Phase 5 / **v0.2.0**: `MC-070`–`MC-073` done; next **MC-074** (empty validate warning).
- Offline gates: `make check` → **114** pytest passed.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Smoke + API pull/validate/backup OK; MLLP E2E hotfix applied |
| mirthoss | Up | Smoke + `e2e-mirthoss` + `e2e-mirthoss-mllp` ACK AA |

Tour notes: [reviews/2026-12-05-live-dual-lab-tour.md](reviews/2026-12-05-live-dual-lab-tour.md)

## Next

Highest open: **MC-074** (validate empty-workspace warning).

---
Updated: 2026-12-05T17:37:10Z  
AI: Composer (Cursor)  
Change: MC-073 code-template seed + E2E shipped.