#!/usr/bin/env python3
# Run: .venv/bin/python scripts/smoke_oielab.py
"""Live smoke against sibling oielab (optional). Exits 0 on skip if unreachable."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.client.mirth_api import MirthApiError, MirthClient  # noqa: E402
from mirthcraft.config import Settings, resolve_active_profile  # noqa: E402
from mirthcraft.core.redactor import Redactor  # noqa: E402
from mirthcraft.tools import diagnostics, discovery  # noqa: E402


async def run() -> int:
    settings, profile, defaults = resolve_active_profile(Settings(target="dev"))
    password = settings.password or profile.resolve_password()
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
                # Best-effort message search (may be empty)
                try:
                    errs = await diagnostics.search_error_messages(
                        client, redactor, cid, limit=5
                    )
                    print(f"OK error_messages={len(errs)} (redacted)")
                except MirthApiError as exc:
                    print(f"WARN search_error_messages: {exc}")
            return 0
    except Exception as exc:  # noqa: BLE001
        print(f"SKIP: oielab unreachable or auth failed: {exc}")
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
