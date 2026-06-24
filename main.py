#!/usr/bin/env python3
"""voice-clip — push-to-talk dictation for Linux/X11/GNOME.

Hold Right Ctrl, speak, release. The audio is transcribed locally with
faster-whisper and pasted into the focused window.

Threading model:
  * main thread        -> pystray icon.run() (owns the GTK main loop)
  * pynput listener    -> its own thread (fires on_start/on_stop)
  * transcription      -> short-lived worker thread (never blocks audio)
  * VU overlay         -> separate child process (Tkinter)

Usage:
  python main.py                # run the tray app
  python main.py --selftest     # non-interactive sanity checks (CI/build)
  python main.py --record-test  # record 3s from the mic and print the text
"""
from __future__ import annotations

import argparse
import fcntl
import os
import subprocess
import sys
import threading
import time

import config


# --------------------------------------------------------------------------- #
# Single-instance lock
# --------------------------------------------------------------------------- #
def acquire_lock():
    fh = open(config.LOCK_PATH, "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    fh.write(str(os.getpid()))
    fh.flush()
    return fh  # keep the handle alive for the process lifetime


# --------------------------------------------------------------------------- #
# The app
# --------------------------------------------------------------------------- #
class VoiceClipApp:
    def __init__(self) -> None:
        from recorder import Recorder
        from transcriber import Transcriber

        self.transcriber = Transcriber()
        self.recorder = Recorder(level_cb=self._on_level)
        self.injector = None          # built lazily (needs GTK)
        self.tray = None
        self.hotkey = None

        self._overlay: subprocess.Popen | None = None
        self._busy = threading.Lock()  # one recording/transcription at a time
        self._model_ready = threading.Event()
        self._target_window: str | None = None  # window focused at record-start

    # -- model warm-up -------------------------------------------------------
    def _warm_model(self) -> None:
        try:
            self.transcriber.load()
        except Exception as exc:
            print(f"[app] model load failed: {exc}", flush=True)
        finally:
            self._model_ready.set()

    # -- overlay process -----------------------------------------------------
    def _start_overlay(self) -> None:
        try:
            self._overlay = subprocess.Popen(
                [sys.executable, config.OVERLAY_SCRIPT],
                stdin=subprocess.PIPE,
                text=True,
            )
        except Exception as exc:
            print(f"[app] overlay failed to start: {exc}", flush=True)
            self._overlay = None

    def _stop_overlay(self) -> None:
        ov = self._overlay
        self._overlay = None
        if ov is None:
            return
        try:
            if ov.stdin:
                ov.stdin.write("STOP\n")
                ov.stdin.flush()
                ov.stdin.close()
        except (BrokenPipeError, ValueError, OSError):
            pass
        try:
            ov.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            ov.terminate()

    def _on_level(self, level: float) -> None:
        self._overlay_send(f"{level:.4f}")

    def _overlay_send(self, msg: str) -> None:
        ov = self._overlay
        if ov is None or ov.stdin is None:
            return
        try:
            ov.stdin.write(f"{msg}\n")
            ov.stdin.flush()
        except (BrokenPipeError, ValueError, OSError):
            pass

    # -- target window capture ----------------------------------------------
    @staticmethod
    def _capture_target_window() -> str | None:
        """ID of the window focused right now (before the overlay pops up)."""
        try:
            out = subprocess.run(
                ["xdotool", "getactivewindow"],
                capture_output=True, text=True, check=False,
            )
            return out.stdout.strip() or None
        except Exception as exc:
            print(f"[app] could not capture target window: {exc}", flush=True)
            return None

    # -- hotkey callbacks ----------------------------------------------------
    def on_start(self) -> None:
        if not self._busy.acquire(blocking=False):
            return  # already recording/transcribing
        # Capture the target FIRST, before the overlay or anything else can
        # perturb focus — this is the window the text will be typed into.
        self._target_window = self._capture_target_window()
        self.tray.set_state("recording")
        self._start_overlay()
        self.recorder.start()

    def on_stop(self) -> None:
        if not self.recorder.recording:
            # press happened but we never started (busy); release the lock if held
            if self._busy.locked():
                try:
                    self._busy.release()
                except RuntimeError:
                    pass
            return
        audio = self.recorder.stop()
        if self.recorder.duration_ms(audio) < config.MIN_RECORDING_MS:
            self._stop_overlay()  # too short: nothing to process, tear down now
            self.tray.set_state("idle")
            self._release_busy()
            return
        # Keep the overlay up but switch it to a "working" animation; it gets
        # torn down only once the text has actually landed (in the worker).
        self._overlay_send("PROCESSING")
        self.tray.set_state("transcribing")
        threading.Thread(target=self._transcribe_and_paste, args=(audio,),
                         daemon=True).start()

    def _release_busy(self) -> None:
        if self._busy.locked():
            try:
                self._busy.release()
            except RuntimeError:
                pass

    def _transcribe_and_paste(self, audio) -> None:  # noqa: ANN001
        target = self._target_window
        try:
            self._model_ready.wait(timeout=60)
            t0 = time.monotonic()
            text = self.transcriber.transcribe(audio)
            dt = time.monotonic() - t0
            print(f"[app] transcribed in {dt:.2f}s: {text!r}", flush=True)
            if text:
                self.injector.inject(text, target)
                self.tray.set_state("done")
            else:
                self.tray.set_state("idle")
        except Exception as exc:
            print(f"[app] transcription error: {exc}", flush=True)
            self.tray.set_state("error")
        finally:
            # Tear the "working" overlay down now that the text has landed.
            self._stop_overlay()
            self._release_busy()
            # bounce back to idle after a moment
            threading.Timer(1.2, lambda: self.tray.set_state("idle")).start()

    # -- lifecycle -----------------------------------------------------------
    def quit(self) -> None:
        if self.hotkey:
            self.hotkey.stop()
        self._stop_overlay()

    def run(self) -> None:
        from hotkey import HotkeyListener
        from injector import Injector
        from tray import Tray

        self.injector = Injector()
        self.tray = Tray(on_quit=self.quit)
        self.hotkey = HotkeyListener(self.on_start, self.on_stop)

        threading.Thread(target=self._warm_model, daemon=True).start()
        self.hotkey.start()
        print("[app] voice-clip running — hold Right Ctrl to talk.", flush=True)
        self.tray.run()  # blocks on main thread until Quit


# --------------------------------------------------------------------------- #
# CLI helpers
# --------------------------------------------------------------------------- #
def record_test(seconds: float = 3.0) -> int:
    from recorder import Recorder
    from transcriber import Transcriber

    print(f"Recording {seconds:.0f}s — speak now…", flush=True)
    rec = Recorder()
    rec.start()
    time.sleep(seconds)
    audio = rec.stop()
    print(f"Captured {rec.duration_ms(audio)/1000:.1f}s, transcribing…", flush=True)
    tr = Transcriber()
    t0 = time.monotonic()
    text = tr.transcribe(audio)
    print(f"[{time.monotonic()-t0:.2f}s] -> {text!r}", flush=True)
    return 0 if text else 1


def selftest() -> int:
    import numpy as np

    ok = True

    def check(name: str, cond: bool) -> None:
        nonlocal ok
        ok = ok and cond
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}", flush=True)

    print("voice-clip selftest", flush=True)

    # imports
    try:
        import sounddevice  # noqa: F401
        import pynput       # noqa: F401
        import pystray      # noqa: F401
        from PIL import Image  # noqa: F401
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
        check("core imports (sounddevice/pynput/pystray/PIL/gi+Gtk3)", True)
    except Exception as exc:
        check(f"core imports ({exc})", False)

    # module imports
    try:
        import recorder, transcriber, injector, hotkey, tray  # noqa: F401
        check("project modules import", True)
    except Exception as exc:
        check(f"project modules import ({exc})", False)

    # xdotool present
    import shutil
    check("xdotool on PATH", shutil.which("xdotool") is not None)

    # model load + transcribe a synthetic clip under the latency target
    try:
        from transcriber import Transcriber
        tr = Transcriber()
        t0 = time.monotonic()
        tr.load()
        load_s = time.monotonic() - t0
        print(f"    model loaded in {load_s:.2f}s", flush=True)
        # 1.5s of quiet noise — proves the path runs end to end without crashing
        rng = np.random.default_rng(0)
        clip = (rng.standard_normal(int(1.5 * config.SAMPLE_RATE)) * 50).astype(np.int16)
        t0 = time.monotonic()
        text = tr.transcribe(clip)
        infer_s = time.monotonic() - t0
        print(f"    inference in {infer_s:.2f}s -> {text!r}", flush=True)
        check("transcribe() returns a string", isinstance(text, str))
        check(f"inference under {config.LATENCY_TARGET_S}s", infer_s < config.LATENCY_TARGET_S)
    except Exception as exc:
        check(f"model load/transcribe ({exc})", False)

    print(f"\n{'ALL PASS' if ok else 'FAILURES PRESENT'}", flush=True)
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="voice-clip")
    parser.add_argument("--selftest", action="store_true",
                        help="non-interactive sanity checks")
    parser.add_argument("--record-test", action="store_true",
                        help="record 3s from the mic and print the transcription")
    args = parser.parse_args()

    if args.selftest:
        return selftest()
    if args.record_test:
        return record_test()

    lock = acquire_lock()
    if lock is None:
        print("voice-clip is already running.", flush=True)
        return 1
    VoiceClipApp().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
