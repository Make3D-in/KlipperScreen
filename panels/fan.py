# -*- coding: utf-8 -*-
"""Fans: one card per fan. Controllable fans get Off / 25 / 50 / 75 / Max and -/+ 5 %;
automatic fans (heater / controller fans) only show their speed."""
import logging

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402

CHANGEABLE_FANS = ["fan", "fan_generic"]
PRESETS = [0, 25, 50, 75, 100]
STEP = 5


class Panel(ScreenPanel):
    def __init__(self, screen, title):
        super().__init__(screen, title or _("Fan"))
        self.devices = {}
        sc = screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731

        self.list = m3d.box(True, S(.5))
        self.list.set_valign(Gtk.Align.START)
        scroll = self._gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.list)
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        self.content.add(scroll)
        self.load_fans()

    # ------------------------------------------------------------ build
    def load_fans(self):
        # only fans you can control: heater / controller fans run on their own, so they are hidden
        fans = [f for f in self._printer.get_fans()
                if not (f.split()[1] if len(f.split()) > 1 else f).startswith("_") and self._changeable(f)]
        # part fan first, then controllable fans, then automatic ones
        fans.sort(key=lambda f: (f != "fan", not self._changeable(f), f))
        for fan in fans:
            self.add_fan(fan)
        if not fans:
            self.list.pack_start(m3d.label(_("No controllable fans configured."), "m3d-muted"), False, False, 0)
        self.list.show_all()

    @staticmethod
    def _changeable(fan):
        return any(fan == x or fan.startswith(x) for x in CHANGEABLE_FANS)

    def add_fan(self, fan):
        logging.info(f"Adding fan: {fan}")
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        changeable = self._changeable(fan)
        name = _("Part fan") if fan == "fan" else fan.split()[1].replace("_", " ").capitalize()
        kind = fan.split()[0] if " " in fan else fan
        sub = {"fan": _("Cools the print"), "fan_generic": _("Manual"), "heater_fan": _("Automatic"),
               "controller_fan": _("Automatic"), "temperature_fan": _("Automatic")}.get(kind, _("Automatic"))

        row = m3d.box(True, S(.4), "m3d-fanrow")
        top = m3d.box(False, S(.6))
        top.pack_start(m3d.image(sc, "fans", S(1.7)), False, False, 0)
        txt = m3d.box(True, 0)
        txt.set_valign(Gtk.Align.CENTER)
        txt.pack_start(m3d.label(name, "m3d-nm", xalign=0, ellipsize=True), False, False, 0)
        txt.pack_start(m3d.label(sub, "m3d-sub", xalign=0), False, False, 0)
        txt.set_size_request(1, -1)
        top.pack_start(txt, True, True, 0)
        pct = m3d.label("--", "m3d-fanpct", xalign=1)
        pct.set_valign(Gtk.Align.CENTER)
        top.pack_end(pct, False, False, 0)
        row.pack_start(top, False, False, 0)

        bar = Gtk.ProgressBar()
        bar.set_valign(Gtk.Align.CENTER)
        row.pack_start(bar, False, False, 0)

        dev = {"changeable": changeable, "pct": pct, "bar": bar, "speed": 0, "presets": {}}
        if changeable:
            ctl = m3d.box(False, S(.4))
            minus = m3d.button(sc, "sub", None, "m3d-fanstep", icon_size=1.2, callback=self.nudge, args=(fan, -STEP))
            plus = m3d.button(sc, "add", None, "m3d-fanstep", icon_size=1.2, callback=self.nudge, args=(fan, STEP))
            for b in (minus, plus):
                b.set_size_request(S(2.8), S(2.5))
            seg = m3d.box(False, S(.2), "m3d-seg", homogeneous=True)
            seg.set_hexpand(True)
            for p in PRESETS:
                text = _("Off") if p == 0 else _("Max") if p == 100 else f"{p}%"
                b = m3d.button(sc, None, text, "m3d-segbtn", callback=self.set_speed, args=(fan, p))
                b.set_size_request(1, S(2.3))
                dev["presets"][p] = b
                seg.pack_start(b, True, True, 0)
            ctl.pack_start(minus, False, False, 0)
            ctl.pack_start(seg, True, True, 0)
            ctl.pack_start(plus, False, False, 0)
            row.pack_start(ctl, False, False, 0)

        self.devices[fan] = dev
        self.list.pack_start(row, False, False, 0)
        self.show_speed(fan, self._printer.get_fan_speed(fan))

    # ------------------------------------------------------------ state
    def show_speed(self, fan, speed):
        dev = self.devices.get(fan)
        if dev is None:
            return
        try:
            pct = max(0, min(100, round(float(speed) * 100)))
        except (TypeError, ValueError):
            pct = 0
        dev["speed"] = pct
        dev["pct"].set_text(f"{pct}%" if pct else _("Off"))
        ctx = dev["pct"].get_style_context()
        (ctx.remove_class if pct else ctx.add_class)("off")
        dev["bar"].set_fraction(pct / 100)
        for p, b in dev["presets"].items():
            bctx = b.get_style_context()
            (bctx.add_class if p == pct else bctx.remove_class)("selected")

    def process_update(self, action, data):
        if action != "notify_status_update":
            return
        for fan in self.devices:
            if fan in data and "speed" in data[fan]:
                self.show_speed(fan, self._printer.get_fan_speed(fan))

    # ------------------------------------------------------------ actions
    def nudge(self, widget, fan, delta):
        self.set_speed(widget, fan, max(0, min(100, self.devices[fan]["speed"] + delta)))

    def set_speed(self, widget, fan, pct):
        if fan == "fan":
            self._screen._ws.klippy.gcode_script(f"M106 S{pct * 2.55:.0f}")
        else:
            self._screen._ws.klippy.gcode_script(f"SET_FAN_SPEED FAN={fan.split()[1]} SPEED={pct / 100:.2f}")
        self.show_speed(fan, pct / 100)  # instant feedback; the printer's report confirms it
        GLib.timeout_add_seconds(1, self.check_fan_speed, fan)

    def check_fan_speed(self, fan):
        self.show_speed(fan, self._printer.get_fan_speed(fan))
        return False
