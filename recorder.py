"""Audio capture via sounddevice — 16 kHz mono int16, cross-platform.

Ported unchanged from the Ubuntu build: sounddevice/PortAudio works
identically on Windows via the bundled wheel. Records into an in-memory
buffer while the push-to-talk key is held, and exposes a live RMS level so
the overlay can draw a VU meter.
"""

from __future__ import annotations

import threading

import numpy as np
import sounddevice as sd

import config


class Recorder:
    """Start/stop microphone capture and return the recorded audio."""

    def __init__(self) -> None:
        self._frames: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()
        self._recording = False
        self.level = 0.0  # latest RMS (0..1), read by the overlay

    # -- stream callback ---------------------------------------------------
    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001
        if status:
            # Overflows are non-fatal; keep going.
            pass
        chunk = indata.copy()
        with self._lock:
            self._frames.append(chunk)
            # RMS on the int16 range -> 0..1 for the meter
            rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
            self.level = min(1.0, rms / 8000.0)

    # -- public API --------------------------------------------------------
    def start(self) -> None:
        if self._recording:
            return
        with self._lock:
            self._frames = []
            self.level = 0.0
        self._stream = sd.InputStream(
            samplerate=config.SAMPLE_RATE,
            channels=config.CHANNELS,
            dtype="int16",
            callback=self._callback,
        )
        self._stream.start()
        self._recording = True

    def stop(self) -> np.ndarray:
        """Stop capture and return float32 mono audio normalized to [-1, 1]."""
        if not self._recording:
            return np.zeros(0, dtype=np.float32)
        self._recording = False
        assert self._stream is not None
        self._stream.stop()
        self._stream.close()
        self._stream = None

        with self._lock:
            if not self._frames:
                return np.zeros(0, dtype=np.float32)
            audio = np.concatenate(self._frames, axis=0).flatten()
            self._frames = []
        self.level = 0.0
        # int16 -> float32 in [-1, 1] as faster-whisper expects
        return audio.astype(np.float32) / 32768.0

    @property
    def is_recording(self) -> bool:
        return self._recording
