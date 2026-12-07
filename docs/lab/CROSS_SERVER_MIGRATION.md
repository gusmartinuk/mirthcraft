# Cross-Server Channel Migration (Case Study & Setup Guide)

Migrating or copying channels between two Mirth Connect / Open Integration Engine (OIE) servers (for example Mirth Connect 4.5.2 -> OIE 4.7.0, legacy cluster -> new cluster, or PROD -> DEV) is a common operational headache:

- **Engine version mismatches:** Importing XML exported from a newer engine into an older engine often fails or silently breaks connector properties.
- **Port collisions:** Source TCP/MLLP/HTTP listener ports may already be bound or unmapped on the target server.
- **Credential sprawl:** Giving an AI agent access to two servers at once should never require plaintext passwords on disk.
- **Wrong-direction accidents:** When copying from `PROD` to `DEV`, a single mis-targeted write can hit production.

This guide walks through the **dual-MCP encrypted-vault setup** and a **real end-to-end migration** (`NHS Validators` copied from Mirth Connect 4.5.2 to OIE 4.7.0 and live-tested over MLLP).

---

## 1. Setup: Dual-MCP with Encrypted Vault (Zero Plaintext Secrets)

### Step 1: Store both servers in the encrypted vault

Launch the hardened local-only (`127.0.0.1`) Vault & Profile Manager:

```bash
uvx mirthcraft ui
```

Add both profiles (for example `mirthoss-dev` and `oielab-dev`), unlock each, and click **Test Connection** to verify credentials and TLS before starting.

- Credentials are encrypted at rest (`scrypt` + `AES-256-GCM`, `0600`) under `~/.mirthcraft/vault/<profile>.enc`.
- If the source server is production, set its policy to **`PROD` (read-only)**. MirthCraft will not even register `push_channel`, `deploy_channels`, or `control_channel` on that server, making accidental `DEV -> PROD` writes impossible by construction.

### Step 2: Unlock both profiles into RAM on separate ports and workspaces

Open **two terminals**. Give each unlocked MCP process its **own workspace directory** (`MIRTHCRAFT_WORKSPACE`) and its **own loopback port** (`--port`):

```bash
# Terminal 1: Target server (OIE 4.7.0, DEV)
MIRTHCRAFT_WORKSPACE=~/mirth-ws-oie uvx mirthcraft unlock oielab-dev --port 8080

# Terminal 2: Source server (Mirth Connect 4.5.2, DEV or PROD)
MIRTHCRAFT_WORKSPACE=~/mirth-ws-mirth uvx mirthcraft unlock mirthoss-dev --port 8081
```

Each terminal prints an isolated Streamable HTTP MCP endpoint and an ephemeral per-session Bearer token:

- `http://127.0.0.1:8080/mcp` + `Authorization: Bearer <token-oie>`
- `http://127.0.0.1:8081/mcp` + `Authorization: Bearer <token-mirth>`

Cross-profile tokens are rejected fail-closed (`HTTP 401`). Pressing `Ctrl+C` in either terminal immediately wipes its credentials and token from RAM.

### Step 3: Wire both MCP servers into your AI client

Register two named HTTP MCP servers in Cursor, Antigravity, or OpenHands (for example `mirthcraft-oielab` pointing to `:8080/mcp` with `<token-oie>`, and `mirthcraft-mirthoss` pointing to `:8081/mcp` with `<token-mirth>`). See [ISOLATED_HTTP_MCP.md](ISOLATED_HTTP_MCP.md) for client configuration snippets.

---

## 2. Real Case Study: Mirth Connect 4.5.2 -> OIE 4.7.0

In this verified walkthrough, an AI agent migrated the **`NHS Validators`** channel (TCP/MLLP HL7 v2 + NHS Mod-11 validator with JSON postprocessor response) from **Mirth Connect 4.5.2** (`mirthoss-dev`, port `8081`) to **OIE 4.7.0** (`oielab-dev`, port `8080`) without ever reading a password from disk or calling Mirth REST directly.

### 1. Inspect and pull the source channel (`mirthoss-dev` MCP)

