"""Ramo Speech-to-Text — Windows entry point and orchestration.

Threading model
---------------
* Main thread      : Tkinter overlay main loop (``Overlay.run``).
* Daemon thread A  : pystray tray icon.
* Daemon thread B  : pynput push-to-talk listener.
* Short-lived      : one worker thread per utterance to transcribe + inject
                     (keeps the key-release callback from blocking).

Flow: hold Right Ctrl -> record + show overlay -> release -> stop, transcribe
on a worker, paste into the active window, hide overlay.

CLI: ``--selftest`` (imports + model load) and ``--record-test`` (3s capture
-> transcription) support the sanity checks without needing the full UI.
"""

from __future__ import annotations

import sys
import threading
import time

import config
import injector
from hotkey import PushToTalk
from overlay import Overlay
from recorder import Recorder
from single_instance import SingleInstance
from tray import Tray
from transcriber import Transcriber


class App:
    def __init__(self) -> None:
        self.recorder = Recorder()
        self.transcriber = Transcriber()
        self.overlay = Overlay(level_source=lambda: self.recorder.level)
        self.ptt = PushToTalk(on_press=self._on_press, on_release=self._on_release)
        self.tray = Tray(status_text=self._status_text, on_quit=self._quit)
        self._busy = threading.Lock()

    # -- status ------------------------------------------------------------
    def _status_text(self) -> str:
        return f"{config.APP_NAME}  •  {config.MODEL} on {self.transcriber.device}"

    # -- hotkey callbacks (pynput thread) ----------------------------------
    def _on_press(self) -> None:
        self.recorder.start()
        self.overlay.show_recording()

    def _on_release(self) -> None:
        audio = self.recorder.stop()
        self.overlay.show_transcribing()
        threading.Thread(target=self._process, args=(audio,), daemon=True).start()

    def _process(self, audio) -> None:  # noqa: ANN001
        # Serialize so overlapping utterances don't race the injector.
        with self._busy:
            try:
                text = self.transcriber.transcribe(audio)
                if text:
                    print(f"[transcribed] {text}")
                    injector.inject(text)
            except Exception as exc:  # noqa: BLE001 - keep the app alive
                print(f"[error] transcription/injection failed: {exc}")
            finally:
                self.overlay.hide()

    # -- lifecycle ---------------------------------------------------------
    def _quit(self) -> None:
        self.ptt.stop()
        self.overlay.quit()  # unblocks the main-thread mainloop

    def run(self) -> None:
        print(f"[startup] loading model '{config.MODEL}' (device={config.DEVICE})…")
        self.transcriber.load()
        self.tray.start()
        self.ptt.start()
        print(f"[ready] hold {config.PTT_KEY} to dictate. Quit from the tray icon.")
        self.overlay.run()  # blocks until quit; returns on tray Quit
        self.tray.stop()
        print("[shutdown] bye")


# ---------------------------------------------------------------------------
# CLI sanity-check entry points
# ---------------------------------------------------------------------------

def _selftest() -> int:
    print("[selftest] importing modules… OK")
    t = Transcriber()
    t0 = time.time()
    t.load()
    print(f"[selftest] model loaded on {t.device}/{t.compute_type} "
          f"in {time.time() - t0:.1f}s")
    # tiny silent buffer to exercise the transcribe path
    import numpy as np
    _ = t.transcribe(np.zeros(config.SAMPLE_RATE, dtype=np.float32))
    print("[selftest] transcribe path OK")
    return 0


def _record_test() -> int:
    import numpy as np  # noqa: F401
    rec = Recorder()
    t = Transcriber()
    t.load()
    print("[record-test] recording 3 seconds — speak now…")
    rec.start()
    time.sleep(3)
    audio = rec.stop()
    print(f"[record-test] captured {audio.size / config.SAMPLE_RATE:.1f}s")
    text = t.transcribe(audio)
    print(f"[record-test] transcription: {text!r}")
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return _selftest()
    if "--record-test" in sys.argv:
        return _record_test()

    lock = SingleInstance()
    if not lock.acquire():
        print("[exit] another instance of Ramo Speech-to-Text is already running.")
        return 1
    try:
        App().run()
    finally:
        lock.release()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
