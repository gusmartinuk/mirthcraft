"""Dynamic multi-target MCP Gateway server for the Control Center Hub (MC-141)."""

from __future__ import annotations

import asyncio
import contextvars
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from mirthcraft import __version__
from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile, Settings
from mirthcraft.core import cert_rotation, ssl_audit, workspace_search
from mirthcraft.core import revisions as revisions_core
from mirthcraft.core.audit import AuditLogger
from mirthcraft.core.impact import analyze_impact as run_impact_analysis
from mirthcraft.core.linter import LintProfile
from mirthcraft.core.master_vault import MasterVaultSession, ProfileCapabilities
from mirthcraft.core.mcp_allowlist import install_tool_allowlist
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.synthetic import TemplateType
from mirthcraft.core.synthetic import synthesize_test_message as build_synthetic_message
from mirthcraft.core.workflows import WorkflowStore
from mirthcraft.tools import (
    authoring,
    diagnostics,
    discovery,
    lifecycle,
    release,
    testing,
    workspace,
)
from mirthcraft.tools import messages as messages_tools
from mirthcraft.tools import (
    scaffold as scaffold_tools,
)
from mirthcraft.tools import server_logs as server_logs_tools

T = TypeVar("T")

# ContextVar set by the ASGI router when a request arrives on /mcp/<profile_key>.
PINNED_TARGET_VAR: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "mirthcraft_pinned_target",
    default=None,
)


class ActivityEntry(BaseModel):
    timestamp: str
    target: str
    tool: str
    status: Literal["ok", "blocked", "error"]
    latency_ms: int
    detail: str | None = None


class HubRuntime:
    """Shared runtime state connecting the Control Center UI and live MCP Gateway."""

    def __init__(
        self,
        session: MasterVaultSession,
        *,
        control_center_url: str = "http://127.0.0.1:8765",
        settings: Settings | None = None,
        max_activity: int = 120,
    ) -> None:
        self.session = session
        self.control_center_url = control_center_url
        self.settings = settings or Settings()
        self.defaults = AppDefaults()
        self.redactor = Redactor.from_yaml(self.settings.redaction_rules_path())
        self.audit_dir = self.session.vault.home_dir / "audit"
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.audit = AuditLogger(self.audit_dir, enabled=self.defaults.audit_enabled)
        self.workflows = WorkflowStore(self.session.vault.home_dir)

        self._clients: dict[str, tuple[str, MirthClient]] = {}
        self._client_lock = asyncio.Lock()
        self._activity: deque[ActivityEntry] = deque(maxlen=max_activity)

    def record_activity(
        self,
        *,
        target: str,
        tool: str,
        status: Literal["ok", "blocked", "error"],
        latency_ms: int,
        detail: str | None = None,
    ) -> None:
        self._activity.appendleft(
            ActivityEntry(
                timestamp=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                target=target,
                tool=tool,
                status=status,
                latency_ms=max(0, latency_ms),
                detail=detail[:240] if detail else None,
            )
        )

    def list_activity(self, limit: int = 50) -> list[dict[str, Any]]:
        return [item.model_dump() for item in list(self._activity)[:limit]]

    def clear_activity(self) -> None:
        self._activity.clear()

    async def close_client(self, key: str) -> None:
        async with self._client_lock:
            entry = self._clients.pop(key, None)
            if entry is not None:
                await entry[1].aclose()

    async def close_all_clients(self) -> None:
        async with self._client_lock:
            entries = list(self._clients.values())
            self._clients.clear()
        for _sig, client in entries:
            await client.aclose()

    def resolve_target(
        self,
        requested_target: str | None,
    ) -> tuple[EnvironmentProfile, str, ProfileCapabilities, Path]:
        """Resolve pinned or requested target against live unlocked Master Vault state."""
        if not self.session.is_unlocked():
            raise PermissionError(
                f"MirthCraft Vault is locked. Unlock it at {self.control_center_url}"
            )

        pinned = PINNED_TARGET_VAR.get()
        if pinned is not None:
            if requested_target is not None and requested_target != pinned:
                raise PermissionError(
                    f"This MCP endpoint is pinned to profile {pinned!r}; "
                    f"cannot access {requested_target!r}."
                )
            key = pinned
        elif requested_target:
            key = requested_target
        else:
            active = self.session.active_profile_keys()
            if len(active) == 1:
                key = active[0]
            elif len(active) == 0:
                raise PermissionError(
                    "No servers are currently enabled in MirthCraft Control Center. "
                    f"Toggle a server ON at {self.control_center_url}"
                )
            else:
                raise ValueError(
                    f"Multiple servers are active ({', '.join(active)}). "
                    "Pass target='<profile_key>' or call list_targets first."
                )

        env_prof, password, caps = self.session.get_runtime_profile(key, require_enabled=True)
        ws = Path(env_prof.workspace or (self.session.vault.home_dir / "workspaces" / key))
        ws.mkdir(parents=True, exist_ok=True)
        return env_prof, password, caps, ws

    async def get_client(
        self,
        profile: EnvironmentProfile,
        password: str,
    ) -> MirthClient:
        sig = f"{profile.base_url}|{profile.username}|{profile.policy.value}|{profile.verify_ssl}"
        async with self._client_lock:
            cached = self._clients.get(profile.key)
            if cached is not None and cached[0] == sig:
                return cached[1]
            if cached is not None:
                await cached[1].aclose()
            client = MirthClient(profile, self.defaults, password=password)
            self._clients[profile.key] = (sig, client)
            return client


