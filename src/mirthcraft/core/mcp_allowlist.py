"""Fail-closed MCP argument allowlists (ADR-0012 / MC-124 / MC-130).

MCP Python ArgModels default to ``extra='ignore'``, so undeclared keys never
reach tool bodies. Re-bind every registered tool to ``extra='forbid'`` and
intercept ``call_tool`` so unknown keys return structured ``ok:false``
(``is_error=true``) instead of silent drops.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import ConfigDict, create_model

from mirthcraft.core.message_filters import FORBIDDEN_ALIAS_HINTS

try:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
except ImportError:  # pragma: no cover
    MCPServer = Any  # type: ignore[misc, assignment]
    ArgModelBase = object  # type: ignore[misc, assignment]

try:
    from mcp_types import CallToolResult, TextContent
except ImportError:  # pragma: no cover - older/newer SDK layouts
    try:
        from mcp.types import CallToolResult, TextContent
    except ImportError:  # pragma: no cover
        CallToolResult = Any  # type: ignore[misc, assignment]
        TextContent = Any  # type: ignore[misc, assignment]

# Kept for docs/tests that name the historical message-query set.
MESSAGE_QUERY_TOOLS = frozenset(
    {"list_messages", "count_messages", "search_error_messages"}
)


class _ForbidArgModel(ArgModelBase):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")


def format_unknown_argument_keys(
    keys: list[str], *, allowed: set[str] | None = None
) -> str:
    """Human-readable rejection for unknown / trap argument keys."""
    parts: list[str] = []
    for key in keys:
        hint = FORBIDDEN_ALIAS_HINTS.get(key)
        if hint:
            parts.append(f"{key} -> use {hint}")
        else:
            parts.append(key)
    msg = (
        "Unknown argument key(s): "
        + ", ".join(parts)
        + ". MirthCraft refuses undeclared tool arguments."
    )
    if allowed:
        msg += " Supported: " + ", ".join(sorted(allowed)) + "."
    elif any(k in FORBIDDEN_ALIAS_HINTS for k in keys):
        msg += (
            " Supported message filters include: channel_id, status, since, until, "
            "text, control_id, include_content, limit, offset."
        )
    return msg


# Back-compat alias used by older tests/docs wording.
format_unknown_filter_keys = format_unknown_argument_keys


def _allowed_property_names(tool: Any) -> set[str]:
    props = (getattr(tool, "parameters", None) or {}).get("properties") or {}
    return set(props)


def _tool_output_schema(tool: Any) -> dict[str, Any]:
    meta = getattr(tool, "fn_metadata", None)
    if meta is not None:
        schema = getattr(meta, "output_schema", None)
        if isinstance(schema, dict):
            return schema
    schema = getattr(tool, "output_schema", None)
    return schema if isinstance(schema, dict) else {}


def rejection_call_result(tool: Any, detail: str) -> Any:
    """Build a CallToolResult that clients can validate against the tool schema.

    Dict-returning tools (``additionalProperties`` object) get ``{ok:false, detail}``.
    Legacy list wrappers that require ``result`` get ``{result: []}`` structured content
    with the same detail in text and ``is_error=true``.
    """
    body: dict[str, Any] = {"ok": False, "detail": detail}
    schema = _tool_output_schema(tool)
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    # list[dict] tools publish required=['result']; dict[str, Any] tools do not.
    if "result" in required or ("result" in props and "ok" not in props):
        structured: dict[str, Any] | None = {"result": []}
    else:
        structured = body
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(body, default=str))],
        structured_content=structured,
        is_error=True,
    )


def _harden_arg_model(tool: Any) -> None:
    """Rebuild the tool ArgModel with ``extra='forbid'`` and refresh JSON schema."""
    meta = getattr(tool, "fn_metadata", None)
    if meta is None:
        return
    old = meta.arg_model
    field_defs: dict[str, Any] = {}
    for name, info in old.model_fields.items():
        # Keep FieldInfo (descriptions, defaults); do not flatten to bare defaults.
        field_defs[name] = (info.annotation, info)
    strict = create_model(
        f"{old.__name__}Allowlist",
        __base__=_ForbidArgModel,
        **field_defs,
    )
    meta.arg_model = strict
    tool.parameters = strict.model_json_schema(by_alias=True)


def _iter_registered_tools(mcp: MCPServer) -> list[tuple[str, Any]]:
    manager = mcp._tool_manager  # noqa: SLF001
    tools = getattr(manager, "_tools", None)
    if isinstance(tools, dict):
        return [(name, tool) for name, tool in tools.items()]
    # Fallback: probe known names via list_tools if available.
    listed = getattr(manager, "list_tools", None)
    if callable(listed):
        out: list[tuple[str, Any]] = []
        for entry in listed() or []:
            name = getattr(entry, "name", None) or (entry if isinstance(entry, str) else None)
            if not name:
                continue
            tool = manager.get_tool(name)
            if tool is not None:
                out.append((name, tool))
        return out
    return []


def install_tool_allowlist(mcp: MCPServer) -> None:
    """Enforce allowlist validation on every registered MCP tool (MC-130)."""
    for _name, tool in _iter_registered_tools(mcp):
        _harden_arg_model(tool)

    original = mcp.call_tool

    async def call_tool(
        name: str,
        arguments: dict[str, Any],
        context: Any = None,
    ) -> Any:
        tool = mcp._tool_manager.get_tool(name)  # noqa: SLF001
        if tool is not None:
            allowed = _allowed_property_names(tool)
            unknown = sorted(set(arguments or {}) - allowed)
            if unknown:
                return rejection_call_result(
                    tool, format_unknown_argument_keys(unknown, allowed=allowed)
                )
        return await original(name, arguments, context)

    mcp.call_tool = call_tool  # type: ignore[method-assign]


def install_message_query_allowlist(mcp: MCPServer) -> None:
    """Back-compat entry point; installs the full tool allowlist (MC-130)."""
    install_tool_allowlist(mcp)
