# 2. Discovery & Impact Analysis

Read-only tools for inspecting engine health, channel catalogs, network/FTP/DB/disk connection maps, routing graphs, reverse blast-radius impact, code templates, and masked Configuration Map keys.

---

## `get_server_info`

**Purpose:** Retrieve Mirth Connect / OIE engine version, server status, JVM/system info, and lightweight channel counts (`GET /api/channels/idsAndNames` + `GET /api/channels/statuses`). Preserves partial server info even if a channel summary endpoint fails with HTTP 500.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "about": { "version": "4.7.0", "name": "Open Integration Engine" },
  "status": { "status": 0 },
  "system_info": { "jvmVersion": "17.0.12", "osName": "Linux" },
  "base_url": "https://oie.internal.test:8443",
  "policy": "DEV",
  "channel_summary": {
    "ok": true,
    "source": "idsAndNames",
    "channel_count": 42,
    "deployed_count": 38,
    "started_count": 36
  }
}
```

---

## `list_channels`

**Purpose:** List all channels with `id`, `name`, `revision` (`null` when absent on summary endpoints), and live dashboard `state` (`STARTED`, `STOPPED`, `PAUSED`, or `null` for undeployed). Uses lightweight `idsAndNames` + `statuses` so one corrupted channel XML never breaks listing.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
[
  {
    "id": "11111111-1111-1111-1111-111111111111",
    "name": "ADT_Inbound_MLLP",
    "revision": 7,
    "state": "STARTED"
  },
  {
    "id": "22222222-2222-2222-2222-222222222222",
    "name": "ORU_Lab_Archive",
    "revision": null,
    "state": "STOPPED"
  }
]
```

---

## `get_channel_topology`

**Purpose:** Build a lightweight channel dependency graph containing `nodes`, `edges` (both `Channel Writer` destinations and JS `router.routeMessage` / `router.routeMessageByChannelId` calls with ConfigMap resolution), `configuration_map_keys`, `code_templates_referenced`, and `external_endpoints`.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "nodes": [
    { "id": "ch-1", "name": "ADT Inbound", "type": "channel" },
    { "id": "ch-2", "name": "FHIR Downstream", "type": "channel" }
  ],
  "edges": [
    { "from": "ch-1", "to": "ch-2", "type": "channel_writer", "label": "Channel Writer" },
    { "from": "ch-1", "to": "ch-2", "type": "js_router", "label": "routeMessageByChannelId", "config_map_key": "downstream.ch.id" }
  ],
  "configuration_map_keys": ["downstream.ch.id", "sftp.host"],
  "code_templates_referenced": ["formatNhsDate"],
  "external_endpoints": [
    { "channel_id": "ch-1", "type": "socket", "value": "0.0.0.0:6661", "connector": "TCP Listener" }
  ]
}
```

---

## `get_connection_map`

**Purpose:** Build a secret-free, filterable inventory of every Mirth/OIE connector across all channels (`TCP`/`MLLP`, `HTTP`/`HTTPS`, `Web Service`/`SOAP`, `File`/`FTP`/`FTPS`/`SFTP`/`SMB`/`S3`/`WEBDAV`/`Document`, `Database`/`JDBC`, `JMS`/`JNDI`, `SMTP`/`SMTPS`, `DICOM`, `Channel Writer`, `JavaScript`) plus all JS `routeMessage*` calls. Safely resolves non-secret Configuration Map values (hosts, ports, paths, channel IDs) while redacting credentials/usernames and isolating single corrupt channels into `errors`.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `role` | `str \| null` | No | `null` | `"source"` or `"destination"` (comma-separated). |
| `category` | `str \| null` | No | `null` | Comma-separated: `tcp`, `http`, `ws`, `file`, `database`, `jms`, `smtp`, `dicom`, `channel`, `script`. |
| `scheme` | `str \| null` | No | `null` | Comma-separated: `FILE`, `FTP`, `FTPS`, `SFTP`, `SMB`, `S3`, `WEBDAV`, `MLLP`, `TCP`, `HTTP`, `HTTPS`, `SOAP`, `JDBC`, `JMS`, `JNDI`, `SMTP`, `SMTPS`, `DICOM`, `VM`, `JS`. |
| `transport` | `str \| null` | No | `null` | Case-insensitive substring match on Mirth `transportName` (e.g. `"File Writer"`). |
| `state` | `str \| null` | No | `null` | Comma-separated channel state: `STARTED`, `STOPPED`, `PAUSED`, `UNDEPLOYED`. |
| `enabled_only` | `bool` | No | `false` | Keep only enabled channels and enabled connectors. |
| `uses_config_map` | `bool \| null` | No | `null` | `true` for ConfigMap-backed endpoints; `false` to audit hardcoded hosts/ports. |
| `query` | `str \| null` | No | `null` | Free-text search across host, port, URL, directory, channel name, or connector name. |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "channel_count": 3,
  "total_connections": 14,
  "matched_connections": 1,
  "by_category": { "database": 1, "file": 5, "http": 2, "tcp": 1 },
  "by_scheme": { "FILE": 2, "FTPS": 1, "JDBC": 1, "MLLP": 1, "SFTP": 1, "SMB": 1 },
  "connections": [
    {
      "channel_id": "ch-adt-001",
      "channel_name": "ADT Inbound Hub",
      "state": "STARTED",
      "role": "destination",
      "connector_name": "SFTP Archive Writer",
      "connector_enabled": true,
      "transport_name": "File Writer",
      "category": "file",
      "scheme": "SFTP",
      "endpoint": { "host_or_path": "${sftp.archive.host}/outbound/adt" },
      "uses_config_map": true,
      "resolved_endpoint": { "host_or_path": "sftp.partner.test/outbound/adt" },
      "config_map_vars": [
        {
          "field": "host_or_path",
          "var": "sftp.archive.host",
          "defined_in_config_map": true,
          "resolved_value": "sftp.partner.test",
          "redacted": false
        }
      ]
    }
  ],
  "js_routes": [],
  "errors": []
}
```

