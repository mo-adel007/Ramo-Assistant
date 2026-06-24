"""Live equalizer VU-meter overlay — runs as a SEPARATE PROCESS.

Why a separate process: pystray owns the GTK main loop on the app's main thread,
and Tkinter needs its own mainloop on a main thread too. Two GUI loops can't
share one thread, so the overlay lives in its own process.

A row of bars bounces with your voice. Each bar is coloured by its own height
(green -> cyan -> yellow -> orange -> red), so louder speech glows warmer. When
you're quiet the bars do a soft idle shimmer so it never looks dead.

Protocol: the parent writes one float per line (0..1) to stdin; "STOP" or EOF
tears the window down. Standalone demo:  python overlay.py --demo
"""
from __future__ import annotations

import math
import random
import sys
import threading
import tkinter as tk

try:
    import config
    TITLE = config.OVERLAY_TITLE
    SUBTITLE = config.OVERLAY_SUBTITLE
except Exception:  # standalone / config missing
    TITLE, SUBTITLE = "Ramo", "speech to text"


def _active_monitor_geometry():
    """(x, y, w, h) of the monitor under the mouse pointer (else primary).

    Tkinter's winfo_screenwidth() spans ALL monitors on X11, so centring there
    lands on the seam between screens. GTK gives us per-monitor geometry.
    Returns None if GTK is unavailable (caller falls back to whole screen).
    """
    try:
        import gi
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk

        display = Gdk.Display.get_default()
        monitor = None
        try:
            seat = display.get_default_seat()
            _screen, px, py = seat.get_pointer().get_position()
            monitor = display.get_monitor_at_point(px, py)
        except Exception:
            monitor = None
        if monitor is None:
            monitor = display.get_primary_monitor()
        g = monitor.get_geometry()
        return g.x, g.y, g.width, g.height
    except Exception:
        return None

# -- look & feel -------------------------------------------------------------
BARS = 13
BAR_W = 9
GAP = 7
MAX_BAR = 48          # tallest a bar can get (px)
PAD = 14
BG = "#0d0d12"

INNER_W = BARS * BAR_W + (BARS + 1) * GAP
INNER_H = MAX_BAR

# colour gradient stops: (position 0..1, (r, g, b))
_STOPS = [
    (0.00, (0x00, 0xE6, 0x76)),   # green
    (0.30, (0x00, 0xE5, 0xFF)),   # cyan
    (0.55, (0xFF, 0xEB, 0x3B)),   # yellow
    (0.78, (0xFF, 0x91, 0x00)),   # orange
    (1.00, (0xFF, 0x17, 0x44)),   # red
]


def _colour(h: float) -> str:
    """Map a 0..1 height to a hex colour along the gradient."""
    h = max(0.0, min(1.0, h))
    for (p0, c0), (p1, c1) in zip(_STOPS, _STOPS[1:]):
        if h <= p1:
            t = 0.0 if p1 == p0 else (h - p0) / (p1 - p0)
            r = int(c0[0] + (c1[0] - c0[0]) * t)
            g = int(c0[1] + (c1[1] - c0[1]) * t)
            b = int(c0[2] + (c1[2] - c0[2]) * t)
            return f"#{r:02x}{g:02x}{b:02x}"
    return "#ff1744"


