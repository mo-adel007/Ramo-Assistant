"""Single-instance enforcement via a Windows named mutex.

Replaces the Ubuntu ``fcntl.flock`` on ``/tmp/voice-clip.lock``. Creating a
named mutex that already exists returns ``ERROR_ALREADY_EXISTS`` — that tells
us another copy is running. The handle is held for the process lifetime; the
OS releases the mutex automatically on exit.
"""

from __future__ import annotations

import win32api
import win32event
import winerror

import config


class SingleInstance:
    def __init__(self, name: str = config.MUTEX_NAME) -> None:
        self._name = name
        self._handle = None
        self.already_running = False

    def acquire(self) -> bool:
        """Return True if this is the only instance; False if one is running."""
        self._handle = win32event.CreateMutex(None, False, self._name)
        self.already_running = (
            win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
        )
        return not self.already_running

    def release(self) -> None:
        if self._handle is not None:
            win32api.CloseHandle(self._handle)
            self._handle = None
