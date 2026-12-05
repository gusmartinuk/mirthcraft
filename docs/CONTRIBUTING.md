# Contributing

## Definition of Done

A backlog item is done when:

1. Code compiles/imports and targeted tests pass (`pytest`).
2. Policy / redaction invariants still pass.
3. `docs/BACKLOG.md` status updated.
4. `docs/CHANGELOG.md` entry added with **UTC timestamp** and **AI or human name**.
5. Behavior changes reflected in SPEC/ADR when applicable.

## Commit messages (English)

Use imperative mood, focused on why:

```text
Add policy-gated MCPServer tool registration

PROD must omit write tools from list_tools, not only reject calls.
```

## Secrets

Never commit `.env`, `secrets/`, passwords, or PHI. Use `.env.example` and synthetic fixtures only.

## Public publish

Before the first public push, complete [PUBLISH_CHECKLIST.md](PUBLISH_CHECKLIST.md). Agents must not push publicly without explicit human approval.

## Writing style

Do not use em dash characters (U+2014) in committed files, CLI/MCP output, release notes, or outreach drafts ([ADR-0011](adr/0011-no-em-dash-writing-style.md)). Use colons for headings and definitions, commas or parentheses for asides, and semicolons or separate sentences for clause joins. En dashes are allowed only for numeric/ID ranges (for example `MC-090`–`MC-095`). Enforced by `tests/test_style_no_em_dash.py`.

## Multi-AI

Follow [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md). Peer reviews should add backlog items rather than undocumented chat-only feedback.

---
Updated: 2026-12-05T19:01:52Z  
AI: Antigravity  
Change: Added Writing style section referencing ADR-0011 (no em dashes).
