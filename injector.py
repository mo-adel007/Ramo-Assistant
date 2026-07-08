"""Text injection on Windows — clipboard save + paste (Ctrl+V) + restore.

Replaces the Ubuntu xdotool/GTK injector. Strategy chosen with the user:
1. Snapshot the current clipboard text.
2. Put the transcription on the clipboard.
3. Simulate Ctrl+V into whatever window has focus.
4. Restore the original clipboard so nothing the user had copied is lost.

Clipboard access can transiently fail (another app holding it), so every
Open/Close is retried briefly.
"""

from __future__ import annotations

import time

import win32api
import win32clipboard
import win32con

import config

VK_CONTROL = 0x11
VK_V = 0x56
KEYEVENTF_KEYUP = 0x0002


def _retry_clipboard(fn, *, attempts: int = 10, delay: float = 0.02):
    """Run a function that opens the clipboard, retrying on transient lock."""
    last: Exception | None = None
    for _ in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - clipboard is flaky under contention
            last = exc
            time.sleep(delay)
    raise RuntimeError(f"Clipboard operation failed after retries: {last}")


def _get_clipboard_text() -> str | None:
    """Return current clipboard unicode text, or None if not text/empty."""
    def _do() -> str | None:
        win32clipboard.OpenClipboard()
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            return None
        finally:
            win32clipboard.CloseClipboard()

    return _retry_clipboard(_do)


def _set_clipboard_text(text: str) -> None:
    def _do() -> None:
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()

    _retry_clipboard(_do)


def _send_ctrl_v() -> None:
    win32api.keybd_event(VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(VK_V, 0, 0, 0)
    win32api.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def inject(text: str) -> None:
    """Paste ``text`` into the active window, preserving the user's clipboard."""
    if not text:
        return

    original = _get_clipboard_text() if config.RESTORE_CLIPBOARD else None

    _set_clipboard_text(text)
    time.sleep(0.03)          # let the clipboard settle before pasting
    _send_ctrl_v()

    if config.RESTORE_CLIPBOARD:
        # Wait for the target app to consume the paste before we overwrite it.
        time.sleep(config.PASTE_SETTLE_SECONDS)
        if original is not None:
            _set_clipboard_text(original)
        else:
            # Original wasn't text (or empty); clear our transcription so it
            # doesn't linger on the clipboard.
            _retry_clipboard(lambda: (
                win32clipboard.OpenClipboard(),
                win32clipboard.EmptyClipboard(),
                win32clipboard.CloseClipboard(),
            ))
