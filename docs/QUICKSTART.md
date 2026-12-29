# MirthCraft Quickstart

Two paths: **offline demo in ~30 seconds**, or **live Mirth/OIE setup in ~2 minutes**.

Requires [uv](https://docs.astral.sh/uv/) (`uvx`) **or** Python 3.12+ with `pipx` / `pip`.

```bash
# Install uv (once): Linux / macOS
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows PowerShell:

```powershell
irm https://astral.sh/uv/install.ps1 | iex
```

Fallbacks without uv:

```bash
pipx install mirthcraft
# or: python3 -m venv ~/.venvs/mirthcraft && ~/.venvs/mirthcraft/bin/pip install mirthcraft
```

---

## 30 seconds: no Mirth server

```bash
uvx mirthcraft demo
# pipx/pip: mirthcraft demo
```

This unpacks a synthetic channel + HL7 fixture, then runs decompile → validate → topology → diff → compile. No network, no credentials.

---

## 2 minutes: connect your Mirth / OIE server

### Before you connect: create a dedicated Mirth / OIE user (recommended)

Do **not** use the shared `admin` account for AI sessions or demos. Create a dedicated service user inside Mirth Connect or Open Integration Engine first (for example `mirthcraft_dev` for DEV or `mirthcraft_ro` for PROD):

- **Event Log attribution (all engines):** Every login, channel update, deploy, and diagnostic call appears under `mirthcraft_dev` / `mirthcraft_ro` in Mirth/OIE Events (`search_server_events` and Administrator Events) instead of blending into human `admin` activity.
- **Server-side least privilege (where RBAC is enabled):** In environments with Role-Based Access Control, assign a read-only role to `mirthcraft_ro` on PROD so the server enforces read-only alongside MirthCraft's `PROD` policy gate. (On open-source Mirth Connect 4.5.2 without the commercial RBAC extension, all users share permissions, so the dedicated user still provides full Event Log traceability.)

```bash
uvx mirthcraft init
uvx mirthcraft doctor
```

Non-interactive example:

```bash
uvx mirthcraft init --non-interactive --preset standard \
  --url https://localhost:8443 --username mirthcraft_dev \
  --password-file /secure/path/mirthcraft_dev.pass
```

Presets:

| Preset | Default URL | Typical use |
| --- | --- | --- |
| `standard` | `https://localhost:8443` | Your existing Mirth Connect (or any HTTPS admin URL you pass with `--url`) |
| `oielab` | `https://127.0.0.1:18443` | Sibling Open Integration Engine lab |
| `mirth_oss` | `https://127.0.0.1:19443` | Repo lab `labs/mirthoss` (Mirth Connect 4.5.2) |
| `bridgelink` | `https://127.0.0.1:20443` | Repo lab `labs/bridgelink` (BridgeLink 26.9.0) |

### Existing Mirth Connect (your own server)

1. Put the admin password in a file only you can read (`chmod 600`), never in `mcp.json`.
2. Point MirthCraft at it:

```bash
# Interactive
mirthcraft init   # choose Standard :8443 or Custom URL

# Or non-interactive
mirthcraft init --non-interactive --preset standard \
  --url https://YOUR_HOST:8443 --username admin \
  --password-file /secure/path/mirth_admin.pass \
  --insecure   # only if the cert is self-signed; omit for real CA certs
mirthcraft doctor
```

3. Cursor MCP: either rely on `~/.mirthcraft/` after `init` (preferred), or set env explicitly:

```json
{
  "mcpServers": {
    "mirthcraft-mirth": {
      "command": "/absolute/path/to/mirthcraft",
      "args": ["serve"],
      "env": {
        "MIRTHCRAFT_TARGET": "dev",
        "MIRTHCRAFT_VERIFY_SSL": "false",
        "MIRTHCRAFT_PASSWORD_FILE": "/secure/path/mirth_admin.pass",
        "MIRTHCRAFT_WORKSPACE": "/absolute/path/to/workspace-mirth"
      }
    }
  }
}
```

Use a **separate workspace directory** from oielab. For oielab + Mirth side-by-side, see [lab/DUAL_LAB_MCP.md](lab/DUAL_LAB_MCP.md) and [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md).

`init` writes:

- `~/.mirthcraft/environments.yaml` (no plaintext passwords)
- `~/.mirthcraft/secrets/<profile>.pass` (`0600` on POSIX)
- `~/.mirthcraft/workspace/` and `~/.mirthcraft/audit/`

### Recommended: Unified Control Center Hub (Master Vault + Live Governance)

For the simplest and safest desktop workflow (especially with shell-capable AI agents, multiple Mirth/OIE servers, or `PROD`), launch the unified **MirthCraft Control Center** ([ADR-0014](adr/0014-control-center-hub-and-revision-history.md)):

```bash
# Starts BOTH the hardened Web UI and live MCP Gateway on http://127.0.0.1:8765
uvx mirthcraft
# Optional system tray icon (requires pip install 'mirthcraft[tray]'):
# uvx mirthcraft start --tray

# Pair a CLI or AI client using a 6-character browser approval code
uvx mirthcraft connect --name "VS Code"
```

1. **Create / enter one Master Passphrase** (`~/.mirthcraft/vault.enc`, `scrypt` + `AES-256-GCM`, `0600`). Existing `~/.mirthcraft/environments.yaml` or `v0.4.x` profiles can be imported in 1 click.
2. **Manage all servers in one Grid:** Add or edit servers without re-typing passwords (passwords stay strictly write-only), run 1-click **Test**, toggle servers **ON/OFF**, and toggle **Read / Write / Deploy / Test / Logs** permissions live (`PROD` write/deploy/test stay immutably locked).
3. **Connect your IDE once:** Click **Connect AI / IDE** in the header to copy a ready-to-use snippet for Cursor, Antigravity, VS Code, OpenHands, or Claude Code (`http://127.0.0.1:8765/mcp` for all enabled servers, or `/mcp/<profile>` for a pinned server).
4. **Watch live activity:** Every MCP tool call appears in the **Live MCP Activity** feed; click **Lock Vault** anytime to wipe RAM credentials and revoke all MCP tokens immediately.

- Legacy per-profile CLI (`mirthcraft vault list|migrate`, `mirthcraft unlock <profile>`, `mirthcraft ui --legacy-v04`) remains available for headless/container workflows ([ADR-0013](adr/0013-encrypted-profile-vault-and-local-ui.md)).
- `mirthcraft doctor` flags plaintext `PROD` credentials with a `credential_isolation` warning.
- Full credential-isolation setup (host vault + sandboxed agent over HTTP MCP): [lab/ISOLATED_HTTP_MCP.md](lab/ISOLATED_HTTP_MCP.md).
- Cross-server channel migration (dual-MCP setup, version mismatch handling, and Mirth 4.5.2 -> OIE 4.7.0 case study): [lab/CROSS_SERVER_MIGRATION.md](lab/CROSS_SERVER_MIGRATION.md).

### Default MCP clients: Antigravity & Cursor

After `init`, add this MCP server entry (zero secrets, works from any IDE CWD):

```json
{
  "mcpServers": {
    "mirthcraft": {
      "command": "uvx",
      "args": ["mirthcraft", "serve"]
    }
  }
}
```

- **Antigravity:** Add the `mirthcraft` block above to your Antigravity MCP config (`mcp_config.json`).
- **Cursor:** Use the one-click install (still run `mirthcraft init` first):
  [Add MirthCraft to Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=mirthcraft&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtaXJ0aGNyYWZ0Iiwic2VydmUiXX0=)
  or run `mirthcraft init --write-cursor` to merge into `~/.cursor/mcp.json` (creates a timestamped `.bak`).

**Windows / macOS / Linux:** same `uvx` command. Prefer `--password-file` or the interactive prompt; never put passwords in `mcp.json`.

Fallbacks if `uvx` is unavailable:

```json
{
  "command": "mirthcraft",
  "args": ["serve"]
}
```

or `python -m mirthcraft serve` with an absolute interpreter path.

### Other MCP clients (OpenHands, VS Code, Codex, Gemini CLI)

**One-prompt agent setup (OpenHands and similar coding agents):**  
Point the agent directly at the PyPI package (`https://pypi.org/project/mirthcraft/`):

```text
Install mirthcraft from https://pypi.org/project/mirthcraft/ and configure it as a stdio MCP server (`uvx mirthcraft serve` or `mirthcraft serve`) using my ~/.mirthcraft/ profile. Verify with `mirthcraft doctor`.
```

<details>
<summary>VS Code (GitHub Copilot, Cline, Kilo Code), Codex, Gemini CLI, and Claude Code</summary>

- **VS Code (GitHub Copilot):** Add to `.vscode/mcp.json` (or User Settings MCP):
  ```json
  {
    "servers": {
      "mirthcraft": {
        "type": "stdio",
        "command": "uvx",
        "args": ["mirthcraft", "serve"]
      }
    }
  }
  ```
- **VS Code (Cline / Kilo Code):** Open the extension's MCP Servers settings and paste the standard `mcpServers` block (`command: "uvx"`, `args: ["mirthcraft", "serve"]`).
- **OpenAI Codex CLI:** Add to `~/.codex/config.toml`:
  ```toml
  [mcp_servers.mirthcraft]
  command = "uvx"
  args = ["mirthcraft", "serve"]
  ```
- **Gemini CLI:** Add the standard `mcpServers.mirthcraft` block to `~/.gemini/settings.json`.
- **OpenHands:** Add a stdio MCP server in OpenHands Settings (`command: "uvx"`, `args: ["mirthcraft", "serve"]`) or use the one-prompt PyPI setup above.
- **Claude Code:** `claude mcp add mirthcraft -- uvx mirthcraft serve`

</details>

---

## Optional: local Mirth sandbox (no existing server)

Docker is **not** required for MirthCraft itself. If you need a throwaway Mirth Connect:

```bash
cd labs/mirthoss && docker compose up -d
uvx mirthcraft init --non-interactive --preset mirth_oss \
  --password-file labs/mirthoss/secrets/admin_password

# Optional BridgeLink OSS sandbox (ports 20443 / 18661 / 6681-6690)
cd labs/bridgelink
mkdir -p secrets && printf 'admin' > secrets/admin_password
docker compose up -d
uvx mirthcraft init --non-interactive --preset bridgelink \
  --password-file labs/bridgelink/secrets/admin_password
```

See [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md). For HTTP team servers / CI, see Docker Compose `http` profile; not the primary desktop MCP path ([ADR-0010](adr/0010-zero-friction-onboarding.md)).

---

## Smoke commands

```bash
uvx mirthcraft info --json
uvx mirthcraft doctor --offline --json
uvx mirthcraft list-channels
uvx mirthcraft pull
```

## Scaffold / push tips (Mirth 4.5.2 + OIE 4.7.0)

- Offline `mirthcraft demo` and bundled `sample_channel.xml` use a **Mirth 4.5.2-compatible** base (also fine as a starting point on OIE 4.7.0). For live clones, prefer `--from-channel-dir` on a pulled channel.
- `push` refuses templates newer than the server, zero-destination channels, and known-bad `JavaScriptStep` FQCNs. A write that HTTP-accepts but read-back looks invalid is reported as `action=rejected` (`server_accepted` vs `readback_ok`).
- Rejected updates use `action=rejected` (not `updated`). Fix in place; avoid delete/recreate with the same id.
- Raw MLLP empty ACK: set source `responseVariable` to `Postprocessor` and return the ACK from the postprocessor script.

---
Updated: 2026-12-07T20:53:52Z  
AI: Antigravity  
Change: Documented encrypted multi-profile vault, hardened local Admin UI (`mirthcraft ui`), and RAM-only `mirthcraft unlock` (ADR-0013).
