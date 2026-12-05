# Project status snapshot

Captured: 2026-12-05T17:45:21Z · AI: Composer (Cursor)

## Code / backlog

- Phases 1–5 **complete** (`MC-070`–`MC-080` done).
- Tree version **`0.2.0`** (pyproject / `__version__` / Compose). **Not tagged / not on PyPI yet** → **OPS-008**.
- Antigravity brief: [reviews/2026-12-05-v0.2.0-antigravity-brief.md](reviews/2026-12-05-v0.2.0-antigravity-brief.md).
- Offline gates: `make check` → **129** pytest; `make smoke-labs` green.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Smoke + API + `smoke-oielab-db` |
| mirthoss | Up | Smoke + E2E + global scripts |

## Next

1. **Antigravity full check** (Gus will request).
2. After sign-off: **OPS-008** — tag `v0.2.0` + GitHub Release / Trusted Publish.

---
Updated: 2026-12-05T17:45:21Z  
AI: Composer (Cursor)  
Change: v0.2.0 tree ready for Antigravity; OPS-008 pending.