def create_hub_mcp_server(hub: HubRuntime) -> MCPServer[Any]:
    """Build the unified live-governed MCPServer mounted on /mcp and /mcp/<profile>."""

    @asynccontextmanager
    async def _lifespan(_server: MCPServer[Any]) -> AsyncIterator[dict[str, Any]]:
        try:
            yield {}
        finally:
            await hub.close_all_clients()

    mcp = MCPServer(
        "mirthcraft",
        version=__version__,
        instructions=(
            "MirthCraft Unified Control Center MCP Gateway. Call list_targets to see "
            "currently enabled Mirth/OIE servers and their live permissions. Pass "
            "target='<profile_key>' when multiple servers are enabled."
        ),
        lifespan=_lifespan,
    )

    async def _execute(
        tool_name: str,
        target: str | None,
        params: dict[str, Any],
        handler: Callable[[MirthClient, EnvironmentProfile, Path], Awaitable[T]],
    ) -> T:
        started = time.perf_counter()
        target_label = target or PINNED_TARGET_VAR.get() or "default"
        scrubbed = hub.redactor.scrub_for_audit(params)
        safe_params = scrubbed if isinstance(scrubbed, dict) else {"value": scrubbed}
        try:
            profile, password, caps, ws = hub.resolve_target(target)
            target_label = profile.key
            if not caps.allows_tool(tool_name, profile.policy):
                elapsed = int((time.perf_counter() - started) * 1000)
                msg = (
                    f"Tool {tool_name!r} is disabled for {profile.key!r} "
                    f"(policy={profile.policy.value}). Enable the required permission "
                    f"in MirthCraft Control Center ({hub.control_center_url})."
                )
                hub.record_activity(
                    target=profile.key,
                    tool=tool_name,
                    status="blocked",
                    latency_ms=elapsed,
                    detail=msg,
                )
                hub.audit.log(
                    tool=tool_name,
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="denied",
                    params_summary=safe_params,
                    detail=msg,
                )
                raise PermissionError(msg)

            client = await hub.get_client(profile, password)
            result = await handler(client, profile, ws)
            elapsed = int((time.perf_counter() - started) * 1000)
            hub.record_activity(
                target=profile.key,
                tool=tool_name,
                status="ok",
                latency_ms=elapsed,
            )
            hub.audit.log(
                tool=tool_name,
                environment=profile.key,
                policy=profile.policy.value,
                status="ok",
                params_summary=safe_params,
            )
            return result
        except PermissionError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            if not any(
                a["tool"] == tool_name and a["status"] == "blocked"
                for a in hub.list_activity(1)
            ):
                hub.record_activity(
                    target=target_label,
                    tool=tool_name,
                    status="blocked",
                    latency_ms=elapsed,
                    detail=str(exc),
                )
            raise ToolError(str(exc)) from exc
        except MirthApiError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            msg = exc.format_summary()
            hub.record_activity(
                target=target_label,
                tool=tool_name,
                status="error",
                latency_ms=elapsed,
                detail=msg,
            )
            hub.audit.log(
                tool=tool_name,
                environment=target_label,
                policy="",
                status="error",
                params_summary=safe_params,
                detail=msg,
            )
            raise ToolError(msg) from exc
        except ValueError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            hub.record_activity(
                target=target_label,
                tool=tool_name,
                status="error",
                latency_ms=elapsed,
                detail=str(exc),
            )
            raise ToolError(str(exc)) from exc
        except Exception as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            hub.record_activity(
                target=target_label,
                tool=tool_name,
                status="error",
                latency_ms=elapsed,
                detail=str(exc),
            )
            raise

    async def _execute_multi_target(
        tool_name: str,
        targets: list[str],
        params: dict[str, Any],
        handler: Callable[[MirthClient, EnvironmentProfile, Path], Awaitable[dict[str, Any]]],
    ) -> dict[str, Any]:
        if not hub.session.is_unlocked():
            raise ToolError(
                f"MirthCraft Vault is locked. Unlock it at {hub.control_center_url}"
            )
        pinned = PINNED_TARGET_VAR.get()
        cleaned = [str(t).strip() for t in targets if str(t).strip()]
        if not cleaned:
            raise ToolError("targets list must not be empty.")
        if cleaned == ["*"]:
            resolved_keys = (
                [pinned] if pinned is not None else hub.session.active_profile_keys()
            )
        else:
            resolved_keys = list(dict.fromkeys(cleaned))
        if not resolved_keys:
            raise ToolError(
                "No servers are currently enabled in MirthCraft Control Center. "
                f"Toggle a server ON at {hub.control_center_url}"
            )
        if pinned is not None:
            foreign = [k for k in resolved_keys if k != pinned]
            if foreign:
                raise ToolError(
                    f"This MCP endpoint is pinned to profile {pinned!r}; "
                    f"cannot access {', '.join(foreign)!r}."
                )

        async def _run_one(key: str) -> tuple[str, dict[str, Any] | None, str | None]:
            try:
                res = await _execute(tool_name, key, {**params, "target": key}, handler)
                return key, res, None
            except Exception as exc:  # noqa: BLE001 - isolate unreachable/blocked target
                return key, None, str(exc)

        outcomes = await asyncio.gather(*[_run_one(k) for k in resolved_keys])
        by_target: dict[str, Any] = {}
        errors: dict[str, str] = {}
        succeeded: list[str] = []
        failed: list[str] = []
        for key, res, err in outcomes:
            if err is not None:
                failed.append(key)
                errors[key] = err
            else:
                succeeded.append(key)
                by_target[key] = res

        return {
            "ok": len(succeeded) > 0,
            "multi_target": True,
            "targets_requested": resolved_keys,
            "targets_succeeded": succeeded,
            "targets_failed": failed,
            "by_target": by_target,
            "errors": errors,
        }

    @mcp.tool()
    async def list_targets() -> dict[str, Any]:
        """List currently enabled Mirth/OIE servers and their live permissions (no secrets)."""
        if not hub.session.is_unlocked():
            return {
                "ok": False,
                "vault_locked": True,
                "control_center_url": hub.control_center_url,
                "detail": f"MirthCraft Vault is locked. Unlock it at {hub.control_center_url}",
                "targets": [],
            }
        pinned = PINNED_TARGET_VAR.get()
        items = [
            {
                "key": p["key"],
                "display_name": p["display_name"],
                "policy": p["policy"],
                "capabilities": p["capabilities"],
                "workspace": p["workspace"],
            }
            for p in hub.session.list_profiles_safe()
            if p["enabled"] and (pinned is None or p["key"] == pinned)
        ]
        return {
            "ok": True,
            "vault_locked": False,
            "pinned_target": pinned,
            "count": len(items),
            "targets": items,
        }

    @mcp.tool()
    async def mirthcraft_menu(code: str | None = None) -> dict[str, Any]:
        """Interactive MirthCraft workflow menu (Lotus 1-2-3 / T-code style).

        Call with no arguments to show the grouped menu (1A, 1B, 2A, 3A, 4B, plus
        user custom prompts). Pass a code (e.g. '1B') or workflow id to get the
        guided interview questions, tool sequence, and prompt template.
        """
        return hub.workflows.menu_payload(code)

    @mcp.tool()
    async def get_server_info(target: str | None = None) -> dict[str, Any]:
        """Return Mirth / OIE engine version, server status, and system info."""
        return await _execute(
            "get_server_info",
            target,
            {"target": target},
            lambda c, _p, _w: discovery.get_server_info(c),
        )

    @mcp.tool()
    async def list_channels(
        name_contains: str | None = None,
        state: str | None = None,
        limit: int | None = None,
        offset: int = 0,
        target: str | None = None,
    ) -> list[dict[str, Any]]:
        """List channels with IDs, names, revisions, and live state (optional filters/paging)."""
        return await _execute(
            "list_channels",
            target,
            {
                "name_contains": name_contains,
                "state": state,
                "limit": limit,
                "offset": offset,
                "target": target,
            },
            lambda c, _p, _w: discovery.list_channels(
                c,
                name_contains=name_contains,
                state=state,
                limit=limit,
                offset=offset,
            ),
        )

    @mcp.tool()
    async def get_channel_topology(
        channel_ids: list[str] | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Return channel graph (Channel Writer + JS routing edges, endpoints, config map keys)."""
        return await _execute(
            "get_channel_topology",
            target,
            {"channel_ids": channel_ids, "target": target},
            lambda c, _p, _w: discovery.get_channel_topology(
                c, channel_ids=channel_ids, redactor=hub.redactor
            ),
        )

    @mcp.tool()
    async def get_connection_map(
        role: str | None = None,
        category: str | None = None,
        scheme: str | None = None,
        transport: str | None = None,
        state: str | None = None,
        enabled_only: bool = False,
        uses_config_map: bool | None = None,
        query: str | None = None,
        channel_ids: list[str] | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Build a secret-free, filterable inventory of every connector and JS route.

        Filter by role ('source','destination'), category ('tcp','http','ws','file',
        'database','jms','smtp','dicom','channel','script'), scheme ('FILE','FTP',
        'FTPS','SFTP','SMB','S3','WEBDAV','MLLP','TCP','HTTP','HTTPS','SOAP','JDBC',
        'JMS','JNDI','SMTP','SMTPS','DICOM','VM','JS'), transport substring, channel
        state ('STARTED','STOPPED','UNDEPLOYED'), enabled_only, uses_config_map, or
        free-text query. Non-secret Configuration Map values are resolved safely;
        credentials and usernames are always redacted.
        """
        return await _execute(
            "get_connection_map",
            target,
            {
                "role": role,
                "category": category,
                "scheme": scheme,
                "transport": transport,
                "state": state,
                "enabled_only": enabled_only,
                "uses_config_map": uses_config_map,
                "query": query,
                "channel_ids": channel_ids,
                "target": target,
            },
            lambda c, _p, _w: discovery.get_connection_map(
                c,
                hub.redactor,
                role=role,
                category=category,
                scheme=scheme,
                transport=transport,
                state=state,
                enabled_only=enabled_only,
                uses_config_map=uses_config_map,
                query=query,
                channel_ids=channel_ids,
            ),
        )

    @mcp.tool()
    async def analyze_impact(
        channel_id: str | None = None,
        code_template: str | None = None,
        config_map_key: str | None = None,
        global_map_key: str | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Compute reverse dependency / blast radius for a channel, template, or map key."""
        return await _execute(
            "analyze_impact",
            target,
            {
                "channel_id": channel_id,
                "code_template": code_template,
                "config_map_key": config_map_key,
                "global_map_key": global_map_key,
                "target": target,
            },
            lambda c, _p, _w: run_impact_analysis(
                c,
                hub.redactor,
                channel_id=channel_id,
                code_template=code_template,
                config_map_key=config_map_key,
                global_map_key=global_map_key,
            ),
        )

    @mcp.tool()
    async def synthesize_test_message(
        redacted_message: str | None = None,
        template_type: TemplateType = "hl7_adt_a01",
        save_filename: str | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Generate a PHI-free synthetic HL7v2 or FHIR test message (Mod-11 valid 999 NHS range).

        Provide a redacted PROD/TEST message to preserve exact segment/field structure, or pick
        template_type ('hl7_adt_a01','hl7_adt_a08','hl7_oru_r01','hl7_orm_o01',
        'fhir_patient','fhir_observation'). Optionally save into workspace/tests/<save_filename>.
        """

        async def _syn(_c: MirthClient, p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            return build_synthetic_message(
                redacted_message=redacted_message,
                template_type=template_type,
                workspace=ws if save_filename else None,
                save_filename=save_filename,
                redactor=hub.redactor,
                allow_save=(p.policy != PolicyProfile.PROD),
            )

        return await _execute(
            "synthesize_test_message",
            target,
            {"template_type": template_type, "save_filename": save_filename, "target": target},
            _syn,
        )

    @mcp.tool()
    async def list_code_templates(target: str | None = None) -> list[dict[str, Any]]:
        """List code template libraries and template summaries."""
        return await _execute(
            "list_code_templates",
            target,
            {"target": target},
            lambda c, _p, _w: c.list_code_templates(),
        )

    @mcp.tool()
    async def get_config_map_keys(target: str | None = None) -> dict[str, Any]:
        """Return configuration map keys with secret values masked."""
        return await _execute(
            "get_config_map_keys",
            target,
            {"target": target},
            lambda c, _p, _w: discovery.get_config_map_keys(c, hub.redactor),
        )

    @mcp.tool()
    async def get_channel_stats(
        channel_id: str,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Return lifetime channel statistics (received/sent/error/filtered/queued)."""
        return await _execute(
            "get_channel_stats",
            target,
            {"channel_id": channel_id, "target": target},
            lambda c, _p, _w: diagnostics.get_channel_stats(c, channel_id),
        )

    @mcp.tool()
    async def list_messages(
        channel_id: str,
        limit: int = 20,
        offset: int = 0,
        since: str | None = None,
        until: str | None = None,
        status: list[str] | str | None = None,
        text: str | None = None,
        control_id: str | None = None,
        include_content: bool = False,
        target: str | None = None,
    ) -> dict[str, Any]:
        """List redacted channel messages with fail-closed filters (ADR-0012)."""
        return await _execute(
            "list_messages",
            target,
            {"channel_id": channel_id, "limit": limit, "since": since, "status": status},
            lambda c, p, _w: messages_tools.list_messages(
                c,
                hub.redactor,
                channel_id=channel_id,
                limit=limit,
                offset=offset,
                since=since,
                until=until,
                status=status,
                text=text,
                control_id=control_id,
                include_content=include_content,
                require_since=p.policy == PolicyProfile.PROD,
            ),
        )

    @mcp.tool()
    async def count_messages(
        channel_id: str,
        since: str | None = None,
        until: str | None = None,
        status: list[str] | str | None = None,
        text: str | None = None,
        control_id: str | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Count channel messages with fail-closed filters (ADR-0012)."""
        return await _execute(
            "count_messages",
            target,
            {"channel_id": channel_id, "since": since, "status": status},
            lambda c, p, _w: messages_tools.count_messages(
                c,
                channel_id=channel_id,
                since=since,
                until=until,
                status=status,
                text=text,
                control_id=control_id,
                require_since=p.policy == PolicyProfile.PROD,
            ),
        )

    @mcp.tool()
    async def search_error_messages(
        channel_id: str,
        limit: int = 20,
        since: str | None = None,
        until: str | None = None,
        text: str | None = None,
        control_id: str | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """List redacted ERROR messages for a channel."""
        return await _execute(
            "search_error_messages",
            target,
            {"channel_id": channel_id, "limit": limit, "since": since},
            lambda c, p, _w: diagnostics.search_error_messages(
                c,
                hub.redactor,
                channel_id,
                limit=limit,
                since=since,
                until=until,
                text=text,
                control_id=control_id,
                require_since=p.policy == PolicyProfile.PROD,
            ),
        )

    @mcp.tool()
    async def get_message_trace(
        channel_id: str,
        message_id: str,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Return redacted per-connector message trace."""
        return await _execute(
            "get_message_trace",
            target,
            {"channel_id": channel_id, "message_id": message_id},
            lambda c, _p, _w: diagnostics.get_message_trace(
                c, hub.redactor, channel_id, message_id
            ),
        )

    @mcp.tool()
    async def search_server_events(
        limit: int = 20,
        offset: int = 0,
        target: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search redacted Mirth/OIE Server Events."""
        return await _execute(
            "search_server_events",
            target,
            {"limit": limit, "offset": offset},
            lambda c, _p, _w: diagnostics.search_server_events(
                c,
                hub.redactor,
                limit=limit,
                offset=offset,
            ),
        )

    @mcp.tool()
    async def search_server_logs(
        limit: int = 50,
        level: str | None = None,
        channel_id: str | None = None,
        since_log_id: int | None = None,
        before_log_id: int | None = None,
        include_system: bool = False,
        include_trace: bool = False,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Search redacted Mirth/OIE Server Logs (requires Logs capability ON)."""
        return await _execute(
            "search_server_logs",
            target,
            {"limit": limit, "level": level, "channel_id": channel_id},
            lambda c, p, _w: server_logs_tools.search_server_logs(
                c,
                hub.redactor,
                limit=limit,
                level=level,
                channel_id=channel_id,
                since_log_id=since_log_id,
                before_log_id=before_log_id,
                include_system=include_system,
                include_trace=include_trace,
                require_channel_id=p.policy == PolicyProfile.PROD,
            ),
        )

    @mcp.tool()
    async def pull_channels(
        channel_ids: list[str] | None = None,
        incremental: bool = True,
        verbose: bool = False,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Pull channels into target's isolated workspace (incremental + compact by default)."""
        return await _execute(
            "pull_channels",
            target,
            {
                "channel_ids": channel_ids,
                "incremental": incremental,
                "verbose": verbose,
                "target": target,
            },
            lambda c, _p, ws: workspace.pull_channels(
                c,
                ws,
                channel_ids=channel_ids,
                incremental=incremental,
                verbose=verbose,
            ),
        )

    @mcp.tool()
    async def search_workspace(
        query: str,
        regex: bool = False,
        case_sensitive: bool = False,
        scopes: list[str] | str | None = None,
        state: str | None = None,
        enabled_only: bool = False,
        channel_ids: list[str] | None = None,
        auto_sync: bool = True,
        max_matches: int = 100,
        target: str | None = None,
        targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Secret-scrubbed search across channels, SSL, connectors, scripts, and ConfigMap.

        Supports multi-target parallel sweeps via targets=['dev','prod'] or targets=['*'].
        """
        if target is not None and targets is not None:
            raise ToolError("Pass either target or targets, not both.")
        params: dict[str, Any] = {
            "query": query,
            "regex": regex,
            "scopes": scopes,
            "state": state,
            "enabled_only": enabled_only,
            "channel_ids": channel_ids,
            "auto_sync": auto_sync,
            "max_matches": max_matches,
        }

        def _handler(
            c: MirthClient, _p: EnvironmentProfile, ws: Path
        ) -> Awaitable[dict[str, Any]]:
            return workspace_search.search_workspace(
                ws,
                hub.redactor,
                query,
                client=c,
                regex=regex,
                case_sensitive=case_sensitive,
                scopes=scopes,
                state=state,
                enabled_only=enabled_only,
                channel_ids=channel_ids,
                auto_sync=auto_sync,
                max_matches=max_matches,
            )

        if targets is not None:
            return await _execute_multi_target("search_workspace", targets, params, _handler)
        return await _execute("search_workspace", target, {**params, "target": target}, _handler)

    @mcp.tool()
    async def audit_certificates(
        alias_filter: str | None = None,
        usage_type: Literal["all", "local", "trusted"] = "all",
        blast_radius: str | None = None,
        expiring_within_days: int | None = None,
        known_aliases: list[str] | None = None,
        channel_ids: list[str] | None = None,
        auto_sync: bool = True,
        target: str | None = None,
        targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Map SSL certificate aliases to connectors with CRITICAL/DORMANT/ORPHAN impact.

        Supports multi-target parallel sweeps via targets=['dev','prod'] or targets=['*'].
        """
        if target is not None and targets is not None:
            raise ToolError("Pass either target or targets, not both.")
        params: dict[str, Any] = {
            "alias_filter": alias_filter,
            "usage_type": usage_type,
            "blast_radius": blast_radius,
            "expiring_within_days": expiring_within_days,
            "channel_ids": channel_ids,
            "auto_sync": auto_sync,
        }

        def _handler(
            c: MirthClient, _p: EnvironmentProfile, ws: Path
        ) -> Awaitable[dict[str, Any]]:
            return ssl_audit.audit_certificates(
                c,
                ws,
                alias_filter=alias_filter,
                usage_type=usage_type,
                blast_radius=blast_radius,
                expiring_within_days=expiring_within_days,
                known_aliases=known_aliases,
                channel_ids=channel_ids,
                auto_sync=auto_sync,
            )

        if targets is not None:
            return await _execute_multi_target("audit_certificates", targets, params, _handler)
        return await _execute("audit_certificates", target, {**params, "target": target}, _handler)

    @mcp.tool()
    async def audit_ssl_posture(
        severity: str | None = None,
        include_hardcoded_secrets: bool = True,
        expiring_within_days: int = 30,
        channel_ids: list[str] | None = None,
        auto_sync: bool = True,
        target: str | None = None,
        targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Audit weak TLS protocols/ciphers, trust bypasses, cert expiry, and secret leaks.

        Supports multi-target parallel sweeps via targets=['dev','prod'] or targets=['*'].
        """
        if target is not None and targets is not None:
            raise ToolError("Pass either target or targets, not both.")
        params: dict[str, Any] = {
            "severity": severity,
            "include_hardcoded_secrets": include_hardcoded_secrets,
            "expiring_within_days": expiring_within_days,
            "channel_ids": channel_ids,
            "auto_sync": auto_sync,
        }

        def _handler(
            c: MirthClient, _p: EnvironmentProfile, ws: Path
        ) -> Awaitable[dict[str, Any]]:
            return ssl_audit.audit_ssl_posture(
                c,
                ws,
                hub.redactor,
                severity=severity,
                include_hardcoded_secrets=include_hardcoded_secrets,
                expiring_within_days=expiring_within_days,
                channel_ids=channel_ids,
                auto_sync=auto_sync,
            )

        if targets is not None:
            return await _execute_multi_target("audit_ssl_posture", targets, params, _handler)
        return await _execute("audit_ssl_posture", target, {**params, "target": target}, _handler)

    @mcp.tool()
    async def plan_certificate_rotation(
        old_alias: str,
        new_alias: str,
        usage_type: Literal["both", "local", "trusted"] = "both",
        channel_ids: list[str] | None = None,
        include_dormant: bool = True,
        auto_sync: bool = True,
        target: str | None = None,
        targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Read-only preview of bulk SSL alias rotation with redacted XML diffs.

        Supports multi-target parallel sweeps via targets=['dev','prod'] or targets=['*'].
        """
        if target is not None and targets is not None:
            raise ToolError("Pass either target or targets, not both.")
        params: dict[str, Any] = {
            "old_alias": old_alias,
            "new_alias": new_alias,
            "usage_type": usage_type,
            "channel_ids": channel_ids,
            "include_dormant": include_dormant,
            "auto_sync": auto_sync,
        }

        def _handler(
            c: MirthClient, _p: EnvironmentProfile, ws: Path
        ) -> Awaitable[dict[str, Any]]:
            return cert_rotation.plan_certificate_rotation(
                c,
                ws,
                hub.redactor,
                old_alias=old_alias,
                new_alias=new_alias,
                usage_type=usage_type,
                channel_ids=channel_ids,
                include_dormant=include_dormant,
                auto_sync=auto_sync,
            )

        if targets is not None:
            return await _execute_multi_target(
                "plan_certificate_rotation", targets, params, _handler
            )
        return await _execute(
            "plan_certificate_rotation", target, {**params, "target": target}, _handler
        )

    @mcp.tool()
    async def apply_certificate_rotation(
        old_alias: str | None = None,
        new_alias: str | None = None,
        usage_type: Literal["both", "local", "trusted"] = "both",
        channel_ids: list[str] | None = None,
        include_dormant: bool = True,
        dry_run: bool = True,
        override: bool = False,
        rollback_batch_id: str | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """DEV-only bulk SSL alias rotation with snapshots and batch rollback (dry_run=true)."""
        return await _execute(
            "apply_certificate_rotation",
            target,
            {
                "old_alias": old_alias,
                "new_alias": new_alias,
                "usage_type": usage_type,
                "channel_ids": channel_ids,
                "include_dormant": include_dormant,
                "dry_run": dry_run,
                "override": override,
                "rollback_batch_id": rollback_batch_id,
                "target": target,
            },
            lambda c, _p, ws: cert_rotation.apply_certificate_rotation(
                c,
                ws,
                hub.redactor,
                old_alias=old_alias,
                new_alias=new_alias,
                usage_type=usage_type,
                channel_ids=channel_ids,
                include_dormant=include_dormant,
                dry_run=dry_run,
                override=override,
                rollback_batch_id=rollback_batch_id,
                standards_path=hub.settings.coding_standards_path(),
            ),
        )

    @mcp.tool()
    async def pull_code_templates(
        library_ids: list[str] | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Pull code template libraries into the target workspace."""
        return await _execute(
            "pull_code_templates",
            target,
            {"library_ids": library_ids, "target": target},
            lambda c, _p, ws: workspace.pull_code_templates(c, ws, library_ids=library_ids),
        )

    @mcp.tool()
    async def pull_global_scripts(target: str | None = None) -> dict[str, Any]:
        """Pull server global scripts into the target workspace."""
        return await _execute(
            "pull_global_scripts",
            target,
            {"target": target},
            lambda c, _p, ws: workspace.pull_global_scripts(c, ws),
        )

    @mcp.tool()
    async def validate_workspace(
        profile: LintProfile = "standard",
        target: str | None = None,
    ) -> dict[str, Any]:
        """Lint workspace scripts (profile='standard' or 'java17_migration')."""

        async def _val(_c: MirthClient, _p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            return workspace.validate_workspace(
                ws, standards_path=hub.settings.coding_standards_path(), profile=profile
            )

        return await _execute(
            "validate_workspace", target, {"profile": profile, "target": target}, _val
        )

    @mcp.tool()
    async def scaffold_channel(
        name: str,
        from_channel_dir: str | None = None,
        from_xml: str | None = None,
        channel_id: str | None = None,
        overwrite: bool = False,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Clone a new channel workspace from a pulled base or bundled fixture."""

        async def _scaf(_c: MirthClient, _p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            return scaffold_tools.scaffold_channel(
                ws,
                name=name,
                from_channel_dir=from_channel_dir,
                from_xml=from_xml,
                channel_id=channel_id,
                overwrite=overwrite,
            )

        return await _execute("scaffold_channel", target, {"name": name, "target": target}, _scaf)

    @mcp.tool()
    async def diff_channel(
        channel_dir: str | None = None,
        channel_id: str | None = None,
        against_server: bool = True,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Diff local compiled scripts vs server or .mirth_base.xml."""

        async def _diff(c: MirthClient, _p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            res = await authoring.diff_channel(
                c if against_server else None,
                ws,
                channel_dir=channel_dir,
                channel_id=channel_id,
                against_server=against_server,
            )
            return res.as_dict()

        return await _execute(
            "diff_channel",
            target,
            {"channel_dir": channel_dir, "channel_id": channel_id},
            _diff,
        )

    @mcp.tool()
    async def compare_channels(
        left_channel_id: str,
        right_channel_id: str,
        left_target: str | None = None,
        right_target: str | None = None,
    ) -> dict[str, Any]:
        """Compare two live channels (same server or cross-server) in RAM (JS/JSON diffs).

        Does not require pull_channels or local disk access. Returns a concise file summary
        (+added/-removed lines) and unified diffs per changed script or connector property.
        """
        started = time.perf_counter()
        target_label = f"{left_target or 'default'}..{right_target or 'default'}"
        try:
            l_prof, l_pw, l_caps, _l_ws = hub.resolve_target(left_target)
            r_prof, r_pw, r_caps, _r_ws = hub.resolve_target(right_target)
            target_label = (
                l_prof.key if l_prof.key == r_prof.key else f"{l_prof.key}->{r_prof.key}"
            )
            for prof, caps in ((l_prof, l_caps), (r_prof, r_caps)):
                if not caps.allows_tool("compare_channels", prof.policy):
                    raise PermissionError(
                        f"Tool 'compare_channels' is disabled for {prof.key!r} "
                        f"(policy={prof.policy.value})."
                    )
            l_client = await hub.get_client(l_prof, l_pw)
            r_client = await hub.get_client(r_prof, r_pw)
            res = await revisions_core.compare_live_channels(
                l_client, left_channel_id, r_client, right_channel_id
            )
            elapsed = int((time.perf_counter() - started) * 1000)
            hub.record_activity(
                target=target_label,
                tool="compare_channels",
                status="ok",
                latency_ms=elapsed,
                detail=f"{res.get('files_changed', 0)} file(s) changed",
            )
            return res
        except PermissionError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            hub.record_activity(
                target=target_label,
                tool="compare_channels",
                status="blocked",
                latency_ms=elapsed,
                detail=str(exc),
            )
            raise ToolError(str(exc)) from exc
        except MirthApiError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            msg = exc.format_summary()
            hub.record_activity(
                target=target_label,
                tool="compare_channels",
                status="error",
                latency_ms=elapsed,
                detail=msg,
            )
            raise ToolError(msg) from exc
        except ValueError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            hub.record_activity(
                target=target_label,
                tool="compare_channels",
                status="error",
                latency_ms=elapsed,
                detail=str(exc),
            )
            raise ToolError(str(exc)) from exc

    @mcp.tool()
    async def list_channel_revisions(
        channel_id: str,
        target: str | None = None,
    ) -> dict[str, Any]:
        """List captured local channel revisions and current live server revision."""
        return await _execute(
            "list_channel_revisions",
            target,
            {"channel_id": channel_id, "target": target},
            lambda c, _p, ws: revisions_core.list_channel_revisions(c, ws, channel_id),
        )

    @mcp.tool()
    async def diff_channel_revisions(
        channel_id: str,
        from_revision: int,
        to_revision: int | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Readable semantic JS/JSON unified diff between two channel revisions (or vs live)."""
        return await _execute(
            "diff_channel_revisions",
            target,
            {
                "channel_id": channel_id,
                "from_revision": from_revision,
                "to_revision": to_revision,
            },
            lambda c, _p, ws: revisions_core.diff_channel_revisions(
                c if to_revision is None else None,
                ws,
                channel_id,
                from_revision,
                to_revision=to_revision,
            ),
        )

    @mcp.tool()
    async def rollback_channel_revision(
        channel_id: str,
        to_revision: int,
        dry_run: bool = True,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Rollback channel to a captured revision (DEV + Write capability; default dry_run)."""
        return await _execute(
            "rollback_channel_revision",
            target,
            {"channel_id": channel_id, "to_revision": to_revision, "dry_run": dry_run},
            lambda c, _p, ws: revisions_core.rollback_channel_revision(
                c,
                ws,
                channel_id,
                to_revision,
                dry_run=dry_run,
                standards_path=hub.settings.coding_standards_path(),
            ),
        )

    @mcp.tool()
    async def push_channel(
        channel_dir: str | None = None,
        channel_id: str | None = None,
        dry_run: bool = True,
        override: bool = False,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Compile + lint-gate and push a channel (DEV + Write capability; default dry_run)."""

        async def _push(c: MirthClient, _p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            res = await authoring.push_channel(
                c,
                ws,
                standards_path=hub.settings.coding_standards_path(),
                channel_dir=channel_dir,
                channel_id=channel_id,
                dry_run=dry_run,
                override=override,
            )
            return res.as_dict()

        return await _execute(
            "push_channel",
            target,
            {"channel_dir": channel_dir, "channel_id": channel_id, "dry_run": dry_run},
            _push,
        )

    @mcp.tool()
    async def push_code_template(
        library_slug: str,
        template_slug: str | None = None,
        dry_run: bool = True,
        override: bool = False,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Lint + push a code template library entry (DEV + Write capability)."""

        async def _push(c: MirthClient, _p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            res = await authoring.push_code_template(
                c,
                ws,
                standards_path=hub.settings.coding_standards_path(),
                library_slug=library_slug,
                template_slug=template_slug,
                dry_run=dry_run,
                override=override,
            )
            return res.as_dict()

        return await _execute(
            "push_code_template",
            target,
            {"library_slug": library_slug, "dry_run": dry_run},
            _push,
        )

    @mcp.tool()
    async def push_global_scripts(
        dry_run: bool = True,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Lint + push workspace/global_scripts (DEV + Write capability)."""

        async def _push(c: MirthClient, _p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            res = await authoring.push_global_scripts(
                c,
                ws,
                standards_path=hub.settings.coding_standards_path(),
                dry_run=dry_run,
            )
            return res.as_dict()

        return await _execute("push_global_scripts", target, {"dry_run": dry_run}, _push)

    @mcp.tool()
    async def deploy_channels(
        channel_ids: list[str],
        undeploy: bool = False,
        dry_run: bool = True,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Deploy or undeploy channels (DEV + Deploy capability; default dry_run)."""

        async def _dep(c: MirthClient, _p: EnvironmentProfile, _ws: Path) -> dict[str, Any]:
            res = await lifecycle.deploy_channels(
                c, channel_ids, undeploy=undeploy, dry_run=dry_run
            )
            return res.as_dict()

        return await _execute(
            "deploy_channels",
            target,
            {"channel_ids": channel_ids, "undeploy": undeploy, "dry_run": dry_run},
            _dep,
        )

    @mcp.tool()
    async def control_channel(
        channel_id: str,
        action: str,
        dry_run: bool = True,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Start/stop/pause/resume/halt a channel (DEV + Deploy capability)."""

        async def _ctrl(c: MirthClient, _p: EnvironmentProfile, _ws: Path) -> dict[str, Any]:
            res = await lifecycle.control_channel(c, channel_id, action, dry_run=dry_run)
            return res.as_dict()

        return await _execute(
            "control_channel",
            target,
            {"channel_id": channel_id, "action": action, "dry_run": dry_run},
            _ctrl,
        )

    @mcp.tool()
    async def run_test_scenario(
        scenario_name: str,
        channel_dir: str | None = None,
        scenarios_path: str | None = None,
        host: str | None = None,
        port: int | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Run synthetic MLLP/HTTP test scenario (DEV/TEST + Test capability)."""

        async def _test(c: MirthClient, p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            res = await testing.run_test_scenario(
                c,
                ws,
                scenario_name=scenario_name,
                channel_dir=channel_dir,
                scenarios_path=scenarios_path,
                host=host,
                port=port,
                redactor=hub.redactor,
                allowed_hosts=p.test_hosts(),
            )
            return res.as_dict()

        return await _execute(
            "run_test_scenario",
            target,
            {"scenario_name": scenario_name, "target": target},
            _test,
        )

    @mcp.tool()
    async def export_backup(
        channel_ids: list[str] | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Export timestamped channel XML + code templates + global scripts backup."""
        return await _execute(
            "export_backup",
            target,
            {"channel_ids": channel_ids, "target": target},
            lambda c, _p, ws: workspace.export_backup(c, ws, channel_ids=channel_ids),
        )

    @mcp.tool()
    async def prepare_prod_release(
        prod_tree: str,
        channel_ids: list[str] | None = None,
        include_code_templates: bool = True,
        include_global_scripts: bool = True,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Offline diff of workspace against a PROD pull/backup tree."""

        async def _rel(_c: MirthClient, _p: EnvironmentProfile, ws: Path) -> dict[str, Any]:
            res = release.prepare_prod_release(
                ws,
                prod_tree,
                channel_ids=channel_ids,
                include_code_templates=include_code_templates,
                include_global_scripts=include_global_scripts,
            )
            return res.as_dict()

        return await _execute(
            "prepare_prod_release",
            target,
            {"prod_tree": prod_tree},
            _rel,
        )

    # Register native MCP Prompts from the unified workflow catalog (Option B).
    for _wf in hub.workflows.list_all():
        _wf_id = _wf.id
        _wf_desc = f"[{_wf.code}] {_wf.title}: {_wf.description}"

        def _make_prompt_fn(wid: str) -> Callable[..., str]:
            def _prompt_fn(target: str = "", details: str = "") -> str:
                wf_now = hub.workflows.get(wid)
                if wf_now is None:
                    return f"Workflow {wid!r} not found."
                rendered = hub.workflows.render_prompt(wid, {"target": target})
                qs = "\n".join(f"- {q}" for q in wf_now.questions)
                extra = f"\nUser details: {details}\n" if details.strip() else ""
                return (
                    f"Workflow [{wf_now.code}] {wf_now.title}\n"
                    f"Tools: {', '.join(wf_now.tools)}\n"
                    f"Guided questions (ask only what is still missing):\n{qs}\n"
                    f"{extra}\n"
                    f"Execution plan:\n{rendered}"
                )

            return _prompt_fn

        mcp.prompt(name=_wf_id, description=_wf_desc)(_make_prompt_fn(_wf_id))

    install_tool_allowlist(mcp)

    # H1 (ADR-0014): Dynamically filter list_tools() by active target(s) policy & capabilities
    # so PROD-only sessions (or pinned /mcp/<prod>) never advertise write/deploy/test tools.
    original_list_tools = mcp.list_tools

    async def _filtered_list_tools() -> list[Any]:
        all_tools = await original_list_tools()
        if not hub.session.is_unlocked():
            return [t for t in all_tools if t.name in {"list_targets", "mirthcraft_menu"}]

        pinned = PINNED_TARGET_VAR.get()
        candidate_keys = (
            [pinned] if pinned is not None else hub.session.active_profile_keys()
        )
        allowed_names: set[str] = {"list_targets", "mirthcraft_menu"}
        for key in candidate_keys:
            try:
                env_prof, _pw, caps = hub.session.get_runtime_profile(
                    key, require_enabled=True
                )
            except Exception:  # noqa: BLE001
                continue
            for tool in all_tools:
                if tool.name in {"list_targets", "mirthcraft_menu"}:
                    continue
                if caps.allows_tool(tool.name, env_prof.policy):
                    allowed_names.add(tool.name)
        return [t for t in all_tools if t.name in allowed_names]

    mcp.list_tools = _filtered_list_tools  # type: ignore[method-assign]
    return mcp
