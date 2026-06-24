"""Central configuration for voice-clip.

Everything tunable lives here so the rest of the modules stay declarative.
Swapping to GPU later is a one-line change: set DEVICE = "cuda".
"""
from __future__ import annotations

import os
from dataclasses import dataclass


# ---- Audio -----------------------------------------------------------------
SAMPLE_RATE = 16_000          # Hz, what Whisper expects
CHANNELS = 1                  # mono
BLOCKSIZE = 1024              # frames per sounddevice callback
DTYPE = "int16"              # 16-bit PCM

# ---- Speech-to-text --------------------------------------------------------
MODEL_NAME = "small.en"      # English-only; better accuracy than base.en on CPU
DEVICE = "cpu"               # <- change to "cuda" once NVIDIA drivers are set up
COMPUTE_TYPE = "int8"        # int8 on CPU, "float16" on GPU
BEAM_SIZE = 1                 # greedy = fastest; bump for accuracy

# Vocabulary biasing: primes Whisper so dev/technical terms ("push", "git",
# "pull request", "SSH"...) aren't misheard as common-word homophones.
#
# NOTE: Whisper truncates the prompt past ~224 tokens (keeps the tail), so this
# is a CURATED list, not a dump. Edit the category lists below — add the names,
# tools and acronyms YOU say most; trim ones you never use to stay in budget.
_VOCAB = {
    "git": [
        "git", "GitHub", "GitLab", "commit", "push", "pull", "fetch",
        "clone", "fork", "merge", "rebase", "branch", "checkout",
        "pull request", "revert",
    ],
    "containers": [
        "Docker", "container", "image", "registry", "Kubernetes",
        "kubectl", "pod", "cluster", "namespace",
    ],
    "cicd_cloud": [
        "CI/CD", "pipeline", "deploy", "rollback", "Terraform", "Jenkins",
        "AWS", "Lambda", "serverless",
    ],
    "networking": [
        "SSH", "HTTP", "HTTPS", "TCP", "UDP", "DNS", "port", "localhost",
        "proxy", "load balancer", "firewall", "VPN",
    ],
    "web_api": [
        "API", "REST", "GraphQL", "endpoint", "webhook", "JSON", "YAML",
        "token",
    ],
    "languages": [
        "Python", "JavaScript", "TypeScript", "Rust", "Go", "React",
        "Node", "FastAPI",
    ],
    "data": [
        "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis", "Kafka",
        "database", "query", "schema",
    ],
    "cs_devops": [
        "algorithm", "hash table", "async", "await", "thread", "regex",
        "logs", "nginx", "bash", "sudo",
    ],
}
INITIAL_PROMPT = "Software engineering and DevOps dictation. Terms: " + ", ".join(
    term for group in _VOCAB.values() for term in group
) + "."

# ---- Hotkey ----------------------------------------------------------------
# pynput key name for the push-to-talk trigger. Right Ctrl by default.
TRIGGER_KEY = "ctrl_r"
DEBOUNCE_MS = 150            # ignore key chatter faster than this
COOLDOWN_MS = 500            # min gap between two recordings

# ---- Injection -------------------------------------------------------------
# How transcribed text enters the focused window:
#   "type"  -> xdotool types keystrokes. Works EVERYWHERE incl. terminals
#              (terminals use Ctrl+Shift+V, not Ctrl+V, so paste no-ops there).
#              Does not touch the clipboard. Default.
#   "paste" -> set clipboard + synthetic Ctrl+V (fast, but no-op in terminals).
INJECT_MODE = "type"
TYPE_DELAY_MS = 4            # per-keystroke delay for xdotool type (snappy)
PASTE_DELAY_MS = 120         # (paste mode) wait after clipboard set before Ctrl+V
TRAILING_SPACE = False       # append a space after the injected text?

# ---- Behaviour -------------------------------------------------------------
MIN_RECORDING_MS = 250       # discard clips shorter than this (accidental taps)
LATENCY_TARGET_S = 3.0       # success bar for a short phrase (informational)

# ---- VU meter calibration (auto-gain) --------------------------------------
# Calibrated from a real mic measurement: pauses ~0.006 RMS, speech peaks ~0.03.
# The recorder subtracts the floor and normalises against a self-adjusting peak
# so the bars stay responsive even on a quiet mic.
MIC_NOISE_FLOOR = 0.006      # RMS below this counts as silence -> flat bars
MIC_PEAK_INIT = 0.03         # starting "loud" reference
MIC_PEAK_DECAY = 0.995       # how fast the peak reference relaxes (per block)
MIC_MIN_SPAN = 0.008         # floor..peak span never collapses below this
MIC_LEVEL_GAMMA = 0.6        # <1 lifts mid-volumes so normal speech reads tall

# ---- Overlay branding ------------------------------------------------------
OVERLAY_TITLE = "Ramo"           # shown on the VU overlay
OVERLAY_SUBTITLE = "speech to text"

# ---- Paths -----------------------------------------------------------------
APP_NAME = "voice-clip"
HERE = os.path.dirname(os.path.abspath(__file__))
LOCK_PATH = os.path.join("/tmp", f"{APP_NAME}.lock")
OVERLAY_SCRIPT = os.path.join(HERE, "overlay.py")


@dataclass
class STTConfig:
    model_name: str = MODEL_NAME
    device: str = DEVICE
    compute_type: str = COMPUTE_TYPE
    beam_size: int = BEAM_SIZE

    @classmethod
    def from_env(cls) -> "STTConfig":
        """Allow quick overrides without editing the file.

        e.g. VOICECLIP_DEVICE=cuda VOICECLIP_COMPUTE=float16 python main.py
        """
        return cls(
            model_name=os.environ.get("VOICECLIP_MODEL", MODEL_NAME),
            device=os.environ.get("VOICECLIP_DEVICE", DEVICE),
            compute_type=os.environ.get("VOICECLIP_COMPUTE", COMPUTE_TYPE),
            beam_size=int(os.environ.get("VOICECLIP_BEAM", BEAM_SIZE)),
        )
