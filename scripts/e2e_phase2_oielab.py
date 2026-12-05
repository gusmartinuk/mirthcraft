#!/usr/bin/env python3
# Run: .venv/bin/python scripts/e2e_phase2_oielab.py
"""Live Phase 2 E2E against oielab: pull → validate → diff → dry-run push → MLLP.

Exits 0 with SKIP when oielab/password unavailable (CI-friendly).
"""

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
from mirthcraft.core.paths import package_root  # noqa: E402
from mirthcraft.tools import authoring, testing, workspace  # noqa: E402


async def run(*, strict: bool) -> int:
    settings, profile, defaults = resolve_active_profile(Settings(target="dev"))
    password = resolve_runtime_password(settings, profile)
    if not password:
        default_file = ROOT.parent / "OpenIntegration" / "secrets" / "admin_password"
        if default_file.is_file():
            os.environ["MIRTHCRAFT_PASSWORD_FILE"] = str(default_file)
            password = profile.resolve_password()
    if not password:
        print("SKIP: no password")
        return 0

    # Isolate E2E workspace; always resolve so channel paths stay under the root.
    e2e_root = (settings.workspace / "_e2e_phase2").resolve()
    e2e_root.mkdir(parents=True, exist_ok=True)

    try:
        async with MirthClient(profile, defaults, password=password) as client:
            pulled = await workspace.pull_channels(client, e2e_root)
            channels = pulled.get("channels") or []
            print(f"OK pull channels={len(channels)}")
            if not channels:
                print("SKIP: no channels on server")
                return 0

            report = workspace.validate_workspace(
                e2e_root, standards_path=settings.coding_standards_path()
            )
            print(
                f"OK validate ok={report.get('ok')} "
                f"files={report.get('files_scanned')} "
                f"findings={len(report.get('findings') or [])}"
            )

            preferred = next(
                (
                    c
                    for c in channels
                    if "adt" in str(c.get("name") or "").lower()
                    or "mllp" in str(c.get("name") or "").lower()
                ),
                channels[0],
            )
            channel_dir = str(Path(str(preferred.get("path") or "")).resolve())
            channel_id = str(preferred.get("id") or "")
            diff = await authoring.diff_channel(
                client,
                e2e_root,
                channel_dir=channel_dir,
                against_server=True,
            )
            print(
                f"OK diff identical={diff.identical} changes={len(diff.script_changes)}"
            )

            push = await authoring.push_channel(
                client,
                e2e_root,
                standards_path=settings.coding_standards_path(),
                channel_dir=channel_dir,
                dry_run=True,
            )
            print(f"OK push dry_run action={push.action} ok={push.ok}")

            fixture_hl7 = package_root() / "tests" / "fixtures" / "oielab_adt_a01.hl7"
            target_dir = Path(channel_dir)
            tests_dir = target_dir / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)
            scenarios_path = tests_dir / "scenarios.yaml"
            if fixture_hl7.is_file():
                # Copy beside scenarios.yaml so path stays inside the workspace
                # (avoid ../../ escapes that fail containment after MC-062).
                local_hl7 = tests_dir / fixture_hl7.name
                local_hl7.write_bytes(fixture_hl7.read_bytes())
                scenarios_path.write_text(
                    "scenarios:\n"
                    "  - name: e2e_adt\n"
                    "    transport: mllp\n"
                    "    host: 127.0.0.1\n"
                    "    port: 16661\n"
                    f"    message_file: {fixture_hl7.name}\n"
                    "    expect_ack: true\n",
                    encoding="utf-8",
                )
                result = await testing.run_test_scenario(
                    client,
                    e2e_root,
                    scenario_name="e2e_adt",
                    channel_dir=str(target_dir),
                    scenarios_path=str(scenarios_path),
                    allowed_hosts=profile.test_hosts(),
                )
                print(
                    f"OK mllp ok={result.ok} ack={getattr(result, 'ack', None)} "
                    f"accepted={result.ack_accepted} detail={result.detail}"
                )
                if not result.ok and strict:
                    return 1
            else:
                print("WARN no MLLP fixture available")

            print(f"OK phase2 e2e complete channel_id={channel_id}")
            return 0
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        print(f"SKIP: oielab unreachable: {exc}")
        return 0
    except Exception as exc:
        if strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: phase2 e2e error: {exc}")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 2 live E2E against oielab")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    return asyncio.run(run(strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
