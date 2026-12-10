# 9. CLI Reference

MirthCraft ships with a full CLI (`uvx mirthcraft ...` or `mirthcraft ...`) mirroring core MCP capabilities.

## Primary Commands

| Command | Description |
| --- | --- |
| `uvx mirthcraft` / `mirthcraft start` | Launch the unified **Control Center Hub** (Master Vault Web UI + live `/mcp` & `/mcp/<profile>` gateways on `127.0.0.1:8765`). Pass `--tray` with `mirthcraft[tray]` for a desktop tray icon. |
| `mirthcraft connect --name "VS Code"` | Pair a CLI or AI client via 6-character browser approval in Control Center. |
| `mirthcraft demo` | Run an offline synthetic demo (no Mirth server required). |
| `mirthcraft init` | Interactive onboarding wizard for standalone `~/.mirthcraft/environments.yaml`. |
| `mirthcraft info [--json]` | Print active config source, resolved target, policy, and registered MCP tools. |
| `mirthcraft doctor [--offline] [--json]` | Diagnose TLS, ports, credentials, and live `/api/server/about` + `idsAndNames` health. |
| `mirthcraft serve [--transport stdio\|http]` | Run standalone single-profile MCP server (`--target <profile>`). |
| `mirthcraft list-channels` | List channels with state and revision. |
| `mirthcraft pull` | Pull channels into the local workspace. |
| `mirthcraft validate` | Lint workspace scripts against `coding_standards.yaml`. |
| `mirthcraft topology` | Build channel routing & dependency graph JSON. |
| `mirthcraft backup` | Export timestamped XML + code template + global script backup. |
| `mirthcraft deploy <channel-uuid> [--apply]` | Deploy/undeploy channel on DEV (dry-run unless `--apply`). |
| `mirthcraft control <channel-uuid> <action> [--apply]` | Start/stop/pause/resume/halt channel on DEV (dry-run unless `--apply`). |
| `mirthcraft prepare-prod-release --prod-tree <path>` | Offline DEV-vs-PROD tree comparison. |
| `mirthcraft map-channel-ids <d_channels.csv>` | Offline `channel_id` <-> `local_channel_id` resolver for companion DB diagnostics. |
