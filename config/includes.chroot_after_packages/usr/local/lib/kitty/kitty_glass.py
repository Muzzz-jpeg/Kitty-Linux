"""Liquid-glass drawing helpers (pure cairo). Used by the overlay, the top bar and the dock."""
import colorsys
import math

import cairo

import kitty_timeline as tl

WIN_W, WIN_H = 520, 240           # overlay window
FULL_W, FULL_H = 372, 78          # pill at rest
DROP = 30                         # droplet diameter
LENS = 1.07                       # magnification of the blurred backdrop inside the glass


# ---------------------------------------------------------------- basic shapes
def rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def poly(cr, pts, dy=0.0):
    cr.new_path()
    cr.move_to(pts[0][0], pts[0][1] + dy)
    for x, y in pts[1:]:
        cr.line_to(x, y + dy)
    cr.close_path()


def text(cr, s, x, y, size, bold=False, alpha=1.0, anchor="l", color=(1, 1, 1)):
    cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)
    adv = cr.text_extents(s).x_advance
    if anchor == "r":
        x -= adv
    elif anchor == "c":
        x -= adv / 2.0
    cr.set_source_rgba(0, 0, 0, 0.28 * alpha)
    cr.move_to(x, y + 1)
    cr.show_text(s)
    cr.set_source_rgba(color[0], color[1], color[2], alpha)
    cr.move_to(x, y)
    cr.show_text(s)
    return adv


# ---------------------------------------------------------------- panels for bar + dock (picom blurs behind these)
def glass_panel(cr, x, y, w, h, r):
    rounded_rect(cr, x, y, w, h, r)
    cr.set_source_rgba(0.05, 0.08, 0.20, 0.24)                       # cool tint under the glass
    cr.fill()
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgba(0.0, 1, 1, 1, 0.30)
    g.add_color_stop_rgba(0.5, 1, 1, 1, 0.07)
    g.add_color_stop_rgba(1.0, 1, 1, 1, 0.15)
    rounded_rect(cr, x, y, w, h, r)
    cr.set_source(g)
    cr.fill()
    cr.save()
    rounded_rect(cr, x, y, w, h, r)
    cr.clip()
    chroma = cairo.LinearGradient(x, 0, x + w, 0)                    # faint cyan -> magenta rim light
    chroma.add_color_stop_rgba(0, 0.45, 0.85, 1.0, 0.20)
    chroma.add_color_stop_rgba(1, 1.0, 0.55, 0.90, 0.20)
    rounded_rect(cr, x + 1.5, y + 1.5, w - 3, h - 3, max(r - 1.5, 0))
    cr.set_source(chroma)
    cr.set_line_width(3)
    cr.stroke()
    rim = cairo.LinearGradient(0, y, 0, y + h)
    rim.add_color_stop_rgba(0.0, 1, 1, 1, 0.90)
    rim.add_color_stop_rgba(0.5, 1, 1, 1, 0.14)
    rim.add_color_stop_rgba(1.0, 1, 1, 1, 0.50)
    rounded_rect(cr, x + 0.75, y + 0.75, w - 1.5, h - 1.5, max(r - 0.75, 0))
    cr.set_source(rim)
    cr.set_line_width(1.5)
    cr.stroke()
    cr.restore()


def bar_panel(cr, w, h):
    cr.rectangle(0, 0, w, h)
    cr.set_source_rgba(0.05, 0.08, 0.20, 0.26)
    cr.fill()
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.24)
    g.add_color_stop_rgba(1, 1, 1, 1, 0.08)
    cr.rectangle(0, 0, w, h)
    cr.set_source(g)
    cr.fill()
    cr.rectangle(0, h - 1, w, 1)
    cr.set_source_rgba(1, 1, 1, 0.28)
    cr.fill()


# ---------------------------------------------------------------- small glyphs
def cat_glyph(cr, cx, cy, s=1.0, alpha=0.95):
    cr.set_source_rgba(1, 1, 1, alpha)
    cr.arc(cx, cy + 1 * s, 6.6 * s, 0, 2 * math.pi)
    cr.fill()
    for sign in (-1, 1):
        cr.move_to(cx + sign * 6.4 * s, cy - 0.5 * s)
        cr.line_to(cx + sign * 5.6 * s, cy - 8.2 * s)
        cr.line_to(cx + sign * 1.6 * s, cy - 5.0 * s)
        cr.close_path()
        cr.fill()
    cr.set_source_rgba(0.1, 0.15, 0.3, 0.9)
    for sign in (-1, 1):
        cr.arc(cx + sign * 2.6 * s, cy + 0.6 * s, 0.9 * s, 0, 2 * math.pi)
        cr.fill()


