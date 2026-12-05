#!/usr/bin/env python3
# Run: .venv/bin/python scripts/seed_mirthoss_mllp.py
"""Idempotently install + deploy mirthoss-hl7-adt-mllp (TCP/MLLP :6661 → host :17661)."""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.client.mirth_api import MirthApiError, MirthClient  # noqa: E402
from mirthcraft.config import Settings, resolve_active_profile, resolve_runtime_password  # noqa: E402
from mirthcraft.core.xml_safe import fromstring_safe, local_name  # noqa: E402
from mirthcraft.tools.lifecycle import control_channel, deploy_channels  # noqa: E402

CHANNEL_NAME = "mirthoss-hl7-adt-mllp"
FIXTURE = ROOT / "tests" / "fixtures" / "mirthoss-hl7-adt-mllp.xml"
OUT_DIR = "/opt/connect/appdata/mirthoss-hl7-out"


def _channel_id_from_xml(xml: str) -> str:
    root = fromstring_safe(xml.encode("utf-8"))
    for child in root:
        if local_name(child.tag) == "id" and child.text:
            return child.text.strip()
    raise ValueError("fixture missing <id>")


def _ensure_outdir() -> None:
    subprocess.run(
        [
            "docker",
            "exec",
            "mirthoss-connect",
            "mkdir",
            "-p",
            OUT_DIR,
        ],
        check=False,
        capture_output=True,
    )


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

    xml = FIXTURE.read_text(encoding="utf-8")
    channel_id = _channel_id_from_xml(xml)
    _ensure_outdir()

    try:
        async with MirthClient(profile, defaults, password=password) as client:
            channels = await client.list_channels()
            by_name = {str(c.get("name")): str(c.get("id")) for c in channels}
            by_id = {str(c.get("id")) for c in channels}
            if channel_id in by_id or CHANNEL_NAME in by_name:
                existing_id = by_name.get(CHANNEL_NAME, channel_id)
                await client.update_channel(existing_id, xml, override=True)
                channel_id = existing_id
                print(f"OK updated channel id={channel_id}")
            else:
                ok = await client.create_channel(xml)
                if not ok:
                    print("FAIL: create_channel returned false", file=sys.stderr)
                    return 1
                print(f"OK created channel id={channel_id}")

            deployed = await deploy_channels(client, [channel_id], dry_run=False)
            started = await control_channel(client, channel_id, "start", dry_run=False)
            print(
                f"OK deploy={deployed.ok} start={started.ok} "
                f"name={CHANNEL_NAME} mllp=127.0.0.1:17661"
            )
            if (not deployed.ok or not started.ok) and strict:
                return 1
            return 0
    except (httpx.ConnectError, httpx.TimeoutException, OSError) as exc:
        print(f"SKIP: mirthoss unreachable: {exc}")
        return 0
    except (MirthApiError, PermissionError, ValueError) as exc:
        if strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: {exc}")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed/deploy mirthoss MLLP ADT channel")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    return asyncio.run(run(strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
