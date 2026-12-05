# ADR-0007: Phase 1 gate, lossless step format, dual-lab, and privacy defaults

- Status: Accepted
- Date: 2026-12-05

## Context

Antigravity Phase 1 audit (`docs/reviews/2026-12-05-phase1-audit.md`) found P0 PHI and API bugs. Gus locked product decisions for Composer (Cursor) on 2026-12-05.

## Decision

1. **Phase 1 gate:** Do not start Phase 2 (`MC-020+`) until `MC-013`–`MC-019`, remaining Phase 1 items `MC-009`–`MC-012` / `MC-050`, and a live oielab smoke pass are complete. Fix order: security (`MC-013` → `MC-014` → `MC-015`) before live smoke.
2. **Multi-step disk format (for `MC-020`):** Option A — per-step files under connector folders (`NN_<slug>.js` / mapper JSON) plus `steps.json` manifest. No single-file `@mirthcraft-step` markers as the primary representation.
3. **Code template workspace:** `workspace/code_templates/<library_slug>/.mirth_base.xml`, `<template_slug>.js`, and `library.meta.json`.
4. **`prepare_prod_release` (Phase 3):** Offline compare of a PROD read-only pull/backup tree against the DEV workspace. Do not open a second live PROD session inside a DEV-locked MCP process.
5. **Redaction:** Mandatory and non-disableable on **all** profiles including `DEV`. No “raw PHI to LLM” escape hatch.
6. **Public hygiene:** Move Turkish draft `spec1.md` to gitignored `scratch/`. Public GitHub URL resolved to `https://github.com/gusmartinuk/mirthcraft` (authenticated owner). `git init` on `main` is authorized.
7. **Pydantic models:** Strict Pydantic v2 request/response/error models are mandatory from Phase 2; introduce them on tools touched during Phase 1 P0 fixes when practical.
8. **Dual lab (later maturity):** Provision a separate open-source Mirth Connect Docker lab from upstream/GitHub (standard install, outside `oielab`). Run automated tests against **both** OIE oielab and Mirth OSS (`MC-051` expanded).

## Consequences

- Backlog priority stays on `MC-013`–`MC-015` before smoke/`MC-009`.
- `docs/lab/MIRTH_OSS.md` and `MC-051` track the second lab.
- Agents must not enable a DEV redaction bypass flag.

---
Updated: 2026-12-05T16:01:00Z  
AI: Composer (Cursor)  
Change: Locked Phase 1 gate, formats, privacy, git/GitHub, and dual-lab direction from Gus.
