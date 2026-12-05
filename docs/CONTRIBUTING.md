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

## Multi-AI

Follow [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md). Peer reviews should add backlog items rather than undocumented chat-only feedback.

---
Updated: 2026-12-05T15:44:13Z  
AI: Composer (Cursor)  
Change: Contribution and Definition of Done standards.
