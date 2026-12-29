"""Unified Workflow & Customizable Prompt Catalog (MC-149: Menu A + Prompts B + UI C)."""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_CODE_RE = re.compile(r"^[A-Z0-9]{1,8}$")


class WorkflowField(BaseModel):
    name: str
    label: str
    kind: Literal["text", "select", "server", "checkbox"] = "text"
    options: list[str] = Field(default_factory=list)
    default: str = ""
    placeholder: str = ""
    required: bool = False


class WorkflowDefinition(BaseModel):
    id: str
    code: str
    group: str
    title: str
    description: str
    tools: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    fields: list[WorkflowField] = Field(default_factory=list)
    prompt_template: str
    builtin: bool = True
    customized: bool = False


def _builtin_workflows() -> list[WorkflowDefinition]:
    return [
        WorkflowDefinition(
            id="mirth-server-health",
            code="1A",
            group="1. Discovery & Inventory",
            title="Server Health & Channel Summary",
            description=(
                "Check engine version, uptime, active channels, and any API/summary errors."
            ),
            tools=["list_targets", "get_server_info", "list_channels"],
            questions=[
                "Which server profile should I inspect (or all enabled targets)?",
                "Do you want only failing/stopped channels or the full summary?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="focus",
                    label="Focus",
                    kind="select",
                    options=["All channels summary", "Only STOPPED / UNDEPLOYED", "Error counts"],
                    default="All channels summary",
                ),
            ],
            prompt_template=(
                "Check Mirth/OIE server health on target '{target}' using get_server_info and "
                "list_channels. Focus: {focus}. Report engine version, channel counts, any "
                "channel_summary warnings, and highlight stopped or erroring channels."
            ),
        ),
        WorkflowDefinition(
            id="mirth-connection-map",
            code="1B",
            group="1. Discovery & Inventory",
            title="Connection, Port, FTP, DB & Disk Map",
            description=(
                "Filterable map of TCP/MLLP, HTTP, FTP/SFTP/FTPS, SMB/Disk, JDBC, JMS, SMTP, "
                "and DICOM endpoints with safe ConfigMap resolution."
            ),
            tools=["get_connection_map"],
            questions=[
                "Which server profile?",
                (
                    "Which category? 1) FTP/SFTP/FTPS  2) TCP/HTTP Listeners  "
                    "3) Database/SQL  4) Disk/SMB Shares  5) All"
                ),
                "Filter by role (source / destination / all) or enabled-only?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="category",
                    label="Category",
                    kind="select",
                    options=[
                        "all",
                        "file",
                        "tcp,http",
                        "database",
                        "ws",
                        "jms",
                        "smtp",
                        "dicom",
                        "channel",
                    ],
                    default="all",
                ),
                WorkflowField(
                    name="scheme",
                    label="Scheme (optional)",
                    kind="select",
                    options=[
                        "",
                        "FTP,SFTP,FTPS",
                        "FILE,SMB",
                        "MLLP,TCP",
                        "HTTP,HTTPS",
                        "JDBC",
                    ],
                    default="",
                ),
                WorkflowField(
                    name="role",
                    label="Role",
                    kind="select",
                    options=["all", "source", "destination"],
                    default="all",
                ),
                WorkflowField(
                    name="enabled_only",
                    label="Enabled channels & connectors only",
                    kind="checkbox",
                    default="false",
                ),
                WorkflowField(
                    name="query",
                    label="Search (IP / port / host / name)",
                    kind="text",
                    placeholder="e.g. 6661 or sftp.partner",
                ),
            ],
            prompt_template=(
                "Run get_connection_map on target '{target}' with category='{category}', "
                "scheme='{scheme}', role='{role}', enabled_only={enabled_only}, query='{query}'. "
                "Present a clean markdown table with channel name, state, role, connector, "
                "scheme, resolved endpoint, and any Configuration Map variables used."
            ),
        ),
        WorkflowDefinition(
            id="mirth-topology",
            code="1C",
            group="1. Discovery & Inventory",
            title="Channel Routing & JS Dependency Graph",
            description=(
                "Map Channel Writer + JavaScript routeMessage/routeMessageByChannelId links, "
                "ConfigMap keys, and code templates."
            ),
            tools=["get_channel_topology", "get_connection_map"],
            questions=[
                "Which server profile?",
                "Map all channels or specific channel IDs/names?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="channel_filter",
                    label="Channel filter (optional)",
                    kind="text",
                    placeholder="Leave blank for all channels",
                ),
            ],
            prompt_template=(
                "Build the channel dependency graph on target '{target}' "
                "(filter: '{channel_filter}') "
                "using get_channel_topology and get_connection_map. Include both Channel Writer "
                "destinations and JS routeMessage/routeMessageByChannelId calls (including "
                "ConfigMap-resolved targets), and summarize as a Mermaid flowchart + table."
            ),
        ),
        WorkflowDefinition(
            id="mirth-config-templates",
            code="1D",
            group="1. Discovery & Inventory",
            title="ConfigMap Keys & Code Template Inventory",
            description=(
                "Inspect masked Configuration Map keys and all Code Template libraries/functions."
            ),
            tools=["get_config_map_keys", "list_code_templates"],
            questions=[
                "Which server profile should I inspect?",
                "Are you looking for a specific key or library name?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="filter_text",
                    label="Filter keyword (optional)",
                    kind="text",
                    placeholder="e.g. sftp, nhs, formatDate",
                ),
            ],
            prompt_template=(
                "Inspect Configuration Map keys (get_config_map_keys) and Code Template libraries "
                "(list_code_templates) on target '{target}' (filter: '{filter_text}'). Present a "
                "grouped table of keys (masked status) and libraries/functions."
            ),
        ),
        WorkflowDefinition(
            id="mirth-channel-docs",
            code="1E",
            group="1. Discovery & Inventory",
            title="Generate Channel / Integration Documentation",
            description=(
                "Produce a complete Markdown technical spec & runbook (endpoints, ConfigMap vars, "
                "Mermaid flow, transformers, error handling)."
            ),
            tools=[
                "list_channels",
                "get_connection_map",
                "get_channel_topology",
                "pull_channels",
            ],
            questions=[
                "Which server profile and channel name/ID (or 'all' for a server overview)?",
                (
                    "Target audience: 1) Technical Runbook  2) Architecture Handover  "
                    "3) Audit Summary?"
                ),
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="channel",
                    label="Channel name/ID (or 'all')",
                    kind="text",
                    placeholder="e.g. ADT Inbound",
                    required=True,
                ),
                WorkflowField(
                    name="doc_style",
                    label="Document style",
                    kind="select",
                    options=["Technical Runbook", "Architecture Handover", "Audit Summary"],
                    default="Technical Runbook",
                ),
            ],
            prompt_template=(
                "Generate a '{doc_style}' Markdown document for channel '{channel}' on target "
                "'{target}'. Use get_connection_map, get_channel_topology, and pull_channels "
                "(read-only) to document: purpose, source/destination connectors & resolved "
                "non-secret ConfigMap variables, Mermaid data-flow diagram, filter/transformer "
                "logic summary, code template dependencies, and operational troubleshooting notes. "
                "Never include secrets or PHI."
            ),
        ),
        WorkflowDefinition(
            id="mirth-impact-analysis",
            code="1F",
            group="1. Discovery & Inventory",
            title="Impact & Blast-Radius Analysis",
            description=(
                "Find every channel affected before changing a Code Template, ConfigMap key, "
                "globalMap key, or upstream channel."
            ),
            tools=["analyze_impact"],
            questions=[
                "Which server profile?",
                (
                    "What are you changing? 1) Channel  2) Code Template function  "
                    "3) ConfigMap key  4) globalMap key"
                ),
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="channel_id",
                    label="Channel ID or name (optional)",
                    kind="text",
                    placeholder="e.g. ADT Inbound",
                ),
                WorkflowField(
                    name="code_template",
                    label="Code Template function (optional)",
                    kind="text",
                    placeholder="e.g. formatNhsNumber",
                ),
                WorkflowField(
                    name="config_map_key",
                    label="ConfigMap key (optional)",
                    kind="text",
                    placeholder="e.g. sftp.archive.host",
                ),
                WorkflowField(
                    name="global_map_key",
                    label="globalMap key (optional)",
                    kind="text",
                    placeholder="e.g. authToken",
                ),
            ],
            prompt_template=(
                "Run analyze_impact on target '{target}' (channel_id='{channel_id}', "
                "code_template='{code_template}', config_map_key='{config_map_key}', "
                "global_map_key='{global_map_key}'). Summarize direct and transitive affected "
                "channels, writers vs readers (for globalMap), and highlight PROD/STARTED risks."
            ),
        ),
        WorkflowDefinition(
            id="mirth-debug-errors",
            code="2A",
            group="2. Diagnostics & Logs",
            title="Deep Channel Error & Root-Cause Triage",
            description=(
                "Full step-by-step error triage: stats, failing messages, redacted traces, "
                "Server Logs, and Server Events -> root cause & safe fix."
            ),
            tools=[
                "get_channel_stats",
                "search_error_messages",
                "get_message_trace",
                "search_server_logs",
                "search_server_events",
            ],
            questions=[
                "Which server profile and channel name/ID?",
                "What time window (e.g. today, yesterday, last 7 days)?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="channel",
                    label="Channel name or ID",
                    kind="text",
                    placeholder="e.g. ADT Inbound",
                    required=True,
                ),
                WorkflowField(
                    name="window",
                    label="Time window",
                    kind="select",
                    options=["today", "yesterday", "last 7 days"],
                    default="today",
                ),
            ],
            prompt_template=(
                "Run a deep error triage on target '{target}' for channel '{channel}' "
                "(window: {window}): 1) get_channel_stats, 2) search_error_messages, "
                "3) get_message_trace on the top 1-3 distinct error patterns (redacted), "
                "4) search_server_logs & search_server_events around the failure timestamp. "
                "Report: error frequency, exact failing connector/step, root cause, and a safe "
                "remediation plan."
            ),
        ),
        WorkflowDefinition(
            id="mirth-message-search",
            code="2B",
            group="2. Diagnostics & Logs",
            title="Message Search, Counts & Redacted Trace",
            description=(
                "Count and list messages by status/date window and inspect redacted "
                "connector traces."
            ),
            tools=["count_messages", "list_messages", "get_message_trace"],
            questions=[
                "Which server profile and channel name/ID?",
                "Which status (ERROR, QUEUED, SENT, FILTERED, ALL) and time window?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="channel",
                    label="Channel name or ID",
                    kind="text",
                    required=True,
                ),
                WorkflowField(
                    name="status",
                    label="Status",
                    kind="select",
                    options=["ERROR", "QUEUED", "SENT", "FILTERED", "ALL"],
                    default="ERROR",
                ),
                WorkflowField(
                    name="window",
                    label="Time window",
                    kind="select",
                    options=["today", "yesterday", "last 7 days"],
                    default="today",
                ),
            ],
            prompt_template=(
                "Query messages for channel '{channel}' on target '{target}' with status={status} "
                "and window='{window}' using count_messages and list_messages. If relevant, run "
                "get_message_trace on sample message IDs (strictly redacted) and summarize."
            ),
        ),
        WorkflowDefinition(
            id="mirth-server-logs-events",
            code="2C",
            group="2. Diagnostics & Logs",
            title="Server Logs & Audit Events Scan",
            description=(
                "Search Mirth/OIE Server Logs (exceptions, timeouts, TLS) and Server Audit Events."
            ),
            tools=["search_server_logs", "search_server_events"],
            questions=[
                "Which server profile?",
                "Filter by log level (ERROR/WARN), keyword, or channel ID?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="level",
                    label="Log level",
                    kind="select",
                    options=["ERROR", "WARN", "INFO"],
                    default="ERROR",
                ),
                WorkflowField(
                    name="keyword",
                    label="Keyword (optional)",
                    kind="text",
                    placeholder="e.g. Timeout, SSL, OutOfMemory",
                ),
            ],
            prompt_template=(
                "Search Server Logs (level={level}, query='{keyword}') and recent Server Events "
                "on target '{target}' using search_server_logs and search_server_events. Group "
                "recurring errors, highlight timestamps, and flag any operational risks."
            ),
        ),
        WorkflowDefinition(
            id="mirth-synthetic-replay",
            code="2D",
            group="2. Diagnostics & Logs",
            title="Synthetic HL7/FHIR Test & DEV Sandbox Replay",
            description=(
                "Generate a PHI-free, Mod-11 valid synthetic test payload (from a redacted PROD "
                "trace or template) and replay it on DEV."
            ),
            tools=["get_message_trace", "synthesize_test_message", "run_test_scenario"],
            questions=[
                "Generate from a redacted PROD/TEST message or from a built-in template?",
                "Which DEV target and host/port should we replay the synthetic payload against?",
            ],
            fields=[
                WorkflowField(name="target", label="DEV Server", kind="server", default=""),
                WorkflowField(
                    name="template_type",
                    label="Template (if not from redacted trace)",
                    kind="select",
                    options=[
                        "hl7_adt_a01",
                        "hl7_adt_a08",
                        "hl7_oru_r01",
                        "hl7_orm_o01",
                        "fhir_patient",
                        "fhir_observation",
                    ],
                    default="hl7_adt_a01",
                ),
                WorkflowField(
                    name="save_filename",
                    label="Save fixture name (optional)",
                    kind="text",
                    placeholder="e.g. syn_adt_a01.hl7",
                ),
            ],
            prompt_template=(
                "Use synthesize_test_message on target '{target}' "
                "(template_type='{template_type}', "
                "save_filename='{save_filename}') to produce a PHI-free synthetic payload with a "
                "Modulus-11 valid 999-range test NHS number. Show the generated payload and offer "
                "to replay it on DEV via run_test_scenario."
            ),
        ),
        WorkflowDefinition(
            id="mirth-compare-channels",
            code="3A",
            group="3. Comparison & History",
            title="Compare Two Channels (Live or Cross-Server)",
            description=(
                "Compare two live channels in RAM (same server or cross-server) with readable "
                "JS/JSON diffs and zero disk pulls."
            ),
            tools=["list_channels", "compare_channels"],
            questions=[
                "Source server + channel name/ID?",
                "Target server + channel name/ID?",
            ],
            fields=[
                WorkflowField(name="source_target", label="Source Server", kind="server"),
                WorkflowField(
                    name="source_channel",
                    label="Source Channel (name or ID)",
                    kind="text",
                    placeholder="e.g. ADT_Inbound",
                    required=True,
                ),
                WorkflowField(name="dest_target", label="Compare Server", kind="server"),
                WorkflowField(
                    name="dest_channel",
                    label="Compare Channel (name or ID)",
                    kind="text",
                    placeholder="Leave blank if same name/ID",
                ),
            ],
            prompt_template=(
                "Compare channel '{source_channel}' on '{source_target}' against "
                "'{dest_channel}' on '{dest_target}' using compare_channels. Summarize added, "
                "removed, and changed JS/JSON files clearly without dumping raw XML."
            ),
        ),
        WorkflowDefinition(
            id="mirth-revision-history",
            code="3B",
            group="3. Comparison & History",
            title="Inspect Revision History & Rollback Preview",
            description="List captured channel revisions and show readable JS/JSON diffs.",
            tools=["list_channel_revisions", "diff_channel_revisions"],
            questions=[
                "Which server profile and channel ID?",
                "Which two revisions should I diff (or latest vs previous)?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server"),
                WorkflowField(
                    name="channel",
                    label="Channel name or ID",
                    kind="text",
                    required=True,
                ),
            ],
            prompt_template=(
                "List captured revisions for channel '{channel}' on '{target}' via "
                "list_channel_revisions, then run diff_channel_revisions between the two most "
                "recent revisions and explain what changed."
            ),
        ),
        WorkflowDefinition(
            id="mirth-release-check",
            code="3C",
            group="3. Comparison & History",
            title="DEV vs PROD Release Readiness",
            description="Offline DEV-vs-PROD tree diff, lint check, and change summary.",
            tools=["prepare_prod_release", "validate_workspace", "get_config_map_keys"],
            questions=[
                "Which DEV and PROD profiles/trees should be compared?",
            ],
            fields=[
                WorkflowField(name="dev_target", label="DEV Server", kind="server"),
                WorkflowField(name="prod_target", label="PROD Server", kind="server"),
            ],
            prompt_template=(
                "Prepare a DEV ('{dev_target}') vs PROD ('{prod_target}') release review using "
                "prepare_prod_release and validate_workspace. List changed channels, ConfigMap "
                "key dependencies, lint findings, and a clean go/no-go checklist."
            ),
        ),
        WorkflowDefinition(
            id="mirth-safe-change",
            code="4A",
            group="4. Authoring & Migration",
            title="Safe Channel Change Loop (DEV)",
            description=(
                "Pull -> edit JS -> lint -> diff -> dry-run push -> apply -> verify read-back."
            ),
            tools=[
                "pull_channels",
                "validate_workspace",
                "diff_channel",
                "push_channel",
                "deploy_channels",
            ],
            questions=[
                "Which DEV server and channel should we modify?",
                "What exact behavior change is needed?",
            ],
            fields=[
                WorkflowField(name="target", label="DEV Server", kind="server"),
                WorkflowField(
                    name="channel",
                    label="Channel name or ID",
                    kind="text",
                    required=True,
                ),
                WorkflowField(
                    name="change_goal",
                    label="Requested change",
                    kind="text",
                    placeholder="e.g. Trim whitespace on PID-5 and log ACK code",
                    required=True,
                ),
            ],
            prompt_template=(
                "On DEV target '{target}', follow the safe change loop for channel '{channel}': "
                "1) pull_channels, 2) apply change: {change_goal}, 3) validate_workspace, "
                "4) diff_channel, 5) push_channel with dry_run=true and show me the diff before "
                "applying."
            ),
        ),
        WorkflowDefinition(
            id="mirth-migrate-channel",
            code="4B",
            group="4. Authoring & Migration",
            title="Cross-Server Channel Migration (Copy & Test)",
            description=(
                "Copy a channel from one server to another (e.g. Mirth 4.5 -> OIE 4.7), remap "
                "ports/endpoints, dry-run push, deploy, and test."
            ),
            tools=[
                "pull_channels",
                "scaffold_channel",
                "validate_workspace",
                "push_channel",
                "deploy_channels",
                "run_test_scenario",
            ],
            questions=[
                "Source server + channel name/ID?",
                "Destination DEV server + new channel name (if different)?",
                "Any ports, hosts, or ConfigMap keys to remap on the target?",
            ],
            fields=[
                WorkflowField(name="source_target", label="Source Server", kind="server"),
                WorkflowField(
                    name="source_channel",
                    label="Source Channel (name or ID)",
                    kind="text",
                    required=True,
                ),
                WorkflowField(name="dest_target", label="Destination DEV Server", kind="server"),
                WorkflowField(
                    name="new_name",
                    label="New Channel Name (optional)",
                    kind="text",
                    placeholder="e.g. ADT_Inbound_Migrated",
                ),
                WorkflowField(
                    name="remap_notes",
                    label="Port / endpoint remaps",
                    kind="text",
                    placeholder="e.g. Change MLLP port 6661 -> 16661",
                ),
            ],
            prompt_template=(
                "Migrate channel '{source_channel}' from '{source_target}' to '{dest_target}' "
                "(new name: '{new_name}', remaps: '{remap_notes}'). Pull from source, check "
                "version compatibility, scaffold on destination, validate_workspace, run "
                "push_channel dry_run=true first, and ask before applying."
            ),
        ),
        WorkflowDefinition(
            id="mirth-backup-export",
            code="4C",
            group="4. Authoring & Migration",
            title="Timestamped Backup Export",
            description="Export channel XMLs, code template libraries, and global scripts.",
            tools=["export_backup"],
            questions=[
                "Which server profile should be backed up?",
                "Include code templates and global scripts?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server"),
                WorkflowField(
                    name="include_all",
                    label="Include code templates & global scripts",
                    kind="checkbox",
                    default="true",
                ),
            ],
            prompt_template=(
                "Run export_backup on target '{target}' (include_code_templates={include_all}, "
                "include_global_scripts={include_all}) and report the backup path and file counts."
            ),
        ),
        WorkflowDefinition(
            id="mirth-channel-control",
            code="4D",
            group="4. Authoring & Migration",
            title="Deploy & Start / Stop / Pause Channel (DEV)",
            description=(
                "Dry-run-first channel deploy/undeploy or start/stop/pause/resume/halt on DEV."
            ),
            tools=["list_channels", "deploy_channels", "control_channel"],
            questions=[
                "Which DEV server and channel name/ID?",
                "Which action (deploy, undeploy, start, stop, pause, resume)?",
            ],
            fields=[
                WorkflowField(name="target", label="DEV Server", kind="server"),
                WorkflowField(
                    name="channel",
                    label="Channel name or ID",
                    kind="text",
                    required=True,
                ),
                WorkflowField(
                    name="action",
                    label="Action",
                    kind="select",
                    options=["deploy", "undeploy", "start", "stop", "pause", "resume"],
                    default="deploy",
                ),
            ],
            prompt_template=(
                "On DEV target '{target}', check current state of channel '{channel}' via "
                "list_channels, then run {action} with dry_run=true first (deploy_channels or "
                "control_channel) and ask for my confirmation before applying."
            ),
        ),
        WorkflowDefinition(
            id="mirth-upgrade-audit",
            code="4E",
            group="4. Authoring & Migration",
            title="Java 17 / OIE 4.7 Upgrade & Migration Audit",
            description=(
                "Pull channels and run validate_workspace(profile='java17_migration') to catch "
                "removed JAXB, sun.*, jTDS, Commons Lang 2, and Rhino traps."
            ),
            tools=["pull_channels", "pull_code_templates", "validate_workspace"],
            questions=[
                "Which server profile should I audit for Java 17 / OIE 4.7 readiness?",
                "Audit all channels or specific channel IDs?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="scope",
                    label="Scope",
                    kind="select",
                    options=["All channels + code templates", "Specific channel IDs"],
                    default="All channels + code templates",
                ),
            ],
            prompt_template=(
                "Audit target '{target}' ({scope}) for Mirth 4.x / OIE 4.7 / Java 17 readiness: "
                "1) pull_channels & pull_code_templates, 2) run "
                "validate_workspace(profile='java17_migration'), 3) group findings by severity "
                "(javax.xml.bind, sun.*, jTDS, Commons Lang 2, importPackage) with exact file "
                "paths, line numbers, and replacement snippets."
            ),
        ),
        WorkflowDefinition(
            id="mirth-search-workspace",
            code="1G",
            group="1. Discovery & Inventory",
            title="Search Channels, SSL, Connectors & Scripts",
            description=(
                "Secret-scrubbed full-text or regex search across channels, SSL config, "
                "connectors, scripts, code templates, global scripts, and masked ConfigMap."
            ),
            tools=["search_workspace"],
            questions=[
                "Which server profile (or targets=['*'] across enabled servers)?",
                "What text or regex should I search for (cert alias, host, URL, ${ConfigMap})?",
                "Should I restrict to specific scopes (ssl, connectors, scripts) or state=STARTED?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="query",
                    label="Query / Regex",
                    kind="text",
                    placeholder="e.g. TLSv1.1 or my-cert-alias",
                    required=True,
                ),
                WorkflowField(
                    name="scopes",
                    label="Scopes",
                    kind="select",
                    options=["all", "ssl", "connectors", "scripts", "code_templates", "config_map"],
                    default="all",
                ),
            ],
            prompt_template=(
                "Search target '{target}' using search_workspace(query='{query}', "
                "scopes='{scopes}'). Summarize matching channels, connector names, "
                "enabled status, and scrubbed snippets without reading raw workspace files."
            ),
        ),
        WorkflowDefinition(
            id="mirth-ssl-cert-audit",
            code="4F",
            group="4. Authoring & Migration",
            title="SSL Certificate Matrix & TLS Posture Audit",
            description=(
                "Classify certificates as CRITICAL/DORMANT/ORPHAN and flag weak TLS protocols, "
                "trustAllCertificates, allowExpiredCertificates, disabled hostname verification, "
                "and hardcoded secrets."
            ),
            tools=["audit_certificates", "audit_ssl_posture"],
            questions=[
                "Which server profile (or multi-target list like ['dev','prod'])?",
                "Filter by specific certificate aliases or expiring_within_days?",
                "Include hardcoded secret checks in connector XML and JS scripts?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="alias_filter",
                    label="Alias filter (optional)",
                    kind="text",
                    placeholder="comma-separated substrings",
                ),
                WorkflowField(
                    name="expiring_within_days",
                    label="Expiring within days",
                    kind="text",
                    default="30",
                ),
            ],
            prompt_template=(
                "Run audit_certificates(alias_filter='{alias_filter}', "
                "expiring_within_days={expiring_within_days}) and audit_ssl_posture("
                "expiring_within_days={expiring_within_days}) on target '{target}'. "
                "Present CRITICAL vs DORMANT vs ORPHAN certs (local vs trusted) and "
                "rank TLS/secret posture findings by severity."
            ),
        ),
        WorkflowDefinition(
            id="mirth-cert-rotation",
            code="4G",
            group="4. Authoring & Migration",
            title="Bulk SSL Certificate Rotation (Dry-Run + Rollback)",
            description=(
                "Preview XML diffs with plan_certificate_rotation on any environment, then "
                "apply on DEV with pre/post snapshots and single-command batch rollback."
            ),
            tools=["plan_certificate_rotation", "apply_certificate_rotation", "deploy_channels"],
            questions=[
                "Which server profile?",
                "What are the old_alias and new_alias values?",
                "Rotate local certificates, trusted certificates, or both?",
            ],
            fields=[
                WorkflowField(name="target", label="Server", kind="server", default=""),
                WorkflowField(
                    name="old_alias",
                    label="Old alias",
                    kind="text",
                    placeholder="old-cert-2025",
                    required=True,
                ),
                WorkflowField(
                    name="new_alias",
                    label="New alias",
                    kind="text",
                    placeholder="new-cert-2026",
                    required=True,
                ),
                WorkflowField(
                    name="usage_type",
                    label="Usage type",
                    kind="select",
                    options=["both", "local", "trusted"],
                    default="both",
                ),
            ],
            prompt_template=(
                "Plan certificate rotation on target '{target}' using "
                "plan_certificate_rotation(old_alias='{old_alias}', new_alias='{new_alias}', "
                "usage_type='{usage_type}'). Review blast radius and XML diffs first; only "
                "if target is DEV and I confirm, run apply_certificate_rotation with "
                "dry_run=false and record the rollback batch_id."
            ),
        ),
    ]


