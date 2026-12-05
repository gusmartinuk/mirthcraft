"""MirthCraft command-line entrypoint."""

from __future__ import annotations

import argparse
import json
import sys

from mirthcraft import __version__
from mirthcraft.config import (
    Settings,
    allowed_tools,
    registered_tools_for_policy,
    resolve_active_profile,
)
from mirthcraft.server import create_mcp_server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mirthcraft", description="MirthCraft MCP bridge")
    parser.add_argument("--version", action="version", version=f"mirthcraft {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="Start the MCP server")
    serve.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
        help="MCP transport (http reserved for Phase 3)",
    )
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)

    info = sub.add_parser("info", help="Show active profile and registered tools")
    info.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "info":
        settings, profile, _defaults = resolve_active_profile(Settings())
        payload = {
            "version": __version__,
            "target": profile.key,
            "policy": profile.policy.value,
            "base_url": profile.base_url,
            "workspace": str(settings.workspace),
            "registered_tools": registered_tools_for_policy(profile.policy),
            "policy_allowed_tools": allowed_tools(profile.policy),
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"mirthcraft {__version__}")
            print(f"target={profile.key} policy={profile.policy.value}")
            print(f"base_url={profile.base_url}")
            print(f"workspace={settings.workspace}")
            print("registered_tools:")
            for name in payload["registered_tools"]:
                print(f"  - {name}")
        return 0

    if args.command == "serve":
        if args.transport == "http":
            print(
                "HTTP/streamable transport packaging lands in Phase 3. Use --transport stdio.",
                file=sys.stderr,
            )
            return 2
        create_mcp_server().run(transport="stdio")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
