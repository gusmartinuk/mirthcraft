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

**Purpose:** List all channels with `id`, `name`, `revision` (`null` when absent on summary endpoints), and live dashboard `state` (`STARTED`, `STOPPED`, `PAUSED`, or `null` for undeployed). Uses lightweight `idsAndNames` + `statuses` so one corrupted channel XML never breaks listing. Supports filtering and pagination to keep LLM context compact.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `name_contains` | `str \| null` | No | `null` | Case-insensitive substring filter on channel name. |
| `state` | `str \| null` | No | `null` | Comma-separated state filter (e.g. `STARTED`, `STOPPED`, `UNDEPLOYED`). |
| `limit` | `int \| null` | No | `null` | Optional maximum number of rows returned. |
| `offset` | `int` | No | `0` | Pagination offset (`>= 0`). |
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

---

## `search_workspace`

**Purpose:** Run secret-scrubbed plain-text or regex searches across synced channels, SSL/TLS settings, connectors, JS scripts, Code Templates, global scripts, and masked Configuration Map entries without giving agents raw filesystem access. Supports parallel multi-target sweeps via `targets` on the Control Center Hub.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `query` | `str` | Yes | - | Search literal or regular expression (max 500 chars). |
| `regex` | `bool` | No | `false` | Interpret `query` as a regular expression. |
| `case_sensitive` | `bool` | No | `false` | Match case strictly when `true`. |
| `scopes` | `list[str] \| str \| null` | No | `"all"` | Comma-separated or list of scopes: `all`, `channels`, `ssl`, `connectors`, `scripts`, `code_templates`, `global_scripts`, `config_map`. |
| `state` | `str \| null` | No | `null` | Filter channels by state (e.g. `STARTED`, `STOPPED`, `UNDEPLOYED`). |
| `enabled_only` | `bool` | No | `false` | Include only enabled channels and enabled connectors. |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `auto_sync` | `bool` | No | `true` | Run revision-aware incremental pull before searching. |
| `max_matches` | `int` | No | `100` | Result limit (capped at `250`). |
| `target` | `str \| null` | No | Active default | Single server profile key (Hub MCP). |
| `targets` | `list[str] \| null` | No | `null` | Parallel multi-target sweep (e.g. `["dev","prod"]` or `["*"]`, Hub MCP only). |

### Example Output

```json
{
  "ok": true,
  "query": "TLSv1.1",
  "regex": false,
  "scopes": ["ssl"],
  "channels_scanned": 42,
  "matched_channels": 1,
  "total_matches": 1,
  "truncated": false,
  "matches": [
    {
      "scope": "ssl",
      "location": "channels/adt-relay/ssl/destination:Partner HTTPS Sender",
      "line": 12,
      "snippet": "<string>TLSv1.1</string>",
      "channel_id": "ch-relay-001",
      "channel_name": "ADT Relay",
      "state": "STARTED",
      "connector_name": "Partner HTTPS Sender",
      "connector_role": "destination",
      "connector_enabled": true
    }
  ]
}
```

---

## `audit_certificates`

**Purpose:** Cross-reference SSL certificate aliases (from channel XML and, when available, the server SSL Manager REST API or `known_aliases`) against every connector and classify blast radius as `CRITICAL` (`STARTED` + channel enabled + connector enabled + SSL enabled), `DORMANT`, or `ORPHAN`, distinguishing `local_certificate` vs `trusted_certificate`.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `alias_filter` | `str \| null` | No | `null` | Comma-separated case-insensitive alias substrings. |
| `usage_type` | `str` | No | `"all"` | `all`, `local`, or `trusted`. |
| `blast_radius` | `str \| null` | No | `null` | Filter by `CRITICAL`, `DORMANT`, or `ORPHAN`. |
| `expiring_within_days` | `int \| null` | No | `null` | Keep only certificates expiring within N days (when expiry metadata is available). |
| `known_aliases` | `list[str] \| null` | No | `null` | Optional manual alias list for detecting `ORPHAN` certs when SSL Manager API is unavailable. |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `auto_sync` | `bool` | No | `true` | Run incremental pull before auditing. |
| `target` | `str \| null` | No | Active default | Single server profile key (Hub MCP). |
| `targets` | `list[str] \| null` | No | `null` | Parallel multi-target sweep (Hub MCP only). |

