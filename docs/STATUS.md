# Project status snapshot

Captured: 2026-12-05T17:14:38Z · AI: Composer (Cursor)

## Code / backlog

- All `MC-001`–`MC-052` and post-release `MC-060`–`MC-063` marked **done** on `main`.
- Version: **0.1.2** on GitHub + PyPI.
- Offline gates: `make check` → **102** pytest, ruff, mypy clean.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Phase 2 E2E available |
| mirthoss | Up | MLLP ADT on `:17661` |

## Ops / release

| ID | Status | Item |
| --- | --- | --- |
| OPS-001 | done | Public repo `https://github.com/gusmartinuk/mirthcraft` |
| REL-001 | done | GitHub/PyPI `v0.1.1` |
| REL-002 | done | GitHub/PyPI `v0.1.2` ([run](https://github.com/gusmartinuk/mirthcraft/actions/runs/47546725361)) |

## Useful commands

```bash
make check
pip install mirthcraft==0.1.2   # after release
```

---
Updated: 2026-12-05T17:16:30Z  
AI: Composer (Cursor)  
Change: v0.1.2 published to PyPI.