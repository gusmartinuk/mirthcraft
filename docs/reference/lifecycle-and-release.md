# 7. Lifecycle, Test & Release

Channel deployment/state controls, synthetic MLLP/HTTP scenario runner, timestamped backups, and offline DEV-vs-PROD release preparation.

---

## `deploy_channels`

**Purpose:** Deploy or undeploy one or more channels on DEV (dry-run by default). Never registered on `PROD`.

- **Policy:** `DEV` only · **Capability:** `deploy`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_ids` | `list[str]` | Yes | - | List of channel UUIDs. |
| `action` | `"deploy" \| "undeploy"` | No | `"deploy"` | Deploy or undeploy action. |
| `dry_run` | `bool` | No | `true` | Dry-run preview unless set to `false`. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{ "ok": true, "action": "deploy", "dry_run": false, "channel_ids": ["ch-adt-001"] }
```

---

## `control_channel`

**Purpose:** Control runtime state of a deployed channel (`start`, `stop`, `pause`, `resume`, `halt`) on DEV (dry-run by default). Never registered on `PROD`.

- **Policy:** `DEV` only · **Capability:** `deploy`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Target channel UUID. |
| `action` | `"start" \| "stop" \| "pause" \| "resume" \| "halt"` | Yes | - | Runtime control action. |
| `dry_run` | `bool` | No | `true` | Dry-run preview unless set to `false`. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{ "ok": true, "channel_id": "ch-adt-001", "action": "start", "dry_run": false }
```

---

## `run_test_scenario`

**Purpose:** Send a synthetic HL7v2 (MLLP) or HTTP test payload defined in a channel's `tests/scenarios.yaml` to an allowlisted `DEV` or `TEST` host (`allowed_test_hosts`), returning the redacted ACK or HTTP response. Never registered on `PROD`.

- **Policy:** `DEV`, `TEST` · **Capability:** `test`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_dir` | `str` | Yes | - | Workspace channel directory containing `tests/scenarios.yaml`. |
| `scenario_name` | `str` | Yes | - | Name of the scenario entry in `scenarios.yaml`. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "scenario": "adt_a01_smoke",
  "transport": "mllp",
  "ack_code": "AA",
  "response_redacted": "MSH|^~\\&|MIRTH|DEST|MIRTHCRAFT_SYN|SYN_FAC|20261210224800||ACK^A01|1|P|2.5\rMSA|AA|SYN20261210224800A1B2\r"
}
```

---

## `export_backup`

**Purpose:** Create a timestamped backup directory (`backup-<UTC>/`) containing flat channel XMLs, pull-shaped code template libraries, global scripts, and `backup.meta.json`. Uses lightweight `idsAndNames` listing so individual healthy channels back up cleanly.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `library_ids` | `list[str] \| null` | No | `null` | Optional subset of code template library UUIDs. |
| `include_code_templates` | `bool` | No | `true` | Include code template libraries. |
| `include_global_scripts` | `bool` | No | `true` | Include global scripts. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "created_at": "20261210T224800Z",
  "target": "oielab-dev",
  "files": ["/home/operator/.mirthcraft/workspaces/oielab-dev/backups/backup-20261210T224800Z/channels/adt-inbound-ch-adt-001.xml"]
}
```

---

## `prepare_prod_release`

**Purpose:** Run an offline DEV-vs-PROD workspace tree comparison across channels, code templates, and global scripts, producing a structured release readiness report without touching PROD.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `prod_tree` | `str` | Yes | - | Path to the pulled PROD workspace or backup tree. |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `include_code_templates` | `bool` | No | `true` | Compare code template libraries. |
| `include_global_scripts` | `bool` | No | `true` | Compare global scripts. |
| `target` | `str \| null` | No | Active default | DEV workspace profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "channels_changed": ["ch-adt-001"],
  "channels_dev_only": [],
  "channels_prod_only": [],
  "code_templates_changed": [],
  "global_scripts_changed": []
}
```
