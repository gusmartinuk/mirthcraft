# 3. Diagnostics & Synthetic Testing

Fail-closed, PHI-redacted message, event, and server log inspection tools, plus PHI-free synthetic HL7v2/FHIR payload generation.

---

## `get_channel_stats`

**Purpose:** Return dashboard statistics (`received`, `filtered`, `queued`, `sent`, `error`) for one channel or all deployed channels.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str \| null` | No | `null` | Specific channel UUID; omit for all deployed channels. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "channelId": "11111111-1111-1111-1111-111111111111",
  "state": "STARTED",
  "statistics": { "received": 1420, "filtered": 12, "queued": 0, "sent": 1405, "error": 3 }
}
```

---

## `count_messages`

**Purpose:** Count messages for a channel matching strict status and date-window filters without fetching message payloads.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Target channel UUID. |
| `statuses` | `list[str] \| null` | No | `null` | Filter by status (`ERROR`, `QUEUED`, `SENT`, `FILTERED`, `TRANSFORMED`, `RECEIVED`, `PENDING`). |
| `since` | `str \| null` | No | `null` | Start time (`"today"`, `"yesterday"`, or ISO-8601 UTC timestamp). |
| `until` | `str \| null` | No | `null` | End time (ISO-8601 UTC; must not be earlier than `since`). |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{ "ok": true, "channel_id": "ch-adt-001", "count": 3 }
```

---

## `list_messages`

**Purpose:** List redacted message metadata summaries for a channel with fail-closed filter validation, paging, and hard result caps (`1..100`).

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Target channel UUID. |
| `statuses` | `list[str] \| null` | No | `null` | Status filter list (e.g. `["ERROR"]`). |
| `since` | `str \| null` | No | `null` | Start date (`"today"`, `"yesterday"`, or ISO-8601). |
| `until` | `str \| null` | No | `null` | End date (ISO-8601). |
| `limit` | `int` | No | `20` | Max messages to return (`1..100`; `<=0` rejected fail-closed). |
| `offset` | `int` | No | `0` | Non-negative pagination offset. |
| `include_content` | `bool` | No | `false` | When `true`, includes PHI-redacted content snippets within byte budget. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "channel_id": "ch-adt-001",
  "count": 1,
  "truncated": false,
  "messages": [
    {
      "message_id": 48102,
      "received_date": "2026-12-10T09:14:22Z",
      "processed": true,
      "statuses": ["ERROR"]
    }
  ]
}
```

---

## `search_error_messages`

**Purpose:** Convenience wrapper around `list_messages` pre-filtered to `statuses=["ERROR"]` with mandatory PHI redaction.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Target channel UUID. |
| `limit` | `int` | No | `20` | Max error messages (`1..100`). |
| `since` | `str \| null` | No | `null` | Start time (`"today"`, `"yesterday"`, ISO-8601). |
| `until` | `str \| null` | No | `null` | End time (ISO-8601). |
| `include_content` | `bool` | No | `false` | Include redacted error/message content snippets. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "channel_id": "ch-adt-001",
  "count": 2,
  "messages": [
    { "message_id": 48102, "statuses": ["ERROR"], "error_summary": "JavaScript transformer error at line 14" }
  ]
}
```

---

## `get_message_trace`

**Purpose:** Retrieve the full connector-by-connector trace for a single message (`RAW`, `TRANSFORMED`, `ENCODED`, `SENT`, `RESPONSE`, `PROCESSING_ERROR`) with mandatory HL7v2, NHS Modulus-11, FHIR, XML, JSON, and secret redaction.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `channel_id` | `str` | Yes | - | Target channel UUID. |
| `message_id` | `int` | Yes | - | Numeric Mirth message ID. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "messageId": 48102,
  "channelId": "ch-adt-001",
  "connectorMessages": [
    {
      "metaDataId": 0,
      "connectorName": "Source",
      "status": "TRANSFORMED",
      "raw": "MSH|^~\\&|EHR|FAC|MIRTH|DEST|20261210091422||ADT^A01|CTRL1|P|2.5\rPID|1||[REDACTED_NHS]||[REDACTED_NAME]||[REDACTED_DOB]"
    },
    {
      "metaDataId": 1,
      "connectorName": "HTTPS FHIR Sender",
      "status": "ERROR",
      "processingError": "SocketTimeoutException: connect timed out"
    }
  ]
}
```

