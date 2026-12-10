# 6. Write & Rollback (DEV Only)

Lint-gated, dry-run-by-default write tools. Never registered under `PROD` and require the live `Write` capability enabled in Control Center.

---

## `push_channel`

**Purpose:** Compile a local workspace channel by patching `.js` edits back into `.mirth_base.xml`, run `WorkspaceLinter`, check target engine version compatibility, enforce **optimistic revision locking** (refuses overwriting if the server revision changed since pull unless `override=true`), upload to DEV, verify read-back, auto-sync `.mirth_base.xml` and `channel.meta.json`, and record pre/post snapshots.

- **Policy:** `DEV` only · **Capability:** `write`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_dir` | `str \| null` | No | `null` | Workspace channel directory slug or path. |
| `channel_id` | `str \| null` | No | `null` | Channel UUID (alternative to `channel_dir`). |
| `dry_run` | `bool` | No | `true` | `true` validates and compiles without modifying the server; `false` applies. |
| `override` | `bool` | No | `false` | Bypass optimistic revision lock when intentionally overwriting a newer server revision. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output (`dry_run=false`)

```json
{
  "ok": true,
  "action": "updated",
  "dry_run": false,
  "channel_id": "ch-adt-001",
  "previous_revision": 7,
  "new_revision": 8,
  "readback_ok": true,
  "base_synced": true,
  "snapshot_recorded": true
}
```

---

## `push_code_template`

**Purpose:** Lint and patch one or all `.js` templates in a Code Template library back into `.mirth_base.xml` and upload to DEV (dry-run by default).

- **Policy:** `DEV` only · **Capability:** `write`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `library_slug` | `str` | Yes | - | Directory slug under `workspace/code_templates/`. |
| `template_slug` | `str \| null` | No | `null` | Single template slug; omit to push all templates in the library. |
| `dry_run` | `bool` | No | `true` | Dry-run preview unless set to `false`. |
| `override` | `bool` | No | `false` | Pass `override=true` to Mirth API if needed. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{ "ok": true, "action": "dry_run", "dry_run": true, "library_id": "lib-001", "template_id": "tmpl-001" }
```

---

## `push_global_scripts`

**Purpose:** Lint and patch `workspace/global_scripts/*.js` back into `.mirth_base.xml` and upload to DEV (dry-run by default).

- **Policy:** `DEV` only · **Capability:** `write`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `dry_run` | `bool` | No | `true` | Dry-run preview unless set to `false`. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{ "ok": true, "action": "updated", "dry_run": false, "scripts_patched": ["deploy.js"] }
```

---

## `rollback_channel_revision`

**Purpose:** Restore a previously captured local revision snapshot onto DEV with lint gating, dry-run semantic diff preview, forward-bumping revision preservation, read-back verification, and workspace refresh.

- **Policy:** `DEV` only · **Capability:** `write`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Target channel UUID. |
| `to_revision` | `int` | Yes | - | Captured local revision number to restore. |
| `dry_run` | `bool` | No | `true` | Dry-run diff preview unless set to `false`. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "action": "rolled_back",
  "previous_revision": 8,
  "rollback_to_revision": 7,
  "new_revision": 9
}
```
