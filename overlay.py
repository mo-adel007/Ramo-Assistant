"""Recording overlay via Tkinter — a small always-on-top status pill.

Threading model: Tkinter is single-threaded, so this class OWNS the Tk root
and runs ``mainloop`` on the main thread (``run()``). All the public control
methods (``show``, ``hide``, ``set_state``, ``quit``) are thread-safe: they
marshal work onto the Tk thread with ``root.after`` so they can be called
from the pynput listener thread or the tray thread.
"""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Callable, Optional

import config


class Overlay:
    def __init__(self, level_source: Optional[Callable[[], float]] = None) -> None:
        self._level_source = level_source or (lambda: 0.0)
        self._q: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self.root: tk.Tk | None = None
        self._canvas: tk.Canvas | None = None
        self._label: tk.Label | None = None
        self._state = "idle"

    # -- Tk-thread setup ---------------------------------------------------
    def _build(self) -> None:
        root = tk.Tk()
        self.root = root
        root.overrideredirect(True)          # no title bar
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.92)
        root.configure(bg="#1e1e1e")

        w, h = 220, 56
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        x = (sw - w) // 2
        y = sh - h - 80                      # near bottom-center
        root.geometry(f"{w}x{h}+{x}+{y}")

        self._canvas = tk.Canvas(root, width=24, height=24, bg="#1e1e1e",
                                 highlightthickness=0)
        self._canvas.place(x=16, y=16)
        self._dot = self._canvas.create_oval(2, 2, 22, 22, fill="#e53935",
                                             outline="")

        self._label = tk.Label(root, text="Listening…", fg="#f5f5f5",
                               bg="#1e1e1e", font=("Segoe UI", 12))
        self._label.place(x=52, y=16)

        root.withdraw()                      # hidden until first show()
        self._pump()                         # start the queue/animation loop

    # -- animation + command pump (runs on Tk thread) ----------------------
    def _pump(self) -> None:
        assert self.root is not None
        # drain thread-safe commands
        try:
            while True:
                self._q.get_nowait()()
        except queue.Empty:
            pass
        # pulse the dot with the mic level while recording
        if self._state == "recording" and self._canvas is not None:
            lvl = self._level_source()
            shade = int(120 + 135 * min(1.0, lvl))
            self._canvas.itemconfig(self._dot, fill=f"#{shade:02x}2020")
        self.root.after(40, self._pump)

    # -- thread-safe controls ---------------------------------------------
    def _post(self, fn: Callable[[], None]) -> None:
        self._q.put(fn)

    def show_recording(self) -> None:
        def _do() -> None:
            self._state = "recording"
            if self._label:
                self._label.config(text="Listening…")
            if self.root:
                self.root.deiconify()
                self.root.attributes("-topmost", True)
        self._post(_do)

    def show_transcribing(self) -> None:
        def _do() -> None:
            self._state = "transcribing"
            if self._label:
                self._label.config(text="Transcribing…")
            if self._canvas:
                self._canvas.itemconfig(self._dot, fill="#fbc02d")
        self._post(_do)

    def hide(self) -> None:
        def _do() -> None:
            self._state = "idle"
            if self.root:
                self.root.withdraw()
        self._post(_do)

    def quit(self) -> None:
        def _do() -> None:
            if self.root:
                self.root.quit()
        self._post(_do)

    # -- main-thread entry point ------------------------------------------
    def run(self) -> None:
        """Build the UI and block on the Tk main loop (call on main thread)."""
        self._build()
        assert self.root is not None
        self.root.mainloop()
        # mainloop returned (quit requested) -> tear down
        try:
            self.root.destroy()
        except tk.TclError:
            pass
