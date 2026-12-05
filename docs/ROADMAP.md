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

**MC-070–MC-080** + pre-tag **MC-081–MC-085** closed. Triggered by post-`v0.1.2` [live dual-lab tour](reviews/2026-12-05-live-dual-lab-tour.md). Package **`v0.2.0`** published to GitHub + PyPI (**OPS-008**).

## Phase 6 / v0.3.0 — Zero-Friction Onboarding (complete — release pending)

Make MirthCraft turnkey for healthcare integration engineers outside Python/git workflows ([ADR-0010](adr/0010-zero-friction-onboarding.md), [handoff brief](reviews/2026-12-05-v0.3.0-onboarding-handoff.md)):

- `~/.mirthcraft/` user config home (`MIRTHCRAFT_HOME`), strict explicit `MIRTHCRAFT_CONFIG`, and YAML `password_file`/`workspace` support for CWD-safe `uvx` IDE launches (**MC-090** done)
- Interactive `mirthcraft init` + read-only `mirthcraft doctor` diagnostics (**MC-091–MC-092** done)
- Bundled synthetic demo fixture in wheel + `mirthcraft demo` + wheel `scaffold` support (**MC-093** done)
- Single-page `docs/QUICKSTART.md`, Cursor install deep-link, `uvx`-first docs (**MC-094** done)
- Clean-room wheel & foreign-CWD verification (**MC-095** done) → **`v0.3.0`** release after Antigravity audit (**OPS-009**)

## Cross-cutting (all phases)

- Multi-AI orchestration docs stay authoritative
- Apache-2.0 compliance (LICENSE, notices)
- No real PHI in repo
- Second lab: open-source Mirth Connect Docker (see [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md))

---
Updated: 2026-12-05T18:20:00Z  
AI: Composer (Cursor)  
Change: Phase 6 implementation complete; OPS-009 pending Antigravity audit.
