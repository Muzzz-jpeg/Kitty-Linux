#!/usr/bin/env python3
"""Kitty Linux shell: liquid-glass top bar + dock, with macOS-style (keyboard attached)
and iPadOS-style (keyboard removed) modes and the glass transition animation."""
import math
import os
import re
import shlex
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11, GLib, Gtk  # noqa: F401  (GdkX11 gives Gdk.Window.get_xid)
try:
    gi.require_version("Wnck", "3.0")
    from gi.repository import Wnck
except (ValueError, ImportError):
    Wnck = None

import cairo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitty_devices
import kitty_glass as glass
import kitty_hw
import kitty_sound
from kitty_overlay import Overlay, Splash, VolumeHud

MODES = {
    # slot = dock cell, pad = dock padding, zoom = hover magnification
    "mac":  dict(bar_h=28, slot=52, pad=7,  margin=8,  radius=20, icon=0.76, zoom=True),
    "ipad": dict(bar_h=32, slot=76, pad=10, margin=14, radius=34, icon=0.80, zoom=False),
}
REST_BOTTOM = 124            # where the animation pill rests above the screen's bottom edge

DEFAULT_ITEMS = """\
Files|system-file-manager|pcmanfm|pcmanfm
Web|web-browser|firefox-esr|firefox
Terminal|utilities-terminal|xterm -fa Monospace -fs 12|xterm
Text|accessories-text-editor|mousepad|mousepad
Wi-Fi|network-wireless|xterm -fa Monospace -fs 14 -e nmtui|nmtui
Install Kitty|system-software-install|sudo -E calamares|calamares
"""


def load_items():
    for path in (os.path.expanduser("~/.config/kitty/dock-items.conf"), "/etc/kitty/dock-items.conf"):
        try:
            raw = open(path).read()
            break
        except OSError:
            raw = None
    raw = raw or DEFAULT_ITEMS
    items = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 3:
            items.append(dict(name=parts[0], icon=parts[1], cmd=parts[2], wm=(parts[3] if len(parts) > 3 else parts[0]).lower()))
    return items


