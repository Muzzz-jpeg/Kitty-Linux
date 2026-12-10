"""Detect the detachable keyboard being attached / removed (udev, no polling)."""
import os
import re

import pyudev
from gi.repository import GLib

CONF_PATHS = ("/etc/kitty/dock.conf", os.path.expanduser("~/.config/kitty/dock.conf"))
DEFAULTS = {
    "match_name": "",
    "ignore_name": r"consumer control|system control|virtual|onboard|power button|sleep button|lid switch|video bus|hid events",
    "debounce_ms": "500",
}


def load_conf():
    cfg = dict(DEFAULTS)
    for path in CONF_PATHS:                      # user file overrides system file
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


def device_name(dev):
    parent = dev.parent
    raw = (parent.get("NAME") if parent is not None else None) or dev.get("NAME") or ""
    return raw.strip('"')


class KeyboardWatcher:
    """Calls on_change(True/False) when the set of real keyboards goes empty <-> non-empty."""

    def __init__(self, on_change):
        self.cfg = load_conf()
        self.match = re.compile(self.cfg["match_name"], re.I) if self.cfg["match_name"] else None
        self.ignore = re.compile(self.cfg["ignore_name"], re.I) if self.cfg["ignore_name"] else None
        self.on_change = on_change
        self.ctx = pyudev.Context()
        self.present = set()
        for dev in self.ctx.list_devices(subsystem="input", ID_INPUT_KEYBOARD="1"):
            if self._wanted(dev):
                self.present.add(dev.device_node)
        self.state = bool(self.present)
        self._timer = 0
        self.monitor = pyudev.Monitor.from_netlink(self.ctx)
        self.monitor.filter_by("input")
        self.monitor.start()
        GLib.io_add_watch(self.monitor.fileno(), GLib.IO_IN, self._readable)

    def _wanted(self, dev):
        if not dev.device_node or not dev.sys_name.startswith("event"):
            return False
        if dev.get("ID_INPUT_KEYBOARD") != "1":
            return False
        name = device_name(dev)
        if self.ignore and self.ignore.search(name):
            return False
        if self.match and not self.match.search(name):
            return False
        return True

    def _readable(self, fd, cond):
        changed = False
        while True:
            dev = self.monitor.poll(timeout=0)
            if dev is None:
                break
            node = dev.device_node
            if not node or not dev.sys_name.startswith("event"):
                continue
            if dev.action == "add" and self._wanted(dev):
                self.present.add(node); changed = True
            elif dev.action == "remove" and node in self.present:
                self.present.discard(node); changed = True
        if changed:
            if self._timer:
                GLib.source_remove(self._timer)
            self._timer = GLib.timeout_add(int(self.cfg["debounce_ms"]), self._settle)
        return True

    def _settle(self):
        self._timer = 0
        now = bool(self.present)
        if now != self.state:
            self.state = now
            self.on_change(now)
        return False


# ------------------------------------------------------------------ charger plug / unplug
POWER = "/sys/class/power_supply"


def _read(path):
    try:
        with open(path) as fh:
            return fh.read().strip()
    except OSError:
        return ""


def charger_present():
    """True if any non-battery supply is online (AC / USB charger); else fall back to the battery saying 'Charging'."""
    try:
        names = sorted(os.listdir(POWER))
    except OSError:
        return False
    saw_supply = False
    for n in names:
        typ = _read("%s/%s/type" % (POWER, n))
        if typ and typ != "Battery":
            saw_supply = True
            if _read("%s/%s/online" % (POWER, n)) == "1":
                return True
    if saw_supply:
        return False
    return any(_read("%s/%s/type" % (POWER, n)) == "Battery" and _read("%s/%s/status" % (POWER, n)) == "Charging"
               for n in names)


class PowerWatcher:
    """Calls on_change(True) when a charger is plugged in and on_change(False) when it is removed."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.state = charger_present()
        self._timer = 0
        self.monitor = pyudev.Monitor.from_netlink(pyudev.Context())
        self.monitor.filter_by("power_supply")
        self.monitor.start()
        GLib.io_add_watch(self.monitor.fileno(), GLib.IO_IN, self._readable)

    def _readable(self, fd, cond):
        while self.monitor.poll(timeout=0) is not None:
            pass
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add(400, self._settle)
        return True

    def _settle(self):
        self._timer = 0
        now = charger_present()
        if now != self.state:
            self.state = now
            self.on_change(now)
        return False
