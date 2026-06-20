"""Text injection: set the clipboard in-process (GTK), then paste with xdotool.

Faithful to the original VoiceClip behaviour: text is placed on the CLIPBOARD
selection and a synthetic Ctrl+V is sent to the focused window. This overwrites
whatever was on the clipboard (accepted trade-off).

Clipboard operations are marshalled onto the GTK main loop (pystray runs one on
the main thread) via GLib.idle_add, because GTK is not thread-safe.
"""
from __future__ import annotations

import shutil
import subprocess
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")  # pin BEFORE the import below, or Gdk defaults to 4.0
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import config  # noqa: E402


class Injector:
    def __init__(self) -> None:
        if shutil.which("xdotool") is None:
            raise RuntimeError("xdotool not found on PATH (sudo apt install xdotool)")
        self._clipboard = None  # built lazily; only "paste" mode needs it

    def _clip(self):
        if self._clipboard is None:
            self._clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        return self._clipboard

    # -- clipboard (must run on the GTK main loop) ---------------------------
    def set_clipboard(self, text: str, timeout: float = 2.0) -> bool:
        done = threading.Event()

        def _set() -> bool:
            clip = self._clip()
            clip.set_text(text, -1)
            clip.store()  # hand off to the clipboard manager
            done.set()
            return False  # one-shot idle callback

        GLib.idle_add(_set)
        return done.wait(timeout)

    def get_clipboard(self, timeout: float = 2.0) -> str:
        result: dict[str, str] = {}
        done = threading.Event()

        def _get() -> bool:
            result["text"] = self._clip().wait_for_text() or ""
            done.set()
            return False

        GLib.idle_add(_get)
        done.wait(timeout)
        return result.get("text", "")

    # -- injection backends --------------------------------------------------
    @staticmethod
    def paste() -> None:
        subprocess.run(
            ["xdotool", "key", "--clearmodifiers", "ctrl+v"],
            check=False,
        )

    @staticmethod
    def type_text(text: str) -> None:
        # Types real keystrokes -> works in terminals, editors, browsers alike.
        subprocess.run(
            ["xdotool", "type", "--clearmodifiers",
             "--delay", str(config.TYPE_DELAY_MS), "--", text],
            check=False,
        )

    def inject(self, text: str) -> bool:
        """Inject text into the focused window per config.INJECT_MODE."""
        if not text:
            return False
        if config.TRAILING_SPACE:
            text = text + " "

        if config.INJECT_MODE == "type":
            self.type_text(text)
            return True

        # paste mode: clipboard + Ctrl+V (note: no-op in terminals)
        if not self.set_clipboard(text):
            print("[injector] clipboard set timed out", flush=True)
            return False
        time.sleep(config.PASTE_DELAY_MS / 1000.0)
        self.paste()
        return True
