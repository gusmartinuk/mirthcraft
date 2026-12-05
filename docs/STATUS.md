# Project status snapshot

Captured: 2026-12-05T17:27:38Z · AI: Composer (Cursor)

## Code / backlog

- Phases 1–4 + post-PyPI hardening `MC-060`–`MC-063` **done**; **`v0.1.2`** on GitHub + PyPI.
- Phase 5 / **v0.2.0**: `MC-070`–`MC-074` done; next **MC-075** (PyPI-first MCP snippets).
- Offline gates: `make check` → **116** pytest passed.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Smoke + API pull/validate/backup OK; MLLP E2E hotfix applied |
| mirthoss | Up | Smoke + `e2e-mirthoss` + `e2e-mirthoss-mllp` ACK AA |

Tour notes: [reviews/2026-12-05-live-dual-lab-tour.md](reviews/2026-12-05-live-dual-lab-tour.md)

## Next

Highest open: **MC-075** (PyPI-first MCP snippet polish).

---
Updated: 2026-12-05T17:38:45Z  
AI: Composer (Cursor)  
Change: MC-074 empty validate guard shipped.