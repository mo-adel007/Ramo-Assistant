"""Global push-to-talk hotkey via pynput — works on Windows unchanged.

Fires ``on_press`` when the configured key (default Right Ctrl) goes down and
``on_release`` when it comes back up. Auto-repeat key-down events are
debounced so recording starts exactly once per physical press.
"""

from __future__ import annotations

from typing import Callable

from pynput import keyboard

import config


def _resolve_key() -> keyboard.Key | keyboard.KeyCode:
    """Map the configured PTT key name to a pynput key object."""
    name = config.PTT_KEY
    if hasattr(keyboard.Key, name):
        return getattr(keyboard.Key, name)
    # single character fallback, e.g. RAMO_PTT_KEY=`
    return keyboard.KeyCode.from_char(name)


class PushToTalk:
    def __init__(self, on_press: Callable[[], None], on_release: Callable[[], None]) -> None:
        self._on_press = on_press
        self._on_release = on_release
        self._target = _resolve_key()
        self._held = False
        self._listener: keyboard.Listener | None = None

    def _handle_press(self, key) -> None:  # noqa: ANN001
        if key == self._target and not self._held:
            self._held = True
            self._on_press()

    def _handle_release(self, key) -> None:  # noqa: ANN001
        if key == self._target and self._held:
            self._held = False
            self._on_release()

    def start(self) -> None:
        """Start listening on a background thread (non-blocking)."""
        self._listener = keyboard.Listener(
            on_press=self._handle_press, on_release=self._handle_release
        )
        self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