### Example Output

```json
{
  "ok": true,
  "channels_scanned": 42,
  "total_certificates": 2,
  "by_blast_radius": { "CRITICAL": 1, "DORMANT": 0, "ORPHAN": 1 },
  "ssl_manager_api": { "available": false, "source_paths": [], "detail": "SSL Manager REST endpoint unavailable." },
  "certificates": [
    { "alias": "partner-live-2026", "blast_radius": "CRITICAL", "usage_roles": ["local_certificate"], "critical_count": 2, "dormant_count": 0, "total_usages": 2 }
  ]
}
```

---

## `audit_ssl_posture`

**Purpose:** Scan TLS configurations, certificate expiry (when exposed by SSL Manager), deprecated protocols (`SSLv2Hello`, `SSLv2`, `SSLv3`, `TLSv1`, `TLSv1.0`, `TLSv1.1`), weak ciphers, `trustAllCertificates`, `allowExpiredCertificates`, disabled hostname verification, and hardcoded secrets in connector XML and JS scripts (never returning raw secret values).

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `severity` | `str \| null` | No | `null` | Comma-separated severity filter (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`). |
| `include_hardcoded_secrets` | `bool` | No | `true` | Scan connector XML and JS scripts for non-parameterized credentials. |
| `expiring_within_days` | `int` | No | `30` | Threshold for `EXPIRING_CERTIFICATE` findings. |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `auto_sync` | `bool` | No | `true` | Run incremental pull before auditing. |
| `target` | `str \| null` | No | Active default | Single server profile key (Hub MCP). |
| `targets` | `list[str] \| null` | No | `null` | Parallel multi-target sweep (Hub MCP only). |

### Example Output

```json
{
  "ok": true,
  "channels_scanned": 42,
  "ssl_connectors_scanned": 9,
  "total_findings": 1,
  "by_severity": { "HIGH": 1 },
  "by_rule": { "WEAK_TLS_PROTOCOL": 1 },
  "findings": [
    { "rule": "WEAK_TLS_PROTOCOL", "severity": "HIGH", "channel_name": "ADT Relay", "connector_name": "Partner HTTPS Sender", "protocols": ["TLSv1.1"] }
  ]
}
```

---

## `plan_certificate_rotation`

**Purpose:** Read-only dry-run planner that locates every connector referencing `old_alias`, computes blast radius, and returns secret-scrubbed unified XML diff previews before changing anything. Safe on `DEV`, `TEST`, and `PROD`.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `old_alias` | `str` | Yes | - | Existing certificate alias to replace. |
| `new_alias` | `str` | Yes | - | Replacement certificate alias. |
| `usage_type` | `str` | No | `"both"` | `both`, `local`, or `trusted`. |
| `channel_ids` | `list[str] \| null` | No | `null` | Optional subset of channel UUIDs. |
| `include_dormant` | `bool` | No | `true` | Include dormant/stopped/disabled connectors in the plan. |
| `auto_sync` | `bool` | No | `true` | Run incremental pull before planning. |
| `target` | `str \| null` | No | Active default | Single server profile key (Hub MCP). |
| `targets` | `list[str] \| null` | No | `null` | Parallel multi-target sweep (Hub MCP only). |

### Example Output

```json
{
  "ok": true,
  "action": "plan",
  "old_alias": "partner-test-2025",
  "new_alias": "partner-test-2026",
  "channels_scanned": 42,
  "channels_affected": 2,
  "connectors_affected": 3,
  "critical_connectors": 2,
  "dormant_connectors": 1
}
```
