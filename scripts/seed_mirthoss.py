#!/usr/bin/env python3
# Run: .venv/bin/python scripts/seed_mirthoss.py
"""Idempotently seed a synthetic sample channel on mirthoss (no real PHI)."""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.client.mirth_api import MirthApiError, MirthClient  # noqa: E402
from mirthcraft.config import Settings, resolve_active_profile, resolve_runtime_password  # noqa: E402

SAMPLE_NAME = "mirthoss-sample-adt"
SAMPLE_XML = ROOT / "tests" / "fixtures" / "sample_channel.xml"


def _prepare_xml() -> str:
    raw = SAMPLE_XML.read_text(encoding="utf-8")
    channel_id = str(uuid.uuid4())
    xml = re.sub(r"<id>[^<]+</id>", f"<id>{channel_id}</id>", raw, count=1)
    return re.sub(r"<name>[^<]+</name>", f"<name>{SAMPLE_NAME}</name>", xml, count=1)


async def run(*, strict: bool) -> int:
    default_file = ROOT / "labs" / "mirthoss" / "secrets" / "admin_password"
    if default_file.is_file() and not os.environ.get("MIRTHCRAFT_MIRTH_PASSWORD_FILE"):
        os.environ["MIRTHCRAFT_MIRTH_PASSWORD_FILE"] = str(default_file)

    try:
        settings, profile, defaults = resolve_active_profile(Settings(target="mirth_oss"))
    except (RuntimeError, KeyError) as exc:
        print(f"SKIP: mirth_oss unavailable: {exc}")
        return 0

    password = resolve_runtime_password(settings, profile)
    if not password:
        print("SKIP: no mirthoss password")
        return 0

    try:
        async with MirthClient(profile, defaults, password=password) as client:
            channels = await client.list_channels()
            existing = [c for c in channels if str(c.get("name")) == SAMPLE_NAME]
            if existing:
                print(
                    f"OK already seeded name={SAMPLE_NAME} "
                    f"id={existing[0].get('id')} channels={len(channels)}"
                )
                return 0
            ok = await client.create_channel(_prepare_xml())
            if not ok:
                print("FAIL: create_channel returned false", file=sys.stderr)
                return 1
            channels = await client.list_channels()
            print(f"OK seeded name={SAMPLE_NAME} channels={len(channels)}")
            return 0
    except (httpx.ConnectError, httpx.TimeoutException, OSError) as exc:
        print(f"SKIP: mirthoss unreachable: {exc}")
        return 0
    except (MirthApiError, PermissionError) as exc:
        if strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: {exc}")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic channel on mirthoss")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    return asyncio.run(run(strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