def wifi_glyph(cr, cx, cy, alpha=0.95):
    cr.set_source_rgba(1, 1, 1, alpha)
    cr.set_line_width(1.8)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for r in (4.5, 8.0, 11.5):
        cr.new_sub_path()
        cr.arc(cx, cy + 6, r, -math.pi * 0.80, -math.pi * 0.20)
        cr.stroke()
    cr.arc(cx, cy + 6, 1.3, 0, 2 * math.pi)
    cr.fill()


def battery_glyph(cr, x, cy, pct, charging, alpha=0.95):
    w, h = 22, 11
    top = cy - h / 2.0
    cr.set_source_rgba(1, 1, 1, alpha * 0.9)
    cr.set_line_width(1.2)
    rounded_rect(cr, x + 0.6, top + 0.6, w - 1.2, h - 1.2, 3)
    cr.stroke()
    cr.rectangle(x + w + 0.5, cy - 2, 1.8, 4)
    cr.fill()
    if charging:
        cr.set_source_rgba(0.45, 0.95, 0.55, alpha)
    rounded_rect(cr, x + 2.2, top + 2.2, max(1.0, (w - 4.4) * pct / 100.0), h - 4.4, 1.6)
    cr.fill()
    return w + 3


def keyboard_glyph(cr, cx, cy, alpha=1.0, scale=1.0):
    cr.save()
    cr.translate(cx, cy)
    cr.scale(scale, scale)
    cr.set_source_rgba(1, 1, 1, alpha * 0.95)
    cr.set_line_width(2.0)
    rounded_rect(cr, -19, -12, 38, 24, 5)
    cr.stroke()
    for row, y in enumerate((-6.5, -1.0)):
        for i in range(5):
            rounded_rect(cr, -13.5 + i * 6, y, 3.6, 3.6, 0.9)
            cr.fill()
    rounded_rect(cr, -8, 5.0, 16, 3.4, 1.2)
    cr.fill()
    cr.restore()


def partial_polyline(cr, pts, progress):
    """Stroke the first `progress` (0..1) of a polyline."""
    segs = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    left = sum(segs) * progress
    cr.move_to(*pts[0])
    for i, ln in enumerate(segs):
        if left <= 0:
            break
        k = min(1.0, left / ln) if ln else 1.0
        cr.line_to(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k)
        left -= ln


# ---------------------------------------------------------------- reusable liquid-glass blob
def glass_shape(cr, pts, bg, cx, cy, w, h, sheen=0.0, content=None, shadow=True):
    """Fill the outline `pts` with liquid glass. `bg` = pre-blurred backdrop surface in window coords (or None)."""
    top, bottom, left = cy - h / 2.0, cy + h / 2.0, cx - w / 2.0
    if shadow:
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for width in (26, 18, 11, 5):
            poly(cr, pts, dy=10)
            cr.set_source_rgba(0.02, 0.04, 0.12, 0.045)
            cr.set_line_width(width)
            cr.stroke_preserve()
            cr.fill()
    cr.save()                                        # backdrop, slightly magnified like a lens
    poly(cr, pts)
    cr.clip()
    if bg is not None:
        cr.translate(cx, cy)
        cr.scale(LENS, LENS)
        cr.translate(-cx, -cy)
        cr.set_source_surface(bg, 0, 0)
        cr.paint()
    else:
        g0 = cairo.LinearGradient(0, top, 0, bottom)
        g0.add_color_stop_rgb(0, 0.28, 0.40, 0.75)
        g0.add_color_stop_rgb(1, 0.40, 0.28, 0.70)
        cr.set_source(g0)
        cr.paint()
    cr.restore()

    cr.save()
    poly(cr, pts)
    cr.clip()
    cr.set_source_rgba(1, 1, 1, 0.16)                # milky tint
    cr.paint()
    sh = cairo.LinearGradient(0, top, 0, bottom)
    sh.add_color_stop_rgba(0.0, 1, 1, 1, 0.34)
    sh.add_color_stop_rgba(0.45, 1, 1, 1, 0.05)
    sh.add_color_stop_rgba(1.0, 0.6, 0.85, 1, 0.16)  # caustic glow along the bottom
    cr.set_source(sh)
    cr.paint()
    hx, hy = left + 0.22 * w, top + 0.30 * h         # specular blob
    spec = cairo.RadialGradient(hx, hy, 0, hx, hy, max(min(h, w) * 0.9, 10))
    spec.add_color_stop_rgba(0, 1, 1, 1, 0.55)
    spec.add_color_stop_rgba(1, 1, 1, 1, 0.0)
    cr.set_source(spec)
    cr.paint()
    if 0 < sheen < 1:                                # light sweep
        sx = left - 80 + (w + 160) * sheen
        band = cairo.LinearGradient(sx - 40, top, sx + 40, top + 30)
        band.add_color_stop_rgba(0, 1, 1, 1, 0)
        band.add_color_stop_rgba(0.5, 1, 1, 1, 0.38)
        band.add_color_stop_rgba(1, 1, 1, 1, 0)
        cr.set_source(band)
        cr.paint()
    chroma = cairo.LinearGradient(left, 0, left + w, 0)
    chroma.add_color_stop_rgba(0, 0.45, 0.85, 1.0, 0.30)
    chroma.add_color_stop_rgba(0.5, 1, 1, 1, 0.0)
    chroma.add_color_stop_rgba(1, 1.0, 0.55, 0.90, 0.30)
    poly(cr, pts)
    cr.set_source(chroma)
    cr.set_line_width(5)
    cr.stroke()
    if content is not None:
        content()
    cr.restore()

    rim = cairo.LinearGradient(0, top, 0, bottom)    # crisp rim light
    rim.add_color_stop_rgba(0.0, 1, 1, 1, 0.90)
    rim.add_color_stop_rgba(0.5, 1, 1, 1, 0.16)
    rim.add_color_stop_rgba(1.0, 1, 1, 1, 0.55)
    poly(cr, pts)
    cr.set_source(rim)
    cr.set_line_width(1.6)
    cr.stroke()


