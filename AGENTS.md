# AGENTS.md: MirthCraft

Entry point for **Cursor**, **Antigravity**, and **OpenHands**.

## Mission

Build a production-grade MCP bridge for Mirth Connect / OIE with safe XML authoring, PHI redaction, and environment policy gates. Public-repo standards. English records.

## Non-negotiables

1. **English** for all committed docs, commits, PRs, backlog, ADRs.
2. After every completed work unit: update docs + backlog + CHANGELOG with **UTC ISO-8601** and **acting AI name**.
3. Run **pytest** before claiming done; fix failures you caused.
4. **PROD** must not register write/deploy/test-inject tools (`tests/test_policy_gate.py`).
5. Never return unredacted message payloads; never commit real PHI or secrets.
6. Patch XML via `.mirth_base.xml`; do not synthesize Mirth XStream XML from scratch.
7. Prefer autonomous progress; ask the human only for push/publish, destructive lab resets, or secret materialization into git.
8. Labs: sibling oielab + `labs/mirthoss` (no submodule).
9. No em dash characters (U+2014) in committed text or user-facing output ([ADR-0011](docs/adr/0011-no-em-dash-writing-style.md)); enforced by `tests/test_style_no_em_dash.py`.

## Read next

1. [docs/SPEC.md](docs/SPEC.md)
2. [docs/AI_ORCHESTRATION.md](docs/AI_ORCHESTRATION.md)
3. [docs/BACKLOG.md](docs/BACKLOG.md)
4. Agent-specific: [docs/agents/CURSOR.md](docs/agents/CURSOR.md) · [docs/agents/ANTIGRAVITY.md](docs/agents/ANTIGRAVITY.md) · [docs/agents/OPENHANDS.md](docs/agents/OPENHANDS.md)

## Quick commands

```bash
source .venv/bin/activate
pip install -e ".[dev]"
make check
mirthcraft info
make smoke-labs    # optional live labs
```

---
Updated: 2026-12-05T19:01:52Z  
AI: Antigravity  
Change: Added non-negotiable #9 (no em dashes, ADR-0011).
