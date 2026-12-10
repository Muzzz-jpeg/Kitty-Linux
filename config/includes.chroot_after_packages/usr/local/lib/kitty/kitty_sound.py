"""Fire-and-forget sound playback. Tries PipeWire, then PulseAudio, then ALSA."""
import os
import shutil
import subprocess

SOUND_DIR = "/usr/share/kitty/sounds"
ENABLED = True
_PLAYERS = (("pw-play", []), ("paplay", []), ("aplay", ["-q"]))


def play(name):
    if not ENABLED:
        return False
    path = os.path.join(SOUND_DIR, name + ".wav")
    if not os.path.exists(path):
        return False
    for exe, args in _PLAYERS:
        found = shutil.which(exe)
        if not found:
            continue
        try:
            subprocess.Popen([found, *args, path], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return True
        except OSError:
            continue
    return False
