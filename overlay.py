"""Floating VU-meter overlay — runs as a SEPARATE PROCESS.

Why a separate process: pystray owns the GTK main loop on the main thread of
the app process, and Tkinter needs its own mainloop on a main thread too. Two
GUI loops can't share one thread, so the overlay lives in its own process.

Protocol: the parent writes one float per line (0..1) to this process's stdin.
A line "STOP" or EOF tears the window down. Run standalone for a quick demo:

    python overlay.py --demo
"""
from __future__ import annotations

import sys
import threading
import tkinter as tk

BAR_W, BAR_H = 260, 14
PAD = 8


class Overlay:
    def __init__(self) -> None:
        self.level = 0.0
        self.alive = True

        self.root = tk.Tk()
        self.root.overrideredirect(True)          # no title bar
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.85)
        except tk.TclError:
            pass
        self.root.configure(bg="#101014")

        w = BAR_W + 2 * PAD
        h = BAR_H + 2 * PAD
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - w) // 2
        y = sh - h - 80                            # near bottom centre
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        self.canvas = tk.Canvas(
            self.root, width=BAR_W, height=BAR_H,
            bg="#101014", highlightthickness=0,
        )
        self.canvas.pack(padx=PAD, pady=PAD)
        self._bg = self.canvas.create_rectangle(
            0, 0, BAR_W, BAR_H, fill="#26262e", outline="",
        )
        self._bar = self.canvas.create_rectangle(
            0, 0, 0, BAR_H, fill="#4fc3f7", outline="",
        )

    def _stdin_reader(self) -> None:
        for raw in sys.stdin:
            line = raw.strip()
            if line == "":
                continue
            if line == "STOP":
                break
            try:
                self.level = max(0.0, min(1.0, float(line)))
            except ValueError:
                pass
        self.alive = False

    def _tick(self) -> None:
        if not self.alive:
            self.root.destroy()
            return
        width = int(self.level * BAR_W)
        # colour shifts green -> blue -> red-ish with level
        colour = "#4fc3f7" if self.level < 0.8 else "#ff7043"
        self.canvas.coords(self._bar, 0, 0, width, BAR_H)
        self.canvas.itemconfig(self._bar, fill=colour)
        self.root.after(33, self._tick)           # ~30 fps

    def run(self) -> None:
        t = threading.Thread(target=self._stdin_reader, daemon=True)
        t.start()
        self.root.after(33, self._tick)
        self.root.mainloop()


def _demo() -> None:
    import math
    import time

    ov = Overlay()

    def feed() -> None:
        i = 0
        while ov.alive and i < 300:
            ov.level = 0.5 + 0.5 * math.sin(i / 5.0)
            time.sleep(0.03)
            i += 1
        ov.alive = False

    threading.Thread(target=feed, daemon=True).start()
    ov.root.after(33, ov._tick)
    ov.root.mainloop()


if __name__ == "__main__":
    if "--demo" in sys.argv:
        _demo()
    else:
        Overlay().run()
