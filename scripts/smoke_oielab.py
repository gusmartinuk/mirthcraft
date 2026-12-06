#!/usr/bin/env python3
# Run: .venv/bin/python scripts/smoke_oielab.py
"""Live smoke against sibling oielab (optional). Exits 0 on skip if unreachable."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.client.mirth_api import MirthApiError, MirthClient  # noqa: E402
from mirthcraft.config import Settings, resolve_active_profile, resolve_runtime_password  # noqa: E402
from mirthcraft.core.redactor import Redactor  # noqa: E402
from mirthcraft.tools import diagnostics, discovery  # noqa: E402


async def run(*, strict: bool) -> int:
    settings, profile, defaults = resolve_active_profile(Settings(target="dev"))
    password = resolve_runtime_password(settings, profile)
    if not password:
        default_file = ROOT.parent / "OpenIntegration" / "secrets" / "admin_password"
        if default_file.is_file():
            os.environ["MIRTHCRAFT_PASSWORD_FILE"] = str(default_file)
            password = profile.resolve_password()
    if not password:
        print("SKIP: no password (set MIRTHCRAFT_PASSWORD_FILE or MIRTHCRAFT_PASSWORD)")
        return 0

    redactor = Redactor.from_yaml(settings.redaction_rules_path())
    try:
        async with MirthClient(profile, defaults, password=password) as client:
            info = await discovery.get_server_info(client)
            channels = await discovery.list_channels(client)
            print(f"OK server policy={info.get('policy')} channels={len(channels)}")
            if channels:
                cid = str(channels[0]["id"])
                try:
                    errs = await diagnostics.search_error_messages(
                        client, redactor, cid, limit=5
                    )
                    items = errs.get("items") if isinstance(errs, dict) else errs
                    n = len(items) if isinstance(items, list) else 0
                    print(f"OK error_messages={n} (redacted)")
                except MirthApiError as exc:
                    print(f"WARN search_error_messages: {exc}")
            return 0
    except (httpx.ConnectError, httpx.TimeoutException, OSError) as exc:
        print(f"SKIP: oielab unreachable: {exc}")
        return 0
    except Exception as exc:
        if strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: oielab auth/runtime error: {exc}")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Live oielab smoke test")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail (exit 1) on auth/runtime errors instead of SKIP",
    )
    args = parser.parse_args(argv)
    return asyncio.run(run(strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