---

## `analyze_impact`

**Purpose:** Compute reverse dependencies and blast radius before changing a channel, Code Template function, Configuration Map key, or `globalMap` / `globalChannelMap` key.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str \| null` | No | `null` | Channel UUID or exact channel name (computes upstream feeders + transitive downstream dependents). |
| `code_template` | `str \| null` | No | `null` | Code Template function name (finds all channels and exact script locations calling it). |
| `config_map_key` | `str \| null` | No | `null` | Configuration Map key (finds both connector `${key}` and JS `$cfg('key')` references). |
| `global_map_key` | `str \| null` | No | `null` | `globalMap` / `globalChannelMap` key (separates `writers` calling `put` from `readers` calling `get`). |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

*Provide at least one of `channel_id`, `code_template`, `config_map_key`, or `global_map_key`.*

### Example Output

```json
{
  "ok": true,
  "channels_scanned": 3,
  "channel_impact": {
    "channel_id": "ch-1",
    "channel_name": "ADT Inbound",
    "upstream_count": 0,
    "downstream_count": 2,
    "upstream_feeders": [],
    "downstream_dependents": [
      { "channel_id": "ch-2", "channel_name": "ADT Router", "state": "STARTED", "depth": 1, "via": "Channel Writer (To Router)" },
      { "channel_id": "ch-3", "channel_name": "SFTP Leaf", "state": "STARTED", "depth": 2, "via": "JS routeMessageByChannelId (configMap:leaf.channel.id)" }
    ]
  },
  "global_map_impact": {
    "key": "syncToken",
    "writer_count": 1,
    "reader_count": 1,
    "writers": [{ "channel_id": "ch-1", "channel_name": "ADT Inbound", "locations": ["globalMap:deploy"] }],
    "readers": [{ "channel_id": "ch-2", "channel_name": "ADT Router", "locations": ["globalMap:destination:JS Forward"] }]
  },
  "errors": []
}
```

---

## `list_code_templates`

**Purpose:** List all Code Template libraries and their contained template summaries on the target server.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
[
  {
    "id": "lib-001",
    "name": "Shared HL7 Helpers",
    "codeTemplates": [
      { "id": "tmpl-001", "name": "formatNhsDate", "type": "FUNCTION" }
    ]
  }
]
```

---

## `get_config_map_keys`

**Purpose:** Return all server Configuration Map keys with every value strictly masked (`[REDACTED]` for sensitive keys, `[PRESENT]` or empty for non-sensitive keys).

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "keys": ["adt.mllp.port", "sftp.password", "webhook.signing"],
  "values": {
    "adt.mllp.port": "[PRESENT]",
    "sftp.password": "[REDACTED]",
    "webhook.signing": "[REDACTED]"
  }
}
```
