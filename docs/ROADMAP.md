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

Phase 2 authoring + validation + lifecycle + synthetic MLLP tests (**MC-020–024**) done; peer-review **MC-026–029** closed; `MC-025` tree-sitter JS gate done (Rhino E4X-aware as of `v0.1.2`).

## Phase 3 — Release prep + HTTP packaging (complete)

`prepare_prod_release`, MCP prompts, streamable-http CLI + Compose `http` profile (**MC-030–032**).

## Phase 4 — DB performance companion (docs + helpers)

Out-of-process read-only `db-mcp` contract documented; offline `map-channel-ids` helper shipped (**MC-040–041**). Live SQL stays outside MirthCraft. Lab smoke: `make smoke-oielab-db` (**MC-078**).

## Phase 5 / v0.2.0 — Ergonomics + completeness (complete)

**MC-070–MC-080** closed: CLI/MCP parity, backups + global scripts, template seed/E2E, PyPI MCP snippets, channel scaffold, dual-lab MCP ergonomics, prepare-prod-release UX. Triggered by post-`v0.1.2` [live dual-lab tour](reviews/2026-12-05-live-dual-lab-tour.md). Package cut (**v0.2.0** tag/PyPI) waits on Gus.

## Cross-cutting (all phases)

- Multi-AI orchestration docs stay authoritative
- Apache-2.0 compliance (LICENSE, notices)
- No real PHI in repo
- Second lab: open-source Mirth Connect Docker (see [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md))

---
Updated: 2026-12-05T17:43:16Z  
AI: Composer (Cursor)  
Change: Phase 5 MC-070–080 marked complete.
