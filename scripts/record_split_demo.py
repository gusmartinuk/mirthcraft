#!/usr/bin/env python3
"""Automated split-screen demo recorder: OpenHands (left) + OIE Web Admin (right).

Uses Playwright with the host's installed Google Chrome (/usr/bin/google-chrome)
to record two 960x1080 browser contexts simultaneously (bypassing X-Frame-Options
cleanly because each pane is its own top-level origin), then stitches them
side-by-side into a 1920x1080 MP4 via ffmpeg, with optional narration audio.

Run via the isolated local tooling venv:
    .tools/video-venv/bin/python scripts/record_split_demo.py --smoke
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

DEFAULT_LEFT_URL = "http://127.0.0.1:8000"
DEFAULT_RIGHT_URL = "https://127.0.0.1:18443/oie-webadmin/"
DEFAULT_CHROME = "/usr/bin/google-chrome"
DEFAULT_OUT = Path("scratch/video/mirthcraft-split-demo.mp4")


def _check_prereqs(chrome_path: str) -> None:
    if not Path(chrome_path).is_file():
        raise SystemExit(f"Chrome binary not found at {chrome_path}")
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg not found in PATH")


def _stitch_split_screen(
    *,
    left_webm: Path,
    right_webm: Path,
    output_mp4: Path,
    audio_path: Path | None = None,
) -> None:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    # Scale/pad both halves to 960x1080 and stack horizontally into 1920x1080.
    filter_complex = (
        "[0:v]scale=960:1080:force_original_aspect_ratio=decrease,"
        "pad=960:1080:(ow-iw)/2:(oh-ih)/2:color=#0f172a,setsar=1[left];"
        "[1:v]scale=960:1080:force_original_aspect_ratio=decrease,"
        "pad=960:1080:(ow-iw)/2:(oh-ih)/2:color=#0f172a,setsar=1[right];"
        "[left][right]hstack=inputs=2[v]"
    )
    cmd: list[str] = [
        "ffmpeg",
        "-y",
        "-i",
        str(left_webm),
        "-i",
        str(right_webm),
    ]
    if audio_path is not None:
        cmd.extend(["-i", str(audio_path)])
    cmd.extend(
        [
            "-filter_complex",
            filter_complex,
            "-map",
            "[v]",
        ]
    )
    if audio_path is not None:
        cmd.extend(["-map", "2:a", "-c:a", "aac", "-b:a", "192k", "-shortest"])
    else:
        cmd.append("-an")
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )
    subprocess.run(cmd, check=True, capture_output=True)


def record_smoke(
    *,
    left_url: str,
    right_url: str,
    chrome_path: str,
    output_mp4: Path,
    duration_seconds: float = 5.0,
    audio_path: Path | None = None,
) -> dict[str, Any]:
    """Capture a short live split-screen smoke clip of OpenHands + OIE Web Admin."""
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(prefix="mc_video_") as tmp:
        tmp_dir = Path(tmp)
        left_dir = tmp_dir / "left"
        right_dir = tmp_dir / "right"
        left_dir.mkdir()
        right_dir.mkdir()

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=chrome_path,
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--ignore-certificate-errors",
                ],
            )
            left_ctx = browser.new_context(
                viewport={"width": 960, "height": 1080},
                ignore_https_errors=True,
                record_video_dir=str(left_dir),
                record_video_size={"width": 960, "height": 1080},
            )
            right_ctx = browser.new_context(
                viewport={"width": 960, "height": 1080},
                ignore_https_errors=True,
                record_video_dir=str(right_dir),
                record_video_size={"width": 960, "height": 1080},
            )

            left_page = left_ctx.new_page()
            right_page = right_ctx.new_page()

            left_page.goto(left_url, wait_until="domcontentloaded", timeout=30000)
            right_page.goto(right_url, wait_until="domcontentloaded", timeout=30000)

            time.sleep(max(1.0, duration_seconds))

            left_title = left_page.title()
            right_title = right_page.title()
            left_final_url = left_page.url
            right_final_url = right_page.url

            # Save still previews for quick visual verification.
            left_png = output_mp4.parent / "preview-left-openhands.png"
            right_png = output_mp4.parent / "preview-right-oie.png"
            output_mp4.parent.mkdir(parents=True, exist_ok=True)
            left_page.screenshot(path=str(left_png))
            right_page.screenshot(path=str(right_png))

            left_video = left_page.video
            right_video = right_page.video

            left_ctx.close()
            right_ctx.close()
            browser.close()

            assert left_video is not None and right_video is not None
            left_webm = Path(left_video.path())
            right_webm = Path(right_video.path())

        _stitch_split_screen(
            left_webm=left_webm,
            right_webm=right_webm,
            output_mp4=output_mp4,
            audio_path=audio_path,
        )

    return {
        "output": str(output_mp4),
        "bytes": output_mp4.stat().st_size,
        "left_url": left_final_url,
        "left_title": left_title,
        "right_url": right_final_url,
        "right_title": right_title,
        "left_preview": str(left_png),
        "right_preview": str(right_png),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Record split-screen OpenHands + OIE Web Admin demo MP4."
    )
    parser.add_argument("--left-url", default=DEFAULT_LEFT_URL)
    parser.add_argument("--right-url", default=DEFAULT_RIGHT_URL)
    parser.add_argument("--chrome", default=DEFAULT_CHROME)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--audio", type=Path, default=None)
    parser.add_argument("--duration", type=float, default=5.0)
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run a short live smoke recording to verify both panes and ffmpeg stitch.",
    )
    args = parser.parse_args(argv)

    _check_prereqs(args.chrome)
    if args.audio is not None and not args.audio.is_file():
        raise SystemExit(f"Audio file not found: {args.audio}")

    info = record_smoke(
        left_url=args.left_url,
        right_url=args.right_url,
        chrome_path=args.chrome,
        output_mp4=args.output,
        duration_seconds=args.duration,
        audio_path=args.audio,
    )
    for k, v in info.items():
        print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
