#!/usr/bin/env python3
"""Prepare a local demo workspace for OPS-012 OBS recording (no Admin JS shells).

Option C: Scene 2 edits channel-level ``preprocessor.js`` (always present),
so OIE Admin filter/transformer clicks are not required.

Usage (from repo root, with oielab up)::

    make seed-demo
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEMO_HOME = Path.home() / ".mirthcraft-demo"
ADT_ID = "ca3ba3d7-9188-45ee-a230-4c2a7af2a12e"
ADT_SLUG = "oielab-hl7-adt-mllp-ca3ba3d7"
FIXTURE_HL7 = ROOT / "tests" / "fixtures" / "oielab_adt_a01.hl7"


def _default_password_file() -> Path:
    env = os.environ.get("MIRTHCRAFT_PASSWORD_FILE")
    if env:
        return Path(env).expanduser()
    return (ROOT.parent / "OpenIntegration" / "secrets" / "admin_password").resolve()


async def _seed(demo_home: Path, password_file: Path, *, empty_channels: bool) -> int:
    from mirthcraft.client.mirth_api import MirthClient
    from mirthcraft.config import Settings, resolve_active_profile, resolve_runtime_password
    from mirthcraft.tools import diagnostics
    from mirthcraft.tools.workspace import pull_channels

    workspace = demo_home / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    (demo_home / "audit").mkdir(parents=True, exist_ok=True)

    if empty_channels and (workspace / "channels").exists():
        shutil.rmtree(workspace / "channels")

    os.environ.setdefault("MIRTHCRAFT_TARGET", "dev")
    os.environ["MIRTHCRAFT_WORKSPACE"] = str(workspace)
    os.environ["MIRTHCRAFT_PASSWORD_FILE"] = str(password_file)
    if "MIRTHCRAFT_VERIFY_SSL" not in os.environ:
        os.environ["MIRTHCRAFT_VERIFY_SSL"] = "false"

    settings, profile, defaults = resolve_active_profile(Settings())
    password = resolve_runtime_password(settings, profile)
    if not password:
        print(f"seed-demo: no password resolved from {password_file}", file=sys.stderr)
        return 1

    async with MirthClient(profile, defaults, password=password) as client:
        pull = await pull_channels(client, workspace)
        stats = await diagnostics.get_channel_stats(client, channel_id=ADT_ID)

    channel_dir = workspace / "channels" / ADT_SLUG
    if not channel_dir.is_dir():
        # slug may differ if name/id mapping changes; find by id suffix
        matches = list((workspace / "channels").glob(f"*-{ADT_ID[:8]}"))
        if not matches:
            print("seed-demo: ADT channel folder missing after pull", file=sys.stderr)
            return 1
        channel_dir = matches[0]

    tests_dir = channel_dir / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    if FIXTURE_HL7.is_file():
        shutil.copy2(FIXTURE_HL7, tests_dir / "oielab_adt_a01.hl7")
    (tests_dir / "scenarios.yaml").write_text(
        "\n".join(
            [
                "# Synthetic demo scenarios for OPS-012 (no real PHI).",
                "scenarios:",
                "  - name: adt_a01_smoke",
                "    transport: mllp",
                "    host: 127.0.0.1",
                "    port: 16661",
                "    message_file: oielab_adt_a01.hl7",
                "    expect_ack: true",
                f"    channel_id: {ADT_ID}",
                "",
            ]
        ),
        encoding="utf-8",
    )

    pre = channel_dir / "scripts" / "preprocessor.js"
    if pre.is_file():
        text = pre.read_text(encoding="utf-8")
        if "mirthcraft demo baseline" not in text:
            # Keep server script intact; Scene 2 edits this file on camera.
            pass

    mcp_env = demo_home / "mcp-env.json"
    mcp_env.write_text(
        "{\n"
        '  "MIRTHCRAFT_TARGET": "dev",\n'
        '  "MIRTHCRAFT_VERIFY_SSL": "false",\n'
        f'  "MIRTHCRAFT_PASSWORD_FILE": "{password_file}",\n'
        f'  "MIRTHCRAFT_WORKSPACE": "{workspace}"\n'
        "}\n",
        encoding="utf-8",
    )

    print("seed-demo: ok")
    print(f"  demo_home:  {demo_home}")
    print(f"  workspace:  {workspace}")
    print(f"  pulled:     {len(pull.get('channels') or [])} channels")
    print(f"  adt_stats:  {stats}")
    print(f"  mcp_env:    {mcp_env}")
    print()
    print("OBS Scene 2 prompt (option C, no Admin JS shells):")
    print(
        '  Pull the HL7 ADT channel, edit scripts/preprocessor.js to log '
        '"ADT preprocess", validate, diff, dry-run push, then apply + deploy.'
    )
    print("MLLP check: cd ../OpenIntegration && make send-hl7")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo-home",
        type=Path,
        default=DEFAULT_DEMO_HOME,
        help=f"Demo home directory (default {DEFAULT_DEMO_HOME})",
    )
    parser.add_argument(
        "--password-file",
        type=Path,
        default=None,
        help="OIE admin password file (default OpenIntegration/secrets/admin_password)",
    )
    parser.add_argument(
        "--empty-channels",
        action="store_true",
        help="Delete workspace/channels before pull so pull_channels is visible on camera",
    )
    args = parser.parse_args()
    password_file = (args.password_file or _default_password_file()).expanduser().resolve()
    if not password_file.is_file():
        print(f"seed-demo: password file missing: {password_file}", file=sys.stderr)
        return 1
    try:
        home = args.demo_home.expanduser().resolve()
        return asyncio.run(_seed(home, password_file, empty_channels=args.empty_channels))
    except Exception as exc:  # noqa: BLE001
        print(f"seed-demo: failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
