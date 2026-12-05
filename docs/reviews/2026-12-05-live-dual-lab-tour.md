# Live dual-lab channel tour (post-v0.1.2)

- **Operator:** Composer (Cursor)
- **UTC:** `2026-12-05T17:27:38Z`
- **Labs:** oielab (`dev` / OIE 4.7.0 `:18443`) + mirthoss (`mirth_oss` / Connect 4.5.2 `:19443`)

## What worked

| Step | oielab | mirthoss |
| --- | --- | --- |
| `mirthcraft info` | OK · 19 tools · DEV | OK · 19 tools · DEV |
| Smoke | `channels=2` | `channels=2` |
| API `pull_channels` | 2 channels | 2 channels |
| `validate_workspace` | 8 files, 0 findings | 8 files, 0 findings |
| `export_backup` | channels-only tree | channels-only tree |
| `prepare_prod_release` vs backup | identical + skip templates note | identical + skip templates note |
| MLLP E2E | was broken (see below); fixed in-session | `make e2e-mirthoss-mllp` ACK AA |
| `make e2e-mirthoss` | — | pull/validate/diff-base OK |

Channels seen:

- oielab: `oielab-hl7-adt-mllp`, `oielab-rbac-probe`
- mirthoss: `mirthoss-hl7-adt-mllp`, `mirthoss-sample-adt`

## Friction → v0.2.0 backlog

1. **CLI surface gap** — `mirthcraft` only exposes `serve|info|compile|push|diff|validate|prepare-prod-release|map-channel-ids`. Agents cannot `pull` / `backup` / `list` / `topology` / `deploy` without MCP or ad-hoc scripts.
2. **E2E path regression** — `make e2e-phase2 --strict` failed: `scenarios.yaml` used `../../../../../tests/fixtures/….hl7`, which escapes the workspace and no longer resolves after MC-062 path hardening. (Fixed same day: copy fixture beside scenarios + allow fixtures allowlist resolution.)
3. **`export_backup` incompleteness** — still channels-only; SPEC §9 already requires code templates (+ global scripts) for Phase 2+.
4. **Password error wording** — missing password said `MIRTHCRAFT_PASSWORD_FILE` even for `mirth_oss` (scoped env is `MIRTHCRAFT_MIRTH_PASSWORD_FILE`). (Fixed same day.)
5. **PyPI / MCP onboarding** — `pip install mirthcraft` + `info` works from `/tmp`, but Cursor snippets still assume an editable clone; no first-class “PyPI binary + PASSWORD_FILE” path in the agent guide.
6. **Empty code-template libraries** — both labs returned `libraries=[]`; pull/push template UX untested live (needs seeded library fixture).
7. **Empty-workspace validate** — `mirthcraft validate` on a CWD without pulled channels reports `ok=True files=0` (easy false confidence for agents).

## Non-goals observed

- Live `db-mcp` still out of process / docs-only (expected Phase 4 companion).
- No global-scripts workspace tree yet.

---
Updated: 2026-12-05T17:27:38Z  
AI: Composer (Cursor)  
Change: Record dual-lab live tour findings for v0.2.0 planning.
