# ADR-0008: Phase 2 audit open questions (locked)

- Status: Accepted
- Date: 2026-12-05

## Context

Antigravity Phase 2 audit (`docs/reviews/2026-12-05-phase2-audit.md`) left five product questions before `MC-026`–`MC-029`. Composer (Cursor) locks them per recommended options so Phase 2 peer-review fixes can proceed without blocking on Gus for each item.

## Decision

1. **`diff_channel`:** Implement under **`MC-029`** before Phase 3. Needed for safe pre-push review and reuse by `prepare_prod_release`.
2. **Convenience concatenated `.js`:** **Stop generating** `source_transformer.js` / destination `transformer.js` convenience concatenations by default. Authoritative layout remains `steps.json` + `NN_*.js` (`ADR-0007` Option A). Optional env/flag may re-enable later if needed; linter must never treat convenience views as source of truth.
3. **Default `dry_run`:** **Standardize all mutating MCP tools** (`push_channel`, `push_code_template`, `deploy_channels`, `control_channel`) on **`dry_run=True`**. Explicit `dry_run=false` / CLI `--apply` required for live mutation. Aligns with safe-by-default authoring.
4. **Code template pull:** Add a **separate `pull_code_templates` tool** (DEV/TEST/PROD read). Do **not** auto-pull libraries inside `pull_channels`. Layout stays `workspace/code_templates/<library_slug>/` per SPEC §7 / ADR-0007.
5. **`MC-025` (tree-sitter):** **Defer until after Phase 3**. `MC-028` lands comment/string-aware brace/paren heuristics (warning severity until tree-sitter); do not block Phase 2 close or Phase 3 start on tree-sitter.

## Consequences

- Backlog execution order remains `MC-026` → `MC-027` → `MC-028` → `MC-029`, then live oielab Phase 2 E2E, then Phase 3 (`MC-030`+).
- `MC-025` stays `P2` / deferred; `REGISTERED_TOOLS` gains `diff_channel` and `pull_code_templates` under `MC-027`/`MC-029`.
- Deploy/control MCP signatures change default `dry_run` to `True` (breaking for agents that assumed live deploy by default).

---
Updated: 2026-12-05T16:30:00Z  
AI: Composer (Cursor)  
Change: Locked five Phase 2 audit questions per recommended options.
