# Project status snapshot

Captured: 2026-12-05T16:57:35Z · AI: Composer (Cursor)

## Code / backlog

- All `MC-001`–`MC-052` (including Phase 1–4 + labs) marked **done** on `main`.
- HEAD tip (at snapshot): see `git log -1 --oneline`.
- Offline gates: `make check` → pytest, ruff, mypy clean.

## Live labs (this host)

| Lab | Status | Notes |
| --- | --- | --- |
| oielab | Up | Phase 2 E2E (`make e2e-phase2`) passed (MLLP ACK) |
| mirthoss | Up | Seeded sample + MLLP ADT (`make e2e-mirthoss-mllp`) |

## Ops / release

| ID | Status | Item |
| --- | --- | --- |
| OPS-001 | done | Public repo `https://github.com/gusmartinuk/mirthcraft` |
| OPS-002 | done | mirthoss test password remains `admin` (gitignored file) |
| OPS-003 | done | Synthetic sample channel seeded |
| REL-001 | done | GitHub Release `v0.1.0` |
| REL-001b | done | GitHub Release `v0.1.1` (bundled YAML defaults in wheel) |
| REL-002 | blocked | PyPI Trusted Publisher one-time link (see [PYPI.md](PYPI.md)) — needs PyPI login |
| LAB-MLLP | done | mirthoss ADT MLLP on `:17661` (`make e2e-mirthoss-mllp`) |

Further pushes: avoid force-push to main.

## Useful commands

```bash
make check
make smoke-labs
make e2e-phase2
make e2e-mirthoss
make e2e-mirthoss-mllp
```

---
Updated: 2026-12-05T16:57:35Z  
AI: Composer (Cursor)  
Change: v0.1.1 bundled config; PyPI still awaits Trusted Publisher.