---

## `synthesize_test_message`

**Purpose:** Generate a guaranteed PHI-free synthetic HL7v2 or FHIR test payload with a Modulus-11 valid `999`-range test NHS number. Always pre-redacts any `redacted_message` input through `Redactor` first so raw PHI can never pass through, preserves Z-segments and field structure, and optionally saves the fixture under `workspace/tests/` (disabled on `PROD`).

- **Policy:** `DEV`, `TEST`, `PROD` (`save_filename` refused on `PROD`) · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `redacted_message` | `str \| null` | No | `null` | Optional redacted HL7v2/FHIR/XML/JSON message whose structure should be preserved. |
| `template_type` | `str` | No | `"hl7_adt_a01"` | Built-in template when `redacted_message` is omitted: `hl7_adt_a01`, `hl7_adt_a08`, `hl7_oru_r01`, `hl7_orm_o01`, `fhir_patient`, `fhir_observation`. |
| `save_filename` | `str \| null` | No | `null` | Optional simple filename to save under `workspace/tests/` (DEV/TEST only; path traversal refused). |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "source": "from_redacted_hl7",
  "format": "hl7v2",
  "synthetic_nhs_number": "9991000018",
  "control_id": "SYN20261210224800A1B2",
  "payload": "MSH|^~\\&|EHR|FAC|MIRTH|DEST|20261210224800||ADT^A01|SYN20261210224800A1B2|P|2.5\rPID|1||9991000018^^^NHS^NH||TEST^SYNTHETIC^J^^MR||19800115|U\r",
  "saved_path": "/home/operator/.mirthcraft/workspaces/oielab-dev/tests/syn_adt.hl7"
}
```

---

## `search_server_events`

**Purpose:** Query Mirth/OIE Server Audit Events (logins, channel deploys, config changes, errors) with secret/PHI scrubbing.

- **Policy:** `DEV`, `TEST`, `PROD` · **Capability:** `read`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `limit` | `int` | No | `50` | Maximum events to return. |
| `level` | `str \| null` | No | `null` | Filter by level (`INFORMATION`, `WARNING`, `ERROR`). |
| `name` | `str \| null` | No | `null` | Event name substring filter. |
| `outcome` | `str \| null` | No | `null` | `SUCCESS` or `FAILURE`. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "count": 1,
  "events": [
    { "id": 904, "dateTime": "2026-12-10T09:10:00Z", "level": "WARNING", "name": "Deploy channel", "outcome": "SUCCESS" }
  ]
}
```

---

## `search_server_logs`

**Purpose:** Search the Mirth/OIE Server Log (`GET /api/extensions/serverlog`) with mandatory PHI/NHS/secret redaction. On `PROD`, requires the `Logs` capability enabled AND an explicit `channel_id`.

- **Policy:** `DEV`, `TEST`, `PROD` (gated) · **Capability:** `logs`

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `limit` | `int` | No | `50` | Maximum log lines to return. |
| `level` | `str \| null` | No | `null` | Minimum log level (`ERROR`, `WARN`, `INFO`, `DEBUG`). |
| `channel_id` | `str \| null` | No | `null` | Filter log entries to one channel (required on `PROD`). |
| `query` | `str \| null` | No | `null` | Case-insensitive substring filter. |
| `target` | `str \| null` | No | Active default | Server profile key (Hub MCP). |

### Example Output

```json
{
  "ok": true,
  "count": 1,
  "logs": [
    {
      "date": "2026-12-10 09:14:22,104",
      "level": "ERROR",
      "category": "com.mirth.connect.connectors.http.HttpDispatcher",
      "message": "Error connecting to https://fhir.partner.test/r4: connect timed out"
    }
  ]
}
```
