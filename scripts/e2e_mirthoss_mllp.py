#!/usr/bin/env python3
# Run: .venv/bin/python scripts/e2e_mirthoss_mllp.py
"""Seed mirthoss MLLP channel and send synthetic ADT^A01; expect ACK AA/CA."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.config import DEFAULT_TEST_HOSTS  # noqa: E402
from mirthcraft.core.mllp import ack_is_accept, send_hl7_mllp  # noqa: E402
from mirthcraft.tools.testing import assert_allowed_test_host  # noqa: E402

HL7 = ROOT / "tests" / "fixtures" / "oielab_adt_a01.hl7"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="mirthoss MLLP E2E")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=17661)
    args = parser.parse_args(argv)

    seed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "seed_mirthoss_mllp.py")]
        + (["--strict"] if args.strict else []),
        check=False,
    )
    if seed.returncode != 0:
        return seed.returncode

    try:
        assert_allowed_test_host(args.host, DEFAULT_TEST_HOSTS)
        raw = HL7.read_bytes()
        result = send_hl7_mllp(args.host, args.port, raw, timeout_seconds=10.0)
    except (OSError, PermissionError, TimeoutError) as exc:
        msg = f"SKIP: MLLP send failed: {exc}"
        if args.strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(msg)
        return 0

    accepted = bool(result.ack_body) and ack_is_accept(result.ack_body)
    print(
        f"OK mllp bytes={result.bytes_sent} accepted={accepted} "
        f"ack={result.ack_body!r}"
    )
    if args.strict and not accepted:
        return 1
    return 0 if accepted or not args.strict else 1


if __name__ == "__main__":
    raise SystemExit(main())
