"""Audio capture via sounddevice.

Push-to-talk model: start() opens a stream and accumulates frames; stop()
returns the captured audio as 16 kHz mono int16 numpy array. A level callback
(RMS, 0..1) is fired per block so the overlay can draw a VU meter.
"""
from __future__ import annotations

import threading
from typing import Callable, Optional

import numpy as np
import sounddevice as sd

import config


class Recorder:
    def __init__(self, level_cb: Optional[Callable[[float], None]] = None) -> None:
        self._level_cb = level_cb
        self._frames: list[np.ndarray] = []
        self._stream: Optional[sd.InputStream] = None
        self._lock = threading.Lock()
        self._recording = False
        self._peak = config.MIC_PEAK_INIT  # auto-gain reference

    @property
    def recording(self) -> bool:
        return self._recording

    def _callback(self, indata, frames, time_info, status):  # noqa: ANN001
        if status:
            # Overflow/underflow — not fatal, just note it.
            print(f"[recorder] stream status: {status}", flush=True)
        with self._lock:
            self._frames.append(indata.copy())
        if self._level_cb is not None:
            block = indata.astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(block * block)) if block.size else 0.0)
            # auto-gain: track a decaying peak and normalise against it so the
            # meter stays lively regardless of how loud/quiet the mic runs.
            self._peak = max(rms, self._peak * config.MIC_PEAK_DECAY)
            span = max(self._peak - config.MIC_NOISE_FLOOR, config.MIC_MIN_SPAN)
            norm = (rms - config.MIC_NOISE_FLOOR) / span
            norm = 0.0 if norm < 0.0 else (1.0 if norm > 1.0 else norm)
            self._level_cb(norm ** config.MIC_LEVEL_GAMMA)

    def start(self) -> None:
        if self._recording:
            return
        with self._lock:
            self._frames = []
        self._stream = sd.InputStream(
            samplerate=config.SAMPLE_RATE,
            channels=config.CHANNELS,
            dtype=config.DTYPE,
            blocksize=config.BLOCKSIZE,
            callback=self._callback,
        )
        self._stream.start()
        self._recording = True

    def stop(self) -> np.ndarray:
        """Stop the stream and return the captured int16 mono samples."""
        if not self._recording:
            return np.zeros(0, dtype=np.int16)
        self._recording = False
        try:
            self._stream.stop()
            self._stream.close()
        finally:
            self._stream = None
        with self._lock:
            if not self._frames:
                return np.zeros(0, dtype=np.int16)
            audio = np.concatenate(self._frames, axis=0).reshape(-1)
        return audio.astype(np.int16)

    @staticmethod
    def duration_ms(audio: np.ndarray) -> float:
        return 1000.0 * len(audio) / config.SAMPLE_RATE
