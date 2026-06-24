"""Speech-to-text via faster-whisper (CTranslate2 backend).

The model is loaded once and reused. Accepts an int16 mono numpy array at
config.SAMPLE_RATE and returns the transcribed text.
"""
from __future__ import annotations

import numpy as np

import config


class Transcriber:
    def __init__(self, cfg: config.STTConfig | None = None) -> None:
        self.cfg = cfg or config.STTConfig.from_env()
        self._model = None  # lazy: importing/loading is slow

    def load(self) -> None:
        if self._model is not None:
            return
        from faster_whisper import WhisperModel  # imported lazily

        self._model = WhisperModel(
            self.cfg.model_name,
            device=self.cfg.device,
            compute_type=self.cfg.compute_type,
        )

    def transcribe(self, audio_int16: np.ndarray) -> str:
        if self._model is None:
            self.load()
        if audio_int16.size == 0:
            return ""
        # faster-whisper wants float32 in [-1, 1].
        audio = audio_int16.astype(np.float32) / 32768.0
        segments, _info = self._model.transcribe(
            audio,
            language="en",
            beam_size=self.cfg.beam_size,
            vad_filter=True,  # trims leading/trailing silence
            initial_prompt=config.INITIAL_PROMPT or None,  # bias toward jargon
        )
        text = "".join(seg.text for seg in segments).strip()
        return text
