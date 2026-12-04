# -*- coding: utf-8 -*-
"""Temps: nozzle + bed with -/+ and keypad, PID calibration, and filament presets (add / delete)."""
import logging
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402

STEP = 5


def num(v):
    return float(v) if isinstance(v, (int, float)) else 0.0


class Panel(ScreenPanel):
    def __init__(self, screen, title=None, **kwargs):
        super().__init__(screen, title or _("Temperature"))
        self.edit_presets = False
        self.pid = getattr(screen, "m3d_pid", None)  # {"dev", "target", "start"} while PID runs
        self.rows = {}
        self.view = None
        self.kp_value = ""
        self.main = None
        self.build_main()
        self.tick = None

    # ---------------------------------------------------------------- devices
    def heater_list(self):
        out = []
        tools = self._printer.get_tools()
        for i, t in enumerate(tools):
            out.append((t, "nozzle", _("Nozzle") if len(tools) == 1 else f"{_('Nozzle')} {i + 1}", 300))
        if self._printer.config_section_exists("heater_bed"):
            out.append(("heater_bed", "bed", _("Bed"), 120))
        for h in self._printer.get_heaters():
            if h.startswith("heater_generic"):
                out.append((h, "heater", h.split(" ", 1)[-1].replace("_", " ").title(), 150))
        return out

    def max_temp(self, dev, fallback):
        try:
            return float((self._printer.get_config_section(dev) or {}).get("max_temp", fallback))
        except (TypeError, ValueError):
            return fallback

    # ---------------------------------------------------------------- main view
    def show(self, widget):
        for child in self.content.get_children():
            self.content.remove(child)
        self.content.add(widget)
        self.content.show_all()
        self.view = widget

    def build_main(self):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        root = m3d.box(True, S(.55), "m3d-temps")
        root.set_hexpand(True)
        root.set_vexpand(True)
        self.rows = {}
        for dev, icon, name, fallback in self.heater_list():
            row = m3d.box(False, S(.7), "m3d-trow")
            row.pack_start(m3d.image(sc, icon, S(2)), False, False, 0)
            txt = m3d.box(True, 0)
            txt.set_valign(Gtk.Align.CENTER)
            namerow = m3d.box(False, S(.4))
            namerow.pack_start(m3d.label(name, "m3d-nm", xalign=0), False, False, 0)
            pidlbl = m3d.label("", "m3d-pidrun", xalign=0, ellipsize=True)
            txt.set_size_request(1, -1)
            namerow.pack_start(pidlbl, False, False, 0)
            txt.pack_start(namerow, False, False, 0)
            cur = m3d.label("--°", "m3d-cur", xalign=0)
            txt.pack_start(cur, False, False, 0)
            row.pack_start(txt, True, True, 0)

            ctl = m3d.box(False, S(.5))
            ctl.set_valign(Gtk.Align.CENTER)
            pidbtn = m3d.button(sc, "fine-tune", "PID", "m3d-pidbtn", icon_size=1.25, vertical=True,
                                color=m3d.pal(sc)["muted"], callback=self.ask_pid, args=(dev, name))
            ctl.pack_start(pidbtn, False, False, 0)
            minus = m3d.button(sc, "sub", None, "m3d-step", icon_size=1.2, callback=self.jog, args=(dev, -STEP))
            target = m3d.button(sc, None, "--", "m3d-target", callback=self.open_keypad, args=(dev, name, fallback))
            plus = m3d.button(sc, "add", None, "m3d-step", icon_size=1.2, callback=self.jog, args=(dev, STEP))
            for b in (minus, plus):
                b.set_size_request(S(2.5), S(2.5))
                b.set_valign(Gtk.Align.CENTER)
            ctl.pack_start(minus, False, False, 0)
            ctl.pack_start(target, False, False, 0)
            ctl.pack_start(plus, False, False, 0)
            row.pack_end(ctl, False, False, 0)
            row.set_size_request(-1, S(3.5))
            root.pack_start(row, False, False, 0)
            self.rows[dev] = {"cur": cur, "target": target, "pid": pidlbl, "pidbtn": pidbtn, "max": fallback}

        # presets
        head = m3d.box(False, S(.5))
        head.pack_start(m3d.label(_("Filament presets"), "m3d-presets-title", xalign=0), True, True, 0)
        edit = m3d.button(sc, None, _("Done") if self.edit_presets else _("Edit"), "ghost",
                          callback=self.toggle_edit)
        head.pack_end(edit, False, False, 0)
        root.pack_start(head, False, False, 0)

        presets = m3d.load_presets(sc)
        grid = Gtk.Grid(row_spacing=S(.45), column_spacing=S(.45), column_homogeneous=True)
        cols = 3 if sc.vertical_mode else 4
        items = list(enumerate(presets))
        i = 0
        for idx, p in items:
            chip = Gtk.Overlay()
            b = Gtk.Button(can_focus=False)
            m3d.cls(b, "m3d-btn", "m3d-chip")
            inner = m3d.box(True, 0)
            inner.pack_start(m3d.label(p["name"], "m3d-chipname", ellipsize=True), False, False, 0)
            inner.pack_start(m3d.label(f"{p['extruder']:.0f}° / {p['bed']:.0f}°", "m3d-chiptemps",
                                       ellipsize=True), False, False, 0)
            b.add(inner)
            # tiny natural width: the grid sizes the chips, so the row never pushes past the screen
            b.set_hexpand(True)
            b.set_size_request(1, S(2.6))
            b.connect("clicked", self.preset_clicked, idx)
            chip.add(b)
            if self.edit_presets:
                d = m3d.button(sc, None, "−", "m3d-delbadge", callback=self.ask_delete, args=(idx,))
                d.set_halign(Gtk.Align.END)
                d.set_valign(Gtk.Align.START)
                chip.add_overlay(d)
            grid.attach(chip, i % cols, i // cols, 1, 1)
            i += 1
        add = m3d.button(sc, "add", _("Add"), "ghost", icon_size=1.1, callback=self.add_form)
        add.set_size_request(1, S(2.6))
        grid.attach(add, i % cols, i // cols, 1, 1)
        i += 1
        cool = m3d.button(sc, "cool-down", _("Cool down"), icon_size=1.1, callback=self.cool_down)
        cool.set_size_request(1, S(2.6))
        grid.attach(cool, i % cols, i // cols, 1, 1)
        grid.set_hexpand(True)
        root.pack_start(grid, False, False, 0)

        self.main = root
        self.show(root)
        self.update()

    def update(self):
        for dev, r in self.rows.items():
            r["cur"].set_text(f"{num(self._printer.get_stat(dev, 'temperature')):.0f}°")
            tgt = num(self._printer.get_stat(dev, "target"))
            m3d.set_button_text(r["target"], f"{tgt:.0f}°" if tgt else _("Off"))
            running = self.pid is not None and self.pid["dev"] == dev
            if running:
                secs = int(time.time() - self.pid["start"])
                r["pid"].set_text(f"{_('Calibrating PID')}… {secs // 60}:{secs % 60:02d}")
            else:
                r["pid"].set_text("")
            r["pidbtn"].set_sensitive(self.pid is None and self._printer.state not in ("printing", "paused"))

    # ---------------------------------------------------------------- target temp
    def set_target(self, dev, value):
        value = max(0.0, min(self.max_temp(dev, self.rows.get(dev, {}).get("max", 300)), float(value)))
        if dev in self._printer.get_tools():
            self._screen._ws.klippy.set_tool_temp(self._printer.get_tool_number(dev), value)
        elif dev == "heater_bed":
            self._screen._ws.klippy.set_bed_temp(value)
        else:
            self._screen._ws.klippy.set_heater_temp(dev.split(" ", 1)[-1], value)
        self._printer.set_stat(dev, {"target": value})
        self.update()

    def jog(self, widget, dev, delta):
        self.set_target(dev, num(self._printer.get_stat(dev, "target")) + delta)

    def cool_down(self, widget):
        for dev, *_rest in self.heater_list():
            self.set_target(dev, 0)

    def preset_clicked(self, widget, idx):
        if self.edit_presets:
            return
        presets = m3d.load_presets(self._screen)
        if 0 <= idx < len(presets):
            m3d.apply_preset(self._screen, presets[idx])
            self._screen.show_popup_message(f"{_('Preheating')} {presets[idx]['name']}", 1)

    # ---------------------------------------------------------------- keypad (no scrolling)
    def open_keypad(self, widget, dev, name, fallback):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        self.kp_value = ""
        self.kp_dev = dev
        portrait = sc.vertical_mode
        root = m3d.box(portrait, S(.8), "m3d-kp")
        root.set_vexpand(True)
        left = m3d.box(True, S(.5))
        left.set_valign(Gtk.Align.CENTER)
        left.set_hexpand(True)
        left.pack_start(m3d.label(f"{name} {_('target')}", "m3d-kp-title", xalign=0), False, False, 0)
        self.kp_display = m3d.label("", "m3d-kp-display", xalign=0)
        left.pack_start(self.kp_display, False, False, 0)
        cur = num(self._printer.get_stat(dev, "temperature"))
        left.pack_start(m3d.label(f"{_('Now')} {cur:.0f}° · max {self.max_temp(dev, fallback):.0f}°",
                                  "m3d-muted", xalign=0), False, False, 0)
        acts = m3d.box(False, S(.4), homogeneous=True)
        acts.pack_start(m3d.button(sc, None, _("Cancel"), callback=lambda w: self.show(self.main)), True, True, 0)
        acts.pack_start(m3d.button(sc, None, _("Set"), "primary", callback=self.kp_set), True, True, 0)
        for b in acts.get_children():
            b.set_size_request(-1, S(2.8))
        left.pack_start(acts, False, False, 0)
        keys = Gtk.Grid(row_spacing=S(.35), column_spacing=S(.35), row_homogeneous=True, column_homogeneous=True)
        keys.set_hexpand(True)
        keys.set_vexpand(True)
        for i, k in enumerate(["1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "⌫"]):
            b = m3d.button(sc, None, k, "m3d-key", callback=self.kp_key, args=(k,))
            keys.attach(b, i % 3, i // 3, 1, 1)
        root.pack_start(left, True, True, 0)
        root.pack_start(keys, True, True, 0)
        self.kp_refresh()
        self.show(root)

    def kp_key(self, widget, k):
        if k == "C":
            self.kp_value = ""
        elif k == "⌫":
            self.kp_value = self.kp_value[:-1]
        elif len(self.kp_value) < 3:
            self.kp_value = (self.kp_value + k).lstrip("0") or "0"
        self.kp_refresh()

    def kp_refresh(self):
        self.kp_display.set_text(f"{self.kp_value or '0'}°")

    def kp_set(self, widget):
        self.set_target(self.kp_dev, float(self.kp_value or 0))
        self.show(self.main)

    # ---------------------------------------------------------------- PID
    def ask_pid(self, widget, dev, name):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        tgt = num(self._printer.get_stat(dev, "target"))
        self.pid_target = tgt if tgt > 0 else (60.0 if dev == "heater_bed" else 215.0)
        body = m3d.box(True, S(.6))
        row = m3d.box(False, S(.5))
        row.pack_start(m3d.label(_("Target"), xalign=0), True, True, 0)
        val = m3d.label(f"{self.pid_target:.0f}°", "m3d-v")
        val.set_size_request(S(4), -1)

        def step(w, d):
            self.pid_target = max(40, min(self.max_temp(dev, 300), self.pid_target + d))
            val.set_text(f"{self.pid_target:.0f}°")
        row.pack_end(m3d.button(sc, "add", None, "m3d-step", icon_size=1.2, callback=step, args=(5,)), False, False, 0)
        row.pack_end(val, False, False, 0)
        row.pack_end(m3d.button(sc, "sub", None, "m3d-step", icon_size=1.2, callback=step, args=(-5,)), False, False, 0)
        body.pack_start(row, False, False, 0)
        mins = "10" if dev == "heater_bed" else "5"
        for t in (_("Use the temperature you normally print at."),
                  _("Takes about %s minutes. Don't print meanwhile.") % mins,
                  _("When it finishes you can save the result to printer.cfg.")):
            body.pack_start(m3d.label("• " + t, "m3d-muted", xalign=0), False, False, 0)
        buttons = [{"name": _("Start"), "response": Gtk.ResponseType.OK, "style": "dialog-primary"},
                   {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL}]
        m3d.sheet(sc, f"{_('Calibrate')} {name} PID", body, buttons, self.start_pid, dev)

    def start_pid(self, dialog, response_id, dev):
        self._gtk.remove_dialog(dialog)
        if response_id != Gtk.ResponseType.OK:
            return
        heater = dev.split(" ", 1)[-1]
        self.pid = {"dev": dev, "target": self.pid_target, "start": time.time()}
        self._screen.m3d_pid = self.pid
        self._screen._ws.klippy.gcode_script(f"PID_CALIBRATE HEATER={heater} TARGET={self.pid_target:.0f}")
        self.update()

    def pid_finished(self, ok, text=""):
        self.pid = None
        self._screen.m3d_pid = None
        self.update()
        if not ok:
            self._screen.show_popup_message(text or _("PID calibration stopped"), 2)
            return
        buttons = [{"name": _("Save"), "response": Gtk.ResponseType.OK, "style": "dialog-primary"},
                   {"name": _("Later"), "response": Gtk.ResponseType.CANCEL}]
        m3d.sheet(self._screen, _("PID calibration done"),
                  _("Save the new values to printer.cfg now? Klipper restarts."), buttons, self.save_pid)

    def save_pid(self, dialog, response_id):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.OK:
            self._screen._ws.klippy.gcode_script("SAVE_CONFIG")

    # ---------------------------------------------------------------- presets
    def toggle_edit(self, widget):
        self.edit_presets = not self.edit_presets
        self.build_main()

    def ask_delete(self, widget, idx):
        presets = m3d.load_presets(self._screen)
        if not 0 <= idx < len(presets):
            return
        buttons = [{"name": _("Delete"), "response": Gtk.ResponseType.OK, "style": "dialog-error"},
                   {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL}]
        m3d.sheet(self._screen, f"{_('Delete')} {presets[idx]['name']}?", None, buttons, self.do_delete, idx)

    def do_delete(self, dialog, response_id, idx):
        self._gtk.remove_dialog(dialog)
        if response_id != Gtk.ResponseType.OK:
            return
        presets = m3d.load_presets(self._screen)
        if 0 <= idx < len(presets):
            presets.pop(idx)
            m3d.save_presets(self._screen, presets)
        self.build_main()

    def add_form(self, widget):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        self.new = {"extruder": 215.0, "bed": 60.0}
        root = m3d.box(True, S(.55), "m3d-temps", "m3d-sheet")
        root.set_vexpand(True)
        root.pack_start(m3d.label(_("New filament preset"), "m3d-sheet-title", xalign=0), False, False, 0)
        self.new_name = Gtk.Entry()
        self.new_name.set_placeholder_text(_("Name, e.g. TPU"))
        self.new_name.set_max_length(12)
        self.new_name.connect("button-press-event", self.form_keyboard)
        self.form_root = root
        root.pack_start(self.new_name, False, False, 0)
        # these rows hide while the keyboard is open, so the form never runs off the bottom
        self.form_rows = m3d.box(True, S(.55))
        root.pack_start(self.form_rows, False, False, 0)
        vals = {}
        for key, name, mx in (("extruder", _("Nozzle"), 300), ("bed", _("Bed"), 120)):
            row = m3d.box(False, S(.5), "m3d-trow")
            row.pack_start(m3d.label(name, "m3d-nm", xalign=0), True, True, 0)
            vals[key] = m3d.label(f"{self.new[key]:.0f}°", "m3d-v")
            vals[key].set_size_request(S(4), -1)

            def step(w, k, d, m):
                self.new[k] = max(0, min(m, self.new[k] + d))
                vals[k].set_text(f"{self.new[k]:.0f}°")
            row.pack_end(m3d.button(sc, "add", None, "m3d-step", icon_size=1.2, callback=step, args=(key, 5, mx)),
                         False, False, 0)
            row.pack_end(vals[key], False, False, 0)
            row.pack_end(m3d.button(sc, "sub", None, "m3d-step", icon_size=1.2, callback=step, args=(key, -5, mx)),
                         False, False, 0)
            self.form_rows.pack_start(row, False, False, 0)
        acts = m3d.box(False, S(.4), homogeneous=True)
        acts.pack_start(m3d.button(sc, None, _("Cancel"), callback=self.close_form), True, True, 0)
        acts.pack_start(m3d.button(sc, None, _("Save"), "primary", callback=self.save_new), True, True, 0)
        for b in acts.get_children():
            b.set_size_request(-1, S(2.7))
        self.form_acts = acts
        root.pack_start(acts, False, False, 0)
        self.show(root)

    def form_keyboard(self, entry, event):
        if self._screen.keyboard is not None:
            return
        self._screen.show_keyboard(entry, box=self.form_root, close_cb=self.form_keyboard_closed)
        # show_keyboard calls show_all on the form, so hide the rows afterwards
        self.form_rows.hide()
        self.form_acts.hide()

    def form_keyboard_closed(self, *args, **kwargs):
        self._screen.remove_keyboard(box=self.form_root)
        self.form_rows.show_all()
        self.form_acts.show_all()

    def close_form(self, widget=None):
        if self._screen.keyboard is not None and getattr(self, "form_root", None) is not None:
            self._screen.remove_keyboard(box=self.form_root)
        self.build_main()

    def save_new(self, widget):
        name = self.new_name.get_text().strip().upper()
        if not name:
            self._screen.show_popup_message(_("Give the preset a name"), 1)
            return
        presets = [p for p in m3d.load_presets(self._screen) if p["name"] != name]
        presets.append({"name": name, "extruder": self.new["extruder"], "bed": self.new["bed"]})
        m3d.save_presets(self._screen, presets)
        self.close_form()

    # ---------------------------------------------------------------- updates
    def process_update(self, action, data):
        if action == "notify_status_update":
            if self.view is self.main:
                self.update()
        elif action == "notify_gcode_response" and self.pid is not None and isinstance(data, str):
            low = data.lower()
            if "pid parameters" in low:
                self.pid_finished(True)
            elif data.startswith("!!") and ("pid" in low or "heater" in low or "calibrat" in low):
                self.pid_finished(False, data.lstrip("!! "))

    def activate(self):
        self.pid = getattr(self._screen, "m3d_pid", None)
        if self.tick is None:
            self.tick = GLib.timeout_add_seconds(1, self._tick)
        if self.view is not self.main:
            self.show(self.main)
        self.update()

    def _tick(self):
        if self.pid is not None and self.view is self.main:
            self.update()
        return True

    def deactivate(self):
        if self.tick is not None:
            GLib.source_remove(self.tick)
            self.tick = None
        self._screen.remove_keyboard()
