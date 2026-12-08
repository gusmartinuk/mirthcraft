# Project status snapshot

Captured: 2026-12-08T19:28:00Z · AI: Antigravity

## Code / backlog

- Latest published release: **`v0.5.1`** on GitHub + PyPI (**ADR-0014**, **`MC-140`–`MC-145`** + **`OPS-027`** done):
  - Unified Master Vault (`~/.mirthcraft/vault.enc`, single Master Passphrase, non-destructive partial edit, 1-click legacy import)
  - Unified Control Center Hub (`uvx mirthcraft` on `127.0.0.1:8765`, Grid/Table UI + live `/mcp` & pinned `/mcp/<profile>` gateways, live ON/OFF + capability switches, dynamic PROD tool omission, Live MCP Activity Feed)
  - Dual-mode AI auth (Session Key + 6-char confirmed browser pairing via `mirthcraft connect`)
  - 31 policy-gated MCP tools including live in-RAM cross-server `compare_channels`, channel revision auto-sync, immutable local snapshot history, semantic JS/JSON `diff_channel_revisions`, and lint-gated DEV `rollback_channel_revision`
  - Optional cross-platform tray companion (`mirthcraft[tray]`, `--tray`)
- Open: **OPS-014** (LinkedIn two-post series), **MC-126** (configurable timezone).

## Links

- Release: https://github.com/gusmartinuk/mirthcraft/releases/tag/v0.5.1
- PyPI: https://pypi.org/project/mirthcraft/0.5.1/
- Product & case studies: https://gusmartin.co.uk/mirthcraft/
- Architecture post: https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/
- Design: [adr/0014-control-center-hub-and-revision-history.md](adr/0014-control-center-hub-and-revision-history.md) · [lab/CROSS_SERVER_MIGRATION.md](lab/CROSS_SERVER_MIGRATION.md)

## Next

1. Update blog and build dedicated MirthCraft Product & Case-Study showcase on `gusmartin.co.uk` (**OPS-027**).
2. **OPS-014** LinkedIn launch posts.

---
Updated: 2026-12-08T18:02:20Z  
AI: Antigravity  
Change: Updated status snapshot for v0.5.0 release.
