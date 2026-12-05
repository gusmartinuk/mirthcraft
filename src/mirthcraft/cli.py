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

    compile_cmd = sub.add_parser(
        "compile",
        help="Patch-compile a pulled channel directory into XML (writes channel.compiled.xml)",
    )
    compile_cmd.add_argument(
        "channel_dir",
        help="Path to workspace/channels/<slug> containing .mirth_base.xml",
    )
    compile_cmd.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output XML path (default: <channel_dir>/channel.compiled.xml)",
    )

    validate_cmd = sub.add_parser(
        "validate",
        help="Lint workspace channel scripts against coding_standards.yaml",
    )
    validate_cmd.add_argument(
        "workspace",
        nargs="?",
        default=None,
        help="Workspace root (default: MIRTHCRAFT_WORKSPACE / ./workspace)",
    )
    validate_cmd.add_argument(
        "--json",
        action="store_true",
        help="Print full LintReport JSON",
    )

    args = parser.parse_args(argv)

    if args.command == "compile":
        from pathlib import Path

        from mirthcraft.core.xml_engine import XmlEngine

        channel_dir = Path(args.channel_dir)
        out = Path(args.output) if args.output else channel_dir / "channel.compiled.xml"
        xml_bytes = XmlEngine().compile_channel(channel_dir)
        out.write_bytes(xml_bytes)
        print(f"wrote {out} ({len(xml_bytes)} bytes)")
        return 0

    if args.command == "validate":
        from pathlib import Path

        from mirthcraft.tools.workspace import validate_workspace

        settings, _profile, _defaults = resolve_active_profile(Settings())
        root = Path(args.workspace) if args.workspace else settings.workspace
        report = validate_workspace(root, standards_path=settings.coding_standards_path())
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            findings = report.get("findings") or []
            errors = [f for f in findings if f.get("severity") == "error"]
            warnings = [f for f in findings if f.get("severity") == "warning"]
            print(
                f"validate ok={report.get('ok')} "
                f"files={report.get('files_scanned')} "
                f"errors={len(errors)} warnings={len(warnings)}"
            )
            for finding in findings:
                loc = finding.get("path", "")
                if finding.get("line"):
                    loc = f"{loc}:{finding['line']}"
                print(
                    f"  [{finding.get('severity')}] {finding.get('rule')}: "
                    f"{finding.get('message')} ({loc})"
                )
        return 0 if report.get("ok") else 1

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