- Called `get_channel_topology` on `mirthoss-dev` to inspect connectors and ports (`NHS Validators` listens on `0.0.0.0:6666`).
- Called `pull_channels(channel_ids=["d2c61c93-bf25-4144-aa8d-3f3c8269b7cd"])` to export the channel into structured workspace files (`.mirth_base.xml`, `channel.meta.json`, `scripts/source_transformer/01_nhs-number-validator.js`, `scripts/postprocessor.js`).

### 2. Check target ports and avoid collisions (`oielab-dev` MCP)

- Called `get_channel_topology` on `oielab-dev` to list all active listener ports (`6661`, `6671`, `8101`, `8102`).
- Confirmed port `6666` was not exposed on the target OIE container and selected free published port **`6672`**.

### 3. Clone safely without inventing XML (`oielab-dev` MCP)

- Called `scaffold_channel` on `oielab-dev`:
  - `name`: `"NHS Validators (Migrated from MirthOSS)"`
  - `from_channel_dir`: pulled source directory
  - Generated a fresh UUID (`58d20581-5525-4ede-8b12-275e37721097`) and preserved the XStream graph from `.mirth_base.xml`.
- Updated the listener port from `6666` to `6672`.

### 4. Lint-gated dry-run, push, and deploy (`oielab-dev` MCP)

- Called `push_channel(..., dry_run=true)` -> compiled `20358` bytes, `lint.ok: true`.
- Called `push_channel(..., dry_run=false)` -> `action: "updated"`, `ok: true`, read-back verified.
- Called `deploy_channels(channel_ids=["58d20581-5525-4ede-8b12-275e37721097"], dry_run=false)` -> state **`STARTED`**.

### 5. Live MLLP test + MCP stats verification

Sent two synthetic MLLP test messages to `127.0.0.1:6672`:

1. **Valid synthetic HL7 `ADT^A01`** (synthetic NHS number `9434765919`, gender `1`, ethnic `A`, marital `M`):
   ```json
   {"type":"hl7","segment":"PID","valid":true,"checked":4,"valid_count":4,"message_type":"ADT^A01","control_id":"MSG001"}
   ```
2. **Invalid NHS number** (`nhs|1234567890`):
   ```json
   {"type":"request","validator":"nhs","value":"1234567890","valid":false,"code":0}
   ```

Verified via `get_channel_stats` on `oielab-dev` MCP:
- `received: 2`, `sent: 2`, `error: 0`.

---

## 3. Handling Engine Version Mismatches

MirthCraft enforces engine version safety automatically during `push_channel`:

| Direction | Behavior | Recommended Workflow |
| --- | --- | --- |
| **Older -> Newer** (e.g. Mirth 4.5.2 -> OIE 4.7.0) | Allowed. Target engine upgrades the compatible XML on import. | `pull_channels` (source) -> `scaffold_channel --from-channel-dir` (target) -> remap ports/endpoints -> `push_channel` (dry-run -> apply) -> `deploy_channels`. |
| **Newer -> Older** (e.g. OIE 4.7.0 -> Mirth 4.5.2) | **Blocked by `push_channel` preflight** if `<version>` in XML is newer than the target server. | 1. `pull_channels` on the newer server to extract `.js` scripts and settings.<br>2. On the **older** target, run `scaffold_channel` from an existing channel base pulled from that older server (so `.mirth_base.xml` matches the older XStream schema).<br>3. Copy the `.js` scripts (transformer, filter, preprocessor, postprocessor) into the scaffolded directory.<br>4. Run `validate_workspace`, then `push_channel` (dry-run -> apply) and `deploy_channels`. |

---

## 4. Clean Teardown

When the migration and verification are complete:

1. Press `Ctrl+C` in both `mirthcraft unlock` terminals to wipe RAM credentials and invalidate both Bearer tokens.
2. Commit or archive the workspace channel directories in Git as an auditable record of what moved and what ports changed.

---
Updated: 2026-12-07T21:36:13Z  
AI: Antigravity  
Change: Added cross-server channel migration setup guide and verified Mirth Connect 4.5.2 -> OIE 4.7.0 case study.
