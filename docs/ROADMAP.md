# Roadmap

## Phase 1: MVP (complete)

Read-only discovery, diagnostics, redaction, pull, backup.

**Exit criteria**

- Unit tests green without a live server (`respx` / fixtures): **met**
- Policy gate test proves `PROD` omits write tools: **met**
- `mypy --strict` on `src/mirthcraft`: **met**
- Live oielab smoke: **met** (2026-12-05)
- Docs + backlog kept current after each work unit: **met**
- Antigravity P0/P1 review items `MC-013`–`MC-019`: **met**

## Phase 2: Authoring + validation + tests (complete)

Phase 2 authoring + validation + lifecycle + synthetic MLLP tests (**MC-020–024**) done; peer-review **MC-026–029** closed; `MC-025` tree-sitter JS gate done (Rhino E4X-aware as of `v0.1.2`).

## Phase 3: Release prep + HTTP packaging (complete)

`prepare_prod_release`, MCP prompts, streamable-http CLI + Compose `http` profile (**MC-030–032**).

## Phase 4: DB performance companion (docs + helpers)

Out-of-process read-only `db-mcp` contract documented; offline `map-channel-ids` helper shipped (**MC-040–041**). Live SQL stays outside MirthCraft. Lab smoke: `make smoke-oielab-db` (**MC-078**).

## Phase 5 / v0.2.0: Ergonomics + completeness (complete)

**MC-070–MC-080** + pre-tag **MC-081–MC-085** closed. Triggered by post-`v0.1.2` [live dual-lab tour](reviews/2026-12-05-live-dual-lab-tour.md). Package **`v0.2.0`** published to GitHub + PyPI (**OPS-008**).

## Phase 6 / v0.3.0: Zero-Friction Onboarding (complete)

Make MirthCraft turnkey for healthcare integration engineers outside Python/git workflows ([ADR-0010](adr/0010-zero-friction-onboarding.md), [handoff brief](reviews/2026-12-05-v0.3.0-onboarding-handoff.md)):

- `~/.mirthcraft/` user config home (`MIRTHCRAFT_HOME`), strict explicit `MIRTHCRAFT_CONFIG`, and YAML `password_file`/`workspace` support for CWD-safe `uvx` IDE launches (**MC-090** done)
- Interactive `mirthcraft init` + read-only `mirthcraft doctor` diagnostics (**MC-091–MC-092** done)
- Bundled synthetic demo fixture in wheel + `mirthcraft demo` + wheel `scaffold` support (**MC-093** done)
- Single-page `docs/QUICKSTART.md`, Cursor install deep-link, `uvx`-first docs (**MC-094** done)
- Clean-room wheel & foreign-CWD verification (**MC-095** done) → **`v0.3.0`** released (**OPS-009** done)
- Post-release onboarding polish (**MC-100–MC-102** done) → **`v0.3.1`** released (**OPS-011** done)

## Phase 7: Launch & outreach (in progress)

Sector-facing launch through Gus's personal site, YouTube, and LinkedIn:

1. Repo polish: trademark notice (**MC-103** done), em dash removal + **ADR-0011** (**MC-104** done), and **`v0.3.1`** release (**OPS-011** done).
2. YouTube 3 to 4 min demo video + 45 to 60s LinkedIn native clip (**OPS-012** done).
3. README demo GIF / preview (**MC-105** done).
4. Personal website engineering case study (**OPS-013** done: https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/).
5. LinkedIn two-post launch series (**OPS-014**).

## Phase 8 / v0.4.x: Encrypted Vault & Credential Isolation (complete)

- Encrypted per-profile vault (`scrypt` + `AES-256-GCM`), hardened local Admin UI (`mirthcraft ui`), RAM-only `mirthcraft unlock`, HTTP `BearerAuthMiddleware`, and `doctor` `credential_isolation` warning ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md), `MC-131a`–`MC-131e` done, **`v0.4.0`** / **`v0.4.1`** published).

## Phase 9 / v0.5.0: Unified Control Center Hub & Semantic Revision History (planned -> active)

Replace split terminal UX with one frictionless local Control Center while adding revision integrity and readable JS/JSON revision diffs ([ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):

1. **Revision Integrity + Semantic History & Diff (`MC-143`):** Auto-sync `<revision>` & `.mirth_base.xml` on `push_channel`, capture immutable local revision snapshots, add `list_channel_revisions`, `diff_channel_revisions` (clean unified JS/JSON diff, not raw XML), and dry-run `rollback_channel_revision`.
2. **Unified Master Vault (`MC-140`):** Single Master Passphrase (`~/.mirthcraft/vault.enc`), non-destructive partial profile edit (password stays write-only), auto-isolated per-profile workspaces, and 1-click import from legacy `environments.yaml` / `v0.4.x` vaults.
3. **Unified Control Center Hub (`MC-141`):** Single `uvx mirthcraft` (`127.0.0.1:8765`) serving Grid/Table Web UI + unified `/mcp` and pinned `/mcp/<profile>` gateways, live ON/OFF toggles, live per-server capability switches (`Read`/`Write`/`Deploy`/`Test`/`Logs`, with `PROD` immutably read-only), and live MCP Activity Feed.
4. **Dual-Mode AI Auth & Zero Black-Screen Bridge (`MC-142`):** Top-bar Session Key (1-click copy/rotate) + 1-Click Browser Pairing (`Approve`/`Deny` with 6-char code) + non-hanging `mirthcraft connect` / smart `serve`.
5. **Optional Desktop Tray (`MC-144`) & Public Showcase (`OPS-027`):** Optional `mirthcraft[tray]` companion, full GitHub/PyPI docs overhaul, and dedicated MirthCraft Product & Case-Study section on `gusmartin.co.uk`.

## Cross-cutting (all phases)

- Multi-AI orchestration docs stay authoritative
- Apache-2.0 compliance (LICENSE, notices)
- No real PHI in repo
- No em dash characters (U+2014) in committed files or user-facing output ([ADR-0011](adr/0011-no-em-dash-writing-style.md))
- Second lab: open-source Mirth Connect Docker (see [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md))

---
Updated: 2026-12-08T17:17:37Z  
AI: Antigravity  
Change: Added Phase 8 (v0.4.x complete) and Phase 9 (v0.5.0 Control Center Hub & Semantic Revision History, ADR-0014).