# ---------------------------------------------------------------- keyboard attach / remove pill
def draw_pill(cr, fr, attached, bg, rest_bottom):
    grow = fr["grow"]
    w = DROP + (FULL_W - DROP) * grow
    h = DROP + (FULL_H - DROP) * grow
    if w < 6:
        return
    travel = rest_bottom + FULL_H
    cx = WIN_W / 2.0
    cy = WIN_H - rest_bottom - FULL_H / 2.0 + fr["fall"] * travel
    pts = tl.capsule_points(cx, cy, w, h, 120, fr["wob_amp"], fr["wob_phase"])
    glass_shape(cr, pts, bg, cx, cy, w, h, sheen=fr["sheen"],
                content=lambda: _content(cr, fr, attached, cx, cy, w, h))


def _content(cr, fr, attached, cx, cy, w, h):
    a = fr["content"]
    if a <= 0.01:
        return
    left, right = cx - w / 2.0, cx + w / 2.0
    gx = left + 46
    keyboard_glyph(cr, gx, cy, alpha=a)
    tick = fr["tick"]
    if not attached and tick > 0:                                       # slash through the keyboard
        line = [(gx - 25, cy - 17), (gx + 25, cy + 17)]
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgba(0, 0, 0, 0.30 * a)
        cr.set_line_width(5)
        partial_polyline(cr, [(x, y + 1) for x, y in line], tick)
        cr.stroke()
        cr.set_source_rgba(1, 1, 1, a)
        cr.set_line_width(2.6)
        partial_polyline(cr, line, tick)
        cr.stroke()
    title = "Keyboard connected" if attached else "Keyboard removed"
    sub = "Desktop mode" if attached else "Tablet mode"
    text(cr, title, left + 92, cy - 3, 18, bold=True, alpha=a)
    text(cr, sub, left + 92, cy + 18, 13, alpha=0.80 * a)
    bx, by = right - 42, cy                                             # success badge
    pop = 0.55 + 0.45 * min(1.0, tick * 1.6)
    if attached:
        cr.set_source_rgba(0.20, 0.78, 0.40, 0.95 * a)
    else:
        cr.set_source_rgba(0.28, 0.55, 1.0, 0.95 * a)
    cr.arc(bx, by, 17 * pop, 0, 2 * math.pi)
    cr.fill()
    if tick > 0:
        cr.set_source_rgba(1, 1, 1, a)
        cr.set_line_width(2.8)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        partial_polyline(cr, [(bx - 7, by + 0.5), (bx - 2, by + 6), (bx + 8, by - 6)], tick)
        cr.stroke()


