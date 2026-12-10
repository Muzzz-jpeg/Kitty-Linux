"""Where the volume buttons and charging port physically are, mapped onto the (possibly rotated) screen."""
import os
import re
import subprocess

CONF_PATHS = ("/etc/kitty/hardware.conf", os.path.expanduser("~/.config/kitty/hardware.conf"))
DEFAULTS = {
    "volume_edge": "left", "volume_up_pos": "0.143", "volume_down_pos": "0.220",
    "charge_edge": "right", "charge_pos": "0.82",
    "rotation": "auto", "splash_radius": "520", "sounds": "on",
}
_PHYS = {   # edge -> (u, v, inward normal x, inward normal y) in native landscape, u,v in 0..1
    "left": lambda p: (0.0, p, 1.0, 0.0),
    "right": lambda p: (1.0, p, -1.0, 0.0),
    "top": lambda p: (p, 0.0, 0.0, 1.0),
    "bottom": lambda p: (p, 1.0, 0.0, -1.0),
}


def load():
    cfg = dict(DEFAULTS)
    for path in CONF_PATHS:
        try:
            with open(path) as fh:
                for line in fh:
                    line = line.split("#", 1)[0].strip()
                    if "=" in line:
                        k, v = line.split("=", 1)
                        cfg[k.strip()] = v.strip()
        except OSError:
            pass
    return cfg


def detect_rotation():
    try:
        out = subprocess.run(["xrandr", "--query"], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return "normal"
    m = re.search(r"\bconnected(?: primary)? \d+x\d+\+\d+\+\d+ (left|right|inverted) \(", out)
    return m.group(1) if m else "normal"


def rotation(cfg):
    r = cfg.get("rotation", "auto")
    return detect_rotation() if r == "auto" else (r if r in ("normal", "left", "right", "inverted") else "normal")


def anchor(edge, pos, rot, sw, sh):
    """Point on the *logical* screen (sw x sh) -> (x, y, inward_nx, inward_ny, logical_edge)."""
    pos = max(0.0, min(1.0, float(pos)))
    u, v, nx, ny = _PHYS[edge](pos)
    if rot == "left":            # xrandr 'left': picture rotated 90 deg counter-clockwise
        lu, lv, nx, ny = 1 - v, u, -ny, nx
    elif rot == "right":         # picture rotated 90 deg clockwise
        lu, lv, nx, ny = v, 1 - u, ny, -nx
    elif rot == "inverted":
        lu, lv, nx, ny = 1 - u, 1 - v, -nx, -ny
    else:
        lu, lv = u, v
    if nx > 0.5:
        le = "left"
    elif nx < -0.5:
        le = "right"
    elif ny > 0.5:
        le = "top"
    else:
        le = "bottom"
    return lu * sw, lv * sh, nx, ny, le
