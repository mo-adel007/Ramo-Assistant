"""Central configuration and GPU DLL bootstrap for Ramo Speech-to-Text (Windows).

Windows quirk: the CUDA/cuDNN runtime DLLs shipped inside the pip
``nvidia-cublas-cu12`` / ``nvidia-cudnn-cu12`` packages land in
``site-packages\\nvidia\\*\\bin`` which is NOT on the DLL search path. Without
adding them, CTranslate2 fails at model-load with
``Could not locate cudnn_ops64_9.dll``. ``add_cuda_dll_dirs()`` fixes this by
calling ``os.add_dll_directory()`` on those folders before the model loads.
"""

from __future__ import annotations

import os
import site
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# User-tunable settings
# ---------------------------------------------------------------------------

# Whisper model. English-only default (fast + accurate for EN dictation).
# Swap to "large-v3" for multilingual, "small.en" for a lighter download.
MODEL = os.environ.get("RAMO_MODEL", "medium.en")

# Preferred compute device. "auto" tries CUDA then falls back to CPU.
DEVICE = os.environ.get("RAMO_DEVICE", "auto")  # "auto" | "cuda" | "cpu"

# Compute precision. float16 on GPU, int8 on CPU (chosen automatically for auto).
GPU_COMPUTE_TYPE = "float16"
CPU_COMPUTE_TYPE = "int8"

# Push-to-talk key. pynput name; default matches the Ubuntu build (Right Ctrl).
PTT_KEY = os.environ.get("RAMO_PTT_KEY", "ctrl_r")

# Audio capture
SAMPLE_RATE = 16_000          # Whisper expects 16 kHz
CHANNELS = 1                  # mono
MAX_RECORD_SECONDS = 60       # safety cap on a single utterance

# Transcription tuning
BEAM_SIZE = 5
VAD_FILTER = True             # trim silence via built-in VAD

# Clipboard behaviour: save the user's clipboard, paste, then restore it.
RESTORE_CLIPBOARD = True
PASTE_SETTLE_SECONDS = 0.12   # wait after Ctrl+V before restoring clipboard

# Single-instance mutex name (global so it spans user sessions).
MUTEX_NAME = "Global\\RamoSpeechToText_SingleInstance"

APP_NAME = "Ramo Speech-to-Text"
APP_DIR = Path(__file__).resolve().parent


def add_cuda_dll_dirs() -> list[str]:
    """Register the pip-installed NVIDIA DLL folders on the DLL search path.

    Returns the list of directories that were added (useful for logging).
    Safe to call when the nvidia packages are absent (returns []).
    """
    if not sys.platform.startswith("win"):
        return []

    added: list[str] = []
    search_roots: list[Path] = []

    # site-packages of the active interpreter (venv + user + global)
    for entry in site.getsitepackages() + [site.getusersitepackages()]:
        search_roots.append(Path(entry) / "nvidia")
    # also relative to this interpreter, covers venv layouts
    search_roots.append(Path(sys.prefix) / "Lib" / "site-packages" / "nvidia")

    seen: set[str] = set()
    for nvidia_root in search_roots:
        if not nvidia_root.is_dir():
            continue
        # cudnn/bin, cublas/bin, etc.
        for bin_dir in nvidia_root.glob("*/bin"):
            key = str(bin_dir).lower()
            if key in seen or not bin_dir.is_dir():
                continue
            seen.add(key)
            try:
                os.add_dll_directory(str(bin_dir))
                # also prepend to PATH so child DLL loads resolve
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
                added.append(str(bin_dir))
            except OSError:
                pass
    return added
