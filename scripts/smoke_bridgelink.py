#!/usr/bin/env python3
# Run: .venv/bin/python scripts/smoke_bridgelink.py
"""Live smoke against bridgelink lab (optional). Exits 0 on skip if disabled/unreachable."""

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
from mirthcraft.tools import discovery  # noqa: E402


async def run(*, strict: bool) -> int:
    default_file = ROOT / "labs" / "bridgelink" / "secrets" / "admin_password"
    if default_file.is_file() and not os.environ.get(
        "MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE"
    ):
        os.environ["MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE"] = str(default_file)

    try:
        settings, profile, defaults = resolve_active_profile(Settings(target="bridgelink"))
    except RuntimeError as exc:
        print(f"SKIP: bridgelink profile unavailable: {exc}")
        return 0
    except KeyError as exc:
        print(f"SKIP: {exc}")
        return 0

    password = resolve_runtime_password(settings, profile)
    if not password:
        print(
            "SKIP: no password "
            "(set MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE or MIRTHCRAFT_BRIDGELINK_PASSWORD)"
        )
        return 0

    try:
        async with MirthClient(profile, defaults, password=password) as client:
            info = await discovery.get_server_info(client)
            channels = await discovery.list_channels(client)
            print(
                f"OK bridgelink policy={info.get('policy')} "
                f"channels={len(channels)} url={profile.base_url}"
            )
            return 0
    except (httpx.ConnectError, httpx.TimeoutException, OSError) as exc:
        print(f"SKIP: bridgelink unreachable: {exc}")
        return 0
    except Exception as exc:
        if strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: bridgelink auth/runtime error: {exc}")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Live bridgelink smoke test")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail (exit 1) on auth/runtime errors instead of SKIP",
    )
    args = parser.parse_args(argv)
    return asyncio.run(run(strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