def launch(cmd):
    try:
        subprocess.Popen(shlex.split(cmd), start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def monitor_geometry():
    disp = Gdk.Display.get_default()
    mon = disp.get_primary_monitor() or disp.get_monitor(0)
    return mon.get_geometry()


def set_strut(win, geo, top=0, bottom=0):
    gw = win.get_window()
    if gw is None:
        return
    try:
        xid = gw.get_xid()
    except AttributeError:
        return
    x0, x1 = geo.x, geo.x + geo.width - 1
    vals = [0, 0, top, bottom, 0, 0, 0, 0, x0 if top else 0, x1 if top else 0, x0 if bottom else 0, x1 if bottom else 0]
    subprocess.Popen(["xprop", "-id", str(xid), "-f", "_NET_WM_STRUT_PARTIAL", "32c",
                      "-set", "_NET_WM_STRUT_PARTIAL", ",".join(map(str, vals))],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def battery():
    base = "/sys/class/power_supply"
    try:
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name)
            if open(p + "/type").read().strip() == "Battery":
                return int(open(p + "/capacity").read()), open(p + "/status").read().strip() == "Charging"
    except (OSError, ValueError):
        pass
    return None


def make_dock_window(wmclass, title):
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_wmclass(wmclass[0], wmclass[1])
    win.set_title(title)
    win.set_type_hint(Gdk.WindowTypeHint.DOCK)
    win.set_decorated(False)
    win.set_accept_focus(False)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_app_paintable(True)
    vis = win.get_screen().get_rgba_visual()
    if vis is not None:
        win.set_visual(vis)
    return win


# ================================================================= top bar
class Bar:
    def __init__(self, shell):
        self.shell = shell
        self.win = make_dock_window(("kitty-bar", "KittyBar"), "kitty-bar")
        self.area = Gtk.DrawingArea()
        self.win.add(self.area)
        self.area.add_events(Gdk.EventMask.BUTTON_RELEASE_MASK)
        self.area.connect("draw", self.on_draw)
        self.area.connect("button-release-event", self.on_click)
        self.hits = []
        self.mode = "mac"

    def apply_mode(self, mode, geo):
        self.mode = mode
        h = MODES[mode]["bar_h"]
        self.area.set_size_request(geo.width, h)
        self.win.resize(geo.width, h)
        self.win.move(geo.x, geo.y)
        self.win.show_all()
        GLib.idle_add(set_strut, self.win, geo, h, 0)
        self.area.queue_draw()

    def on_click(self, _a, ev):
        for x0, x1, fn in self.hits:
            if x0 <= ev.x <= x1:
                fn()
                return True
        return False

    def on_draw(self, area, cr):
        W, H = area.get_allocated_width(), area.get_allocated_height()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        glass.bar_panel(cr, W, H)
        self.hits = []
        now = GLib.DateTime.new_now_local()
        base = H / 2.0 + 4.5
        batt = battery()
        if self.mode == "mac":
            glass.cat_glyph(cr, 22, H / 2.0)
            x = 38 + glass.text(cr, "Kitty", 38, base, 13, bold=True) + 14
            app = self.shell.active_app_name()
            if app:
                glass.text(cr, app, x, base, 13, alpha=0.85)
            x = W - 16
            x -= glass.text(cr, now.format("%a %-d %b  %H:%M"), x, base, 13, anchor="r") + 18
            if batt:
                glass.text(cr, "%d%%" % batt[0], x, base, 12, anchor="r", alpha=0.9)
                x -= 38
                x -= glass.battery_glyph(cr, x - 24, H / 2.0, batt[0], batt[1]) + 14
            glass.wifi_glyph(cr, x - 8, H / 2.0 - 7)
            self.hits.append((x - 26, x + 8, lambda: launch("xterm -fa Monospace -fs 14 -e nmtui")))
        else:
            x = 18
            x += glass.text(cr, now.format("%H:%M"), x, base, 15, bold=True) + 10
            glass.text(cr, now.format("%a %-d %b"), x, base, 13, alpha=0.8)
            x = W - 18
            if batt:
                glass.text(cr, "%d%%" % batt[0], x, base, 13, anchor="r", alpha=0.9)
                x -= 44
                x -= glass.battery_glyph(cr, x - 24, H / 2.0, batt[0], batt[1]) + 16
            glass.wifi_glyph(cr, x - 8, H / 2.0 - 7)
            self.hits.append((x - 28, x + 12, lambda: launch("xterm -fa Monospace -fs 14 -e nmtui")))
            x -= 34
            glass.keyboard_glyph(cr, x - 12, H / 2.0, alpha=0.95, scale=0.55)       # toggles the on-screen keyboard
            self.hits.append((x - 34, x + 6, self.shell.toggle_osk))
        return False


# ================================================================= dock
class Dock:
    def __init__(self, shell):
        self.shell = shell
        self.win = make_dock_window(("kitty-dock", "KittyDock"), "kitty-dock")
        self.area = Gtk.DrawingArea()
        self.win.add(self.area)
        self.area.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK |
                             Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.area.connect("draw", self.on_draw)
        self.area.connect("motion-notify-event", self.on_motion)
        self.area.connect("leave-notify-event", self.on_leave)
        self.area.connect("button-press-event", self.on_press)
        self.area.connect("button-release-event", self.on_release)
        self.items = load_items()
        self.pixbufs = {}
        self.hover_x = None
        self.pressed = None
        self.mode = "mac"
        self.w = self.h = 10

    def icon(self, name):
        if name not in self.pixbufs:
            theme = Gtk.IconTheme.get_default()
            pb = None
            for cand in (name, "application-x-executable"):
                try:
                    pb = theme.load_icon(cand, 128, Gtk.IconLookupFlags.FORCE_SIZE)
                    break
                except GLib.Error:
                    continue
            self.pixbufs[name] = pb
        return self.pixbufs[name]

    def apply_mode(self, mode, geo):
        self.mode = mode
        m = MODES[mode]
        self.w = int(len(self.items) * m["slot"] + 2 * m["pad"])
        self.h = int(m["slot"] + 2 * m["pad"])
        x = geo.x + (geo.width - self.w) // 2
        y = geo.y + geo.height - self.h - m["margin"]
        self.area.set_size_request(self.w, self.h)
        self.win.resize(self.w, self.h)
        self.win.move(x, y)
        self.win.show_all()
        GLib.idle_add(self._after_resize, geo, self.h + m["margin"])
        self.area.queue_draw()

    def _after_resize(self, geo, strut):
        gw = self.win.get_window()
        if gw is not None:                                      # round the window shape so picom's blur follows the pill
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.w, self.h)
            c = cairo.Context(surf)
            glass.rounded_rect(c, 0, 0, self.w, self.h, MODES[self.mode]["radius"])
            c.set_source_rgba(0, 0, 0, 1)
            c.fill()
            gw.shape_combine_region(Gdk.cairo_region_create_from_surface(surf), 0, 0)
        set_strut(self.win, geo, 0, strut)
        return False

    def slot_at(self, x):
        m = MODES[self.mode]
        i = int((x - m["pad"]) // m["slot"])
        return i if 0 <= i < len(self.items) else None

    def on_motion(self, _a, ev):
        self.hover_x = ev.x
        self.area.queue_draw()
        return True

    def on_leave(self, *_a):
        self.hover_x = None
        self.area.queue_draw()
        return True

    def on_press(self, _a, ev):
        self.pressed = self.slot_at(ev.x)
        self.area.queue_draw()
        return True

    def on_release(self, _a, ev):
        hit = self.slot_at(ev.x)
        if hit is not None and hit == self.pressed:
            launch(self.items[hit]["cmd"])
        self.pressed = None
        self.area.queue_draw()
        return True

    def on_draw(self, area, cr):
        m = MODES[self.mode]
        W, H = area.get_allocated_width(), area.get_allocated_height()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        glass.glass_panel(cr, 0, 0, W, H, m["radius"])
        running = self.shell.running_classes()
        for i, it in enumerate(self.items):
            cx = m["pad"] + m["slot"] * (i + 0.5)
            scale = 1.0
            if m["zoom"] and self.hover_x is not None:
                d = abs(self.hover_x - cx) / m["slot"]
                scale += 0.30 * math.exp(-(d * d) / (2 * 0.8 * 0.8))
            if self.pressed == i:
                scale *= 0.88
            size = m["slot"] * m["icon"] * scale
            cy = H / 2.0 - (scale - 1.0) * m["slot"] * 0.30
            pb = self.icon(it["icon"])
            if pb is not None:
                cr.save()
                cr.translate(cx, cy)
                s = size / 128.0
                cr.scale(s, s)
                Gdk.cairo_set_source_pixbuf(cr, pb, -64, -64)
                cr.paint()
                cr.restore()
            if any(it["wm"] in c for c in running):
                cr.set_source_rgba(1, 1, 1, 0.9)
                cr.arc(cx, H - 4.5, 2.0, 0, 2 * math.pi)
                cr.fill()
        return False


# ================================================================= shell
class Shell:
    def __init__(self):
        css = Gtk.CssProvider()
        css.load_from_data(b"window, window.background { background: transparent; }")
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.geo = monitor_geometry()
        self.overlay = Overlay()
        self.overlay.place(self.geo)
        self.hw = kitty_hw.load()
        kitty_sound.ENABLED = self.hw.get('sounds', 'on').lower() != 'off'
        self.splash = Splash()
        self.hud = VolumeHud()
        self._vol, self._muted = 50, False
        self.bar = Bar(self)
        self.dock = Dock(self)
        self.mode = None
        self.wnck = None
        if Wnck is not None:
            try:
                Wnck.set_client_type(Wnck.ClientType.PAGER)
                self.wnck = Wnck.Screen.get_default()
                self.wnck.force_update()
                self.wnck.connect("active-window-changed", lambda *_: self.bar.area.queue_draw())
                self.wnck.connect("window-opened", self._window_opened)
                self.wnck.connect("window-closed", lambda *_: self.dock.area.queue_draw())
            except Exception:
                self.wnck = None
        self.watcher = kitty_devices.KeyboardWatcher(self.on_keyboard)
        self.attached = self.watcher.state
        self.power = kitty_devices.PowerWatcher(self.on_power)
        self.set_mode("mac" if self.attached else "ipad")
        GLib.timeout_add_seconds(15, self._refresh)
        self._start_fifo()

    # ---- mode handling --------------------------------------------------
    def on_keyboard(self, attached):
        self.transition(attached)

    def transition(self, attached):
        self.attached = attached
        self.overlay.play(attached, REST_BOTTOM)
        GLib.timeout_add(450, self._apply_mode_once, "mac" if attached else "ipad")   # morph while the glass pill is up

    def _apply_mode_once(self, mode):
        self.set_mode(mode)
        return False

    def set_mode(self, mode):
        self.mode = mode
        self.bar.apply_mode(mode, self.geo)
        self.dock.apply_mode(mode, self.geo)
        self._apply_window_policy(mode)

    def _apply_window_policy(self, mode):
        if self.wnck is None:
            return
        for w in self.wnck.get_windows():
            self._policy_for(w, mode)

    def _policy_for(self, w, mode):
        if w.get_window_type() != Wnck.WindowType.NORMAL:
            return
        xid = str(w.get_xid())
        if mode == "ipad":      # no title bars, fullscreen-ish apps
            subprocess.Popen(["xprop", "-id", xid, "-f", "_MOTIF_WM_HINTS", "32c", "-set", "_MOTIF_WM_HINTS", "2, 0, 0, 0, 0"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            w.maximize()
        else:
            subprocess.Popen(["xprop", "-id", xid, "-remove", "_MOTIF_WM_HINTS"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _window_opened(self, _scr, w):
        self.dock.area.queue_draw()
        if self.mode == "ipad":
            GLib.timeout_add(200, lambda: (self._policy_for(w, "ipad"), False)[1])

    def _refresh(self):
        self.bar.area.queue_draw()
        self.dock.area.queue_draw()
        return True

    # ---- charger + volume buttons ----------------------------------------
    def on_power(self, plugged):
        if plugged:
            self.play_splash()

    def play_splash(self):
        geo = monitor_geometry()
        x, y, nx, ny, _edge = kitty_hw.anchor(self.hw["charge_edge"], self.hw["charge_pos"],
                                              kitty_hw.rotation(self.hw), geo.width, geo.height)
        batt = battery()
        self.splash.play(geo, x, y, nx, ny, float(self.hw["splash_radius"]), batt[0] if batt else None)

    def _sync_volume(self):
        try:
            out = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True,
                                 text=True, timeout=0.6).stdout
            m = re.search(r"Volume:\s*([0-9.]+)", out)
            if m:
                self._vol, self._muted = int(round(float(m.group(1)) * 100)), "[MUTED]" in out
        except (OSError, subprocess.SubprocessError, ValueError):
            pass                                   # no audio stack: keep a virtual level so the HUD still works

    def volume(self, delta=0, toggle_mute=False):
        if not self.hud.get_visible():
            self._sync_volume()
            self.hud.configure(monitor_geometry(), self.hw)
        prev = 0.0 if self._muted else self._vol / 100.0
        limit = 0
        if toggle_mute:
            self._muted, which = not self._muted, "mute"
        else:
            which = "up" if delta > 0 else "down"
            if delta > 0 and self._vol >= 100 and not self._muted:
                limit = 1
            elif delta < 0 and self._vol <= 0:
                limit = -1
            self._vol = max(0, min(100, self._vol + delta))
            if delta > 0:
                self._muted = False
        quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            subprocess.Popen(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "%d%%" % self._vol], **quiet)
            subprocess.Popen(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if self._muted else "0"], **quiet)
        except OSError:
            pass
        if not self._muted:
            kitty_sound.play("tick")
        self.hud.bump(self._vol / 100.0, self._muted, limit, which, prev)

    # ---- helpers used by the widgets ----------------------------------
    def active_app_name(self):
        if self.wnck is None:
            return ""
        w = self.wnck.get_active_window()
        if w is None or w.get_window_type() != Wnck.WindowType.NORMAL:
            return ""
        app = w.get_application()
        return (app.get_name() if app else w.get_name() or "")[:36]

    def running_classes(self):
        if self.wnck is None:
            return []
        out = []
        for w in self.wnck.get_windows():
            if w.get_window_type() == Wnck.WindowType.NORMAL:
                out.append((w.get_class_group_name() or "").lower())
        return [c for c in out if c]

    def toggle_osk(self):
        subprocess.Popen(["dbus-send", "--type=method_call", "--dest=org.onboard.Onboard", "/org/onboard/Onboard/Keyboard",
                          "org.onboard.Onboard.Keyboard.ToggleVisible"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if subprocess.call(["pgrep", "-x", "onboard"], stdout=subprocess.DEVNULL) != 0:
            launch("onboard")

    # ---- `kitty-modectl` control pipe ----------------------------------
    def _start_fifo(self):
        path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "kitty-shell.fifo")
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        os.mkfifo(path, 0o600)
        self._fifo = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        GLib.io_add_watch(self._fifo, GLib.IO_IN, self._on_fifo)

    def _on_fifo(self, fd, _cond):
        try:
            data = os.read(fd, 256).decode(errors="ignore")
        except BlockingIOError:
            return True
        for cmd in data.split():
            if cmd == "toggle":
                self.transition(not self.attached)
            elif cmd == "attach":
                self.transition(True)
            elif cmd == "detach":
                self.transition(False)
            elif cmd in ("mac", "ipad"):
                self.set_mode(cmd)
            elif cmd == "vol-up":
                self.volume(+5)
            elif cmd == "vol-down":
                self.volume(-5)
            elif cmd == "mute":
                self.volume(toggle_mute=True)
            elif cmd == "plug":
                self.play_splash()
        return True


def main():
    GLib.set_prgname("kitty-shell")
    Shell()
    Gtk.main()


if __name__ == "__main__":
    main()
