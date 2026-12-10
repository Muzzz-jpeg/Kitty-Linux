"""Animation maths for the Kitty glass overlay. Pure Python: no GTK, no cairo."""
import math

T_ICON = 0.30      # keyboard glyph starts fading in
T_TICK = 0.75      # tick / slash starts drawing
T_SUCCESS = 0.85   # success sound fires
T_EXIT = 2.25      # pill starts collapsing back into a droplet
T_TOTAL = 3.0


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def smoothstep(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * (3 - 2 * t)


def spring(t, freq=1.4, zeta=0.5):
    """Under-damped spring step response: 0 -> 1 with a little overshoot (closed form, frame-rate independent)."""
    if t <= 0:
        return 0.0
    w0 = 2 * math.pi * freq
    wd = w0 * math.sqrt(1 - zeta * zeta)
    a = zeta * w0
    return 1 - math.exp(-a * t) * (math.cos(wd * t) + (a / wd) * math.sin(wd * t))


def frame(t):
    """Everything the renderer needs at time t (seconds since the animation started)."""
    enter = spring(t)
    exit_p = clamp((t - T_EXIT) / 0.65) ** 3
    grow = max(0.0, enter * (1 - exit_p))                 # 0 = droplet, 1 = full pill, >1 = overshoot
    wob = 5.0 * math.exp(-2.8 * t) + 4.0 * math.sin(math.pi * clamp((t - T_EXIT) / 0.65))
    content = smoothstep(T_ICON, T_ICON + 0.25, t) * (1 - smoothstep(T_EXIT - 0.15, T_EXIT + 0.1, t))
    tick = smoothstep(T_TICK, T_TICK + 0.40, t)
    return {
        "t": t,
        "grow": grow,
        "fall": (1 - enter) + exit_p,                     # >0 below rest position, <0 above (overshoot)
        "wob_amp": wob,
        "wob_phase": 16.0 * t,
        "content": content,
        "tick": tick,
        "sheen": clamp((t - 0.45) / 0.9),
        "done": t >= T_TOTAL,
    }


def capsule_points(cx, cy, w, h, n=120, wob_amp=0.0, wob_phase=0.0):
    """Outline of a stadium/capsule (w x h) as n points, with a liquid ripple along the normals."""
    r = h / 2.0
    w = max(w, h)
    a = w / 2.0 - r
    L = 2 * a
    arc = math.pi * r
    per = 2 * L + 2 * arc
    pts = []
    for i in range(n):
        s = per * i / n
        if s < L:
            x, y, nx, ny = -a + s, -r, 0.0, -1.0
        elif s < L + arc:
            th = (s - L) / r - math.pi / 2
            x, y, nx, ny = a + r * math.cos(th), r * math.sin(th), math.cos(th), math.sin(th)
        elif s < 2 * L + arc:
            u = s - L - arc
            x, y, nx, ny = a - u, r, 0.0, 1.0
        else:
            th = (s - 2 * L - arc) / r + math.pi / 2
            x, y, nx, ny = -a + r * math.cos(th), r * math.sin(th), math.cos(th), math.sin(th)
        d = wob_amp * math.sin(2 * math.pi * 3 * i / n + wob_phase)
        pts.append((cx + x + nx * d, cy + y + ny * d))
    return pts


# ================================================================== charging splash
import random as _random

SPLASH_TOTAL = 2.5
_RING_DELAYS = (0.0, 0.16, 0.32)
_rng = _random.Random(11)
# (angle offset from the inward normal [rad], speed px/s, radius px, start delay s)
DROPS = [((_rng.random() - 0.5) * math.radians(150), 240 + _rng.random() * 420, 3 + _rng.random() * 5.5, _rng.random() * 0.22)
         for _ in range(16)]


def ease_out(p):
    return 1 - (1 - p) ** 3


def splash_frame(t):
    rings = []
    for i, d in enumerate(_RING_DELAYS):
        p = clamp((t - d) / 1.5)
        if 0 < p < 1:
            rings.append({"p": ease_out(p), "a": (1 - p) ** 1.6, "thick": 15 * (1 - 0.7 * p) + 2,
                          "wob": 1.0 - 0.5 * p, "idx": i})
    exit_p = smoothstep(1.85, 2.3, t)
    return {
        "t": t,
        "flash": max(0.0, 1 - t / 0.45) ** 2,
        "rings": rings,
        "dome": max(0.0, spring(t, 1.8, 0.45)) * (1 - exit_p),
        "badge": max(0.0, spring(t - 0.45, 2.0, 0.5)) * (1 - exit_p),
        "badge_a": smoothstep(0.45, 0.65, t) * (1 - exit_p),
        "done": t >= SPLASH_TOTAL,
    }


def drop_state(i, t):
    """(distance, size, alpha) of droplet i at time t, or None if not visible."""
    ang, speed, size, delay = DROPS[i]
    tt = t - delay
    if tt <= 0 or tt > 1.4:
        return None
    k = 3.0
    return speed * (1 - math.exp(-k * tt)) / k, size * (1 - 0.6 * clamp(tt / 1.4)), 1 - clamp(tt / 1.4) ** 1.5


# ================================================================== volume pill (iOS style)
class Spring:
    """Tiny damped spring for UI values that follow a target (semi-implicit Euler, stable at any dt)."""

    def __init__(self, value=0.0, k=380.0, c=23.0):
        self.x, self.v, self.target, self.k, self.c = value, 0.0, value, k, c

    def step(self, dt):
        dt = min(dt, 1 / 30.0)
        self.v += (self.k * (self.target - self.x) - self.c * self.v) * dt
        self.x += self.v * dt
        return self.x
