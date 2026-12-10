# Project status snapshot

Captured: 2026-12-10T22:10:00Z · AI: Antigravity

## Code / backlog

- Latest published release: **`v0.5.4`** on GitHub + PyPI (`MC-140`..`MC-151` done, **295 passed**):
  - **Unified Workflow & Customizable Prompt System (`MC-149`):** Lotus 1-2-3 / T-code `mirthcraft_menu` MCP tool (15 built-in playbooks `1A`..`4D` + custom `5A`..), native Hub MCP Prompts (`/mirth-...`), and Control Center **Prompts & Tasks** form builder + custom prompt editor (`~/.mirthcraft/workflows.json`).
  - **Security & Concurrency Hardening (`MC-150`):** Expanded ConfigMap secret heuristics (`sign`, `hmac`, `webhook`, `salt`, `oauth`, `jwt`, `sas`, `pem`, `pfx`, `jks`, `pgp`, `cipher`, `encrypt`), embedded secret scrubbing in semantic JS/JSON diffs (`compare_channels` / `diff_channel_revisions`), and optimistic revision locking on `push_channel`.
  - **Vault-Encrypted Persistent Session Key & Direct Docker MCP (`MC-151`):** `mc_sess_...` persists encrypted inside `vault.enc` across restarts (still `423 Locked` when locked, rotates on Rotate); `/mcp` accepts `Host: host.docker.internal` for Docker-hosted agents like OpenHands (Admin UI stays loopback-only).
  - **33 policy-gated MCP tools** (`get_connection_map`, `mirthcraft_menu`, resilient `idsAndNames` health checks, Windows `MAX_PATH` safety, Control Center Hub, Master Vault).
- Next (`v0.6.0`): Synthetic HL7/FHIR test message generator + DEV replay, `analyze_impact` (Code Template + `globalMap` + ConfigMap), and Java 17 / OIE migration linter profile.

## Links

- Release: https://github.com/gusmartinuk/mirthcraft/releases/tag/v0.5.4
- PyPI: https://pypi.org/project/mirthcraft/0.5.4/
- Product & case studies: https://gusmartin.co.uk/mirthcraft/
- Architecture post: https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/
- Design: [adr/0014-control-center-hub-and-revision-history.md](adr/0014-control-center-hub-and-revision-history.md) · [lab/CROSS_SERVER_MIGRATION.md](lab/CROSS_SERVER_MIGRATION.md)

---
Updated: 2026-12-10T21:17:30Z  
AI: Antigravity  
Change: Synced status snapshot to v0.5.3 + pre-v0.5.4 (MC-149, MC-150).
