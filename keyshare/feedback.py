"""A short sound on every switch, so you always know where you're typing."""

import subprocess
import sys
import threading

_MAC_SOUNDS = {"local": "Pop", "remote": "Tink", "both": "Glass",
               "refused": "Basso", "connected": "Hero"}
_WIN_TONES = {"local": 440, "remote": 880, "both": 660, "refused": 200, "connected": 1000}

enabled = True


def _play(kind):
    if not enabled:
        return
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["afplay", f"/System/Library/Sounds/{_MAC_SOUNDS[kind]}.aiff"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif sys.platform == "win32":
            import winsound

            threading.Thread(target=winsound.Beep, args=(_WIN_TONES[kind], 90),
                             daemon=True).start()
    except Exception:
        pass


def mode(name):
    _play(name)


def refused():
    _play("refused")


def connected():
    _play("connected")
