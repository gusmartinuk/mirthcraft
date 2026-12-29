# MCP Tool Reference Book (40 Tools)

Every MirthCraft MCP tool enforces:

1. **Strict argument allowlists (`extra=forbid`):** Unknown parameters are rejected fail-closed before any Mirth API call.
2. **Environment policy gates (`DEV` / `TEST` / `PROD`):** Under `PROD`, write, deploy, control, test-injection, and rollback tools are omitted from `list_tools()` by construction and blocked at runtime.
3. **Live Control Center capability pills:** Even on `DEV`, you can toggle `Read`, `Write`, `Deploy`, `Test`, and `Logs` live without restarting your IDE.
4. **Mandatory PHI and secret redaction:** Diagnostic payloads, logs, traces, ConfigMap keys, and script diffs scrub credentials and patient identifiers before reaching the model.
5. **Multi-target routing:** On the unified Control Center Hub (`/mcp`), every server tool accepts an optional `target` profile key (e.g. `target="oielab-dev"`). On a pinned endpoint (`/mcp/<profile>`) or standalone stdio server, `target` is implicit.

## Reference Chapters

| Chapter | Tools | Policy |
| --- | --- | --- |
| [1. Gateway & Workflow Menu](gateway-and-menu.md) | `list_targets`, `mirthcraft_menu` | All |
| [2. Discovery & Impact Analysis](discovery-and-impact.md) | `get_server_info`, `list_channels`, `get_channel_topology`, `get_connection_map`, `analyze_impact`, `list_code_templates`, `get_config_map_keys`, `search_workspace`, `audit_certificates`, `audit_ssl_posture`, `plan_certificate_rotation` | DEV / TEST / PROD |
| [3. Diagnostics & Synthetic Testing](diagnostics-and-synthetic.md) | `get_channel_stats`, `count_messages`, `list_messages`, `search_error_messages`, `get_message_trace`, `synthesize_test_message`, `search_server_events`, `search_server_logs` | DEV / TEST / PROD* |
| [4. Comparison & Revision History](comparison-and-history.md) | `compare_channels`, `diff_channel`, `list_channel_revisions`, `diff_channel_revisions` | DEV / TEST / PROD |
| [5. Workspace & Authoring](workspace-and-authoring.md) | `pull_channels`, `pull_code_templates`, `pull_global_scripts`, `validate_workspace`, `scaffold_channel` | DEV / TEST / PROD |
| [6. Write & Rollback](write-and-rollback.md) | `push_channel`, `push_code_template`, `push_global_scripts`, `rollback_channel_revision`, `apply_certificate_rotation` | DEV only (`Write`) |
| [7. Lifecycle, Test & Release](lifecycle-and-release.md) | `deploy_channels`, `control_channel`, `run_test_scenario`, `export_backup`, `prepare_prod_release` | DEV / DEV+TEST / All |
| [8. Guided Workflow Menu (21 Playbooks)](workflows.md) | `1A`..`4G` + user custom `5A`.. | All |
| [9. CLI Reference](cli.md) | `mirthcraft` subcommands | Local / Policy-gated |

*\*`search_server_logs` on `PROD` requires `Logs` enabled and an explicit `channel_id`; `synthesize_test_message` blocks `save_filename` on `PROD`.*
