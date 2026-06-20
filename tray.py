"""System-tray icon via pystray (AppIndicator backend on GNOME).

Shows the app state through the icon colour and tooltip. icon.run() blocks and
MUST be called on the main thread — it owns the GTK main loop that the injector
also relies on. A small set of PIL-drawn glyphs stands in for the macToggle
original's emoji states.
"""
from __future__ import annotations

from typing import Callable

from PIL import Image, ImageDraw
import pystray

import config

# state -> (tooltip, colour)
STATES = {
    "idle":         ("Ready — hold Right Ctrl to talk", "#9aa0a6"),
    "recording":    ("Recording…",                       "#ea4335"),
    "transcribing": ("Transcribing…",                    "#fbbc04"),
    "done":         ("Pasted ✓",                          "#34a853"),
    "error":        ("Error",                            "#d93025"),
}


def _make_icon(colour: str) -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # filled disc
    d.ellipse((6, 6, size - 6, size - 6), fill=colour)
    # simple mic glyph in white
    d.rounded_rectangle((27, 16, 37, 36), radius=5, fill="#ffffff")
    d.arc((22, 24, 42, 44), start=0, end=180, fill="#ffffff", width=3)
    d.line((32, 44, 32, 50), fill="#ffffff", width=3)
    d.line((25, 50, 39, 50), fill="#ffffff", width=3)
    return img


_ICONS = {state: _make_icon(colour) for state, (_, colour) in STATES.items()}


class Tray:
    def __init__(self, on_quit: Callable[[], None]) -> None:
        self._on_quit = on_quit
        self._icon = pystray.Icon(
            config.APP_NAME,
            icon=_ICONS["idle"],
            title=STATES["idle"][0],
            menu=pystray.Menu(
                pystray.MenuItem("voice-clip", None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", self._quit),
            ),
        )

    def set_state(self, state: str) -> None:
        if state not in STATES:
            return
        self._icon.icon = _ICONS[state]
        self._icon.title = STATES[state][0]

    def _quit(self, icon, item) -> None:  # noqa: ANN001
        try:
            self._on_quit()
        finally:
            icon.stop()

    def run(self) -> None:
        """Blocks on the main thread until Quit."""
        self._icon.run()

    def stop(self) -> None:
        self._icon.stop()