# ---------------------------------------------------------------- charging splash (NameDrop-style liquid ripples)
def _iridescent(x0, y0, x1, y1, alpha, t, k):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    n = 7
    for i in range(n):
        pos = i / (n - 1.0)
        hue = 0.55 + 0.33 * (0.5 + 0.5 * math.sin(2 * math.pi * (pos * 0.9 + 0.25 * t + 0.3 * k)))   # cyan..blue..violet..pink
        r, gg, b = colorsys.hsv_to_rgb(hue % 1.0, 0.55, 1.0)
        g.add_color_stop_rgba(pos, r, gg, b, alpha)
    return g


def bolt_glyph(cr, cx, cy, alpha=1.0, s=1.0):
    cr.set_source_rgba(0.50, 0.98, 0.60, alpha)
    pts = [(2, -12), (-7, 2), (-1, 2), (-3, 12), (7, -3), (1, -3)]
    cr.move_to(cx + pts[0][0] * s, cy + pts[0][1] * s)
    for x, y in pts[1:]:
        cr.line_to(cx + x * s, cy + y * s)
    cr.close_path()
    cr.fill()


def draw_splash(cr, fr, ox, oy, nx, ny, R, bg, pct):
    """(ox, oy) = charging port on the window; (nx, ny) = unit vector pointing into the screen."""
    t = fr["t"]
    base = math.atan2(ny, nx)
    tx, ty = -ny, nx                                           # tangent along the edge

    if fr["flash"] > 0.01:                                     # impact flash
        f = fr["flash"]
        g = cairo.RadialGradient(ox, oy, 0, ox, oy, 170)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.85 * f)
        g.add_color_stop_rgba(0.35, 0.55, 0.9, 1, 0.40 * f)
        g.add_color_stop_rgba(1, 0.55, 0.9, 1, 0)
        cr.set_source(g)
        cr.arc(ox, oy, 170, 0, 2 * math.pi)
        cr.fill()

    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_BUTT)
    for ring in fr["rings"]:                                   # expanding liquid ripples
        r, a, thick = R * ring["p"], ring["a"], ring["thick"]
        if r < 6 or a < 0.01:
            continue
        pts = []
        K, span = 64, math.radians(100)
        for j in range(K + 1):
            th = base - span + 2 * span * j / K
            rr = r * (1 + 0.022 * ring["wob"] * math.sin(7 * th + 12 * t + ring["idx"]))
            pts.append((ox + rr * math.cos(th), oy + rr * math.sin(th)))
        gx0, gy0 = ox - tx * r, oy - ty * r
        gx1, gy1 = ox + tx * r, oy + ty * r
        for width, alpha in ((thick * 3.2, 0.10 * a), (thick, 0.36 * a)):
            cr.set_source(_iridescent(gx0, gy0, gx1, gy1, alpha, t, ring["idx"]))
            cr.set_line_width(width)
            cr.move_to(*pts[0])
            for p in pts[1:]:
                cr.line_to(*p)
            cr.stroke()
        cr.set_source_rgba(1, 1, 1, 0.85 * a)                  # glassy rim light
        cr.set_line_width(1.6)
        cr.move_to(*pts[0])
        for p in pts[1:]:
            cr.line_to(*p)
        cr.stroke()

    for i in range(len(tl.DROPS)):                             # flung droplets
        st = tl.drop_state(i, t)
        if st is None:
            continue
        dist, size, a = st
        ang = base + tl.DROPS[i][0]
        x, y = ox + dist * math.cos(ang), oy + dist * math.sin(ang)
        g = cairo.RadialGradient(x - size * 0.3, y - size * 0.35, 0, x, y, size)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.95 * a)
        g.add_color_stop_rgba(0.6, 0.65, 0.88, 1, 0.55 * a)
        g.add_color_stop_rgba(1, 0.75, 0.6, 1, 0.15 * a)
        cr.set_source(g)
        cr.arc(x, y, size, 0, 2 * math.pi)
        cr.fill()

    if fr["dome"] > 0.02:                                      # liquid dome bulging out of the port
        rd = 44 * fr["dome"]
        g = cairo.RadialGradient(ox, oy, 0, ox, oy, rd)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.80)
        g.add_color_stop_rgba(0.6, 0.55, 0.88, 1, 0.38)
        g.add_color_stop_rgba(1, 0.55, 0.7, 1, 0.12)
        cr.set_source(g)
        cr.arc(ox, oy, rd, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.75)
        cr.set_line_width(1.6)
        cr.arc(ox, oy, rd, 0, 2 * math.pi)
        cr.stroke()

    if fr["badge"] > 0.02:                                     # "Charging 63%" glass pill beside the port
        sc = fr["badge"]
        w, h = 176 * sc, 50 * sc
        cx, cy = ox + nx * 118, oy + ny * 118
        pts = tl.capsule_points(cx, cy, w, h, 80)
        a = fr["badge_a"]

        def badge_content():
            if a < 0.05:
                return
            bolt_glyph(cr, cx - w / 2 + 28 * sc, cy, alpha=a, s=1.0)
            text(cr, "Charging", cx - w / 2 + 50 * sc, cy - (2 if pct is not None else -5), 15, bold=True, alpha=a)
            if pct is not None:
                text(cr, "%d%%" % pct, cx - w / 2 + 50 * sc, cy + 15, 12, alpha=0.82 * a)

        glass_shape(cr, pts, bg, cx, cy, w, h, content=badge_content, shadow=False)


