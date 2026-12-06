# MirthCraft documentation index

All committed project records are **English**. Local operator commands may be Turkish; AI agents must write docs, commits, PRs, backlog, and ADRs in English.

## Document map

| Path | Description |
| --- | --- |
| [QUICKSTART.md](QUICKSTART.md) | 30s demo + 2min `init` / Cursor MCP (start here) |
| [SPEC.md](SPEC.md) | Normative specification (source of truth for behavior) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Component map and data flow |
| [ROADMAP.md](ROADMAP.md) | Phased delivery plan |
| [BACKLOG.md](BACKLOG.md) | Prioritized backlog (`MC-xxx`) |
| [DECISIONS.md](DECISIONS.md) | ADR index |
| [adr/](adr/) | Individual Architecture Decision Records |
| [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md) | Multi-agent operating model |
| [agents/](agents/) | Per-agent instructions (Cursor, Antigravity, OpenHands) |
| [lab/](lab/) | Lab integration notes (oielab, Mirth OSS, password wiring, db-mcp) |
| [STATUS.md](STATUS.md) | Current project/lab status snapshot |
| [PUBLISH_CHECKLIST.md](PUBLISH_CHECKLIST.md) | Pre-public GitHub publish gate |
| [PYPI.md](PYPI.md) | PyPI Trusted Publishing setup |
| [MCP.md](MCP.md) | `uvx`-first Cursor/Antigravity MCP snippets |
| [releases/](releases/) | GitHub Release note drafts |
| [db-mcp.md](db-mcp.md) | Out-of-process DB companion contract |
| [CHANGELOG.md](CHANGELOG.md) | Chronological changes |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution and documentation standards |
| [templates/](templates/) | Issue / session note templates |
| [reviews/](reviews/) | Peer AI audit reports and handoff feedback |
| [outreach/](outreach/) | Public launch plan and outreach outlines (YouTube, site, LinkedIn) |
| [design/message-query.md](design/message-query.md) | Message list/count MCP family (filters, traps, acceptance) |
| `scratch/spec1.md` (gitignored) | Historical Turkish draft; superseded by SPEC.md |

## Documentation stamp & style rules (mandatory)

All committed docs and user-facing output follow [ADR-0011](adr/0011-no-em-dash-writing-style.md): **no em dash characters (U+2014)** (enforced by `tests/test_style_no_em_dash.py`).

Every material documentation update must append a footer (or CHANGELOG entry) with:

1. **UTC timestamp**: ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`)
2. **Acting AI name**: e.g. `Composer (Cursor)`, `Antigravity`, `OpenHands`
3. **Short summary** of what changed

Example:

```text
---
Updated: 2026-05-12T15:45:00Z
AI: Composer (Cursor)
Change: Initial docs index and governance rules.
```

## Related root files

- [`../AGENTS.md`](../AGENTS.md): entrypoint for all coding agents
- [`../.cursor/rules/`](../.cursor/rules/): Cursor-specific rules
- [`../README.md`](../README.md): project overview

---
Updated: 2026-12-05T19:01:52Z  
AI: Antigravity  
Change: Indexed docs/outreach/ and added ADR-0011 no-em-dash style rule.
