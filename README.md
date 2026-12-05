# MirthCraft

MCP bridge for **Mirth Connect** and **Open Integration Engine (OIE)**. Safe discovery, diagnostics, workspace sync, and (later) authoring — with environment policy gates and PHI/PII redaction.

**License:** Apache-2.0  
**Status:** Alpha — Phases 1–4 core complete; labs/publish checklist remaining  
**Python:** 3.12+

## Why MirthCraft

This is not a 1:1 REST wrapper. Design principles:

1. **Token economy + deterministic XML** — LLMs edit `.js` / `.json`; MirthCraft patches `.mirth_base.xml`.
2. **Zero-trust by environment** — `PROD` never registers write/deploy tools.
3. **Privacy by design** — message content is redacted before it reaches the model.
4. **Git-friendly workspace** — develop locally; MCP syncs, validates, and prepares releases.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# Set MIRTHCRAFT_PASSWORD to the oielab admin password if integrating live

mirthcraft info
pytest
```

### MCP (stdio) for IDEs

```bash
mirthcraft serve --transport stdio
```

Point Cursor / Antigravity / OpenHands at the `mirthcraft` CLI. See [docs/AI_ORCHESTRATION.md](docs/AI_ORCHESTRATION.md).

### Docker

```bash
docker compose build
docker compose run --rm mirthcraft info --json
```

## Local labs

| Lab | Role | Docs |
| --- | --- | --- |
| Sibling **OpenIntegration** (`oielab`) | Primary DEV target (OIE 4.7.0) | [docs/lab/OIELAB.md](docs/lab/OIELAB.md) |
| Open-source Mirth Connect | Scaffolded second DEV target (`labs/mirthoss`) | [docs/lab/MIRTH_OSS.md](docs/lab/MIRTH_OSS.md) |

Default DEV URL: `https://127.0.0.1:18443` (oielab HTTPS).

## Documentation

All project records live under [`docs/`](docs/README.md) and are written in **English** (public-repo ready). Local spoken/command language may be Turkish; committed artifacts stay English.

| Doc | Purpose |
| --- | --- |
| [docs/SPEC.md](docs/SPEC.md) | Normative product/technical specification |
| [docs/BACKLOG.md](docs/BACKLOG.md) | Prioritized work items |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Records index |
| [docs/AI_ORCHESTRATION.md](docs/AI_ORCHESTRATION.md) | Multi-AI workflow (Cursor, Antigravity, OpenHands) |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Release / session change log |

## Naming

| Component | Value |
| --- | --- |
| Repo / product | `mirthcraft` |
| Python package | `mirthcraft` |
| MCP server name | `mirthcraft` |
| CLI | `mirthcraft` |
| Resource URI scheme | `mirthcraft://…` |
| Env prefix | `MIRTHCRAFT_` |

## Safety

- Never commit real PHI, passwords, or production URLs.
- Fixtures must be synthetic.
- `PROD` policy is read-only by construction (see `tests/test_policy_gate.py`).
