"""Click-through liquid-glass overlay windows: keyboard pill, charging splash, volume pill."""
import time

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gtk

import kitty_glass as glass
import kitty_hw
import kitty_sound
import kitty_timeline as tl


class _FxWindow(Gtk.Window):
    """Override-redirect, transparent, click-through window that animates on a frame clock."""
    WMCLASS = ("kitty-fx", "KittyFx")

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_wmclass(*self.WMCLASS)
        self.set_title(self.WMCLASS[0])
        self.set_decorated(False)
        self.set_accept_focus(False)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis is not None:
            self.set_visual(vis)
        self.connect("realize", lambda _w: self._clickthrough())
        self.connect("draw", self._draw)
        self._x = self._y = 0
        self._w = self._h = 1
        self._bg = None
        self._tick_id = 0

    def _clickthrough(self):
        gw = self.get_window()
        if gw is not None:
            gw.input_shape_combine_region(cairo.Region(), 0, 0)      # clicks fall straight through

    def set_geometry(self, x, y, w, h):
        self._x, self._y, self._w, self._h = int(x), int(y), max(1, int(w)), max(1, int(h))
        self.set_default_size(self._w, self._h)
        if self.get_realized():
            self.resize(self._w, self._h)
        self.move(self._x, self._y)

    # blurred snapshot of what is behind the window (two bilinear down-scales, one up-scale)
    def grab_backdrop(self):
        w, h = self._w, self._h
        try:
            pb = Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), self._x, self._y, w, h)
        except Exception:
            pb = None
        if pb is None:
            self._bg = None
            return
        small = pb.scale_simple(max(2, w // 10), max(2, h // 10), GdkPixbuf.InterpType.BILINEAR)
        small = small.scale_simple(max(2, w // 28), max(2, h // 28), GdkPixbuf.InterpType.BILINEAR)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        cr.scale(w / small.get_width(), h / small.get_height())
        Gdk.cairo_set_source_pixbuf(cr, small, 0, 0)
        cr.paint()
        self._bg = surf

    def start(self, regrab=True):
        if regrab:
            if self.get_visible():
                self.hide()
            self.grab_backdrop()
        if not self.get_visible():
            self.show()
        gw = self.get_window()
        if gw is not None:
            gw.raise_()
        self._clickthrough()
        if not self._tick_id:
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _on_tick(self, _widget, _clock):
        if not self._step(time.monotonic()):
            self._tick_id = 0
            self.hide()
            return False
        self.queue_draw()
        return True

    def _draw(self, _widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        self.paint(cr)
        return True

    def _step(self, now):
        return False

    def paint(self, cr):
        pass


# ------------------------------------------------------------------ keyboard attach / remove
class Overlay(_FxWindow):
    WMCLASS = ("kitty-overlay", "KittyOverlay")

    def __init__(self):
        super().__init__()
        self._attached = True
        self._rest_bottom = 124
        self._t0 = 0.0
        self._success_done = False

    def place(self, geo):
        self.set_geometry(geo.x + (geo.width - glass.WIN_W) // 2, geo.y + geo.height - glass.WIN_H, glass.WIN_W, glass.WIN_H)

    def play(self, attached, rest_bottom=124):
        self._attached = attached
        self._rest_bottom = rest_bottom
        self._t0 = time.monotonic()
        self._success_done = False
        kitty_sound.play("click")
        self.start()

    def _step(self, now):
        t = now - self._t0
        if not self._success_done and t >= tl.T_SUCCESS:
            self._success_done = True
            kitty_sound.play("success" if self._attached else "success_low")
        return t < tl.T_TOTAL

    def paint(self, cr):
        glass.draw_pill(cr, tl.frame(time.monotonic() - self._t0), self._attached, self._bg, self._rest_bottom)


# ------------------------------------------------------------------ charger plugged in
class Splash(_FxWindow):
    WMCLASS = ("kitty-splash", "KittySplash")

    def __init__(self):
        super().__init__()
        self._t0 = 0.0
        self._o = (0, 0)
        self._n = (-1.0, 0.0)
        self._R = 500
        self._pct = None

    def play(self, geo, ox, oy, nx, ny, radius, pct):
        R = int(radius)
        x0, x1 = max(0, int(ox - R)), min(geo.width, int(ox + R))
        y0, y1 = max(0, int(oy - R)), min(geo.height, int(oy + R))
        self.set_geometry(geo.x + x0, geo.y + y0, x1 - x0, y1 - y0)
        self._o, self._n, self._R, self._pct = (ox - x0, oy - y0), (nx, ny), R, pct
        self._t0 = time.monotonic()
        kitty_sound.play("charge")
        self.start()

    def _step(self, now):
        return now - self._t0 < tl.SPLASH_TOTAL

    def paint(self, cr):
        glass.draw_splash(cr, tl.splash_frame(time.monotonic() - self._t0),
                          self._o[0], self._o[1], self._n[0], self._n[1], self._R, self._bg, self._pct)


# ------------------------------------------------------------------ volume buttons
class VolumeHud(_FxWindow):
    WMCLASS = ("kitty-volume", "KittyVolume")
    HOLD = 1.7

    def __init__(self):
        super().__init__()
        S = tl.Spring
        self.slide, self.level = S(0, 260, 20), S(0, 320, 22)
        self.squash, self.along = S(0, 520, 17), S(0, 300, 24)
        self.muted = False
        self._along_for = {"up": 0.0, "down": 0.0, "mute": 0.0}
        self._matrix = cairo.Matrix()
        self._last_input = 0.0
        self._last_tick = 0.0
        self._now = 0.0

    def configure(self, geo, cfg):
        """Work out where the volume buttons are on the (possibly rotated) screen and size the window to hug that edge."""
        rot = kitty_hw.rotation(cfg)
        sw, sh = geo.width, geo.height
        ux, uy, _nx, _ny, edge = kitty_hw.anchor(cfg["volume_edge"], cfg["volume_up_pos"], rot, sw, sh)
        dx, dy, *_ = kitty_hw.anchor(cfg["volume_edge"], cfg["volume_down_pos"], rot, sw, sh)
        D, L = glass.HUD_DEPTH, glass.HUD_ALONG
        clamp = lambda v, lo, hi: max(lo, min(hi, v))
        if edge in ("left", "right"):
            mid = (uy + dy) / 2.0
            y0 = clamp(mid - L / 2.0, 0, max(0, sh - L))
            x0 = 0 if edge == "left" else sw - D
            w, h, off, up, dn = D, L, y0, uy, dy
        else:
            mid = (ux + dx) / 2.0
            x0 = clamp(mid - L / 2.0, 0, max(0, sw - L))
            y0 = 0 if edge == "top" else sh - D
            w, h, off, up, dn = L, D, x0, ux, dx
        self._matrix = {
            "left": cairo.Matrix(1, 0, 0, 1, 0, 0),
            "right": cairo.Matrix(-1, 0, 0, 1, D, 0),
            "top": cairo.Matrix(0, 1, 1, 0, 0, 0),
            "bottom": cairo.Matrix(0, -1, 1, 0, 0, D),
        }[edge]
        self._along_for = {"up": up - off, "down": dn - off, "mute": mid - off}
        self.set_geometry(geo.x + x0, geo.y + y0, w, h)

    def bump(self, level, muted, limit, which, prev):
        """Called on every volume key press. limit = +1/-1 when the press hit the top/bottom."""
        now = time.monotonic()
        first = not self.get_visible()
        self.muted = muted
        self.level.target = 0.0 if muted else level
        self.along.target = self._along_for.get(which, self._along_for["mute"])
        self.slide.target = 1.0
        self.squash.v += 18.0 if limit else 5.0                       # rubber-band squeeze at the limits
        self._last_input = now
        if first:
            self.slide.x = self.slide.v = 0.0
            self.level.x, self.level.v = (0.0 if muted else prev), 0.0
            self.along.x = self.along.target
            self._last_tick = now
            self.start(regrab=True)
        else:
            self.start(regrab=False)

    def _step(self, now):
        dt = now - self._last_tick if self._last_tick else 1 / 60.0
        self._last_tick, self._now = now, now
        if now - self._last_input > self.HOLD:
            self.slide.target = 0.0
        for sp in (self.slide, self.level, self.squash, self.along):
            sp.step(dt)
        return not (self.slide.target == 0.0 and abs(self.slide.x) < 0.02 and abs(self.slide.v) < 0.1)

    def paint(self, cr):
        glass.draw_volume(cr, {
            "matrix": self._matrix, "along": self.along.x, "slide": self.slide.x, "level": self.level.x,
            "muted": self.muted, "squash": self.squash.x,
            "wob": min(5.0, abs(self.level.v) * 22.0) + 0.6, "phase": self._now * 18.0,
        }, self._bg)
