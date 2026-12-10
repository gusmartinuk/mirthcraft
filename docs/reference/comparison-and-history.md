# 4. Comparison & Revision History

Read-only tools for comparing live channels (same server or cross-server in RAM), diffing local workspaces against live servers, and inspecting captured revision history with readable JS/JSON diffs. Embedded passwords, API keys, and Bearer tokens are automatically scrubbed from unified diffs.

---

## `compare_channels`

**Purpose:** Compare any two live channels directly in RAM without pulling to disk. Supports same-server comparisons and cross-server comparisons on the Control Center Hub (e.g. `oielab-dev` vs `hospital-prod`). Returns a concise file summary (`+added/-removed`) and readable unified JS/JSON diffs.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Left/source channel UUID. |
| `other_channel_id` | `str \| null` | No | `channel_id` | Right/comparison channel UUID (defaults to same UUID for cross-server comparison). |
| `target` | `str \| null` | No | Active default | Left server profile key (Hub MCP). |
| `other_target` | `str \| null` | No | `target` | Right server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "identical": false,
  "files_changed": 1,
  "summary": ["scripts/destinations/01_fhir/connector.json (+1/-1)"],
  "changes": [
    {
      "path": "scripts/destinations/01_fhir/connector.json",
      "change": "changed",
      "added_lines": 1,
      "removed_lines": 1,
      "unified_diff": "--- oielab-dev/scripts/destinations/01_fhir/connector.json\n+++ hospital-prod/scripts/destinations/01_fhir/connector.json\n@@ -4 +4 @@\n-  \"port\": \"6661\"\n+  \"port\": \"6672\"\n"
    }
  ]
}
```

---

## `diff_channel`

**Purpose:** Compare a local workspace channel directory (compiled from `.mirth_base.xml` + edited `.js` files) against the live server or against its pulled base.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_dir` | `str \| null` | No | `null` | Workspace channel directory slug or path. |
| `channel_id` | `str \| null` | No | `null` | Channel UUID (alternative to `channel_dir`). |
| `against_server` | `bool` | No | `true` | `true` compares against live server; `false` compares against local `.mirth_base.xml`. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "identical": false,
  "compared_to": "server",
  "channel_id": "ch-adt-001",
  "script_changes": [
    { "path": "scripts/source_transformer/01_normalize-pid.js", "change": "changed" }
  ]
}
```

---

## `list_channel_revisions`

**Purpose:** List locally captured immutable revision snapshots (`workspace/.history/<channel_id>/`) together with the channel's live server `<revision>`.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Channel UUID. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "channel_id": "ch-adt-001",
  "live_revision": 8,
  "snapshot_count": 2,
  "revisions": [
    { "revision": 7, "source": "pull", "captured_at": "2026-12-10T09:00:00Z" },
    { "revision": 8, "source": "post_push", "captured_at": "2026-12-10T09:30:00Z" }
  ]
}
```

---

## `diff_channel_revisions`

**Purpose:** Produce a readable unified JS/JSON diff between two captured revisions (or between a captured revision and the live server XML).

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Channel UUID. |
| `from_revision` | `int` | Yes | - | Starting captured revision number. |
| `to_revision` | `int \| null` | No | `null` | Ending captured revision number; omit to compare against live server. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "identical": false,
  "from_label": "rev-7",
  "to_label": "rev-8",
  "files_changed": 1,
  "summary": ["scripts/deploy.js (+2/-0)"]
}
```
