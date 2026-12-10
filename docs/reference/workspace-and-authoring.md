# 5. Workspace & Authoring

Read-only tools for pulling channels, code templates, and global scripts into a Git-friendly local workspace, linting scripts with Rhino E4X and Java 17 / OIE migration rules, and scaffolding new channels from verified bases.

---

## `pull_channels`

**Purpose:** Decompile server channels into `workspace/channels/<slug>/` with immutable `.mirth_base.xml`, `channel.meta.json`, editable `.js` scripts, and structured `.json` step files. Uses deterministic bounded slugs + Windows extended-length path handling (`MAX_PATH` safe) and captures revision snapshots in `workspace/.history/`.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs to pull. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "pulled_at": "2026-12-10T10:00:00Z",
  "target": "oielab-dev",
  "channels": [
    { "id": "ch-adt-001", "name": "ADT Inbound", "path": "/home/operator/.mirthcraft/workspaces/oielab-dev/channels/adt-inbound-ch-adt-0" }
  ]
}
```

---

## `pull_code_templates`

**Purpose:** Pull Code Template libraries into `workspace/code_templates/<slug>/` with `.mirth_base.xml`, `library.meta.json`, and one `.js` file per template.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `library_ids` | `list[str] \| null` | No | `null` | Optional subset of library UUIDs. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "target": "oielab-dev",
  "libraries": [
    { "id": "lib-001", "name": "Shared HL7 Helpers", "path": "/home/operator/.mirthcraft/workspaces/oielab-dev/code_templates/shared-hl7-helpers-lib-001" }
  ]
}
```

---

## `pull_global_scripts`

**Purpose:** Pull server Global Scripts (`deploy.js`, `undeploy.js`, `preprocessor.js`, `postprocessor.js`) into `workspace/global_scripts/` with `.mirth_base.xml`.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "path": "/home/operator/.mirthcraft/workspaces/oielab-dev/global_scripts",
  "scripts": ["deploy.js", "undeploy.js", "preprocessor.js", "postprocessor.js"]
}
```

---

## `validate_workspace`

**Purpose:** Lint all channel, code-template, and global scripts in the local workspace using Rhino E4X-aware tree-sitter parsing and `coding_standards.yaml`. Supports `profile="java17_migration"` to audit for Mirth 3.x/4.x -> Java 17 / OIE 4.7 upgrade traps (`javax.xml.bind`, `sun.*`, removed Java EE modules, deprecated `importPackage()`, legacy jTDS drivers, Commons Lang 2).

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `profile` | `"standard" \| "java17_migration"` | No | `"standard"` | Rule profile; use `"java17_migration"` for upgrade readiness audits. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output (`profile="java17_migration"`)

```json
{
  "ok": false,
  "profile": "java17_migration",
  "files_scanned": 14,
  "findings": [
    {
      "path": "channels/legacy-ch/scripts/deploy.js",
      "line": 2,
      "rule": "java17_jaxb_removed",
      "severity": "error",
      "message": "javax.xml.bind (JAXB) was removed in Java 11+. Replace DatatypeConverter Base64 calls with java.util.Base64 or Jakarta XML bindings."
    }
  ]
}
```

---

## `scaffold_channel`

**Purpose:** Create a new local workspace channel by cloning a verified `.mirth_base.xml` (from an existing pulled channel directory or explicit XML file) with a fresh UUID and new channel name. Never invents XStream XML from scratch.

- **Policy:** `DEV`, `TEST`, `PROD` (local workspace only) · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `name` | `str` | Yes | - | Name for the newly scaffolded channel. |
| `from_channel_dir` | `str \| null` | No | `null` | Existing pulled channel directory to clone from. |
| `from_xml` | `str \| null` | No | `null` | Path to a verified channel XML file (alternative to `from_channel_dir`). |
| `channel_id` | `str \| null` | No | Auto UUID | Explicit UUID for the new channel. |
| `overwrite` | `bool` | No | `false` | Allow overwriting an existing target directory. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "channel_id": "a9f8c7d6-1111-4222-8333-444455556666",
  "channel_name": "ADT_Inbound_OIE47",
  "path": "/home/operator/.mirthcraft/workspaces/oielab-dev/channels/adt-inbound-oie47-a9f8c7d6"
}
```