class WorkflowStore:
    """Manage built-in workflows + user custom/override prompts in ~/.mirthcraft/workflows.json."""

    def __init__(self, home_dir: Path) -> None:
        self.home_dir = home_dir
        self.path = home_dir / "workflows.json"
        self._builtins: dict[str, WorkflowDefinition] = {
            w.id: w for w in _builtin_workflows()
        }

    def _load_custom(self) -> dict[str, dict[str, Any]]:
        if not self.path.is_file():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        items = raw.get("workflows")
        if not isinstance(items, dict):
            return {}
        return {str(k): v for k, v in items.items() if isinstance(v, dict)}

    def _save_custom(self, data: dict[str, dict[str, Any]]) -> None:
        self.home_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"version": 1, "workflows": data}, indent=2, sort_keys=True) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix="workflows-", suffix=".tmp", dir=str(self.home_dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            if os.name == "posix":
                os.chmod(tmp_name, 0o600)
            os.replace(tmp_name, self.path)
        finally:
            if os.path.exists(tmp_name):
                with contextlib.suppress(OSError):
                    os.unlink(tmp_name)

    def list_all(self) -> list[WorkflowDefinition]:
        custom = self._load_custom()
        out: list[WorkflowDefinition] = []
        for wid, base in self._builtins.items():
            if wid in custom:
                merged = base.model_dump()
                merged.update(custom[wid])
                merged["id"] = wid
                merged["builtin"] = True
                merged["customized"] = True
                out.append(WorkflowDefinition.model_validate(merged))
            else:
                out.append(base)
        for wid, raw in sorted(custom.items()):
            if wid in self._builtins:
                continue
            item = dict(raw)
            item["id"] = wid
            item["builtin"] = False
            item["customized"] = True
            out.append(WorkflowDefinition.model_validate(item))
        out.sort(key=lambda w: (w.code, w.id))
        return out

    def get(self, code_or_id: str) -> WorkflowDefinition | None:
        needle = code_or_id.strip().lower()
        for wf in self.list_all():
            if wf.id.lower() == needle or wf.code.lower() == needle:
                return wf
        return None

    def upsert(self, payload: dict[str, Any]) -> WorkflowDefinition:
        wid = str(payload.get("id") or "").strip().lower()
        code = str(payload.get("code") or "").strip().upper()
        title = str(payload.get("title") or "").strip()
        prompt_template = str(payload.get("prompt_template") or "").strip()
        if not _ID_RE.match(wid):
            raise ValueError("Invalid workflow id (use 2-64 lowercase letters, digits, '-' or '_')")
        if not _CODE_RE.match(code):
            raise ValueError("Invalid workflow code (use 1-8 uppercase letters/digits, e.g. 5A)")
        if not title:
            raise ValueError("Workflow title is required")
        if not prompt_template:
            raise ValueError("Workflow prompt_template is required")

        # Prevent duplicate codes across different workflow IDs
        for existing in self.list_all():
            if existing.code == code and existing.id != wid:
                raise ValueError(f"Code {code!r} is already used by workflow {existing.id!r}")

        fields_raw = payload.get("fields") or []
        fields = [WorkflowField.model_validate(f) for f in fields_raw]
        tools = [str(t).strip() for t in (payload.get("tools") or []) if str(t).strip()]
        questions = [str(q).strip() for q in (payload.get("questions") or []) if str(q).strip()]
        is_builtin = wid in self._builtins
        default_group = "5. Custom" if not is_builtin else self._builtins[wid].group
        group = str(payload.get("group") or default_group).strip()
        description = str(payload.get("description") or "").strip()

        wf = WorkflowDefinition(
            id=wid,
            code=code,
            group=group,
            title=title,
            description=description,
            tools=tools,
            questions=questions,
            fields=fields,
            prompt_template=prompt_template,
            builtin=is_builtin,
            customized=True,
        )
        custom = self._load_custom()
        custom[wid] = wf.model_dump()
        self._save_custom(custom)
        return wf

    def delete_or_reset(self, workflow_id: str) -> dict[str, Any]:
        wid = workflow_id.strip().lower()
        custom = self._load_custom()
        if wid in custom:
            del custom[wid]
            self._save_custom(custom)
            if wid in self._builtins:
                return {"ok": True, "action": "reset", "id": wid}
            return {"ok": True, "action": "deleted", "id": wid}
        if wid in self._builtins:
            return {"ok": True, "action": "already_default", "id": wid}
        raise KeyError(f"Workflow {wid!r} not found")

    def render_prompt(self, code_or_id: str, values: dict[str, Any] | None = None) -> str:
        wf = self.get(code_or_id)
        if wf is None:
            raise KeyError(f"Unknown workflow {code_or_id!r}")
        supplied = values or {}
        ctx: dict[str, str] = {}
        for f in wf.fields:
            raw = supplied.get(f.name, f.default)
            ctx[f.name] = "" if raw is None else str(raw)
        for k, v in supplied.items():
            if k not in ctx:
                ctx[str(k)] = "" if v is None else str(v)

        def _sub(match: re.Match[str]) -> str:
            key = match.group(1)
            return ctx.get(key, match.group(0))

        return re.sub(r"\{([a-zA-Z0-9_]+)\}", _sub, wf.prompt_template)

    def menu_payload(self, code: str | None = None) -> dict[str, Any]:
        """Return the Lotus 1-2-3 / T-code menu tree, or one guided workflow playbook."""
        if code:
            wf = self.get(code)
            if wf is None:
                available = [f"{w.code} ({w.id})" for w in self.list_all()]
                return {
                    "ok": False,
                    "error": f"Unknown workflow code/id: {code!r}",
                    "available": available,
                }
            return {
                "ok": True,
                "workflow": wf.model_dump(),
                "instructions": (
                    "Ask the user any unanswered questions from `workflow.questions` concisely "
                    "(numbered choices when possible), then execute `workflow.tools` following "
                    "`workflow.prompt_template`."
                ),
            }

        grouped: dict[str, list[dict[str, Any]]] = {}
        for wf in self.list_all():
            grouped.setdefault(wf.group, []).append(
                {
                    "code": wf.code,
                    "id": wf.id,
                    "title": wf.title,
                    "description": wf.description,
                    "custom": not wf.builtin or wf.customized,
                }
            )
        return {
            "ok": True,
            "usage": (
                "Reply with a short code (e.g. '1B', '2A', '4B') or call "
                "mirthcraft_menu(code='1B') to launch that guided workflow. "
                "Users can add or edit custom prompts in Control Center -> Prompts & Tasks."
            ),
            "groups": grouped,
        }
