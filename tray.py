"""System tray icon via pystray (Windows win32 backend).

Replaces the Ubuntu GTK/AppIndicator tray. pystray auto-selects its win32
backend on Windows — no GTK, no AppIndicator. The icon runs on its OWN daemon
thread (``start()``) so it doesn't fight the Tkinter main loop that owns the
main thread. A menu exposes the model/device status and a Quit action.
"""

from __future__ import annotations

import threading
from typing import Callable

import pystray
from PIL import Image, ImageDraw

import config


def _make_icon_image() -> Image.Image:
    """Draw a simple microphone glyph so no external asset is needed."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # mic body
    d.rounded_rectangle([24, 12, 40, 40], radius=8, fill=(229, 57, 53, 255))
    # stand
    d.arc([18, 26, 46, 50], start=0, end=180, fill=(245, 245, 245, 255), width=3)
    d.line([32, 50, 32, 56], fill=(245, 245, 245, 255), width=3)
    d.line([24, 56, 40, 56], fill=(245, 245, 245, 255), width=3)
    return img


class Tray:
    def __init__(self, status_text: Callable[[], str], on_quit: Callable[[], None]) -> None:
        self._status_text = status_text
        self._on_quit = on_quit
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    def _menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(lambda item: self._status_text(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self._quit),
        )

    def _quit(self) -> None:
        self._on_quit()
        if self._icon is not None:
            self._icon.stop()

    def start(self) -> None:
        """Run the tray icon on a background daemon thread."""
        self._icon = pystray.Icon(
            "ramo_stt",
            icon=_make_icon_image(),
            title=config.APP_NAME,
            menu=self._menu(),
        )
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._icon is not None:
            self._icon.stop()
