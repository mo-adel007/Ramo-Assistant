"""Speech-to-text via faster-whisper — GPU (float16) with CPU (int8) fallback.

Cross-platform core. On Windows the only extra step is calling
``config.add_cuda_dll_dirs()`` before constructing the model so CTranslate2
can find the pip-installed cuDNN/cuBLAS DLLs. If CUDA init fails for any
reason we transparently retry on CPU so the app always works.
"""

from __future__ import annotations

import numpy as np
from faster_whisper import WhisperModel

import config


class Transcriber:
    def __init__(self) -> None:
        self.model: WhisperModel | None = None
        self.device: str = "?"
        self.compute_type: str = "?"

    def load(self) -> None:
        """Load the model, preferring GPU and falling back to CPU."""
        config.add_cuda_dll_dirs()

        want = config.DEVICE
        attempts: list[tuple[str, str]] = []
        if want in ("auto", "cuda"):
            attempts.append(("cuda", config.GPU_COMPUTE_TYPE))
        if want in ("auto", "cpu") or want == "cuda":
            attempts.append(("cpu", config.CPU_COMPUTE_TYPE))

        last_err: Exception | None = None
        for device, compute_type in attempts:
            try:
                self.model = WhisperModel(
                    config.MODEL, device=device, compute_type=compute_type
                )
                self.device = device
                self.compute_type = compute_type
                print(f"[transcriber] loaded {config.MODEL} on {device}/{compute_type}")
                return
            except Exception as exc:  # noqa: BLE001 - fall back on any GPU failure
                last_err = exc
                print(f"[transcriber] {device}/{compute_type} failed: {exc}")
        raise RuntimeError(f"Could not load Whisper model: {last_err}")

    def transcribe(self, audio: np.ndarray) -> str:
        """Return the transcription for a float32 mono @16kHz array."""
        if self.model is None:
            raise RuntimeError("Transcriber.load() must be called first")
        if audio.size == 0:
            return ""
        segments, _info = self.model.transcribe(
            audio,
            beam_size=config.BEAM_SIZE,
            vad_filter=config.VAD_FILTER,
            language=None if not config.MODEL.endswith(".en") else "en",
        )
        return "".join(seg.text for seg in segments).strip()
