"""MirthCraft command-line entrypoint."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mirthcraft import __version__
from mirthcraft.config import (
    Settings,
    allowed_tools,
    is_tool_allowed,
    registered_tools_for_policy,
    resolve_active_profile,
    resolve_runtime_password,
)
from mirthcraft.server import create_mcp_server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mirthcraft", description="MirthCraft MCP bridge")
    parser.add_argument("--version", action="version", version=f"mirthcraft {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="Start the MCP server")
    serve.add_argument(
        "--transport",
        choices=("stdio", "http", "streamable-http"),
        default="stdio",
        help="MCP transport (`http` is an alias for streamable-http)",
    )
    serve.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host for streamable-http (default 127.0.0.1)",
    )
    serve.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Bind port for streamable-http (default 8080)",
    )
    serve.add_argument(
        "--path",
        default="/mcp",
        help="URL path for streamable-http (default /mcp)",
    )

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

    push_cmd = sub.add_parser(
        "push",
        help="Compile + lint-gate and push a channel (default: dry-run)",
    )
    push_cmd.add_argument(
        "channel_dir",
        help="Channel directory path or slug under workspace/channels/",
    )
    push_cmd.add_argument(
        "--apply",
        action="store_true",
        help="Actually PUT to the server (omit for dry-run)",
    )
    push_cmd.add_argument(
        "--override",
        action="store_true",
        help="Override server revision conflict",
    )
    push_cmd.add_argument("--json", action="store_true", help="Print PushResult JSON")

    diff_cmd = sub.add_parser(
        "diff",
        help="Diff local channel scripts vs server or .mirth_base.xml",
    )
    diff_cmd.add_argument(
        "channel_dir",
        help="Channel directory path or slug under workspace/channels/",
    )
    diff_cmd.add_argument(
        "--base",
        action="store_true",
        help="Compare against pulled .mirth_base.xml instead of live server",
    )
    diff_cmd.add_argument("--json", action="store_true", help="Print DiffResult JSON")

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

    release_cmd = sub.add_parser(
        "prepare-prod-release",
        help="Offline compare workspace to a PROD pull/backup tree (no live PROD session)",
    )
    release_cmd.add_argument(
        "prod_tree",
        help="Path to PROD pull workspace root or export_backup directory",
    )
    release_cmd.add_argument(
        "--channel-id",
        action="append",
        dest="channel_ids",
        default=None,
        help="Limit comparison to channel id (repeatable)",
    )
    release_cmd.add_argument(
        "--no-code-templates",
        action="store_true",
        help="Skip code_templates/ comparison",
    )
    release_cmd.add_argument(
        "--json",
        action="store_true",
        help="Print PrepareProdReleaseResult JSON",
    )

    map_cmd = sub.add_parser(
        "map-channel-ids",
        help="Resolve channel_id ↔ local_channel_id from an offline d_channels dump",
    )
    map_cmd.add_argument(
        "map_file",
        help="CSV or JSON dump of d_channels (channel_id, local_channel_id)",
    )
    map_cmd.add_argument(
        "--channel-id",
        default=None,
        help="Look up local_channel_id for this UUID",
    )
    map_cmd.add_argument(
        "--local-channel-id",
        type=int,
        default=None,
        help="Look up channel_id for this numeric local id",
    )
    map_cmd.add_argument("--json", action="store_true", help="Print JSON mapping/result")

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

    if args.command == "diff":
        import asyncio

        from mirthcraft.client.mirth_api import MirthClient
        from mirthcraft.tools.authoring import diff_channel

        settings, profile, defaults = resolve_active_profile(Settings())
        against_server = not args.base

        async def _diff() -> dict[str, Any]:
            if against_server:
                password = resolve_runtime_password(settings, profile)
                async with MirthClient(profile, defaults, password=password) as client:
                    result = await diff_channel(
                        client,
                        settings.workspace,
                        channel_dir=args.channel_dir,
                        against_server=True,
                    )
            else:
                result = await diff_channel(
                    None,
                    settings.workspace,
                    channel_dir=args.channel_dir,
                    against_server=False,
                )
            return result.as_dict()

        payload: dict[str, Any] = asyncio.run(_diff())
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            changes = payload.get("script_changes") or []
            print(
                f"diff compared_to={payload.get('compared_to')} "
                f"identical={payload.get('identical')} "
                f"changes={len(changes) if isinstance(changes, list) else 0}"
            )
            if isinstance(changes, list):
                for change in changes:
                    if isinstance(change, dict):
                        print(f"  [{change.get('change')}] {change.get('path')}")
            if payload.get("detail"):
                print(payload["detail"])
        return 0 if payload.get("ok") else 1

    if args.command == "prepare-prod-release":
        from mirthcraft.tools.release import prepare_prod_release

        settings, profile, _defaults = resolve_active_profile(Settings())
        if not is_tool_allowed("prepare_prod_release", profile.policy):
            print(
                f"Refusing prepare-prod-release under policy={profile.policy.value} "
                f"(target={profile.key}). DEV or PROD only.",
                file=sys.stderr,
            )
            return 2
        release_result = prepare_prod_release(
            settings.workspace,
            args.prod_tree,
            channel_ids=args.channel_ids,
            include_code_templates=not args.no_code_templates,
        )
        release_payload = release_result.as_dict()
        if args.json:
            print(json.dumps(release_payload, indent=2))
        else:
            print(
                f"prepare-prod-release identical={release_payload.get('identical')} "
                f"layout={release_payload.get('prod_layout')} "
                f"channels={len(release_payload.get('channels') or [])} "
                f"templates={len(release_payload.get('code_templates') or [])}"
            )
            for channel in release_payload.get("channels") or []:
                if not isinstance(channel, dict):
                    continue
                print(
                    f"  channel [{channel.get('presence')}] "
                    f"{channel.get('channel_name') or channel.get('channel_id')} "
                    f"identical={channel.get('identical')}"
                )
                for change in channel.get("script_changes") or []:
                    if isinstance(change, dict):
                        print(f"    [{change.get('change')}] {change.get('path')}")
            for library in release_payload.get("code_templates") or []:
                if not isinstance(library, dict):
                    continue
                print(
                    f"  template [{library.get('presence')}] "
                    f"{library.get('library_name') or library.get('library_id')} "
                    f"identical={library.get('identical')}"
                )
            if release_payload.get("detail"):
                print(release_payload["detail"])
        return 0 if release_payload.get("ok") and release_payload.get("identical") else 1

    if args.command == "map-channel-ids":
        from pathlib import Path

        from mirthcraft.tools.db_bridge import (
            load_channel_id_map,
            resolve_channel_id,
            resolve_local_channel_id,
        )

        mapping = load_channel_id_map(Path(args.map_file))
        if args.channel_id:
            local_id = resolve_local_channel_id(args.channel_id, mapping)
            payload_map: dict[str, Any] = {
                "channel_id": args.channel_id,
                "local_channel_id": local_id,
            }
        elif args.local_channel_id is not None:
            channel_id = resolve_channel_id(args.local_channel_id, mapping)
            payload_map = {
                "channel_id": channel_id,
                "local_channel_id": args.local_channel_id,
            }
        else:
            payload_map = {
                "count": len(mapping),
                "channels": [
                    {"channel_id": cid, "local_channel_id": lid}
                    for cid, lid in sorted(mapping.items(), key=lambda item: item[1])
                ],
            }
        if args.json:
            print(json.dumps(payload_map, indent=2))
        elif "channels" in payload_map:
            print(f"mapped_channels={payload_map['count']}")
            channels = payload_map["channels"]
            assert isinstance(channels, list)
            for row in channels:
                if isinstance(row, dict):
                    print(f"  {row['local_channel_id']}\t{row['channel_id']}")
        else:
            print(
                f"channel_id={payload_map['channel_id']} "
                f"local_channel_id={payload_map['local_channel_id']}"
            )
        return 0

    if args.command == "push":
        import asyncio

        from mirthcraft.client.mirth_api import MirthClient
        from mirthcraft.core.audit import AuditLogger
        from mirthcraft.tools.authoring import prepare_channel_push, push_channel

        settings, profile, defaults = resolve_active_profile(Settings())
        audit = AuditLogger(settings.audit_dir, enabled=defaults.audit_enabled)
        if not args.apply:
            result, _compiled = prepare_channel_push(
                settings.workspace,
                standards_path=settings.coding_standards_path(),
                channel_dir=args.channel_dir,
                dry_run=True,
                override=args.override,
                target=profile.key,
            )
            payload = result.as_dict()
            audit.log(
                tool="push_channel",
                environment=profile.key,
                policy=profile.policy.value,
                status="ok" if payload.get("ok") else "blocked",
                params_summary={
                    "channel_dir": args.channel_dir,
                    "dry_run": True,
                    "override": args.override,
                },
                detail=str(payload.get("detail") or payload.get("action")),
                actor="cli",
            )
        else:
            if not is_tool_allowed("push_channel", profile.policy):
                audit.log(
                    tool="push_channel",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="denied",
                    params_summary={
                        "channel_dir": args.channel_dir,
                        "dry_run": False,
                        "override": args.override,
                    },
                    detail="CLI push --apply denied by policy",
                    actor="cli",
                )
                print(
                    f"Refusing push --apply under policy={profile.policy.value} "
                    f"(target={profile.key}). DEV only.",
                    file=sys.stderr,
                )
                return 2

            password = resolve_runtime_password(settings, profile)

            async def _push() -> dict[str, object]:
                async with MirthClient(profile, defaults, password=password) as client:
                    pushed = await push_channel(
                        client,
                        settings.workspace,
                        standards_path=settings.coding_standards_path(),
                        channel_dir=args.channel_dir,
                        dry_run=False,
                        override=args.override,
                    )
                    return pushed.as_dict()

            try:
                payload = asyncio.run(_push())
                audit.log(
                    tool="push_channel",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="ok" if payload.get("ok") else "error",
                    params_summary={
                        "channel_dir": args.channel_dir,
                        "dry_run": False,
                        "override": args.override,
                        "channel_id": payload.get("channel_id"),
                    },
                    detail=str(payload.get("detail") or payload.get("action")),
                    actor="cli",
                )
            except Exception as exc:
                audit.log(
                    tool="push_channel",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="error",
                    params_summary={
                        "channel_dir": args.channel_dir,
                        "dry_run": False,
                        "override": args.override,
                    },
                    detail=str(exc),
                    actor="cli",
                )
                raise

        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"push action={payload.get('action')} ok={payload.get('ok')} "
                f"channel_id={payload.get('channel_id')} bytes={payload.get('compiled_bytes')}"
            )
            if payload.get("detail"):
                print(payload["detail"])
        return 0 if payload.get("ok") else 1

    if args.command == "info":
        settings, profile, _defaults = resolve_active_profile(Settings())
        registered = registered_tools_for_policy(profile.policy)
        info_payload: dict[str, Any] = {
            "version": __version__,
            "target": profile.key,
            "policy": profile.policy.value,
            "base_url": profile.base_url,
            "workspace": str(settings.workspace),
            "registered_tools": registered,
            "policy_allowed_tools": allowed_tools(profile.policy),
        }
        if args.json:
            print(json.dumps(info_payload, indent=2))
        else:
            print(f"mirthcraft {__version__}")
            print(f"target={profile.key} policy={profile.policy.value}")
            print(f"base_url={profile.base_url}")
            print(f"workspace={settings.workspace}")
            print("registered_tools:")
            for name in registered:
                print(f"  - {name}")
        return 0

    if args.command == "serve":
        transport = args.transport
        if transport == "http":
            transport = "streamable-http"
        if transport == "streamable-http":
            create_mcp_server().run(
                transport="streamable-http",
                host=args.host,
                port=args.port,
                streamable_http_path=args.path,
            )
        else:
            create_mcp_server().run(transport="stdio")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
