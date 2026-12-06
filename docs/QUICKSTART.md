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

```bash
uvx mirthcraft init
uvx mirthcraft doctor
```

Non-interactive example:

```bash
uvx mirthcraft init --non-interactive --preset standard \
  --url https://localhost:8443 --username admin \
  --password-file /secure/path/admin.pass
```

Presets:

| Preset | Default URL | Typical use |
| --- | --- | --- |
| `standard` | `https://localhost:8443` | Your existing Mirth Connect (or any HTTPS admin URL you pass with `--url`) |
| `oielab` | `https://127.0.0.1:18443` | Sibling Open Integration Engine lab |
| `mirth_oss` | `https://127.0.0.1:19443` | Repo lab `labs/mirthoss` (Mirth Connect 4.5.2) |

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

### Cursor / Antigravity / Claude Desktop

After `init`, paste this MCP server (zero secrets, works from any IDE CWD):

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

Or one-click Cursor install (still run `mirthcraft init` first):

[Add MirthCraft to Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=mirthcraft&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtaXJ0aGNyYWZ0Iiwic2VydmUiXX0=)

`init --write-cursor` can merge the same entry into `~/.cursor/mcp.json` (creates a timestamped `.bak`).

**Windows / macOS / Linux:** same `uvx` command. Prefer `--password-file` or the interactive prompt; never put passwords in `mcp.json`.

Fallbacks if `uvx` is unavailable:

```json
{
  "command": "mirthcraft",
  "args": ["serve"]
}
```

or `python -m mirthcraft serve` with an absolute interpreter path.

---

## Optional: local Mirth sandbox (no existing server)

Docker is **not** required for MirthCraft itself. If you need a throwaway Mirth Connect:

```bash
cd labs/mirthoss && docker compose up -d
uvx mirthcraft init --non-interactive --preset mirth_oss \
  --password-file labs/mirthoss/secrets/admin_password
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
Updated: 2026-12-06T08:45:00Z  
AI: Composer (Cursor)  
Change: Scaffold/push dual-lab tips + Raw Postprocessor ACK (MC-107–MC-111).
