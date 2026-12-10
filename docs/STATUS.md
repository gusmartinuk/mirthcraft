# Project status snapshot

Captured: 2026-12-10T22:36:30Z · AI: Antigravity

## Code / backlog

- Latest published release: **`v0.6.0`** on GitHub + PyPI (`MC-140`..`MC-154` done, **302 passed**, **35 MCP tools**, **18 guided workflows**):
  - **Synthetic HL7v2 / FHIR Test Generator (`MC-152`):** `synthesize_test_message` (pre-redacts input via `Redactor`, generates Mod-11 valid `999`-range test NHS numbers, preserves Z-segments/JSON structure, blocks `save_filename` on `PROD`).
  - **Reverse Dependency & Impact Analysis (`MC-153`):** `analyze_impact` across transitive downstream channels (`Channel Writer` + JS `routeMessage*`), Code Template call sites, ConfigMap keys, and `globalMap` / `globalChannelMap` writers vs readers.
  - **Java 17 / OIE 4.7 Migration Linter (`MC-154`):** `validate_workspace(profile="java17_migration")` catching removed JAXB, `sun.*`, Java EE modules, deprecated `importPackage()`, jTDS, and Commons Lang 2.
  - **Unified Workflow Menu & Customizable Prompts (`MC-149`):** 18 built-in playbooks (`1A`..`4E`) + custom `5A`.. across `mirthcraft_menu`, Hub MCP Prompts, and Control Center **Prompts & Tasks** builder.
  - **Vault-Encrypted Persistent Session Key & Direct Docker MCP (`MC-151`):** `mc_sess_...` persists encrypted in `vault.enc` while timed auto-lock still enforces `423 Locked`; `/mcp` accepts `host.docker.internal` for OpenHands.

## Links

- Release: https://github.com/gusmartinuk/mirthcraft/releases/tag/v0.6.0
- PyPI: https://pypi.org/project/mirthcraft/0.6.0/
- Product & case studies: https://gusmartin.co.uk/mirthcraft/
- Architecture post: https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/
- Design: [adr/0014-control-center-hub-and-revision-history.md](adr/0014-control-center-hub-and-revision-history.md) · [lab/CROSS_SERVER_MIGRATION.md](lab/CROSS_SERVER_MIGRATION.md)

---
Updated: 2026-12-10T21:17:30Z  
AI: Antigravity  
Change: Synced status snapshot to v0.5.3 + pre-v0.5.4 (MC-149, MC-150).
