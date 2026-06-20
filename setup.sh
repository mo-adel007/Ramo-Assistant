#!/usr/bin/env bash
# voice-clip setup — creates a venv on the SYSTEM python (3.12) so PyGObject/GTK
# from python3-gi are available, installs deps, and (optionally) enables
# autostart on login.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$HERE/.venv"
SYS_PY="/usr/bin/python3"

echo "==> voice-clip setup in $HERE"

# 1. system deps sanity ------------------------------------------------------
missing=()
command -v xdotool >/dev/null || missing+=("xdotool")
"$SYS_PY" -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" 2>/dev/null \
  || missing+=("python3-gi gir1.2-gtk-3.0")
"$SYS_PY" -c "import gi; gi.require_version('AyatanaAppIndicator3','0.1'); from gi.repository import AyatanaAppIndicator3" 2>/dev/null \
  || missing+=("gir1.2-ayatanaappindicator3-0.1")
# ldconfig may not be on a conda PATH; check via full path or the lib file.
if ! { /sbin/ldconfig -p 2>/dev/null || ldconfig -p 2>/dev/null; } | grep -qi portaudio \
   && ! ls /usr/lib/*/libportaudio.so.2 >/dev/null 2>&1; then
  missing+=("libportaudio2")
fi
if (( ${#missing[@]} )); then
  echo "!! Missing system packages: ${missing[*]}"
  echo "   sudo apt install ${missing[*]}"
  exit 1
fi

# 2. venv --------------------------------------------------------------------
if [[ ! -d "$VENV" ]]; then
  echo "==> creating venv (system-site-packages) with $SYS_PY"
  "$SYS_PY" -m venv --system-site-packages "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
python -m pip install --upgrade pip >/dev/null
echo "==> installing Python deps"
python -m pip install -r "$HERE/requirements.txt"

# 3. verify gi reachable from inside the venv --------------------------------
python -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk; print('  gi/Gtk3 OK inside venv')"

# 4. AppIndicator extension (Ubuntu ships it; just check) ---------------------
if command -v gnome-extensions >/dev/null; then
  if gnome-extensions list 2>/dev/null | grep -qi appindicator; then
    ext="$(gnome-extensions list | grep -i appindicator | head -1)"
    state="$(gnome-extensions info "$ext" 2>/dev/null | awk -F': ' '/State/{print $2}')"
    echo "  AppIndicator extension: $ext ($state)"
    if [[ "$state" != "ACTIVE" && "$state" != "ENABLED" ]]; then
      echo "  enabling $ext"; gnome-extensions enable "$ext" || true
    fi
  else
    echo "!! No AppIndicator extension found — the tray icon may not appear."
    echo "   Install 'AppIndicator and KStatusNotifierItem Support' from GNOME Extensions."
  fi
fi

# 5. autostart ---------------------------------------------------------------
if [[ "${1:-}" == "--autostart" ]]; then
  AUTODIR="$HOME/.config/autostart"
  mkdir -p "$AUTODIR"
  cat > "$AUTODIR/voice-clip.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=voice-clip
Comment=Push-to-talk dictation (hold Right Ctrl)
Exec=$VENV/bin/python $HERE/main.py
Icon=audio-input-microphone
Terminal=false
X-GNOME-Autostart-enabled=true
Categories=Utility;
EOF
  echo "==> autostart installed: $AUTODIR/voice-clip.desktop"
fi

echo
echo "Done. Try it:"
echo "  $VENV/bin/python $HERE/main.py --selftest"
echo "  $VENV/bin/python $HERE/main.py --record-test"
echo "  $VENV/bin/python $HERE/main.py        # run the tray app"
echo "Enable autostart later with:  ./setup.sh --autostart"
