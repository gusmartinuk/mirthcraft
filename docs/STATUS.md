# Project status snapshot

Captured: 2026-12-29T14:19:29Z · AI: Antigravity

## Code / backlog

- Latest release: **`v0.7.1`** on GitHub + PyPI (`MC-140`..`MC-163` done, **317 passed**, **40 MCP tools**, **21 guided workflows**):
  - **Control Center Pairing & Polling Fix (`MC-157`):** In-place pairing banner reconciliation by `request_id` with `pairingDrafts` and Enter-to-approve plus JSON diff guards so the 3-second poll never wipes inputs or selections.
  - **Incremental Sync & Filtered Listing (`MC-158`):** Revision-aware concurrent `pull_channels` (compact summary default, full list in `manifest.json`, `verbose=true` opt-in) and `name_contains`/`state`/`limit`/`offset` filters on `list_channels`.
  - **Secret-Scrubbed Workspace Search (`MC-159`):** Shared `secrets_scrub.py` scrubber (PEM keys, XML secret tags preserving `${ConfigMap}`, auth headers, inline URL/JDBC creds, JS literals) reused by semantic diffs and `search_workspace` (scrubbed before matching to prevent secret oracles).
  - **SSL Certificate Matrix & Posture Audit (`MC-160`):** Best-effort `MirthClient.get_ssl_certificates()` probe (graceful 403/404/405/501 fallback), `audit_certificates` (`CRITICAL`/`DORMANT`/`ORPHAN`, `local_certificate` vs `trusted_certificate`, `known_aliases`), and `audit_ssl_posture` (weak TLS protocols/ciphers, trust bypasses, cert expiry, hardcoded secrets).
  - **Multi-Target Sweeps & Bulk Cert Rotation (`MC-161`):** Hub MCP `targets=[...]` / `targets=["*"]` parallel sweeps (pin-isolated) on read/plan tools; DEV-only `apply_certificate_rotation` with in-place XML patching, deduplication, optimistic revision lock, pre/post snapshots, batch manifest, and `rollback_batch_id` rollback.
  - **BridgeLink OSS Lab (`MC-156`):** Triple-lab compatibility alongside OIE 4.7 and Mirth Connect 4.5.2 (`labs/bridgelink`, `innovarhealthcare/bridgelink:26.9.0`, HTTPS `:20443`, MLLP `6681-6690`, `smoke_bridgelink.py`, ADR-0015).
  - **Unified Workflow Menu & Customizable Prompts (`MC-149`..`MC-162`):** 21 built-in playbooks (`1A`..`4G`) + custom `5A`.. across `mirthcraft_menu`, Hub MCP Prompts, and Control Center **Prompts & Tasks** builder.
  - **Synthetic HL7v2/FHIR, Impact Analysis & Java 17 Linter (`MC-152`..`MC-154`):** `synthesize_test_message`, `analyze_impact`, and `validate_workspace(profile="java17_migration")`.

## Links

- Release: https://github.com/gusmartinuk/mirthcraft/releases/tag/v0.7.1
- PyPI: https://pypi.org/project/mirthcraft/0.7.1/
- Reference Book: https://gusmartinuk.github.io/mirthcraft/
- Product & case studies: https://gusmartin.co.uk/mirthcraft/
- Architecture post: https://gusmartin.co.uk/blog/mirthcraft-zero-trust-mcp/
- Design: [adr/0014-control-center-hub-and-revision-history.md](adr/0014-control-center-hub-and-revision-history.md) · [adr/0015-bridgelink-lab.md](adr/0015-bridgelink-lab.md) · [lab/CROSS_SERVER_MIGRATION.md](lab/CROSS_SERVER_MIGRATION.md)

---
Updated: 2026-12-29T14:19:29Z  
AI: Antigravity  
Change: Synced status snapshot to v0.7.1 (PyPI README, metadata, docs/PYPI.md, docs/ROADMAP.md refresh).
