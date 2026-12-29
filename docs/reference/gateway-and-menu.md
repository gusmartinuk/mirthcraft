# 1. Gateway & Workflow Menu

Tools for discovering active Mirth/OIE targets and launching guided workflows from any AI client.

---

## `list_targets`

**Purpose:** List all currently enabled Mirth/OIE server profiles in the Control Center Hub together with their policy (`DEV`, `TEST`, `PROD`) and live capability flags. Never returns URLs, usernames, or passwords.

- **Policy:** All (available even while vault is locked, returning `vault_locked: true` with the unlock URL)
- **Capability:** Always allowed

### Parameters

None.

### Example Output

```json
{
  "ok": true,
  "vault_locked": false,
  "pinned_target": null,
  "count": 2,
  "targets": [
    {
      "key": "oielab-dev",
      "display_name": "OIE 4.7 Lab",
      "policy": "DEV",
      "capabilities": {
        "read": true,
        "write": true,
        "deploy": true,
        "test": true,
        "logs": true
      },
      "workspace": "/home/operator/.mirthcraft/workspaces/oielab-dev"
    },
    {
      "key": "hospital-prod",
      "display_name": "Hospital PROD",
      "policy": "PROD",
      "capabilities": {
        "read": true,
        "write": false,
        "deploy": false,
        "test": false,
        "logs": true
      },
      "workspace": "/home/operator/.mirthcraft/workspaces/hospital-prod"
    }
  ]
}
```

---

## `mirthcraft_menu`

**Purpose:** Interactive Lotus 1-2-3 / T-code workflow menu. Call with no arguments to display the grouped menu of 21 built-in workflows (`1A`..`4G`) plus any user custom prompts (`5A`..). Pass a short code (e.g. `"1B"`, `"1G"`, `"4F"`, `"4G"`) or workflow slug to receive guided interview questions, tool sequence, and prompt template.

- **Policy:** All (read-only)
- **Capability:** Always allowed

### Parameters

| Name | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `code` | `str \| null` | No | `null` | Short code (e.g. `"1B"`, `"1E"`, `"1G"`, `"2D"`, `"4E"`, `"4F"`, `"4G"`) or workflow ID (e.g. `"mirth-connection-map"`). Omit to list all groups. |

### Example Chat Prompts

- `"Show me the MirthCraft menu"`
- `"Run workflow 1B"`

### Example Output (`code="1F"`)

```json
{
  "ok": true,
  "workflow": {
    "id": "mirth-impact-analysis",
    "code": "1F",
    "group": "1. Discovery & Inventory",
    "title": "Impact & Blast-Radius Analysis",
    "tools": ["analyze_impact"],
    "questions": [
      "Which server profile?",
      "What are you changing? 1) Channel  2) Code Template function  3) ConfigMap key  4) globalMap key"
    ]
  },
  "instructions": "Ask the user any unanswered questions from `workflow.questions` concisely (numbered choices when possible), then execute `workflow.tools` following `workflow.prompt_template`."
}
```
