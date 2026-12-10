#!/usr/bin/env python3
"""Generate Kitty Linux sounds + wallpaper (needs numpy + Pillow). Output is already shipped in the kit."""
import math, os, wave
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "includes.chroot_after_packages")
SND = os.path.join(ROOT, "usr/share/kitty/sounds")
BG = os.path.join(ROOT, "usr/share/backgrounds/kitty")
SR = 44100
rng = np.random.default_rng(7)

def write_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())

def bell(freq, dur, start, total, amp=1.0):
    n = int(total * SR); t = np.arange(n) / SR
    tt = np.clip(t - start, 0, None)
    env = np.exp(-tt / 0.26) * (t >= start)
    env *= np.minimum(1, tt / 0.004)            # 4 ms attack, no click
    tone = (np.sin(2*np.pi*freq*tt) + 0.32*np.sin(2*np.pi*freq*2.0*tt)*np.exp(-tt/0.12)
            + 0.10*np.sin(2*np.pi*freq*3.01*tt)*np.exp(-tt/0.07))
    return amp * env * tone

def click():
    n = int(0.075 * SR); t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = noise - np.concatenate([[0], noise[:-1]]) * 0.95       # crude high-pass
    x = 0.35*noise*np.exp(-t/0.0045) + 0.55*np.sin(2*np.pi*2100*t)*np.exp(-t/0.010) \
        + 0.35*np.sin(2*np.pi*240*t)*np.exp(-t/0.018)
    x *= np.minimum(1, t/0.0006)
    return 0.8 * x / np.max(np.abs(x))

def chime(notes, gap, total=0.95):
    x = sum(bell(f, 0.8, i*gap, total, a) for i, (f, a) in enumerate(notes))
    fade = np.minimum(1, (total - np.arange(len(x))/SR) / 0.06)
    x = x * fade
    return 0.6 * x / np.max(np.abs(x))

def tick():
    n = int(0.03 * SR); t = np.arange(n) / SR
    x = 0.55*np.sin(2*np.pi*1500*t)*np.exp(-t/0.0055) + 0.10*rng.standard_normal(n)*np.exp(-t/0.003)
    return 0.45 * x / np.max(np.abs(x))

def charge():
    """Glassy two-note 'plink' with a soft water-splash whoosh underneath."""
    total = 1.0; n = int(total * SR); t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    kernel = np.ones(28) / 28.0                                        # crude low-pass
    swish = np.convolve(noise, kernel, mode="same") * np.exp(-t/0.14) * np.minimum(1, t/0.02)
    swish *= 0.9 / np.max(np.abs(swish))
    x = 0.55*swish + bell(880, 0.8, 0.0, total, 0.9) + bell(1319, 0.8, 0.10, total, 0.8)
    x *= np.minimum(1, (total - t) / 0.08)
    return 0.6 * x / np.max(np.abs(x))

def make_sounds():
    os.makedirs(SND, exist_ok=True)
    write_wav(os.path.join(SND, "click.wav"), click())
    write_wav(os.path.join(SND, "success.wav"), chime([(784, 1.0), (1047, 0.9), (1319, 0.85)], 0.095))
    write_wav(os.path.join(SND, "success_low.wav"), chime([(587, 1.0), (784, 0.9), (988, 0.85)], 0.11))
    write_wav(os.path.join(SND, "tick.wav"), tick())
    write_wav(os.path.join(SND, "charge.wav"), charge())

def make_wallpaper(w=1600, h=1000):
    os.makedirs(BG, exist_ok=True)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = (xx / w * 0.6 + yy / h * 0.4)
    c0 = np.array([14, 22, 58], np.float32); c1 = np.array([22, 70, 120], np.float32); c2 = np.array([40, 36, 104], np.float32)
    base = c0 + (c1 - c0) * np.clip(u*1.6, 0, 1)[..., None]
    base = base + (c2 - c0) * np.clip(u*1.6 - 0.8, 0, 1)[..., None] * 0.6
    img = Image.fromarray(np.clip(base, 0, 255).astype("uint8"), "RGB")
    layer = Image.new("RGB", (w, h), (0, 0, 0))
    from PIL import ImageDraw
    d = ImageDraw.Draw(layer)
    blobs = [(0.18, 0.30, 0.26, (255, 92, 170)), (0.78, 0.22, 0.22, (70, 210, 255)),
             (0.62, 0.78, 0.30, (140, 90, 255)), (0.12, 0.85, 0.20, (255, 170, 80)),
             (0.45, 0.50, 0.16, (60, 255, 200))]
    for bx, by, br, col in blobs:
        r = int(br * h); cx, cy = int(bx*w), int(by*h)
        d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=col)
    layer = layer.filter(ImageFilter.GaussianBlur(h * 0.11))
    out = np.clip(np.asarray(img, np.float32) + np.asarray(layer, np.float32) * 0.55, 0, 255)
    out += rng.normal(0, 1.2, out.shape)                              # dither to avoid banding
    Image.fromarray(np.clip(out, 0, 255).astype("uint8"), "RGB").save(os.path.join(BG, "kitty-default.png"), optimize=True)

if __name__ == "__main__":
    make_sounds(); make_wallpaper(); print("assets written")
