# 8. Guided Workflow Menu (21 Playbooks + Custom Prompts)

MirthCraft exposes all **21 built-in workflows** from a single catalog (`src/mirthcraft/core/workflows.py`) across three interfaces simultaneously:

1. **Lotus 1-2-3 / T-code Chat Menu:** Call `mirthcraft_menu()` in any AI client, then reply with a short code like `1B`, `1E`, `1F`, `1G`, `2A`, `2D`, `4E`, `4F`, or `4G`.
2. **Native Hub MCP Prompts:** Type `/` in Cursor, VS Code Copilot, or Claude Desktop to pick `/mirth-connection-map`, `/mirth-channel-docs`, `/mirth-impact-analysis`, etc.
3. **Control Center Prompts & Tasks Builder:** Open **Prompts & Tasks** in the local Web UI (`http://127.0.0.1:8765`), pick a workflow, fill the auto-populated server dropdowns, click **Copy Prompt**, or click **+ New Prompt / Edit / Reset Default** to customize prompts stored in `~/.mirthcraft/workflows.json` (`0600`).

## Complete Built-in Catalog

| Code | Slash Prompt ID | Group | Title | Primary MCP Tools |
| --- | --- | --- | --- | --- |
| `1A` | `mirth-server-health` | 1. Discovery & Inventory | Server Health & Channel Summary | `list_targets`, `get_server_info`, `list_channels` |
| `1B` | `mirth-connection-map` | 1. Discovery & Inventory | Connection, Port, FTP, DB & Disk Map | `get_connection_map` |
| `1C` | `mirth-topology` | 1. Discovery & Inventory | Channel Routing & JS Dependency Graph | `get_channel_topology`, `get_connection_map` |
| `1D` | `mirth-config-templates` | 1. Discovery & Inventory | ConfigMap Keys & Code Template Inventory | `get_config_map_keys`, `list_code_templates` |
| `1E` | `mirth-channel-docs` | 1. Discovery & Inventory | Generate Channel / Integration Documentation | `list_channels`, `get_connection_map`, `get_channel_topology`, `pull_channels` |
| `1F` | `mirth-impact-analysis` | 1. Discovery & Inventory | Impact & Blast-Radius Analysis | `analyze_impact` |
| `1G` | `mirth-search-workspace` | 1. Discovery & Inventory | Search Channels, SSL, Connectors & Scripts | `search_workspace` |
| `2A` | `mirth-debug-errors` | 2. Diagnostics & Logs | Deep Channel Error & Root-Cause Triage | `get_channel_stats`, `search_error_messages`, `get_message_trace`, `search_server_logs`, `search_server_events` |
| `2B` | `mirth-message-search` | 2. Diagnostics & Logs | Message Search, Counts & Redacted Trace | `count_messages`, `list_messages`, `get_message_trace` |
| `2C` | `mirth-server-logs-events` | 2. Diagnostics & Logs | Server Logs & Audit Events Scan | `search_server_logs`, `search_server_events` |
| `2D` | `mirth-synthetic-replay` | 2. Diagnostics & Logs | Synthetic HL7/FHIR Test & DEV Sandbox Replay | `get_message_trace`, `synthesize_test_message`, `run_test_scenario` |
| `3A` | `mirth-compare-channels` | 3. Comparison & History | Compare Two Channels (Live or Cross-Server) | `list_channels`, `compare_channels` |
| `3B` | `mirth-revision-history` | 3. Comparison & History | Inspect Revision History & Rollback Preview | `list_channel_revisions`, `diff_channel_revisions` |
| `3C` | `mirth-release-check` | 3. Comparison & History | DEV vs PROD Release Readiness | `prepare_prod_release`, `validate_workspace`, `get_config_map_keys` |
| `4A` | `mirth-safe-change` | 4. Authoring & Migration | Safe Channel Change Loop (DEV) | `pull_channels`, `validate_workspace`, `diff_channel`, `push_channel`, `deploy_channels` |
| `4B` | `mirth-migrate-channel` | 4. Authoring & Migration | Cross-Server Channel Migration (Copy & Test) | `pull_channels`, `scaffold_channel`, `validate_workspace`, `push_channel`, `deploy_channels`, `run_test_scenario` |
| `4C` | `mirth-backup-export` | 4. Authoring & Migration | Timestamped Backup Export | `export_backup` |
| `4D` | `mirth-channel-control` | 4. Authoring & Migration | Deploy & Start / Stop / Pause Channel (DEV) | `list_channels`, `deploy_channels`, `control_channel` |
| `4E` | `mirth-upgrade-audit` | 4. Authoring & Migration | Java 17 / OIE 4.7 Upgrade & Migration Audit | `pull_channels`, `pull_code_templates`, `validate_workspace` |
| `4F` | `mirth-ssl-cert-audit` | 4. Authoring & Migration | SSL Certificate Matrix & TLS Posture Audit | `audit_certificates`, `audit_ssl_posture` |
| `4G` | `mirth-cert-rotation` | 4. Authoring & Migration | Bulk SSL Certificate Rotation (Dry-Run + Rollback) | `plan_certificate_rotation`, `apply_certificate_rotation`, `deploy_channels` |

## Adding Custom Workflows (`5A`, `5B`, ...)

Users can add custom playbooks or override any built-in prompt template directly from Control Center (**Prompts & Tasks -> + New Prompt**) or by editing `~/.mirthcraft/workflows.json`. Custom workflows immediately appear in `mirthcraft_menu()` alongside built-in codes.
