# Roadmap

## Phase 1 — MVP (complete pending live oielab confirmation)

Read-only discovery, diagnostics, redaction, pull, backup.

**Exit criteria**

- Unit tests green without a live server (`respx` / fixtures) — **met** (33 passed)
- Policy gate test proves `PROD` omits write tools — **met**
- `mypy --strict` on `src/mirthcraft` — **met**
- Smoke script + password wiring documented — **met** (`scripts/smoke_oielab.py`); run live when oielab is up
- Docs + backlog kept current after each work unit — **met**
- Antigravity P0/P1 review items `MC-013`–`MC-019` — **met**

## Phase 2 — Authoring + validation + tests

Patch compile, linter gate, push/deploy/control, synthetic test runner on `DEV`/`TEST`.

## Phase 3 — Release prep + HTTP packaging

`prepare_prod_release`, MCP prompts, FastAPI/streamable-http Docker image.

## Phase 4 — DB performance companion

Out-of-process read-only `db-mcp` workflows (Mirth message tables + EXPLAIN).

## Cross-cutting (all phases)

- Multi-AI orchestration docs stay authoritative
- Apache-2.0 compliance (LICENSE, notices)
- No real PHI in repo
- Second lab: open-source Mirth Connect Docker (see [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md))

---
Updated: 2026-12-05T16:06:12Z  
AI: Composer (Cursor)  
Change: Marked Phase 1 exit criteria met pending optional live oielab smoke.
