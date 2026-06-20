# voice-clip (Linux)

Push-to-talk dictation for **Ubuntu / X11 / GNOME**. Hold **Right Ctrl**, speak,
release — the audio is transcribed locally with [faster-whisper] and pasted into
whatever window has focus. No cloud, no accounts.

A faithful Linux port of [Riaan-Fourie/voice-clip] (macOS). The macOS→Linux swaps:

| Concern        | macOS original      | Linux here          |
|----------------|---------------------|---------------------|
| Hotkey         | CGEventTap (Quartz) | `pynput`            |
| Audio          | sounddevice         | `sounddevice`       |
| STT            | mlx-whisper (Metal) | `faster-whisper`    |
| Text injection | pbcopy + Quartz ⌘V  | GTK clipboard + `xdotool` Ctrl+V |
| Tray           | rumps (menu bar)    | `pystray` (AppIndicator) |
| Overlay        | NSPanel             | Tkinter (child process) |

## Requirements

System packages (Ubuntu):

```bash
sudo apt install xdotool python3-gi gir1.2-gtk-3.0 \
                 gir1.2-ayatanaappindicator3-0.1 libportaudio2
```

`gir1.2-ayatanaappindicator3-0.1` is the GObject-Introspection typelib pystray
needs to draw the tray icon — the `.so` ships with Ubuntu but the typelib does
not, so this one is easy to miss.

GNOME shows the tray icon via the **AppIndicator** extension (Ubuntu ships it
enabled by default).

## Install

```bash
cd ~/voice-clip
./setup.sh              # creates .venv on system python 3.12, installs deps
./setup.sh --autostart  # …and start in the tray on every login
```

`setup.sh` builds the venv with `--system-site-packages` so the system
PyGObject/GTK are reachable (they are not pip-installable cleanly on conda
Python, which is why we use `/usr/bin/python3`).

## Use

```bash
.venv/bin/python main.py              # run the tray app
.venv/bin/python main.py --selftest   # non-interactive sanity checks
.venv/bin/python main.py --record-test  # record 3s and print the transcription
```

Then: focus any text field, **hold Right Ctrl**, speak, release. The tray icon
shows state (grey idle → red recording → amber transcribing → green pasted).

## Configuration

Everything tunable lives in `config.py`. Notable knobs:

- `TRIGGER_KEY` — push-to-talk key (default `ctrl_r`)
- `MODEL_NAME` — `base.en` (swap for `small.en` for accuracy)
- `DEVICE` / `COMPUTE_TYPE` — **`cpu` / `int8`** now; set `cuda` / `float16`
  once the NVIDIA driver is installed (GTX 1650). Or override per-run:
  `VOICECLIP_DEVICE=cuda VOICECLIP_COMPUTE=float16 .venv/bin/python main.py`

## Notes / trade-offs

- Pasting **overwrites the clipboard** (faithful to the original).
- First run downloads the `base.en` model (~140 MB) once.
- Designed for **X11**. On Wayland, global key capture and synthetic paste are
  restricted and would need evdev/uinput + ydotool instead.

[faster-whisper]: https://github.com/SYSTRAN/faster-whisper
[Riaan-Fourie/voice-clip]: https://github.com/Riaan-Fourie/voice-clip
