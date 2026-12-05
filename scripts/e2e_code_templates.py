#!/usr/bin/env python3
# Run: .venv/bin/python scripts/e2e_code_templates.py --target mirth_oss --strict
"""Live E2E: seed → pull code templates → edit → dry-run push."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import tempfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from seed_code_templates import (  # noqa: E402
    SAMPLE_LIB_NAME,
    SAMPLE_TMPL_NAME,
    seed_target,
)

from mirthcraft.client.mirth_api import MirthApiError, MirthClient  # noqa: E402
from mirthcraft.config import Settings, resolve_active_profile, resolve_runtime_password  # noqa: E402
from mirthcraft.tools import authoring, workspace  # noqa: E402


def _password_bootstrap(target: str) -> None:
    if target == "mirth_oss":
        default_file = ROOT / "labs" / "mirthoss" / "secrets" / "admin_password"
        if default_file.is_file() and not os.environ.get("MIRTHCRAFT_MIRTH_PASSWORD_FILE"):
            os.environ["MIRTHCRAFT_MIRTH_PASSWORD_FILE"] = str(default_file)
        return
    default_file = ROOT.parent / "OpenIntegration" / "secrets" / "admin_password"
    if default_file.is_file() and not os.environ.get("MIRTHCRAFT_PASSWORD_FILE"):
        os.environ["MIRTHCRAFT_PASSWORD_FILE"] = str(default_file)


async def run_one(target: str, *, strict: bool) -> int:
    _password_bootstrap(target)
    seeded = await seed_target(target, strict=strict)
    if seeded != 0:
        return seeded

    try:
        settings, profile, defaults = resolve_active_profile(Settings(target=target))
    except (RuntimeError, KeyError) as exc:
        print(f"SKIP: target={target} unavailable: {exc}")
        return 0
    password = resolve_runtime_password(settings, profile)
    if not password:
        print(f"SKIP: target={target} no password")
        return 0

    e2e_root = Path(tempfile.mkdtemp(prefix=f"mc-e2e-tmpl-{target}-"))
    try:
        async with MirthClient(profile, defaults, password=password) as client:
            pulled = await workspace.pull_code_templates(client, e2e_root)
            libraries = pulled.get("libraries") or []
            sample = next(
                (item for item in libraries if SAMPLE_LIB_NAME in str(item.get("name") or "")),
                None,
            )
            if sample is None:
                # fall back: match by path slug
                sample = next(
                    (
                        item
                        for item in libraries
                        if "mirthcraft-sample-helpers" in str(item.get("path") or "")
                    ),
                    None,
                )
            if sample is None:
                msg = f"FAIL: sample library not pulled target={target} libraries={libraries}"
                if strict:
                    print(msg, file=sys.stderr)
                    return 1
                print(f"SKIP: {msg}")
                return 0

            lib_dir = Path(str(sample["path"]))
            slug = lib_dir.name
            js_candidates = sorted(lib_dir.glob("*.js"))
            js_path = next(
                (p for p in js_candidates if SAMPLE_TMPL_NAME.lower() in p.stem.lower()),
                js_candidates[0] if js_candidates else None,
            )
            if js_path is None:
                print(f"FAIL: no template js under {lib_dir}", file=sys.stderr)
                return 1
            original = js_path.read_text(encoding="utf-8")
            js_path.write_text(
                original.rstrip() + "\n// mirthcraft e2e marker\n",
                encoding="utf-8",
            )
            print(f"OK pull target={target} library={slug} js={js_path.name}")

            pushed = await authoring.push_code_template(
                client,
                e2e_root,
                standards_path=settings.coding_standards_path(),
                library_slug=slug,
                template_slug=js_path.stem,
                dry_run=True,
            )
            print(
                f"OK push dry_run target={target} action={pushed.action} "
                f"ok={pushed.ok} template_id={pushed.template_id}"
            )
            if not pushed.ok and strict:
                print(pushed.detail, file=sys.stderr)
                return 1
            return 0 if pushed.ok else 1
    except (httpx.ConnectError, httpx.TimeoutException, OSError) as exc:
        print(f"SKIP: target={target} unreachable: {exc}")
        return 0
    except (MirthApiError, PermissionError, ValueError, FileNotFoundError) as exc:
        if strict:
            print(f"FAIL: target={target} {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: target={target} {exc}")
        return 0


async def run(*, targets: list[str], strict: bool) -> int:
    code = 0
    for target in targets:
        rc = await run_one(target, strict=strict)
        if rc != 0:
            code = rc
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E2E code template pull/push dry-run")
    parser.add_argument(
        "--target",
        action="append",
        dest="targets",
        choices=("dev", "mirth_oss"),
        default=None,
    )
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    targets = args.targets or ["dev", "mirth_oss"]
    return asyncio.run(run(targets=targets, strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
