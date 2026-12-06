"""Fail-closed MCP argument allowlists (ADR-0012 / MC-124).

MCP Python ArgModels default to ``extra='ignore'``, so undeclared keys never
reach tool bodies. Re-bind selected tools to ``extra='forbid'`` and intercept
``call_tool`` so unknown keys return structured ``ok:false`` instead of a silent
unfiltered Mirth query.
"""

from __future__ import annotations

import json
from typing import Any

from mcp_types import CallToolResult, TextContent
from pydantic import ConfigDict, create_model

from mirthcraft.core.message_filters import FORBIDDEN_ALIAS_HINTS

try:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
except ImportError:  # pragma: no cover
    MCPServer = Any  # type: ignore[misc, assignment]
    ArgModelBase = object  # type: ignore[misc, assignment]

MESSAGE_QUERY_TOOLS = frozenset(
    {"list_messages", "count_messages", "search_error_messages"}
)

_SUPPORTED_HINT = (
    "Supported keys depend on the tool; common filters: channel_id, status, since, "
    "until, text, control_id, include_content, limit, offset."
)


class _ForbidArgModel(ArgModelBase):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")


def format_unknown_filter_keys(keys: list[str]) -> str:
    """Human-readable rejection for unknown / trap filter keys."""
    parts: list[str] = []
    for key in keys:
        hint = FORBIDDEN_ALIAS_HINTS.get(key)
        if hint:
            parts.append(f"{key} -> use {hint}")
        else:
            parts.append(key)
    return (
        "Unknown filter key(s): "
        + ", ".join(parts)
        + ". Mirth silently ignores unknown query params; MirthCraft refuses them. "
        + _SUPPORTED_HINT
    )


def _allowed_property_names(tool: Any) -> set[str]:
    props = (getattr(tool, "parameters", None) or {}).get("properties") or {}
    return set(props)


def _harden_arg_model(tool: Any) -> None:
    """Rebuild the tool ArgModel with ``extra='forbid'`` and refresh JSON schema."""
    meta = getattr(tool, "fn_metadata", None)
    if meta is None:
        return
    old = meta.arg_model
    field_defs: dict[str, Any] = {}
    for name, info in old.model_fields.items():
        annotation = info.annotation
        if info.is_required():
            field_defs[name] = (annotation, ...)
        else:
            field_defs[name] = (annotation, info.default)
    strict = create_model(
        f"{old.__name__}Allowlist",
        __base__=_ForbidArgModel,
        **field_defs,
    )
    meta.arg_model = strict
    tool.parameters = strict.model_json_schema(by_alias=True)


def install_message_query_allowlist(mcp: MCPServer) -> None:
    """Enforce allowlist validation on message-query MCP tools."""
    for name in MESSAGE_QUERY_TOOLS:
        tool = mcp._tool_manager.get_tool(name)  # noqa: SLF001
        if tool is not None:
            _harden_arg_model(tool)

    original = mcp.call_tool

    async def call_tool(
        name: str,
        arguments: dict[str, Any],
        context: Any = None,
    ) -> Any:
        if name in MESSAGE_QUERY_TOOLS:
            tool = mcp._tool_manager.get_tool(name)  # noqa: SLF001
            if tool is not None:
                allowed = _allowed_property_names(tool)
                unknown = sorted(set(arguments or {}) - allowed)
                if unknown:
                    body = {
                        "ok": False,
                        "detail": format_unknown_filter_keys(unknown),
                    }
                    return CallToolResult(
                        content=[
                            TextContent(type="text", text=json.dumps(body, default=str))
                        ],
                        structured_content=body,
                        is_error=False,
                    )
        return await original(name, arguments, context)

    mcp.call_tool = call_tool  # type: ignore[method-assign]