# ---------------------------------------------------------------- iOS-style volume pill
HUD_THICK, HUD_LEN = 54, 200      # pill size in its own frame (thickness measured inwards from the screen edge)
HUD_INSET = 16
HUD_DEPTH, HUD_ALONG = 110, 280   # overlay window size in that frame


def speaker_glyph(cr, cx, cy, level, muted, color, alpha=0.95):
    cr.set_source_rgba(color[0], color[1], color[2], alpha)
    cone = [(-9, -3.5), (-4, -3.5), (1, -8), (1, 8), (-4, 3.5), (-9, 3.5)]
    cr.move_to(cx + cone[0][0], cy + cone[0][1])
    for x, y in cone[1:]:
        cr.line_to(cx + x, cy + y)
    cr.close_path()
    cr.fill()
    cr.set_line_width(1.8)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    if muted:
        for a, b in (((5, -4), (11, 4)), ((5, 4), (11, -4))):
            cr.move_to(cx + a[0], cy + a[1])
            cr.line_to(cx + b[0], cy + b[1])
            cr.stroke()
        return
    waves = 1 if level < 0.34 else (2 if level < 0.67 else 3)
    for i in range(waves):
        r = 5 + i * 4
        cr.new_sub_path()
        cr.arc(cx + 1, cy, r, -math.pi / 3.2, math.pi / 3.2)
        cr.stroke()


def draw_volume(cr, st, bg):
    """st: matrix (pill frame -> window), along (centre along the edge), slide, level, muted, squash, wob, phase."""
    m = st["matrix"]
    sq = max(0.0, st["squash"])
    thick = HUD_THICK * (1 + 0.12 * min(sq, 1.5))
    length = HUD_LEN * (1 - 0.035 * min(sq, 1.5))
    ccx = HUD_INSET + thick / 2.0 - (1 - st["slide"]) * (HUD_INSET + HUD_THICK + 36)
    ccy = st["along"]
    raw = tl.capsule_points(0, 0, length, thick, 100)
    pts = [m.transform_point(ccx + y, ccy + x) for x, y in raw]            # vertical capsule in pill frame -> window
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    cx, cy = (max(xs) + min(xs)) / 2.0, (max(ys) + min(ys)) / 2.0
    level = max(0.0, min(1.0, st["level"]))
    y_bot = ccy + length / 2.0

    def content():
        cr.save()
        cr.transform(m)
        track = length - 8
        fy = y_bot - 4 - level * track
        g = cairo.LinearGradient(0, fy, 0, y_bot)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.96)
        g.add_color_stop_rgba(1, 0.86, 0.92, 1, 0.88)
        cr.set_source(g)
        cr.move_to(ccx - thick / 2.0, y_bot)
        steps = 14
        for i in range(steps + 1):
            x = ccx - thick / 2.0 + thick * i / steps
            cr.line_to(x, fy + (st["wob"] * math.sin(i / steps * 2 * math.pi + st["phase"]) if level > 0.02 else 0))
        cr.line_to(ccx + thick / 2.0, y_bot)
        cr.close_path()
        cr.fill()
        cr.restore()
        ix, iy = m.transform_point(ccx, y_bot - 24)                       # icon stays upright whatever the edge
        dark = level > 0.12 and not st["muted"]
        speaker_glyph(cr, ix, iy, level, st["muted"], (0.15, 0.18, 0.28) if dark else (1, 1, 1), 0.95)

    glass_shape(cr, pts, bg, cx, cy, w, h, content=content)
