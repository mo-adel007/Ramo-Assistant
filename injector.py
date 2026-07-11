"""Text injection on Windows — type real keystrokes into the focused window.

Replaces the previous clipboard + Ctrl+V paste strategy. Pasting via Ctrl+V
only works in normal text fields; terminals (CMD, PowerShell, the VS Code
integrated terminal, SSH TUIs) do NOT treat Ctrl+V as paste, so dictated text
silently never appeared there.

Instead we synthesize actual keystrokes via ``pynput`` (already a dependency
for the push-to-talk listener). ``Controller.type`` emits the text as real
character input through Windows ``SendInput``, so it lands in whatever window
has focus — editors, browsers, chat boxes, and terminals alike — and never
touches the user's clipboard.

Note: characters are sent one at a time, so a literal newline in ``text`` acts
like pressing Enter. Whisper single-utterance output effectively never contains
newlines, so the text is typed verbatim to preserve the transcription exactly.
"""

from __future__ import annotations

from pynput.keyboard import Controller

_kbd = Controller()


def inject(text: str) -> None:
    """Type ``text`` as keystrokes into the active window."""
    if not text:
        return
    _kbd.type(text)
