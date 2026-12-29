# Integration Cookbooks (How-To Guides)

Real-world step-by-step recipes using MirthCraft's 40 MCP tools and 21 guided workflows.

---

## 1. Full Connection, Port, FTP, DB & Disk Audit (Zero DB Access Required)

**Workflow code:** `1B` (`/mirth-connection-map`)

Instead of running ad-hoc SQL queries against the Mirth database, ask your AI:

- *"Run `1B` on `hospital-prod` and list all FTP / SFTP / FTPS connections."*
  - Tool call: `get_connection_map(category="file", scheme="FTP,SFTP,FTPS", target="hospital-prod")`
- *"List all TCP and HTTP Listener ports (active and inactive)."*
  - Tool call: `get_connection_map(role="source", category="tcp,http", target="hospital-prod")`
- *"Find all channels writing to disk or SMB shares."*
  - Tool call: `get_connection_map(category="file", scheme="FILE,SMB", target="hospital-prod")`
- *"Find hardcoded endpoints that do NOT use Configuration Map variables."*
  - Tool call: `get_connection_map(uses_config_map=False, target="hospital-prod")`

Non-secret Configuration Map variables (hosts, ports, directories, target channel IDs) are resolved automatically while passwords, usernames, tokens, and signing keys stay `[REDACTED]`.

---

## 2. PROD Failure -> PHI-Free Synthetic DEV Replay

**Workflow codes:** `2A` -> `2D`

1. **Triage on PROD (read-only):** Run `search_error_messages` and `get_message_trace` on PROD. All patient names, DOBs, NHS numbers, and addresses are automatically redacted.
2. **Synthesize a safe replay payload:** Call `synthesize_test_message(redacted_message=<trace_raw>, save_filename="repro_adt.hl7", target="oielab-dev")`. MirthCraft pre-redacts the input again, preserves every custom Z-segment and field position, generates a Modulus-11 valid `999`-range test NHS number, refreshes `MSH-7` and `MSH-10`, and saves the fixture under `workspace/tests/`.
3. **Fix and verify on DEV:** Pull the channel (`pull_channels`), edit the transformer `.js`, lint (`validate_workspace`), push (`push_channel`), and replay (`run_test_scenario`) until you get an `AA` ACK.

---

## 3. Pre-Change Impact Analysis (Code Templates, ConfigMap & `globalMap`)

**Workflow code:** `1F` (`/mirth-impact-analysis`)

Before modifying a shared helper or stopping an inbound channel:

- *"Check impact of changing Code Template `formatNhsDate` on `hospital-prod`."*
  - Tool call: `analyze_impact(code_template="formatNhsDate", target="hospital-prod")`
- *"Who writes and who reads `globalMap` key `syncToken`?"*
  - Tool call: `analyze_impact(global_map_key="syncToken", target="hospital-prod")`
- *"If I stop `ADT Inbound`, which downstream channels (1st and 2nd hop) will stop receiving messages?"*
  - Tool call: `analyze_impact(channel_id="ADT Inbound", target="hospital-prod")`

---

## 4. Java 17 / OIE 4.7 Upgrade Readiness Audit

**Workflow code:** `4E` (`/mirth-upgrade-audit`)

1. Pull channels and code templates: `pull_channels` + `pull_code_templates`.
2. Run `validate_workspace(profile="java17_migration")`.
3. Review every line-numbered finding for removed `javax.xml.bind` (JAXB), `sun.*`/`com.sun.*` internal packages, removed Java EE modules, deprecated `importPackage()`, legacy jTDS drivers, and Commons Lang 2 (`org.apache.commons.lang.*`).

---

## 5. Cross-Server Channel Migration (e.g. Mirth 4.5.2 -> OIE 4.7.0)

**Workflow code:** `4B` (`/mirth-migrate-channel`)

See the dedicated [Cross-Server Migration Case Study](../lab/CROSS_SERVER_MIGRATION.md) for the complete version-compatibility matrix and port-remapping walkthrough.

---

## 6. SSL Certificate Inventory, TLS Posture Audit & Safe Bulk Rotation

**Workflow codes:** `1G` (`/mirth-search-workspace`), `4F` (`/mirth-ssl-cert-audit`), `4G` (`/mirth-cert-rotation`)

1. **Search across all servers without raw disk access:**
   - `search_workspace(query="TLSv1\\.1", regex=true, scopes="ssl", enabled_only=true, targets=["dev","prep","prod"])`
   - Text is scrubbed **before** matching so hardcoded passwords, PEM keys, and auth headers are never returned or leaked via search.
2. **Classify certificates by blast radius:**
   - `audit_certificates(alias_filter="partner", expiring_within_days=30, targets=["*"])`
   - Groups aliases into `CRITICAL` (`STARTED` + enabled channel + enabled connector + SSL enabled), `DORMANT`, and `ORPHAN` (distinguishing `local_certificate` vs `trusted_certificate`). Pass `known_aliases=[...]` when the server's SSL Manager REST API is absent.
3. **Check TLS hygiene and hardcoded secrets:**
   - `audit_ssl_posture(expiring_within_days=30, include_hardcoded_secrets=true, targets=["*"])`
   - Flags expired/expiring certs, deprecated protocols (`SSLv2Hello`, `SSLv3`, `TLSv1`, `TLSv1.1`), weak ciphers, `trustAllCertificates`, `allowExpiredCertificates`, disabled hostname verification, and non-parameterized credentials (never echoing secret values).
4. **Plan rotation safely everywhere, apply only on DEV:**
   - Preview on `DEV`, `TEST`, or `PROD`: `plan_certificate_rotation(old_alias="partner-2025", new_alias="partner-2026", usage_type="both")`
   - Apply on `DEV` after confirmation: `apply_certificate_rotation(old_alias="partner-2025", new_alias="partner-2026", dry_run=false)` (records `pre_push`/`post_push` snapshots and returns `batch_id`).
   - One-command rollback if needed: `apply_certificate_rotation(rollback_batch_id="<batch_id>", dry_run=false)`.
