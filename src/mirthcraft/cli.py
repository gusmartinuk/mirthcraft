"""MirthCraft command-line entrypoint."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from mirthcraft import __version__
from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import (
    AppDefaults,
    EnvironmentProfile,
    PolicyProfile,
    Settings,
    allowed_tools,
    is_tool_allowed,
    registered_tools_for_profile,
    resolve_active_profile,
    resolve_runtime_password,
)
from mirthcraft.server import create_mcp_server, run_streamable_http_server


def _refuse_policy(tool: str, profile: EnvironmentProfile, *, hint: str) -> int:
    print(
        f"Refusing {tool} under policy={profile.policy.value} "
        f"(target={profile.key}). {hint}",
        file=sys.stderr,
    )
    return 2


def _run_with_client[T](
    settings: Settings,
    profile: EnvironmentProfile,
    defaults: AppDefaults,
    fn: Callable[[MirthClient], Awaitable[T]],
) -> T:
    password = resolve_runtime_password(settings, profile)

    async def _run() -> T:
        async with MirthClient(profile, defaults, password=password) as client:
            return await fn(client)

    return asyncio.run(_run())


def _cli_settings(args: argparse.Namespace) -> Settings:
    """Build Settings for this invocation without mutating process env."""
    if getattr(args, "target", None):
        return Settings(target=args.target)
    return Settings()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mirthcraft", description="MirthCraft MCP bridge")
    parser.add_argument("--version", action="version", version=f"mirthcraft {__version__}")
    parser.add_argument(
        "--target",
        default=None,
        help="Override MIRTHCRAFT_TARGET for this invocation (dual-lab CLI ergonomics)",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    start_cmd = sub.add_parser(
        "start",
        help="Launch MirthCraft Control Center Hub (Master Vault UI + live MCP Gateway)",
    )
    start_cmd.add_argument("--home", type=Path, default=None, help="Override MIRTHCRAFT_HOME")
    start_cmd.add_argument("--host", default="127.0.0.1")
    start_cmd.add_argument("--port", type=int, default=8765)
    start_cmd.add_argument("--no-browser", action="store_true")
    start_cmd.add_argument(
        "--tray",
        action="store_true",
        help="Show optional desktop system tray icon (requires mirthcraft[tray])",
    )

    connect_cmd = sub.add_parser(
        "connect",
        help="Pair a CLI or AI client with the Control Center Hub (6-char browser approval)",
    )
    connect_cmd.add_argument("--hub-url", default="http://127.0.0.1:8765")
    connect_cmd.add_argument("--name", default="CLI / AI Client", help="Display name shown in UI")
    connect_cmd.add_argument("--timeout", type=int, default=180, help="Approval wait timeout (s)")
    connect_cmd.add_argument("--json", action="store_true")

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

    doctor_cmd = sub.add_parser(
        "doctor",
        help="Read-only diagnostics for config, paths, secrets, and Mirth connectivity",
    )
    doctor_cmd.add_argument(
        "--offline",
        action="store_true",
        help="Skip live Mirth/OIE connectivity probe",
    )
    doctor_cmd.add_argument("--json", action="store_true")

    init_cmd = sub.add_parser(
        "init",
        help="Create ~/.mirthcraft config + secret and print a zero-secret MCP snippet",
    )
    init_cmd.add_argument("--non-interactive", action="store_true")
    init_cmd.add_argument("--profile", default="dev")
    init_cmd.add_argument(
        "--policy",
        default="DEV",
        choices=("DEV", "TEST", "PROD", "dev", "test", "prod"),
    )
    init_cmd.add_argument(
        "--preset",
        default="standard",
        choices=("standard", "oielab", "mirth_oss", "bridgelink", "custom"),
    )
    init_cmd.add_argument("--url", default=None, help="Override base URL")
    init_cmd.add_argument("--username", default="admin")
    init_cmd.add_argument(
        "--password-file",
        default=None,
        help="Read password from file (never pass --password on argv)",
    )
    init_cmd.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read password from stdin",
    )
    init_cmd.add_argument(
        "--insecure",
        action="store_true",
        help="Disable TLS verify (refused for PROD)",
    )
    init_cmd.add_argument("--ca-bundle", default=None)
    init_cmd.add_argument("--workspace", default=None)
    init_cmd.add_argument(
        "--no-test",
        action="store_true",
        help="Skip post-write doctor connectivity check",
    )
    init_cmd.add_argument(
        "--write-cursor",
        action="store_true",
        help="Merge mcpServers entry into ~/.cursor/mcp.json (with .bak)",
    )
    init_cmd.add_argument("--cursor-config", default=None)
    init_cmd.add_argument("--json", action="store_true")

    demo_cmd = sub.add_parser(
        "demo",
        help="Offline synthetic channel walkthrough (no Mirth server required)",
    )
    demo_cmd.add_argument(
        "--out",
        default="./mirthcraft-demo",
        help="Output directory for demo workspace (default ./mirthcraft-demo)",
    )
    demo_cmd.add_argument("--force", action="store_true", help="Overwrite existing --out")
    demo_cmd.add_argument("--json", action="store_true")

    scaffold_cmd = sub.add_parser(
        "scaffold",
        help="Clone a channel workspace from a pulled base or fixture (no invented XML)",
    )
    scaffold_cmd.add_argument("--name", required=True, help="New channel display name")
    scaffold_cmd.add_argument(
        "--from-channel-dir",
        default=None,
        help="Existing pulled channel dir/slug under workspace/channels/",
    )
    scaffold_cmd.add_argument(
        "--from-xml",
        default=None,
        help=(
            "Channel XML under workspace, absolute path, bundled demo "
            "(sample_channel.xml), or tests/fixtures in editable checkouts"
        ),
    )
    scaffold_cmd.add_argument(
        "--channel-id",
        default=None,
        help="Optional UUID (default: random)",
    )
    scaffold_cmd.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing workspace/channels/<slug> directory",
    )
    scaffold_cmd.add_argument("--json", action="store_true")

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

    push_gs_cmd = sub.add_parser(
        "push-global-scripts",
        help="Lint + push workspace/global_scripts (DEV only; default dry-run)",
    )
    push_gs_cmd.add_argument(
        "--apply",
        action="store_true",
        help="Actually PUT to the server (omit for dry-run)",
    )
    push_gs_cmd.add_argument("--json", action="store_true", help="Print PushResult JSON")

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
        "prod_tree_pos",
        nargs="?",
        default=None,
        metavar="PROD_TREE",
        help="Path to PROD pull workspace root or export_backup directory",
    )
    release_cmd.add_argument(
        "--prod-tree",
        dest="prod_tree_opt",
        default=None,
        help="Alias for PROD_TREE (preferred in scripts/docs)",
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

    list_cmd = sub.add_parser(
        "list-channels",
        help="List channels on the active Mirth/OIE target (with dashboard state)",
    )
    list_cmd.add_argument("--json", action="store_true")

    vault_cmd = sub.add_parser(
        "vault",
        help="Manage encrypted multi-profile vault (~/.mirthcraft/vault/*.enc; ADR-0013)",
    )
    vault_sub = vault_cmd.add_subparsers(dest="vault_command", required=True)
    vault_list = vault_sub.add_parser("list", help="List encrypted profiles (no secrets shown)")
    vault_list.add_argument("--vault-dir", type=Path, default=None)
    vault_list.add_argument("--json", action="store_true")

    vault_migrate = vault_sub.add_parser(
        "migrate",
        help="Encrypt an existing profile from environments.yaml into ~/.mirthcraft/vault/",
    )
    vault_migrate.add_argument(
        "--profile",
        default=None,
        help="Profile key to migrate (defaults to active target)",
    )
    vault_migrate.add_argument("--vault-dir", type=Path, default=None)

    unlock_cmd = sub.add_parser(
        "unlock",
        help="Unlock an encrypted vault profile in RAM and serve MCP (ADR-0013)",
    )
    unlock_cmd.add_argument(
        "profile",
        nargs="?",
        default=None,
        help="Encrypted profile key under ~/.mirthcraft/vault/ (omit with --web)",
    )
    unlock_cmd.add_argument(
        "--web",
        action="store_true",
        help="Launch the hardened local Vault & Profile Admin UI on 127.0.0.1",
    )
    unlock_cmd.add_argument("--vault-dir", type=Path, default=None)
    unlock_cmd.add_argument(
        "--transport",
        choices=("http", "streamable-http", "stdio"),
        default="http",
        help="MCP transport for the unlocked session (default: http with Bearer auth)",
    )
    unlock_cmd.add_argument("--host", default="127.0.0.1")
    unlock_cmd.add_argument("--port", type=int, default=8080)
    unlock_cmd.add_argument("--path", default="/mcp")
    unlock_cmd.add_argument(
        "--allow-remote-bind",
        action="store_true",
        help="Allow non-loopback --host bind (requires Bearer auth)",
    )
    unlock_cmd.add_argument(
        "--no-bearer-auth",
        action="store_true",
        help="Disable per-session Bearer auth on loopback HTTP (not recommended)",
    )
    unlock_cmd.add_argument("--no-browser", action="store_true")

    ui_cmd = sub.add_parser(
        "ui",
        help="Launch MirthCraft Control Center Hub (alias for 'start'; --legacy-v04 for old UI)",
    )
    ui_cmd.add_argument("--home", type=Path, default=None)
    ui_cmd.add_argument("--vault-dir", type=Path, default=None)
    ui_cmd.add_argument("--host", default="127.0.0.1")
    ui_cmd.add_argument("--port", type=int, default=8765)
    ui_cmd.add_argument("--no-browser", action="store_true")
    ui_cmd.add_argument("--tray", action="store_true")
    ui_cmd.add_argument(
        "--legacy-v04",
        action="store_true",
        help="Run the legacy v0.4 per-profile Vault UI instead of the unified Control Center",
    )

    pull_cmd = sub.add_parser(
        "pull",
        help="Pull channels, code templates, and/or global scripts into the workspace",
    )
    pull_cmd.add_argument(
        "--channel-id",
        action="append",
        dest="channel_ids",
        default=None,
        help="Limit channel pull to id (repeatable)",
    )
    pull_cmd.add_argument(
        "--library-id",
        action="append",
        dest="library_ids",
        default=None,
        help="Limit code-template pull to library id (repeatable)",
    )
    pull_cmd.add_argument(
        "--channels-only",
        action="store_true",
        help="Skip code templates and global scripts",
    )
    pull_cmd.add_argument(
        "--templates-only",
        action="store_true",
        help="Skip channels and global scripts (code templates only)",
    )
    pull_cmd.add_argument(
        "--global-scripts-only",
        action="store_true",
        help="Skip channels and code templates (global scripts only)",
    )
    pull_cmd.add_argument(
        "--skip-global-scripts",
        action="store_true",
        help="Do not pull server global scripts",
    )
    pull_cmd.add_argument("--json", action="store_true")

    backup_cmd = sub.add_parser(
        "backup",
        help="Export timestamped channel XML + code template backup under workspace/backups/",
    )
    backup_cmd.add_argument(
        "--channel-id",
        action="append",
        dest="channel_ids",
        default=None,
        help="Limit backup to channel id (repeatable)",
    )
    backup_cmd.add_argument(
        "--library-id",
        action="append",
        dest="library_ids",
        default=None,
        help="Limit code-template backup to library id (repeatable)",
    )
    backup_cmd.add_argument(
        "--channels-only",
        action="store_true",
        help="Skip code template libraries (legacy channel-only backup)",
    )
    backup_cmd.add_argument(
        "--out",
        default=None,
        help="Backup root directory (default: <workspace>/backups)",
    )
    backup_cmd.add_argument("--json", action="store_true")

    topology_cmd = sub.add_parser(
        "topology",
        help="Build channel topology from live server XML (or local --channel-dir)",
    )
    topology_cmd.add_argument(
        "--channel-id",
        action="append",
        dest="channel_ids",
        default=None,
        help="Limit to channel id (repeatable; live mode)",
    )
    topology_cmd.add_argument(
        "--channel-dir",
        default=None,
        help="Offline: build topology from a pulled channel directory (.mirth_base.xml)",
    )
    topology_cmd.add_argument("--json", action="store_true")

    deploy_cmd = sub.add_parser(
        "deploy",
        help="Deploy or undeploy channels (DEV only; default dry-run)",
    )
    deploy_cmd.add_argument(
        "channel_ids",
        nargs="+",
        help="One or more channel UUIDs",
    )
    deploy_cmd.add_argument(
        "--undeploy",
        action="store_true",
        help="Undeploy instead of deploy",
    )
    deploy_cmd.add_argument(
        "--apply",
        action="store_true",
        help="Actually call the server (omit for dry-run)",
    )
    deploy_cmd.add_argument("--json", action="store_true")

    control_cmd = sub.add_parser(
        "control",
        help="Start/stop/pause/resume/halt a channel (DEV only; default dry-run)",
    )
    control_cmd.add_argument("channel_id", help="Channel UUID")
    control_cmd.add_argument(
        "action",
        choices=("start", "stop", "pause", "resume", "halt"),
        help="Lifecycle action",
    )
    control_cmd.add_argument(
        "--apply",
        action="store_true",
        help="Actually call the server (omit for dry-run)",
    )
    control_cmd.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "doctor":
        from mirthcraft.tools.doctor import format_doctor_text, run_doctor

        doctor_report = run_doctor(_cli_settings(args), offline=args.offline)
        if args.json:
            print(json.dumps(doctor_report.model_dump(), indent=2))
        else:
            print(format_doctor_text(doctor_report))
        return 0 if doctor_report.ok else 1

    if args.command == "init":
        from mirthcraft.tools.init_wizard import format_init_text, run_init

        try:
            init_result = run_init(
                non_interactive=args.non_interactive,
                profile=args.profile,
                policy=str(args.policy).upper(),
                preset=args.preset,
                url=args.url,
                username=args.username,
                password_file=Path(args.password_file) if args.password_file else None,
                password_stdin=args.password_stdin,
                insecure=args.insecure,
                ca_bundle=args.ca_bundle,
                workspace=Path(args.workspace) if args.workspace else None,
                no_test=args.no_test,
                write_cursor=args.write_cursor,
                cursor_config=Path(args.cursor_config) if args.cursor_config else None,
            )
        except Exception as exc:  # noqa: BLE001 - surface wizard errors cleanly
            print(f"init failed: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(init_result.as_dict(), indent=2))
        else:
            print(format_init_text(init_result))
        return 0 if init_result.ok else 1

    if args.command == "demo":
        from mirthcraft.tools.demo import format_demo_text, run_demo

        try:
            demo_payload = run_demo(out=Path(args.out), force=args.force)
        except Exception as exc:  # noqa: BLE001
            print(f"demo failed: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(demo_payload, indent=2))
        else:
            print(format_demo_text(demo_payload))
        return 0 if demo_payload.get("ok") else 1

    if args.command == "list-channels":
        from mirthcraft.tools.discovery import list_channels

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        if not is_tool_allowed("list_channels", profile.policy):
            return _refuse_policy("list-channels", profile, hint="Not allowed for this policy.")

        def _list(client: MirthClient) -> Awaitable[list[dict[str, Any]]]:
            return list_channels(client)

        rows = _run_with_client(settings, profile, defaults, _list)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            print(f"channels={len(rows)} target={profile.key}")
            for row in rows:
                print(
                    f"  {row.get('state') or '-':<10} "
                    f"{row.get('id')}  {row.get('name')}"
                )
        return 0

    if args.command == "pull":
        from mirthcraft.tools import workspace as workspace_tools

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        exclusives = sum(
            1
            for flag in (
                args.templates_only,
                args.channels_only,
                args.global_scripts_only,
            )
            if flag
        )
        if exclusives > 1:
            print(
                "Choose at most one of --channels-only / --templates-only / "
                "--global-scripts-only",
                file=sys.stderr,
            )
            return 2
        pull_channels = not args.templates_only and not args.global_scripts_only
        pull_templates = not args.channels_only and not args.global_scripts_only
        pull_globals = (
            args.global_scripts_only
            or (
                not args.channels_only
                and not args.templates_only
                and not args.skip_global_scripts
            )
        )
        if pull_channels and not is_tool_allowed("pull_channels", profile.policy):
            return _refuse_policy("pull", profile, hint="pull_channels not allowed.")
        if pull_templates and not is_tool_allowed("pull_code_templates", profile.policy):
            return _refuse_policy("pull", profile, hint="pull_code_templates not allowed.")
        if pull_globals and not is_tool_allowed("pull_global_scripts", profile.policy):
            return _refuse_policy("pull", profile, hint="pull_global_scripts not allowed.")

        async def _pull(client: MirthClient) -> dict[str, Any]:
            payload: dict[str, Any] = {"workspace": str(settings.workspace)}
            if pull_channels:
                payload["channels"] = await workspace_tools.pull_channels(
                    client,
                    settings.workspace,
                    channel_ids=args.channel_ids,
                )
            if pull_templates:
                payload["code_templates"] = await workspace_tools.pull_code_templates(
                    client,
                    settings.workspace,
                    library_ids=args.library_ids,
                )
            if pull_globals:
                payload["global_scripts"] = await workspace_tools.pull_global_scripts(
                    client,
                    settings.workspace,
                )
            return payload

        pulled = _run_with_client(settings, profile, defaults, _pull)
        if args.json:
            print(json.dumps(pulled, indent=2))
        else:
            ch = pulled.get("channels") or {}
            tm = pulled.get("code_templates") or {}
            gs = pulled.get("global_scripts") or {}
            print(
                f"pull workspace={pulled.get('workspace')} "
                f"channels={len(ch.get('channels') or [])} "
                f"libraries={len(tm.get('libraries') or [])} "
                f"global_scripts={len(gs.get('scripts') or [])}"
            )
            for item in ch.get("channels") or []:
                if isinstance(item, dict):
                    print(f"  channel {item.get('id')} -> {item.get('path')}")
            for item in tm.get("libraries") or []:
                if isinstance(item, dict):
                    print(f"  library {item.get('id')} -> {item.get('path')}")
            if gs:
                print(f"  global_scripts -> {gs.get('path')}")
        return 0

    if args.command == "backup":
        from mirthcraft.tools import workspace as workspace_tools

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        if not is_tool_allowed("export_backup", profile.policy):
            return _refuse_policy("backup", profile, hint="export_backup not allowed.")
        backup_root = Path(args.out) if args.out else settings.workspace / "backups"

        async def _backup(client: MirthClient) -> dict[str, Any]:
            return await workspace_tools.export_backup(
                client,
                backup_root,
                channel_ids=args.channel_ids,
                library_ids=args.library_ids,
                include_code_templates=not args.channels_only,
                include_global_scripts=not args.channels_only,
            )

        meta = _run_with_client(settings, profile, defaults, _backup)
        if args.json:
            print(json.dumps(meta, indent=2))
        else:
            libs = meta.get("code_template_libraries") or []
            gs = meta.get("global_scripts") or {}
            print(
                f"backup target={meta.get('target')} "
                f"files={len(meta.get('files') or [])} "
                f"libraries={len(libs)} "
                f"global_scripts={len(gs.get('scripts') or [])} "
                f"created_at={meta.get('created_at')}"
            )
            for path in meta.get("files") or []:
                print(f"  channel {path}")
            for lib in libs:
                if isinstance(lib, dict):
                    print(f"  library {lib.get('id')} -> {lib.get('path')}")
            if gs:
                print(f"  global_scripts -> {gs.get('path')}")
        return 0

    if args.command == "topology":
        from mirthcraft.core.topology import TopologyBuilder
        from mirthcraft.tools.discovery import get_channel_topology

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        if args.channel_dir:
            from mirthcraft.tools.authoring import resolve_channel_dir

            channel_path = resolve_channel_dir(
                settings.workspace, channel_dir=args.channel_dir
            )
            base = channel_path / ".mirth_base.xml"
            if not base.is_file():
                print(f"Missing {base}", file=sys.stderr)
                return 1
            meta_id = None
            meta_path = channel_path / "channel.meta.json"
            if meta_path.is_file():
                meta_id = json.loads(meta_path.read_text(encoding="utf-8")).get("id")
            cid = str(meta_id or channel_path.name)
            topo = TopologyBuilder().build_from_channel_xml({cid: base.read_text(encoding="utf-8")})
        else:
            if not is_tool_allowed("get_channel_topology", profile.policy):
                return _refuse_policy(
                    "topology", profile, hint="get_channel_topology not allowed."
                )

            def _topo(client: MirthClient) -> Awaitable[dict[str, Any]]:
                return get_channel_topology(client, channel_ids=args.channel_ids)

            topo = _run_with_client(settings, profile, defaults, _topo)
        if args.json:
            print(json.dumps(topo, indent=2))
        else:
            nodes = topo.get("nodes") or []
            edges = topo.get("edges") or []
            print(f"topology nodes={len(nodes)} edges={len(edges)}")
            for node in nodes[:50]:
                if isinstance(node, dict):
                    print(
                        f"  [{node.get('kind') or node.get('type') or 'node'}] "
                        f"{node.get('id') or node.get('name')}"
                    )
            if len(nodes) > 50:
                print(f"  … {len(nodes) - 50} more")
        return 0

    if args.command == "deploy":
        from mirthcraft.core.audit import AuditLogger
        from mirthcraft.tools.lifecycle import LifecycleResult, deploy_channels

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        audit = AuditLogger(settings.audit_dir, enabled=defaults.audit_enabled)
        if not is_tool_allowed("deploy_channels", profile.policy):
            audit.log(
                tool="deploy_channels",
                environment=profile.key,
                policy=profile.policy.value,
                status="denied",
                params_summary={"channel_ids": list(args.channel_ids), "apply": args.apply},
                detail="CLI deploy denied by policy",
                actor="cli",
            )
            return _refuse_policy("deploy", profile, hint="DEV only.")
        if args.apply and profile.policy != PolicyProfile.DEV:
            audit.log(
                tool="deploy_channels",
                environment=profile.key,
                policy=profile.policy.value,
                status="denied",
                params_summary={"channel_ids": list(args.channel_ids), "apply": True},
                detail="CLI deploy --apply denied by policy",
                actor="cli",
            )
            return _refuse_policy("deploy --apply", profile, hint="DEV only.")

        if not args.apply:
            payload = LifecycleResult(
                ok=True,
                action="undeploy" if args.undeploy else "deploy",
                channel_ids=list(args.channel_ids),
                target=profile.key,
                dry_run=True,
                detail="Dry-run only; server not modified",
            ).as_dict()
            audit.log(
                tool="deploy_channels",
                environment=profile.key,
                policy=profile.policy.value,
                status="ok",
                params_summary={
                    "channel_ids": list(args.channel_ids),
                    "undeploy": args.undeploy,
                    "dry_run": True,
                },
                detail=str(payload.get("detail")),
                actor="cli",
            )
        else:

            async def _deploy(client: MirthClient) -> dict[str, Any]:
                result = await deploy_channels(
                    client,
                    list(args.channel_ids),
                    undeploy=args.undeploy,
                    dry_run=False,
                )
                return result.as_dict()

            try:
                payload = _run_with_client(settings, profile, defaults, _deploy)
                audit.log(
                    tool="deploy_channels",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="ok" if payload.get("ok") else "error",
                    params_summary={
                        "channel_ids": list(args.channel_ids),
                        "undeploy": args.undeploy,
                        "dry_run": False,
                    },
                    detail=str(payload.get("detail") or payload.get("action")),
                    actor="cli",
                )
            except Exception as exc:
                audit.log(
                    tool="deploy_channels",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="error",
                    params_summary={"channel_ids": list(args.channel_ids), "dry_run": False},
                    detail=str(exc),
                    actor="cli",
                )
                raise
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"deploy action={payload.get('action')} ok={payload.get('ok')} "
                f"dry_run={payload.get('dry_run')} "
                f"channels={len(payload.get('channel_ids') or [])}"
            )
            if payload.get("detail"):
                print(payload["detail"])
        return 0 if payload.get("ok") else 1

    if args.command == "control":
        from mirthcraft.core.audit import AuditLogger
        from mirthcraft.tools.lifecycle import LifecycleResult, control_channel

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        audit = AuditLogger(settings.audit_dir, enabled=defaults.audit_enabled)
        if not is_tool_allowed("control_channel", profile.policy):
            audit.log(
                tool="control_channel",
                environment=profile.key,
                policy=profile.policy.value,
                status="denied",
                params_summary={"channel_id": args.channel_id, "action": args.action},
                detail="CLI control denied by policy",
                actor="cli",
            )
            return _refuse_policy("control", profile, hint="DEV only.")
        if args.apply and profile.policy != PolicyProfile.DEV:
            audit.log(
                tool="control_channel",
                environment=profile.key,
                policy=profile.policy.value,
                status="denied",
                params_summary={
                    "channel_id": args.channel_id,
                    "action": args.action,
                    "apply": True,
                },
                detail="CLI control --apply denied by policy",
                actor="cli",
            )
            return _refuse_policy("control --apply", profile, hint="DEV only.")

        if not args.apply:
            payload = LifecycleResult(
                ok=True,
                action=args.action,
                channel_ids=[args.channel_id],
                target=profile.key,
                dry_run=True,
                detail="Dry-run only; server not modified",
            ).as_dict()
            audit.log(
                tool="control_channel",
                environment=profile.key,
                policy=profile.policy.value,
                status="ok",
                params_summary={
                    "channel_id": args.channel_id,
                    "action": args.action,
                    "dry_run": True,
                },
                detail=str(payload.get("detail")),
                actor="cli",
            )
        else:

            async def _control(client: MirthClient) -> dict[str, Any]:
                result = await control_channel(
                    client,
                    args.channel_id,
                    args.action,
                    dry_run=False,
                )
                return result.as_dict()

            try:
                payload = _run_with_client(settings, profile, defaults, _control)
                audit.log(
                    tool="control_channel",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="ok" if payload.get("ok") else "error",
                    params_summary={
                        "channel_id": args.channel_id,
                        "action": args.action,
                        "dry_run": False,
                    },
                    detail=str(payload.get("detail") or payload.get("action")),
                    actor="cli",
                )
            except Exception as exc:
                audit.log(
                    tool="control_channel",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="error",
                    params_summary={
                        "channel_id": args.channel_id,
                        "action": args.action,
                        "dry_run": False,
                    },
                    detail=str(exc),
                    actor="cli",
                )
                raise
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"control action={payload.get('action')} ok={payload.get('ok')} "
                f"dry_run={payload.get('dry_run')} "
                f"channel_id={args.channel_id}"
            )
            if payload.get("detail"):
                print(payload["detail"])
        return 0 if payload.get("ok") else 1

    if args.command == "scaffold":
        from mirthcraft.tools.scaffold import scaffold_channel

        settings, profile, _defaults = resolve_active_profile(_cli_settings(args))
        if not is_tool_allowed("scaffold_channel", profile.policy):
            return _refuse_policy("scaffold", profile, hint="scaffold_channel not allowed.")
        if bool(args.from_channel_dir) == bool(args.from_xml):
            print("Provide exactly one of --from-channel-dir / --from-xml", file=sys.stderr)
            return 2
        try:
            payload = scaffold_channel(
                settings.workspace,
                name=args.name,
                from_channel_dir=args.from_channel_dir,
                from_xml=args.from_xml,
                channel_id=args.channel_id,
                overwrite=args.overwrite,
            )
        except (FileNotFoundError, ValueError, PermissionError, FileExistsError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"scaffold ok={payload.get('ok')} name={payload.get('channel_name')} "
                f"id={payload.get('channel_id')} -> {payload.get('path')}"
            )
        return 0 if payload.get("ok") else 1

    if args.command == "compile":
        from mirthcraft.core.xml_engine import XmlEngine

        channel_dir = Path(args.channel_dir)
        out = Path(args.output) if args.output else channel_dir / "channel.compiled.xml"
        xml_bytes = XmlEngine().compile_channel(channel_dir)
        out.write_bytes(xml_bytes)
        print(f"wrote {out} ({len(xml_bytes)} bytes)")
        return 0

    if args.command == "validate":
        from mirthcraft.tools.workspace import validate_workspace

        settings, _profile, _defaults = resolve_active_profile(_cli_settings(args))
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
            if int(report.get("files_scanned") or 0) == 0 and not args.json:
                print(
                    "hint: empty workspace; run `mirthcraft pull` then validate again",
                    file=sys.stderr,
                )
        return 0 if report.get("ok") else 1

    if args.command == "diff":
        from mirthcraft.tools.authoring import diff_channel

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        against_server = not args.base

        if against_server:

            async def _diff_live(client: MirthClient) -> dict[str, Any]:
                result = await diff_channel(
                    client,
                    settings.workspace,
                    channel_dir=args.channel_dir,
                    against_server=True,
                )
                return result.as_dict()

            payload = _run_with_client(settings, profile, defaults, _diff_live)
        else:

            async def _diff_base() -> dict[str, Any]:
                result = await diff_channel(
                    None,
                    settings.workspace,
                    channel_dir=args.channel_dir,
                    against_server=False,
                )
                return result.as_dict()

            payload = asyncio.run(_diff_base())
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

        settings, profile, _defaults = resolve_active_profile(_cli_settings(args))
        if not is_tool_allowed("prepare_prod_release", profile.policy):
            print(
                f"Refusing prepare-prod-release under policy={profile.policy.value} "
                f"(target={profile.key}). DEV or PROD only.",
                file=sys.stderr,
            )
            return 2
        prod_tree = args.prod_tree_opt or args.prod_tree_pos
        if not prod_tree:
            print(
                "Provide PROD_TREE or --prod-tree (pull workspace root or backup-* dir).",
                file=sys.stderr,
            )
            return 2
        if args.prod_tree_opt and args.prod_tree_pos and args.prod_tree_opt != args.prod_tree_pos:
            print("Conflicting PROD_TREE and --prod-tree values.", file=sys.stderr)
            return 2
        release_result = prepare_prod_release(
            settings.workspace,
            prod_tree,
            channel_ids=args.channel_ids,
            include_code_templates=not args.no_code_templates,
        )
        release_payload = release_result.as_dict()
        if args.json:
            print(json.dumps(release_payload, indent=2))
        else:
            print(
                f"prepare-prod-release ok={release_payload.get('ok')} "
                f"identical={release_payload.get('identical')} "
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
            for note in release_payload.get("notes") or []:
                print(f"  note: {note}")
            if release_payload.get("detail"):
                print(release_payload["detail"])
        return 0 if release_payload.get("ok") and release_payload.get("identical") else 1

    if args.command == "map-channel-ids":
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

    if args.command == "push-global-scripts":
        from mirthcraft.core.audit import AuditLogger
        from mirthcraft.tools.authoring import push_global_scripts

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
        audit = AuditLogger(settings.audit_dir, enabled=defaults.audit_enabled)
        if not is_tool_allowed("push_global_scripts", profile.policy):
            audit.log(
                tool="push_global_scripts",
                environment=profile.key,
                policy=profile.policy.value,
                status="denied",
                params_summary={"apply": args.apply},
                detail="CLI push-global-scripts denied by policy",
                actor="cli",
            )
            return _refuse_policy(
                "push-global-scripts",
                profile,
                hint="push_global_scripts is DEV-only.",
            )

        if not args.apply:

            async def _dry() -> dict[str, Any]:
                result = await push_global_scripts(
                    None,
                    settings.workspace,
                    standards_path=settings.coding_standards_path(),
                    dry_run=True,
                    target=profile.key,
                )
                return result.as_dict()

            payload = asyncio.run(_dry())
            audit.log(
                tool="push_global_scripts",
                environment=profile.key,
                policy=profile.policy.value,
                status="ok" if payload.get("ok") else "blocked",
                params_summary={"dry_run": True},
                detail=str(payload.get("detail") or payload.get("action")),
                actor="cli",
            )
        else:

            async def _push_gs(client: MirthClient) -> dict[str, Any]:
                result = await push_global_scripts(
                    client,
                    settings.workspace,
                    standards_path=settings.coding_standards_path(),
                    dry_run=False,
                    target=profile.key,
                )
                return result.as_dict()

            try:
                payload = _run_with_client(settings, profile, defaults, _push_gs)
                audit.log(
                    tool="push_global_scripts",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="ok" if payload.get("ok") else "error",
                    params_summary={"dry_run": False},
                    detail=str(payload.get("detail") or payload.get("action")),
                    actor="cli",
                )
            except Exception as exc:
                audit.log(
                    tool="push_global_scripts",
                    environment=profile.key,
                    policy=profile.policy.value,
                    status="error",
                    params_summary={"dry_run": False},
                    detail=str(exc),
                    actor="cli",
                )
                raise
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"push-global-scripts action={payload.get('action')} "
                f"ok={payload.get('ok')} bytes={payload.get('compiled_bytes')}"
            )
            if payload.get("detail"):
                print(payload["detail"])
        return 0 if payload.get("ok") else 1

    if args.command == "push":
        from mirthcraft.core.audit import AuditLogger
        from mirthcraft.tools.authoring import prepare_channel_push, push_channel

        settings, profile, defaults = resolve_active_profile(_cli_settings(args))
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
        settings, profile, _defaults = resolve_active_profile(_cli_settings(args))
        registered = registered_tools_for_profile(profile)
        info_payload: dict[str, Any] = {
            "version": __version__,
            "target": profile.key,
            "policy": profile.policy.value,
            "base_url": profile.base_url,
            "workspace": str(settings.workspace),
            "registered_tools": registered,
            "policy_allowed_tools": allowed_tools(profile.policy),
            "allow_server_logs": profile.allow_server_logs,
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

    if args.command == "vault":
        import getpass

        from mirthcraft.core.vault import (
            ProfileVault,
            VaultError,
            VaultProfilePayload,
        )

        vault = ProfileVault(args.vault_dir)
        if args.vault_command == "list":
            rows = [s.as_dict() for s in vault.list_profiles()]
            if args.json:
                print(json.dumps(rows, indent=2))
            elif not rows:
                print(f"No encrypted profiles in {vault.vault_dir}")
            else:
                for row in rows:
                    print(
                        f"- {row['key']} ({row['display_name']}) "
                        f"policy={row['policy']} updated={row['updated_at']}"
                    )
            return 0
        if args.vault_command == "migrate":
            base_settings = _cli_settings(args)
            if args.profile:
                base_settings = base_settings.model_copy(update={"target": args.profile})
            settings, profile, _defaults = resolve_active_profile(base_settings)
            password = resolve_runtime_password(settings, profile)
            if not password:
                print(
                    f"Cannot migrate {profile.key!r}: no password resolved for profile.",
                    file=sys.stderr,
                )
                return 2
            pw1 = getpass.getpass(f"New vault passphrase for '{profile.key}' (min 8 chars): ")
            pw2 = getpass.getpass("Confirm vault passphrase: ")
            if pw1 != pw2:
                print("Passphrases do not match.", file=sys.stderr)
                return 2
            try:
                vault_payload = VaultProfilePayload(
                    key=profile.key,
                    display_name=profile.display_name,
                    base_url=profile.base_url,
                    username=profile.username,
                    password=password,
                    verify_ssl=profile.verify_ssl,
                    ca_bundle_path=profile.ca_bundle_path,
                    policy=profile.policy,
                    allow_server_logs=profile.allow_server_logs,
                    allowed_test_hosts=list(profile.allowed_test_hosts),
                    workspace=profile.workspace,
                    notes=profile.notes,
                )
                summary = vault.save_profile(vault_payload, pw1)
            except (VaultError, ValueError) as exc:
                print(f"Vault migration failed: {exc}", file=sys.stderr)
                return 2
            print(
                f"Encrypted profile '{summary.key}' ({summary.policy.value}) -> {summary.path}\n"
                "Plaintext files were left untouched; remove them manually once verified."
            )
            return 0

    if args.command == "unlock":
        import getpass
        import secrets
        import webbrowser

        import uvicorn

        from mirthcraft.core.vault import ProfileVault, VaultError, VaultSessionStore
        from mirthcraft.core.vault_ui import create_vault_ui_app, resolve_mcp_bearer_token

        if args.web:
            if args.host not in {"127.0.0.1", "localhost", "::1"}:
                print(
                    "Refusing non-loopback --host for Vault UI (ADR-0013 requires 127.0.0.1).",
                    file=sys.stderr,
                )
                return 2
            vault = ProfileVault(args.vault_dir)
            store = VaultSessionStore()
            app, launch_token = create_vault_ui_app(vault, store)
            ui_port = 8765 if args.port == 8080 else args.port
            url = f"http://{args.host}:{ui_port}/?token={launch_token}"
            print(f"MirthCraft Vault & Profile Manager: {url}")
            print("Ctrl+C to lock all unlocked profiles and exit.")
            if not args.no_browser:
                webbrowser.open(url)
            uvicorn.run(app, host=args.host, port=ui_port)
            return 0

        if not args.profile:
            print("Provide a profile key or pass --web.", file=sys.stderr)
            return 2

        transport = args.transport
        if transport == "http":
            transport = "streamable-http"
        is_loopback = args.host in {"127.0.0.1", "localhost", "::1"}
        if transport == "streamable-http" and not is_loopback:
            if not args.allow_remote_bind:
                print(
                    "Refusing non-loopback --host for unlock (pass --allow-remote-bind "
                    "with Bearer auth for container/network binding).",
                    file=sys.stderr,
                )
                return 2
            if args.no_bearer_auth:
                print(
                    "Refusing --allow-remote-bind together with --no-bearer-auth.",
                    file=sys.stderr,
                )
                return 2

        vault = ProfileVault(args.vault_dir)
        passphrase = getpass.getpass(f"Vault passphrase for '{args.profile}': ")
        try:
            unlocked_payload = vault.load_profile(args.profile, passphrase)
        except VaultError as exc:
            print(f"Unlock failed: {exc}", file=sys.stderr)
            return 2
        env_prof, runtime_pw = unlocked_payload.to_environment_profile()
        server = create_mcp_server(
            _cli_settings(args), runtime_profile=(env_prof, runtime_pw)
        )
        if transport == "streamable-http":
            token = None
            if not args.no_bearer_auth:
                token = resolve_mcp_bearer_token() or secrets.token_urlsafe(24)
                print(
                    f"Unlocked '{env_prof.key}' ({env_prof.policy.value}) in RAM.\n"
                    f"MCP endpoint: http://{args.host}:{args.port}{args.path}\n"
                    f"Authorization: Bearer {token}\n"
                    "Credentials stay in RAM only (Ctrl+C to lock and exit).",
                    file=sys.stderr,
                )
            run_streamable_http_server(
                server,
                host=args.host,
                port=args.port,
                path=args.path,
                bearer_token=token,
            )
        else:
            server.run(transport="stdio")
        return 0

    if args.command in {None, "start"} or (args.command == "ui" and not args.legacy_v04):
        import webbrowser

        import uvicorn

        from mirthcraft.core.control_center import create_control_center_app
        from mirthcraft.core.tray import start_tray_icon

        host = getattr(args, "host", "127.0.0.1")
        port = getattr(args, "port", 8765)
        home_dir = getattr(args, "home", None)
        no_browser = getattr(args, "no_browser", False)
        use_tray = getattr(args, "tray", False)

        if host not in {"127.0.0.1", "localhost", "::1"}:
            print(
                "Refusing non-loopback --host for Control Center (requires 127.0.0.1).",
                file=sys.stderr,
            )
            return 2

        hub_app, state = create_control_center_app(home_dir=home_dir, host=host, port=port)
        launch_url = f"http://{host}:{port}/?token={state.launch_token}"
        print(f"MirthCraft Control Center: {launch_url}")
        print(f"MCP Gateway endpoint:      http://{host}:{port}/mcp")
        print("Ctrl+C to lock Master Vault and exit.")

        config = uvicorn.Config(hub_app, host=host, port=port)
        uv_server = uvicorn.Server(config)

        if use_tray:
            def _tray_lock() -> None:
                state.session.lock()
                state.revoke_all_mcp_tokens()

            ok_tray, tray_msg = start_tray_icon(
                open_url=state.mint_launch_url,
                on_lock=_tray_lock,
                on_quit=lambda: setattr(uv_server, "should_exit", True),
            )
            print(f"Tray: {tray_msg}", file=sys.stderr if not ok_tray else sys.stdout)

        if not no_browser:
            webbrowser.open(launch_url)
        uv_server.run()
        return 0

    if args.command == "connect":
        import time as _time

        import httpx

        hub_url = args.hub_url.rstrip("/")
        try:
            health_resp = httpx.get(f"{hub_url}/health", timeout=3.0)
            health = health_resp.json()
        except Exception:  # noqa: BLE001
            msg = (
                f"MirthCraft Control Center is not running at {hub_url}. "
                "Start it with: uvx mirthcraft"
            )
            if args.json:
                print(json.dumps({"ok": False, "detail": msg}))
            else:
                print(msg, file=sys.stderr)
            return 2

        if not health.get("unlocked"):
            print(
                f"Control Center is running at {hub_url}, waiting for you to unlock "
                "the Master Vault and approve this client...",
                file=sys.stderr,
            )

        req_resp = httpx.post(
            f"{hub_url}/api/pair/request",
            json={"client_name": args.name},
            timeout=5.0,
        )
        req_data = req_resp.json()
        if not req_data.get("ok"):
            print(req_data.get("detail") or "Pairing request failed", file=sys.stderr)
            return 2

        rid = req_data["request_id"]
        code = req_data["code"]
        print(
            f"Pairing code: {code}\n"
            f"Open {hub_url} in your browser and click [Approve] for '{args.name}'.",
            file=sys.stderr,
        )
        deadline = _time.monotonic() + max(5, args.timeout)
        while _time.monotonic() < deadline:
            poll = httpx.get(f"{hub_url}/api/pair/poll/{rid}", timeout=5.0).json()
            status = poll.get("status")
            if status == "approved":
                if args.json:
                    print(json.dumps(poll, indent=2))
                else:
                    print(
                        f"Approved!\nMCP URL: {poll['mcp_url']}\n"
                        f"Authorization: Bearer {poll['token']}"
                    )
                return 0
            if status in {"denied", "expired"}:
                if args.json:
                    print(json.dumps(poll, indent=2))
                else:
                    print(f"Pairing {status}.", file=sys.stderr)
                return 1
            _time.sleep(1.0)
        print("Pairing timed out waiting for browser approval.", file=sys.stderr)
        return 1

    if args.command == "ui":
        import webbrowser

        import uvicorn

        from mirthcraft.core.vault import ProfileVault, VaultSessionStore
        from mirthcraft.core.vault_ui import create_vault_ui_app

        if args.host not in {"127.0.0.1", "localhost", "::1"}:
            print(
                "Refusing non-loopback --host for Vault UI (ADR-0013 requires 127.0.0.1).",
                file=sys.stderr,
            )
            return 2
        vault = ProfileVault(args.vault_dir)
        store = VaultSessionStore()
        app, launch_token = create_vault_ui_app(vault, store)
        url = f"http://{args.host}:{args.port}/?token={launch_token}"
        print(f"MirthCraft Vault & Profile Manager (legacy v0.4): {url}")
        print("Ctrl+C to lock all unlocked profiles and exit.")
        if not args.no_browser:
            webbrowser.open(url)
        uvicorn.run(app, host=args.host, port=args.port)
        return 0

    if args.command == "serve":
        from mirthcraft.core.vault_ui import resolve_mcp_bearer_token

        transport = args.transport
        server = create_mcp_server(_cli_settings(args))
        if transport == "http":
            transport = "streamable-http"
        if transport == "streamable-http":
            run_streamable_http_server(
                server,
                host=args.host,
                port=args.port,
                path=args.path,
                bearer_token=resolve_mcp_bearer_token(),
            )
        else:
            server.run(transport="stdio")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