class Overlay:
    def __init__(self) -> None:
        self.level = 0.0
        self.alive = True
        self.mode = "vu"            # "vu" while recording, "processing" after
        self._proc_labelled = False  # subtitle swapped to "processing…" once
        self._t = 0.0
        self._heights = [0.05] * BARS
        # per-bar animation params so the bars dance independently
        self._speed = [random.uniform(0.18, 0.42) for _ in range(BARS)]
        self._phase = [random.uniform(0.0, math.tau) for _ in range(BARS)]

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.92)
        except tk.TclError:
            pass
        self.root.configure(bg=BG)

        # branding row: title + subtitle
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=PAD, pady=(PAD, 0))
        tk.Label(
            header, text=TITLE, bg=BG, fg="#4fc3f7",
            font=("Sans", 11, "bold"),
        ).pack(side="left")
        self._subtitle = tk.Label(
            header, text=f"  {SUBTITLE}", bg=BG, fg="#6b6b78",
            font=("Sans", 8),
        )
        self._subtitle.pack(side="left", anchor="s", pady=(0, 2))

        self.canvas = tk.Canvas(
            self.root, width=INNER_W, height=INNER_H,
            bg=BG, highlightthickness=0,
        )
        self.canvas.pack(padx=PAD, pady=(4, PAD))

        # size & place on the monitor under the pointer (multi-monitor safe)
        w = INNER_W + 2 * PAD
        h = INNER_H + 2 * PAD + 26  # + header height
        geo = _active_monitor_geometry()
        if geo is not None:
            mx, my, mw, mh = geo
        else:
            mx, my = 0, 0
            mw = self.root.winfo_screenwidth()
            mh = self.root.winfo_screenheight()
        x = mx + (mw - w) // 2
        y = my + mh - h - 90
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        # build bar + dim "track" rectangles once; we just move/recolour them
        self._bars = []
        self._tracks = []
        for i in range(BARS):
            x0 = GAP + i * (BAR_W + GAP)
            x1 = x0 + BAR_W
            self._tracks.append(self.canvas.create_rectangle(
                x0, 0, x1, INNER_H, fill="#1b1b24", outline="",
            ))
            self._bars.append(self.canvas.create_rectangle(
                x0, INNER_H, x1, INNER_H, fill="#00e676", outline="",
            ))

    # -- input ---------------------------------------------------------------
    def _stdin_reader(self) -> None:
        for raw in sys.stdin:
            line = raw.strip()
            if line == "":
                continue
            if line == "STOP":
                break
            if line == "PROCESSING":
                # voice is done; switch to the "working in the background" look
                self.mode = "processing"
                continue
            try:
                self.level = max(0.0, min(1.0, float(line)))
            except ValueError:
                pass
        self.alive = False

    # -- animation -----------------------------------------------------------
    def _tick(self) -> None:
        if not self.alive:
            self.root.destroy()
            return

        if self.mode == "processing":
            self._tick_processing()
            self.root.after(28, self._tick)
            return

        lvl = self.level
        for i in range(BARS):
            osc = 0.5 + 0.5 * math.sin(self._t * self._speed[i] * 6.0 + self._phase[i])
            if lvl < 0.06:
                # near-flat resting state: a barely-there slow breath
                target = 0.04 + 0.02 * osc
            else:
                # bars driven by voice: tall + lively, modulated per-bar
                target = lvl * (0.55 + 0.45 * osc)
                target += random.uniform(-0.05, 0.05) * lvl
            target = max(0.03, min(1.0, target))
            cur = self._heights[i]
            # rise quickly, fall a bit slower (classic VU feel)
            cur += (target - cur) * (0.55 if target > cur else 0.28)
            self._heights[i] = cur

            x0 = GAP + i * (BAR_W + GAP)
            x1 = x0 + BAR_W
            top = INNER_H - cur * MAX_BAR
            self.canvas.coords(self._bars[i], x0, top, x1, INNER_H)
            self.canvas.itemconfig(self._bars[i], fill=_colour(cur))

        self._t += 0.12
        self.root.after(28, self._tick)                    # ~35 fps

    def _tick_processing(self) -> None:
        """A bright crest sweeps back and forth across the bars — reads as
        'working in the background' while transcription runs off-screen."""
        if not self._proc_labelled:
            self._subtitle.config(text="  processing…")
            self._proc_labelled = True

        # smooth back-and-forth crest position across the row
        centre = (0.5 + 0.5 * math.sin(self._t * 1.1)) * (BARS - 1)
        for i in range(BARS):
            d = abs(i - centre)
            target = max(0.05, 1.0 - d / 2.4)   # tall near the crest, low far away
            cur = self._heights[i]
            cur += (target - cur) * 0.5
            self._heights[i] = cur

            x0 = GAP + i * (BAR_W + GAP)
            x1 = x0 + BAR_W
            top = INNER_H - cur * MAX_BAR
            self.canvas.coords(self._bars[i], x0, top, x1, INNER_H)
            self.canvas.itemconfig(self._bars[i], fill=_colour(cur))

        self._t += 0.12

    def run(self) -> None:
        threading.Thread(target=self._stdin_reader, daemon=True).start()
        self.root.after(28, self._tick)
        self.root.mainloop()


def _demo() -> None:
    import time

    ov = Overlay()

    def feed() -> None:
        i = 0
        while ov.alive and i < 500:
            # fake a voice that swells and dips
            ov.level = max(0.0, 0.55 + 0.45 * math.sin(i / 12.0)
                           + random.uniform(-0.1, 0.1))
            time.sleep(0.03)
            i += 1
        ov.alive = False

    threading.Thread(target=feed, daemon=True).start()
    ov.root.after(28, ov._tick)
    ov.root.mainloop()


if __name__ == "__main__":
    if "--demo" in sys.argv:
        _demo()
    else:
        Overlay().run()
