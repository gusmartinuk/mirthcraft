# Multi-AI orchestration

MirthCraft is developed by **multiple AI coding agents** in parallel or sequence. Humans (Gus) give high-level goals — preferably without approving every micro-step. Agents must leave an auditable trail so peer agents can review and continue.

## Participating agents

| Agent | Role | Instruction file |
| --- | --- | --- |
| **Cursor** (Composer / other models) | Primary implementer in this IDE | [agents/CURSOR.md](agents/CURSOR.md), [`../AGENTS.md`](../AGENTS.md), `.cursor/rules/` |
| **Antigravity** | Implementer / reviewer in Antigravity IDE | [agents/ANTIGRAVITY.md](agents/ANTIGRAVITY.md) |
| **OpenHands** | Autonomous coding / review loops | [agents/OPENHANDS.md](agents/OPENHANDS.md) |

## Operating loop (mandatory)

```mermaid
flowchart TD
  pick[Pick_highest_P0_backlog_item]
  impl[Implement_or_review]
  test[Run_pytest_and_linters]
  docs[Update_docs_backlog_changelog]
  stamp[Stamp_UTC_and_AI_name]
  handoff[Leave_handoff_note_if_blocked]
  pick --> impl --> test --> docs --> stamp --> handoff --> pick
```

1. **Select** the highest-priority `todo` / `doing` item in [`BACKLOG.md`](BACKLOG.md).
2. **Implement** without waiting for step-by-step human approval unless blocked on secrets, destructive ops, or public publish.
3. **Test** — at minimum `pytest`. Prefer `ruff check` when touching Python.
4. **Document** — update SPEC/ARCHITECTURE/BACKLOG/CHANGELOG as needed.
5. **Stamp** every doc change with UTC ISO-8601 + acting AI name.
6. **Handoff** — if blocked, write a short English note in CHANGELOG and mark backlog `blocked`.

## Language policy

| Surface | Language |
| --- | --- |
| GitHub (docs, commits, PRs, issues, ADRs, backlog) | **English** |
| Local chat with Gus | Turkish OK |
| Code identifiers / comments | English |

## Autonomy boundaries

**Do autonomously**

- Code, tests, docs, backlog/ADR updates inside this repo
- Running pytest / ruff / mypy
- Building Docker images for MirthCraft
- Starting/stopping **mirthcraft** compose project

**Ask Gus first**

- `git push` / creating the public remote
- Changing licenses or collecting real credentials into the repo
- Touching sibling projects destructively (`OpenIntegration` `make reset`, unrelated containers)
- Any production Mirth/OIE mutation outside documented DEV lab

## Review contract (peer AI)

When reviewing another agent’s work:

1. Read CHANGELOG entries since last review.
2. Run `pytest`.
3. Check policy tests still pass.
4. File findings as backlog items (`MC-xxx`) or inline ADR amendments — English only.
5. Stamp your review note with timestamp + AI name.

## Identity strings (use consistently)

| Runtime | Stamp name |
| --- | --- |
| Cursor Composer | `Composer (Cursor)` |
| Other Cursor model | `<Model> (Cursor)` |
| Antigravity | `Antigravity` |
| OpenHands | `OpenHands` |

---
Updated: 2026-12-05T15:44:13Z  
AI: Composer (Cursor)  
Change: Defined multi-AI orchestration loop, autonomy boundaries, and stamp identities.
