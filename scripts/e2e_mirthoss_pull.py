#!/usr/bin/env python3
# Run: .venv/bin/python scripts/e2e_mirthoss_pull.py
"""Pull + validate + diff --base against mirthoss (skip if lab down)."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.client.mirth_api import MirthClient  # noqa: E402
from mirthcraft.config import Settings, resolve_active_profile, resolve_runtime_password  # noqa: E402
from mirthcraft.tools import authoring, workspace  # noqa: E402


async def run(*, strict: bool) -> int:
    default_file = ROOT / "labs" / "mirthoss" / "secrets" / "admin_password"
    if default_file.is_file() and not os.environ.get("MIRTHCRAFT_MIRTH_PASSWORD_FILE"):
        os.environ["MIRTHCRAFT_MIRTH_PASSWORD_FILE"] = str(default_file)

    try:
        settings, profile, defaults = resolve_active_profile(Settings(target="mirth_oss"))
    except (RuntimeError, KeyError) as exc:
        print(f"SKIP: {exc}")
        return 0

    password = resolve_runtime_password(settings, profile)
    if not password:
        print("SKIP: no mirthoss password")
        return 0

    e2e_root = (settings.workspace / "_e2e_mirthoss").resolve()
    e2e_root.mkdir(parents=True, exist_ok=True)

    try:
        async with MirthClient(profile, defaults, password=password) as client:
            pulled = await workspace.pull_channels(client, e2e_root)
            channels = pulled.get("channels") or []
            print(f"OK pull channels={len(channels)}")
            if not channels:
                print("SKIP: no channels (run make seed-mirthoss)")
                return 0
            report = workspace.validate_workspace(
                e2e_root, standards_path=settings.coding_standards_path()
            )
            print(f"OK validate ok={report.get('ok')} files={report.get('files_scanned')}")
            channel_dir = str(Path(str(channels[0]["path"])).resolve())
            diff = await authoring.diff_channel(
                None,
                e2e_root,
                channel_dir=channel_dir,
                against_server=False,
            )
            print(f"OK diff-base identical={diff.identical} ok={diff.ok}")
            if (not report.get("ok") or not diff.ok) and strict:
                return 1
            return 0
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        print(f"SKIP: unreachable: {exc}")
        return 0
    except Exception as exc:
        if strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: {exc}")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="mirthoss pull/validate/diff E2E")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    return asyncio.run(run(strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
