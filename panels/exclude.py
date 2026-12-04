# -*- coding: utf-8 -*-
"""Exclude objects: bed seen from above + list of parts, each can be excluded after confirming."""
import logging
import math

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


class Panel(ScreenPanel):
    def __init__(self, screen, title=None, **kwargs):
        super().__init__(screen, title or _("Exclude objects"))
        sc = screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        portrait = sc.vertical_mode
        self.objects = []
        self.excluded = []
        self.current = None
        self.hit = []  # (x0, y0, x1, y1, index) in widget pixels

        root = m3d.box(True, S(.6), "m3d-ex")
        root.set_hexpand(True)
        root.set_vexpand(True)

        top = m3d.box(False, S(.6), "m3d-topbar")
        top.pack_start(m3d.button(sc, "back", _("Back"), "m3d-back", "primary", icon_size=1.2, color="#ffffff",
                                  callback=lambda w: sc._menu_go_back()), False, False, 0)
        top.pack_start(m3d.label(_("Exclude objects"), "m3d-h2", xalign=0), True, True, 0)
        self.count = m3d.label("", "m3d-note")
        top.pack_end(self.count, False, False, 0)
        root.pack_start(top, False, False, 0)

        main = m3d.box(portrait, S(.8))
        main.set_vexpand(True)
        frame = m3d.box(False, 0, "m3d-exmap")
        self.map = Gtk.DrawingArea()
        self.map.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.map.connect("draw", self.draw_map)
        self.map.connect("button-press-event", self.map_pressed)
        avail_h = sc.height - m3d.fs(sc) * (10.8 if sc.height > 360 else 9)
        side = int(min(avail_h * (.5 if portrait else 1), sc.width * (.8 if portrait else .4)))
        self.map.set_size_request(side, side)
        frame.pack_start(self.map, True, True, S(.4))
        frame.set_halign(Gtk.Align.CENTER)
        frame.set_valign(Gtk.Align.START if not portrait else Gtk.Align.CENTER)
        main.pack_start(frame, False, False, 0)

        self.list = m3d.box(True, S(.4))
        scroll = self._gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.list)
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        main.pack_start(scroll, True, True, 0)
        root.pack_start(main, True, True, 0)

        self.content.add(root)
        self.read_state()
        self.rebuild_list()

    # ---------------------------------------------------------------- state
    def read_state(self):
        objs = self._printer.get_stat("exclude_object", "objects")
        self.objects = objs if isinstance(objs, list) else []
        exc = self._printer.get_stat("exclude_object", "excluded_objects")
        self.excluded = exc if isinstance(exc, list) else []
        self.current = self._printer.get_stat("exclude_object", "current_object")

    def live_count(self):
        return len([o for o in self.objects if o.get("name") not in self.excluded])

    def rebuild_list(self):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        for child in self.list.get_children():
            self.list.remove(child)
        live = self.live_count()
        self.count.set_text(f"{live} {_('of')} {len(self.objects)} {_('printing')}")
        for i, obj in enumerate(self.objects):
            name = obj.get("name", f"object {i + 1}")
            gone = name in self.excluded
            row = m3d.box(False, S(.7), "m3d-exrow", "gone" if gone else None)
            num = m3d.label(str(i + 1), "m3d-num")
            num.set_valign(Gtk.Align.CENTER)
            row.pack_start(num, False, False, 0)
            txt = m3d.box(True, 0)
            txt.set_valign(Gtk.Align.CENTER)
            nm = m3d.label(name.replace("_", " ") if len(name) > 28 else name, "m3d-nm", xalign=0, ellipsize=True)
            if gone:
                nm.set_markup(f"<s>{_esc(name)}</s>")
            txt.pack_start(nm, False, False, 0)
            now = (not gone) and name == self.current
            st = m3d.label(_("Excluded") if gone else _("Printing now") if now else _("Printing"),
                           "m3d-st", "now" if now else None, xalign=0)
            txt.pack_start(st, False, False, 0)
            row.pack_start(txt, True, True, 0)
            if not gone:
                b = m3d.button(sc, None, _("Exclude"), "danger", callback=self.ask, args=(i,))
                b.set_sensitive(live > 1)
                b.set_size_request(-1, S(2.5))
                b.set_valign(Gtk.Align.CENTER)
                row.pack_end(b, False, False, 0)
            row.set_size_request(-1, S(3.1))
            self.list.pack_start(row, False, False, 0)
        if not self.objects:
            self.list.pack_start(m3d.label(_("This G-code has no objects to exclude."), "m3d-muted"),
                                 False, False, S(1))
        self.list.show_all()
        self.map.queue_draw()

    # ---------------------------------------------------------------- map
    def _bed(self):
        def rng(axis):
            sec = self._printer.get_config_section(f"stepper_{axis}") or {}
            try:
                return float(sec.get("position_min", 0)), float(sec.get("position_max", 235))
            except (TypeError, ValueError):
                return 0.0, 235.0
        return rng("x"), rng("y")

    def draw_map(self, widget, cr):
        p = m3d.pal(self._screen)
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        (x0, x1), (y0, y1) = self._bed()
        span = max(x1 - x0, y1 - y0, 1)
        scale = min(w, h) / span
        ox = (w - (x1 - x0) * scale) / 2
        oy = (h - (y1 - y0) * scale) / 2

        def tx(x):
            return ox + (x - x0) * scale

        def ty(y):  # bed Y grows away from you = up on screen
            return oy + (y1 - y) * scale

        cr.set_line_width(1)
        cr.set_source_rgb(*_rgb(p["press"]))
        for k in range(1, 5):
            gx = ox + (x1 - x0) * scale * k / 5
            gy = oy + (y1 - y0) * scale * k / 5
            cr.move_to(gx, oy)
            cr.line_to(gx, oy + (y1 - y0) * scale)
            cr.move_to(ox, gy)
            cr.line_to(ox + (x1 - x0) * scale, gy)
        cr.stroke()

        self.hit = []
        fs = m3d.fs(self._screen)
        for i, obj in enumerate(self.objects):
            poly = obj.get("polygon") or []
            if poly:
                xs = [pt[0] for pt in poly]
                ys = [pt[1] for pt in poly]
                bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
            elif obj.get("center"):
                cx, cy = obj["center"][:2]
                bx0, bx1, by0, by1 = cx - 10, cx + 10, cy - 10, cy + 10
            else:
                continue
            rx0, ry0, rx1, ry1 = tx(bx0), ty(by1), tx(bx1), ty(by0)
            rx1, ry1 = max(rx1, rx0 + fs * 1.4), max(ry1, ry0 + fs * 1.4)
            name = obj.get("name")
            gone = name in self.excluded
            now = (not gone) and name == self.current
            self._round_rect(cr, rx0, ry0, rx1 - rx0, ry1 - ry0, min(6, (rx1 - rx0) / 4))
            acc = _rgb(p["accent"])
            if gone:
                cr.set_source_rgba(*_rgb(p["press"]), .9)
                cr.fill_preserve()
                cr.set_source_rgb(*_rgb(p["muted"]))
                cr.set_dash([5, 4])
                cr.set_line_width(2)
                cr.stroke()
                cr.set_dash([])
            else:
                cr.set_source_rgba(*acc, .6 if now else .22)
                cr.fill_preserve()
                cr.set_source_rgb(*acc)
                cr.set_line_width(4 if now else 2.5)
                cr.stroke()
                self.hit.append((rx0, ry0, rx1, ry1, i))
            cr.set_source_rgb(*_rgb(p["muted"] if gone else p["text"]))
            if gone:  # draw the cross (the toy font has no ✕ glyph)
                mx, my, d = (rx0 + rx1) / 2, (ry0 + ry1) / 2, fs * .35
                cr.set_line_width(2)
                cr.move_to(mx - d, my - d)
                cr.line_to(mx + d, my + d)
                cr.move_to(mx + d, my - d)
                cr.line_to(mx - d, my + d)
                cr.stroke()
                continue
            cr.select_font_face("Sans", 0, 1)
            cr.set_font_size(fs * .9)
            txt = str(i + 1)
            ext = cr.text_extents(txt)
            cr.move_to((rx0 + rx1) / 2 - ext.width / 2 - ext.x_bearing, (ry0 + ry1) / 2 - ext.height / 2 - ext.y_bearing)
            cr.show_text(txt)
        return False

    @staticmethod
    def _round_rect(cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def map_pressed(self, widget, event):
        for x0, y0, x1, y1, i in self.hit:
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self.ask(widget, i)
                return True
        return False

    # ---------------------------------------------------------------- actions
    def ask(self, widget, index):
        name = self.objects[index].get("name")
        if self.live_count() <= 1:
            # Klipper misbehaves when the last object is excluded: cancel the print instead
            self._screen.show_popup_message(_("This is the last part. Use Stop to end the print."), 1)
            return
        buttons = [{"name": _("Exclude"), "response": Gtk.ResponseType.OK, "style": "dialog-error"},
                   {"name": _("Keep printing it"), "response": Gtk.ResponseType.CANCEL}]
        m3d.sheet(self._screen, f"{_('Exclude')} {name}?",
                  _("The printer stops printing this part for the rest of the job. This can't be undone."),
                  buttons, self.confirm, name)

    def confirm(self, dialog, response_id, name):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.OK:
            logging.info(f"Excluding {name}")
            self._screen._ws.klippy.gcode_script(f"EXCLUDE_OBJECT NAME={name}")

    def process_update(self, action, data):
        if action == "notify_status_update" and isinstance(data, dict) and "exclude_object" in data:
            self.read_state()
            self.rebuild_list()
            if self.objects and self.live_count() == 0:
                self._screen._menu_go_back()
        elif action == "notify_gcode_response" and isinstance(data, str) and "Excluding object" in data:
            self._screen.show_popup_message(data, level=1)

    def activate(self):
        self.read_state()
        self.rebuild_list()


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
