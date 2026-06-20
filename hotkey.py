"""Global push-to-talk hotkey via pynput.

Watches the trigger key (Right Ctrl by default). Key-down -> on_press_start,
key-up -> on_release_stop. Includes debounce (ignore rapid chatter) and a
cooldown (minimum gap between recordings). pynput's listener runs on its own
thread, so callbacks fire off the main thread.
"""
from __future__ import annotations

import time
from typing import Callable

from pynput import keyboard

import config


def _resolve_key(name: str) -> keyboard.Key:
    try:
        return getattr(keyboard.Key, name)
    except AttributeError as exc:  # pragma: no cover - config error
        raise ValueError(f"Unknown trigger key: {name!r}") from exc


class HotkeyListener:
    def __init__(
        self,
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
    ) -> None:
        self._on_start = on_start
        self._on_stop = on_stop
        self._key = _resolve_key(config.TRIGGER_KEY)
        self._held = False           # is the trigger currently down?
        self._last_event = 0.0       # debounce timestamp
        self._last_start = 0.0       # cooldown timestamp
        self._listener: keyboard.Listener | None = None

    def _now(self) -> float:
        return time.monotonic()

    def _on_press(self, key) -> None:  # noqa: ANN001
        if key != self._key or self._held:
            return
        now = self._now()
        if (now - self._last_event) * 1000 < config.DEBOUNCE_MS:
            return
        if (now - self._last_start) * 1000 < config.COOLDOWN_MS:
            return
        self._held = True
        self._last_event = now
        self._last_start = now
        try:
            self._on_start()
        except Exception as exc:  # don't let a callback kill the listener
            print(f"[hotkey] on_start error: {exc}", flush=True)

    def _on_release(self, key) -> None:  # noqa: ANN001
        if key != self._key or not self._held:
            return
        self._held = False
        self._last_event = self._now()
        try:
            self._on_stop()
        except Exception as exc:
            print(f"[hotkey] on_stop error: {exc}", flush=True)

    def start(self) -> None:
        self._listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
