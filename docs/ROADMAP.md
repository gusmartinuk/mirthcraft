# Roadmap

## Phase 1 — MVP (complete)

Read-only discovery, diagnostics, redaction, pull, backup.

**Exit criteria**

- Unit tests green without a live server (`respx` / fixtures) — **met**
- Policy gate test proves `PROD` omits write tools — **met**
- `mypy --strict` on `src/mirthcraft` — **met**
- Live oielab smoke — **met** (2026-12-05)
- Docs + backlog kept current after each work unit — **met**
- Antigravity P0/P1 review items `MC-013`–`MC-019` — **met**

## Phase 2 — Authoring + validation + tests (complete)

Phase 2 authoring + validation + lifecycle + synthetic MLLP tests (**MC-020–024**) done; peer-review **MC-026–029** closed; `MC-025` tree-sitter deferred post–Phase 3.

## Phase 3 — Release prep + HTTP packaging (complete)

`prepare_prod_release`, MCP prompts, streamable-http CLI + Compose `http` profile (**MC-030–032**).

## Phase 4 — DB performance companion

Out-of-process read-only `db-mcp` workflows (Mirth message tables + EXPLAIN).

## Cross-cutting (all phases)

- Multi-AI orchestration docs stay authoritative
- Apache-2.0 compliance (LICENSE, notices)
- No real PHI in repo
- Second lab: open-source Mirth Connect Docker (see [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md))

---
Updated: 2026-12-05T16:37:46Z  
AI: Composer (Cursor)  
Change: Phase 3 (MC-030–032) complete; Phase 4 next.
