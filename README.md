# Ramo Speech-to-Text (Windows)

Local push-to-talk voice dictation. Hold **Right Ctrl**, speak, release — your
words are transcribed on-device with [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
and pasted into whatever window has focus. No cloud, no accounts.

Windows-native rebuild of the Ubuntu [Ramo-Assistant](https://github.com/mo-adel007/Ramo-Assistant):
the AI pipeline is unchanged; the OS-integration layer (text injection, tray,
single-instance, autostart) was rewritten for Win32.

## Requirements

- Windows 10/11 x64
- Python 3.13 ([python.org](https://www.python.org/downloads/))
- NVIDIA GPU optional (RTX 4060 tested). Runs on CPU automatically if absent.

## Install

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

This creates a `.venv`, installs dependencies (incl. CUDA/cuDNN runtime,
~2–3 GB), runs a self-test that loads the Whisper model, and registers an
autostart shortcut in your Startup folder.

Flags:
- `-NoAutostart` — install without the login shortcut
- `-Uninstall` — remove the autostart shortcut

## Run

- **Windowless (tray only):** double-click `start.bat`
- **With console logs:** `.venv\Scripts\python.exe main.py`
- Hold **Right Ctrl** to dictate. Quit from the tray icon.

## Configuration

Settings live in `config.py`, overridable via environment variables:

| Setting | Env var | Default | Notes |
|---|---|---|---|
| Model | `RAMO_MODEL` | `medium.en` | `large-v3` for multilingual, `small.en` for light |
| Device | `RAMO_DEVICE` | `auto` | `auto` \| `cuda` \| `cpu` |
| PTT key | `RAMO_PTT_KEY` | `ctrl_r` | any pynput key name |

## Sanity checks

```powershell
.venv\Scripts\python.exe main.py --selftest      # imports + model load + device
.venv\Scripts\python.exe main.py --record-test   # 3s capture -> transcription
```

## Architecture

| Module | Role |
|---|---|
| `recorder.py` | sounddevice 16 kHz mono capture + live level |
| `transcriber.py` | faster-whisper, GPU float16 → CPU int8 fallback |
| `hotkey.py` | pynput Right-Ctrl push-to-talk |
| `overlay.py` | Tkinter recording pill (owns the Tk main loop) |
| `injector.py` | pynput keystroke typing (works in terminals too) |
| `tray.py` | pystray Windows tray icon (own thread) |
| `single_instance.py` | Windows named-mutex lock |
| `config.py` | settings + CUDA DLL bootstrap |
| `main.py` | orchestration + threading |

### CUDA on Windows note
The cuDNN/cuBLAS DLLs ship inside the pip `nvidia-*` packages under
`site-packages\nvidia\*\bin`, which Windows does not search by default.
`config.add_cuda_dll_dirs()` registers them via `os.add_dll_directory()` at
startup — this is what prevents the common `cudnn_ops64_9.dll not found` error.
