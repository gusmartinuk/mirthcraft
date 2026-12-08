"""Optional cross-platform system tray companion for MirthCraft Control Center (MC-144)."""

from __future__ import annotations

import os
import sys
import threading
import webbrowser
from collections.abc import Callable
from typing import Any


def _has_desktop_display() -> bool:
    if sys.platform in {"win32", "darwin"}:
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def start_tray_icon(
    *,
    open_url: str | Callable[[], str],
    on_quit: Callable[[], None],
    on_lock: Callable[[], None] | None = None,
    title: str = "MirthCraft Control Center",
) -> tuple[bool, str]:
    """Launch an optional pystray system tray icon in a background daemon thread.

    Gracefully returns ``(False, reason)`` if ``mirthcraft[tray]`` extras are not
    installed or no graphical display is available (e.g. headless Linux / CI).
    """
    if not _has_desktop_display():
        return False, "No desktop display detected (skipping system tray)."
    try:
        import importlib

        pystray: Any = importlib.import_module("pystray")
        pil_image: Any = importlib.import_module("PIL.Image")
        pil_draw: Any = importlib.import_module("PIL.ImageDraw")
    except ImportError:
        return (
            False,
            "System tray requires optional extra: pip install 'mirthcraft[tray]'",
        )

    img = pil_image.new("RGBA", (64, 64), (7, 13, 26, 255))
    draw = pil_draw.Draw(img)
    draw.rounded_rectangle((6, 6, 58, 58), radius=14, fill=(15, 118, 110, 255))
    draw.polygon(
        [
            (18, 46),
            (18, 18),
            (32, 34),
            (46, 18),
            (46, 46),
            (39, 46),
            (39, 29),
            (32, 38),
            (25, 29),
            (25, 46),
        ],
        fill=(241, 245, 249, 255),
    )

    def _on_open(_icon: Any, _item: Any) -> None:
        target = open_url() if callable(open_url) else open_url
        webbrowser.open(target)

    def _on_exit(icon: Any, _item: Any) -> None:
        try:
            icon.stop()
        finally:
            on_quit()

    items: list[Any] = [pystray.MenuItem("Open Control Center", _on_open, default=True)]
    if on_lock is not None:
        lock_cb = on_lock

        def _on_lock(_icon: Any, _item: Any) -> None:
            lock_cb()

        items.append(pystray.MenuItem("Lock Vault", _on_lock))
    items.append(pystray.MenuItem("Quit MirthCraft", _on_exit))

    menu = pystray.Menu(*items)
    icon = pystray.Icon("mirthcraft", img, title, menu)
    thread = threading.Thread(target=icon.run, name="mirthcraft-tray", daemon=True)
    thread.start()
    return True, "System tray icon started."
