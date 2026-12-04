# -*- coding: utf-8 -*-
import logging
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango
from math import pi, sqrt, trunc
from time import time
from ks_includes.screen_panel import ScreenPanel
from ks_includes.KlippyGtk import find_widget
from ks_includes.widgets.keypad import Keypad
from ks_includes import make3d_ui as m3d
from datetime import datetime, timedelta


class Panel(ScreenPanel):
    def create_telemetry_button(self, icon_name, default_text, callback, extra=None):
        btn = Gtk.Button()
        btn.get_style_context().add_class("job-pill-btn")
        btn.set_hexpand(True)
        btn.set_vexpand(True)
        btn.set_halign(Gtk.Align.FILL)
        btn.set_valign(Gtk.Align.FILL)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_margin_left(6)
        box.set_margin_right(6)

        # Prominent 30x30 icon image for bold appearance
        img = self._gtk.Image(icon_name, 30, 30)
        img.set_halign(Gtk.Align.START)
        img.set_valign(Gtk.Align.CENTER)
        box.pack_start(img, False, False, 0)

        # Centered value label
        lbl = Gtk.Label(label=default_text)
        lbl.set_halign(Gtk.Align.CENTER)
        lbl.set_valign(Gtk.Align.CENTER)
        lbl.set_hexpand(True)
        box.pack_start(lbl, True, True, 0)

        btn.add(box)
        if callback == "numpad":
            btn.connect("clicked", self.show_numpad, extra)
        elif callback:
            cb_data = {"panel": callback}
            if extra:
                cb_data["extra"] = extra
            btn.connect("clicked", self.menu_item_clicked, cb_data)
        return btn, lbl

    def __init__(self, screen, title):
        title = title or _("Job Status")
        super().__init__(screen, title)
        
        self.grid = Gtk.Grid()
        self.grid.set_hexpand(True)
        self.grid.set_vexpand(True)
        self.grid.set_border_width(10)
        self.grid.set_row_spacing(10)
        
        # KlipperScreen Backend Variables
        self.pos_z = 0.0
        self.oheight = 0.0
        self.filename = ""
        self.filename_label = {'complete': "Filename", 'current': "Filename"}
        self.can_close = False
        self.file_metadata = {}
        self.state = "standby"
        self.progress = 0.0
        self.zoffset = 0.0
        self.current_extruder = self._printer.get_stat("toolhead", "extruder")
        self.animation_timeout = None
        self.update_timeout = None
        
        # State & Pause/Resume Synchronization
        self._pending_state = None
        self._pending_state_time = 0
        self.pause_reason = ""
        self.is_manual_pause = False
        self.is_resuming = False
        self.filament_warning_active = False

        # CSS styling for popup and status label
        css_data = """
        .printing-status,
        .status-paused {
            font-weight: bold;
        }
        .message_popup_echo {
            background-color: #27ae60;
        }
        .message_popup_echo,
        .message_popup_echo label {
            color: #ffffff;
            font-weight: bold;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css_data.encode())
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        
        # Numpad overlay state
        self.numpad_visible = False
        self.numpad_overlay = None
        self.active_heater = None

        # Speed Backend Variables
        self.speed = 100
        self.speed_factor = 1.0
        self.vel = 0.0
        self.req_speed = 0
        self.mms = _("mm/s")
        
        self.labels = {}
        self.buttons = {}

        # --- UI LAYOUT (Make3D) ---
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        portrait = sc.vertical_mode
        compact = sc.height <= 360
        self.time_left_s = None

        root = m3d.box(portrait, S(.9), "m3d-job")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # left: progress ring with the G-code picture inside, % and layer under it
        left = m3d.box(True, S(.15))
        self.ring = m3d.Ring(sc)
        avail_h = sc.height - m3d.fs(sc) * (5.6 if compact else 6.4)
        ring_d = int(min(avail_h * (.42 if portrait else .74), sc.width * (.5 if portrait else .3)))
        self.ring.set_size_request(ring_d, ring_d)
        self.ring.set_hexpand(False)
        self.ring.set_vexpand(False)
        self.ring.set_halign(Gtk.Align.CENTER)
        left.pack_start(self.ring, False, False, 0)
        self.labels['progress_text'] = m3d.label("0%", "m3d-pct")
        self.labels['layer'] = m3d.label("", "m3d-layer")
        left.pack_start(self.labels['progress_text'], False, False, 0)
        left.pack_start(self.labels['layer'], False, False, 0)
        left.set_valign(Gtk.Align.CENTER)

        # right: name / time, stats, controls
        right = m3d.box(True, S(.55))
        right.set_hexpand(True)
        right.set_valign(Gtk.Align.CENTER)

        jtop = m3d.box(False, S(.6))
        jtext = m3d.box(True, 0)
        jtext.set_hexpand(True)
        namerow = m3d.box(False, S(.5))
        self.labels['file'] = m3d.label("Filename", "m3d-fname", xalign=0, ellipsize=True)
        self.labels['file'].set_hexpand(True)
        namerow.pack_start(self.labels['file'], True, True, 0)
        jtext.pack_start(namerow, False, False, 0)
        self.labels['when'] = m3d.label("--", "m3d-when", xalign=0, ellipsize=True)
        jtext.pack_start(self.labels['when'], False, False, 0)
        subrow = m3d.box(False, S(.6))
        self.labels['lcdmessage'] = m3d.label(_("Printing"), "m3d-status", xalign=0, ellipsize=True)
        self.labels['details_info'] = m3d.label("", "m3d-sub", xalign=0, ellipsize=True)
        subrow.pack_start(self.labels['lcdmessage'], False, False, 0)
        subrow.pack_start(self.labels['details_info'], False, False, 0)
        jtext.pack_start(subrow, False, False, 0)
        jtop.pack_start(jtext, True, True, 0)

        self.buttons['objects'] = Gtk.Button(can_focus=False)
        m3d.cls(self.buttons['objects'], "m3d-btn", "m3d-objbtn")
        ob = m3d.box(True, S(.1))
        ob.pack_start(m3d.image(sc, "exclude", S(1.5)), False, False, 0)
        self.labels['obj_count'] = m3d.label("", "m3d-objcount")
        ob.pack_start(self.labels['obj_count'], False, False, 0)
        ob.pack_start(m3d.label(_("objects"), "m3d-objword"), False, False, 0)
        self.buttons['objects'].add(ob)
        self.buttons['objects'].set_valign(Gtk.Align.START)
        self.buttons['objects'].connect("clicked", self.open_exclude)
        self.buttons['objects'].set_no_show_all(True)
        for w in ob.get_children():
            w.show()
        ob.show()
        jtop.pack_start(self.buttons['objects'], False, False, 0)
        right.pack_start(jtop, False, False, 0)

        # stats 2 x 2: nozzle, bed, speed, flow (fan and Z offset are not shown)
        stats = Gtk.Grid(row_spacing=S(.35), column_homogeneous=True, row_homogeneous=True)
        m3d.cls(stats, "m3d-stats")
        for key in ("fan", "z"):  # still updated by the status code, never shown
            for part in ("k", "v", "u"):
                self.labels[f"{key}_{part}"] = Gtk.Label()
        cells = [("noz", "nozzle", _("Nozzle")), ("bed", "bed", _("Bed")),
                 ("spd", "speed+", _("Speed")), ("flow", "flow+", _("Flow"))]
        ncol = 2
        for i, (key, icon, name) in enumerate(cells):
            cell = m3d.box(True, 0, "m3d-stat", "first" if i % ncol == 0 else None)
            k = m3d.box(False, S(.25))
            k.pack_start(m3d.image(sc, icon, S(.95), m3d.pal(sc)["muted"]), False, False, 0)
            self.labels[f"{key}_k"] = m3d.label(name, "m3d-k", xalign=0)
            k.pack_start(self.labels[f"{key}_k"], False, False, 0)
            cell.pack_start(k, False, False, 0)
            v = m3d.box(False, S(.2))
            self.labels[f"{key}_v"] = m3d.label("--", "m3d-v", xalign=0)
            self.labels[f"{key}_u"] = m3d.label("", "m3d-u", xalign=0)
            self.labels[f"{key}_u"].set_valign(Gtk.Align.END)
            self.labels[f"{key}_u"].set_margin_bottom(S(.12))
            v.pack_start(self.labels[f"{key}_v"], False, False, 0)
            v.pack_start(self.labels[f"{key}_u"], False, False, 0)
            cell.pack_start(v, False, False, 0)
            stats.attach(cell, i % ncol, i // ncol, 1, 1)
        right.pack_start(stats, False, False, 0)

        # controls 2 x 2 (filled by show_buttons_for_state)
        self.create_buttons()
        self.buttons['button_grid'] = Gtk.Grid(row_spacing=S(.45), column_spacing=S(.45),
                                               row_homogeneous=True, column_homogeneous=True)
        self.buttons['button_grid'].set_hexpand(True)
        right.pack_start(self.buttons['button_grid'], False, False, 0)

        # fixed left column: changing text on the right (time, message) never shifts the layout
        if not portrait:
            left.set_size_request(int(sc.width * .34), -1)
        root.pack_start(left, False, False, 0)
        right.set_size_request(1, -1)
        root.pack_start(right, True, True, 0)

        state = self._printer.get_stat("print_stats", "state")
        self.state = state if (isinstance(state, str) and state) else "standby"
        self.show_buttons_for_state()

        # Dummy widgets other code may still touch
        self.progress_bar = Gtk.ProgressBar()
        for name in ('extrusion', 'fan', 'elapsed', 'z', 'speed'):
            self.buttons[name] = Gtk.Button()
        self.labels['thumbnail'] = Gtk.Image()
        self.status_grid = Gtk.Grid()

        self.content.add(root)
        self.content.show_all()

    def show_numpad(self, widget, device):
        if self.numpad_visible:
            self.hide_numpad()
            
        current_ext = self.current_extruder if isinstance(self.current_extruder, str) and self.current_extruder else "extruder"
        device_name = current_ext if device in ["extruder", "nozzle"] else device
        self.active_heater = device_name
        
        self.keypad = Keypad(self._screen, self.change_target_temp, self.calibrate_pid, self.hide_numpad)
        self.keypad.show_pid(True)
        self.keypad.clear()
        
        if device_name == "heater_bed":
            icon_name = "bed"
            label_text = _("Bed")
        else:
            icon_name = "extruder"
            label_text = _("Nozzle")
            
        left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        left_box.set_valign(Gtk.Align.CENTER)
        left_box.set_halign(Gtk.Align.CENTER)
        left_box.set_hexpand(True)
        left_box.set_vexpand(True)
        
        large_icon = self._gtk.Image(icon_name, 120, 120)
        large_icon.set_halign(Gtk.Align.CENTER)
        left_box.pack_start(large_icon, False, False, 0)
        
        large_lbl = Gtk.Label(label=label_text)
        large_lbl.get_style_context().add_class("keypad-left-lbl")
        large_lbl.set_halign(Gtk.Align.CENTER)
        left_box.pack_start(large_lbl, False, False, 0)
        
        actual = self._printer.get_stat(device_name, "temperature")
        target = self._printer.get_stat(device_name, "target")
        actual = float(actual) if isinstance(actual, (int, float)) else 0.0
        target = float(target) if isinstance(target, (int, float)) else 0.0
        
        if target > 0:
            temp_text = f"{actual:.0f} / {target:.0f} \u00b0C"
        else:
            temp_text = f"{actual:.0f} \u00b0C"
            
        numpad_temp_lbl = Gtk.Label(label=temp_text)
        numpad_temp_lbl.get_style_context().add_class("keypad-temp-lbl")
        numpad_temp_lbl.set_halign(Gtk.Align.CENTER)
        left_box.pack_start(numpad_temp_lbl, False, False, 0)
        self.labels["numpad_temp"] = numpad_temp_lbl
        
        self.numpad_overlay = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=25)
        self.numpad_overlay.get_style_context().add_class("keypad-popup-overlay")
        self.numpad_overlay.set_hexpand(True)
        self.numpad_overlay.set_vexpand(True)
        self.numpad_overlay.set_margin_top(10)
        self.numpad_overlay.set_margin_bottom(10)
        self.numpad_overlay.set_margin_left(15)
        self.numpad_overlay.set_margin_right(15)
        
        self.numpad_overlay.pack_start(left_box, True, True, 0)
        self.numpad_overlay.pack_start(self.keypad, True, True, 0)
        
        self.content.remove(self.main_vbox)
        self.content.add(self.numpad_overlay)
        self.content.show_all()
        self.numpad_visible = True

    def hide_numpad(self, widget=None):
        if self.numpad_visible and self.numpad_overlay:
            self.content.remove(self.numpad_overlay)
            self.content.add(self.main_vbox)
            self.content.show_all()
            self.numpad_visible = False

    def change_target_temp(self, temp):
        if not self.active_heater:
            return
        device = self.active_heater
        if device == "heater_bed":
            self._screen._ws.klippy.set_bed_temp(temp)
        else:
            self._screen._ws.klippy.set_tool_temp(self._printer.get_tool_number(device), temp)
        if self.numpad_visible:
            self.hide_numpad()

    def calibrate_pid(self, widget=None):
        if not self.active_heater:
            return
        device = self.active_heater
        target = 60 if device == "heater_bed" else 200
        script = f"PID_CALIBRATE HEATER={device} TARGET={target}"
        self._screen._send_action(widget, "printer.gcode.script", {"script": script})
        if self.numpad_visible:
            self.hide_numpad()

    def create_buttons(self):
        sc = self._screen
        white = "#ffffff"

        def ctrl(icon, text, *cls_, color=None):
            return m3d.button(sc, icon, text, "m3d-ctrl", *cls_, icon_size=1.5, color=color)

        self.buttons['pause'] = ctrl("pause", _("Pause"))
        self.buttons['resume'] = ctrl("resume", _("Resume"), "primary")
        self.buttons['cancel'] = ctrl("stop", _("Stop"), "danger", color=m3d.pal(sc)["err"])
        self.buttons['zoffset'] = ctrl("home-z", _("Z offset"))
        self.buttons['fine_tune'] = ctrl("spd-normal", _("Speed"))
        self.labels['speed_mode'] = m3d.label("", "m3d-mode")
        self.buttons['fine_tune'].get_child().pack_start(self.labels['speed_mode'], False, False, 0)
        self.buttons['menu'] = ctrl("home", _("Home"))
        self.buttons['restart'] = ctrl("refresh", _("Print again"), "primary", color=white)
        self.buttons['save_offset_probe'] = ctrl("home-z", _("Save Z"))
        self.buttons['save_offset_endstop'] = ctrl("home-z", _("Save Z"))
        self.buttons['save_config'] = ctrl("complete", _("Save Z"))
        self.buttons['save_config'].connect("clicked", self.save_pending_config)

        self.buttons['cancel'].connect("clicked", self.cancel)
        self.buttons['fine_tune'].connect("clicked", self.show_speed_sheet)
        self.buttons['zoffset'].connect("clicked", self.open_zoffset)
        self.buttons['menu'].connect("clicked", self.close_panel)
        self.buttons['pause'].connect("clicked", self.pause)
        self.buttons['restart'].connect("clicked", self.restart)
        self.buttons['resume'].connect("clicked", self.resume)
        self.buttons['save_offset_probe'].connect("clicked", self.save_offset, "probe")
        self.buttons['save_offset_endstop'].connect("clicked", self.save_offset, "endstop")

    # ---- Make3D screens opened from here
    def open_zoffset(self, widget):
        self._screen.show_panel("zoffset", _("Z offset"))

    def open_exclude(self, widget):
        self._screen.show_panel("exclude", _("Exclude objects"))

    def show_speed_sheet(self, widget):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        grid = Gtk.Grid(row_spacing=S(.5), column_spacing=S(.5), column_homogeneous=True, row_homogeneous=True)
        grid.set_vexpand(True)
        cols = 2 if sc.vertical_mode else 4
        cur = self.speed
        for i, (key, name, pct, icon) in enumerate(m3d.SPEED_MODES):
            b = m3d.button(sc, icon, _(name), "m3d-mode-btn", "selected" if cur == pct else None,
                           icon_size=2.6, vertical=True)
            b.get_child().pack_start(m3d.label(f"{pct}%", "m3d-pctlbl"), False, False, 0)
            b.connect("clicked", self.set_speed_mode, pct)
            grid.attach(b, i % cols, i // cols, 1, 1)
        buttons = [{"name": _("Close"), "response": Gtk.ResponseType.CANCEL}]
        self._speed_dialog = m3d.sheet(sc, _("Print speed"), grid, buttons,
                                       lambda d, r: self._gtk.remove_dialog(d))

    def set_speed_mode(self, widget, pct):
        self._screen._ws.klippy.gcode_script(f"M220 S{pct}")
        self.speed = pct
        self.speed_factor = pct / 100
        self.update_speed_button()
        if getattr(self, "_speed_dialog", None) is not None:
            self._gtk.remove_dialog(self._speed_dialog)
            self._speed_dialog = None

    def update_speed_button(self):
        mode = next((m for m in m3d.SPEED_MODES if m[2] == self.speed), None)
        self.labels['speed_mode'].set_text(_(mode[1]) if mode else f"{self.speed}%")
        m3d.set_button_icon(self._screen, self.buttons['fine_tune'], mode[3] if mode else "spd-normal", 1.5)

    def save_offset(self, widget, device):
        sign = "+" if self.zoffset > 0 else "-"
        label = Gtk.Label(hexpand=True, vexpand=True, wrap=True)
        saved_z_offset = None
        msg = f"Apply {sign}{abs(self.zoffset)} offset to {device}?"
        if device == "probe":
            msg = _("Apply %s%.3f offset to Probe?") % (sign, abs(self.zoffset))
            if probe := self._printer.get_probe():
                saved_z_offset = probe.get('z_offset') if isinstance(probe, dict) else None
        elif device == "endstop":
            msg = _("Apply %s%.3f offset to Endstop?") % (sign, abs(self.zoffset))
            cfg_sections = self._printer.get_config_section_list()
            if 'stepper_z' in cfg_sections:
                sec = self._printer.get_config_section('stepper_z')
                saved_z_offset = sec.get('position_endstop') if isinstance(sec, dict) else None
            elif 'stepper_a' in cfg_sections:
                sec = self._printer.get_config_section('stepper_a')
                saved_z_offset = sec.get('position_endstop') if isinstance(sec, dict) else None
        if saved_z_offset is not None:
            msg += "\n\n" + _("Saved offset: %s") % saved_z_offset
        label.set_label(msg)
        buttons = [
            {"name": _("Apply"), "response": Gtk.ResponseType.APPLY, "style": 'dialog-default'},
            {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL, "style": 'dialog-error'}
        ]
        self._gtk.Dialog(_("Save Z"), buttons, label, self.save_confirm, device)

    def save_pending_config(self, widget):
        buttons = [{"name": _("Save"), "response": Gtk.ResponseType.OK, "style": "dialog-primary"},
                   {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL}]
        m3d.sheet(self._screen, _("Write the new Z offset to printer.cfg?"), _("Klipper restarts after saving."),
                  buttons, self._save_pending_response)

    def _save_pending_response(self, dialog, response_id):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.OK:
            self._screen.m3d_pending_save = False
            self._screen._ws.klippy.gcode_script("SAVE_CONFIG")

    def save_confirm(self, dialog, response_id, device):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.APPLY:
            if device == "probe":
                self._screen._ws.klippy.gcode_script("Z_OFFSET_APPLY_PROBE")
            elif device == "endstop":
                self._screen._ws.klippy.gcode_script("Z_OFFSET_APPLY_ENDSTOP")
            self._screen._ws.klippy.gcode_script("SAVE_CONFIG")

    def show_buttons_for_state(self):
        grid = self.buttons['button_grid']
        for child in grid.get_children():
            grid.remove(child)
        if self.state in ("printing", "paused"):
            first = self.buttons['resume'] if self.state == "paused" else self.buttons['pause']
            layout = [first, self.buttons['cancel'], self.buttons['zoffset'], self.buttons['fine_tune']]
            self.can_close = False
        else:
            layout = []
            if self.filename:
                layout.append(self.buttons['restart'])
            offset = self._printer.get_stat("gcode_move", "homing_origin")
            zoffset = float(offset[2]) if (isinstance(offset, (list, tuple)) and len(offset) > 2) else self.zoffset
            if getattr(self._screen, "m3d_pending_save", False):
                # Z offset was saved while printing: only SAVE_CONFIG is left to do
                layout.append(self.buttons['save_config'])
            elif zoffset != 0:
                if "Z_OFFSET_APPLY_ENDSTOP" in self._printer.available_commands:
                    layout.append(self.buttons['save_offset_endstop'])
                elif "Z_OFFSET_APPLY_PROBE" in self._printer.available_commands:
                    layout.append(self.buttons['save_offset_probe'])
            if self.state != "cancelling":
                layout.append(self.buttons['menu'])
                self.can_close = True
        for i, b in enumerate(layout):
            b.set_sensitive(True)
            b.set_hexpand(True)
            b.set_size_request(-1, m3d.S(self._screen, 2.9 if self._screen.height > 360 else 2.5))
            grid.attach(b, i % 2, i // 2, 1, 1)
        grid.show_all()
        self.ring.set_paused(self.state == "paused")
        self.update_objects_button()

    def update_objects_button(self):
        objects = self._printer.get_stat("exclude_object", "objects")
        objects = objects if isinstance(objects, list) else []
        excluded = self._printer.get_stat("exclude_object", "excluded_objects")
        excluded = excluded if isinstance(excluded, list) else []
        show = len(objects) > 1 and self.state in ("printing", "paused")
        self.buttons['objects'].set_visible(show)
        if show:
            self.labels['obj_count'].set_text(f"{len(objects) - len(excluded)}/{len(objects)}")

    def _check_and_update_state(self, new_state, msg=""):
        if not new_state or not isinstance(new_state, str):
            return

        # If user hit Resume and nozzle is currently reheating or toolhead moving:
        if self.is_resuming:
            if new_state == "printing":
                self.is_resuming = False
                self._pending_state = None
                self._screen.close_popup_message()
            elif new_state in ["complete", "cancelled", "cancelling", "error"]:
                self.is_resuming = False
                self._pending_state = None
                self._screen.close_popup_message()
            elif new_state == "paused":
                # Klipper is still in the middle of RESUME macro (heating nozzle or BASE_RESUME move)
                # Stay in printing state, do not revert to paused, and do not trigger any runout popup!
                return

        # Do not switch to paused if print is already complete, cancelled, cancelling, or in standby
        if self.state in ("complete", "cancelled", "cancelling", "standby") and new_state == "paused":
            return

        # If user recently clicked pause/resume/cancel, respect pending state
        if self._pending_state:
            if new_state == self._pending_state:
                self._pending_state = None
            elif (time() - self._pending_state_time) < 3.0:
                return
            else:
                self._pending_state = None

        if new_state != self.state:
            self.set_state(new_state, msg=msg)

    def update_status_display(self):
        if 'lcdmessage' not in self.labels:
            return

        ctx = self.labels['lcdmessage'].get_style_context()
        # m3d-st-* names: the theme's own ".error" class paints a red background (red on red)
        for c in ("m3d-st-paused", "m3d-st-done", "m3d-st-error"):
            ctx.remove_class(c)
        if self.state == "complete":
            ctx.add_class("m3d-st-done")
        elif self.state in ("error", "cancelled", "cancelling"):
            ctx.add_class("m3d-st-error")
        elif self.state == "paused":
            ctx.add_class("m3d-st-paused")

        if self.state == "paused":
            ctx.add_class("status-paused")
            self.labels['lcdmessage'].set_label(self.pause_reason or _("Paused"))
            self.labels['lcdmessage'].show()
        elif self.state == "printing":
            ctx.remove_class("status-paused")

            disp_msg = self._printer.get_stat("display_status", "message")
            if disp_msg:
                clean_disp = str(disp_msg).strip()
                lower_d = clean_disp.lower()
                # If M117 was from pause/filament event, return to "Printing"
                if any(k in lower_d for k in ["filament", "runout", "jam", "clog", "ready", "inserted", "paused", "pause"]):
                    self.labels['lcdmessage'].set_label("Printing")
                else:
                    self.labels['lcdmessage'].set_label(clean_disp)
            else:
                self.labels['lcdmessage'].set_label("Printing")
            self.labels['lcdmessage'].show()
        elif self.state in ["complete", "cancelled", "cancelling", "error", "standby"]:
            ctx.remove_class("status-paused")
            self.labels['lcdmessage'].set_label(self.state.capitalize())
            self.labels['lcdmessage'].show()

    def process_update(self, action, data):
        if action == "notify_gcode_response":
            if isinstance(data, str):
                if "action:cancel" in data:
                    self.set_state("cancelled")
                elif "action:paused" in data:
                    if not self.is_resuming:
                        self._check_and_update_state("paused")
                elif "action:resumed" in data:
                    self.pause_reason = ""
                    self.is_manual_pause = False
                    self.is_resuming = False
                    self.filament_warning_active = False
                    self._screen.close_popup_message()
                    self._check_and_update_state("printing")

                # Detect filament runout / jam / pause messages in gcode responses
                clean_data = data.strip()
                if clean_data.startswith(("//", "!!", "echo:")):
                    msg_body = clean_data.split(":", 1)[-1].strip() if ":" in clean_data else clean_data.lstrip("/! ").strip()
                    lower_msg = msg_body.lower()
                    if any(k in lower_msg for k in ["filament", "runout", "jam", "clog"]):
                        # Only handle filament popups/warnings if printer is actually in PAUSED state
                        if self.state != "paused" or self.is_resuming:
                            return
                        if any(k in lower_msg for k in ["inserted", "ready"]):
                            if self.filament_warning_active:
                                self.filament_warning_active = False
                                self._screen.close_popup_message()
                                self._screen.show_popup_message(msg_body, level=1)
                        else:
                            self.is_manual_pause = False
                            self.filament_warning_active = True
                        self.pause_reason = msg_body
                        self.update_status_display()
            return
        elif action == "notify_metadata_update" and isinstance(data, dict) and data.get('filename') == self.filename:
            self.get_file_metadata(response=True)
            return
        elif action == "notify_status_update" and isinstance(data, dict):
            # 1. Update state from print_stats immediately
            if "print_stats" in data:
                ps = data["print_stats"]
                if "state" in ps and isinstance(ps["state"], str):
                    self._check_and_update_state(ps["state"], msg=str(ps.get("message") or ""))
                if "message" in ps and ps["message"]:
                    msg_str = str(ps["message"]).strip()
                    lower_m = msg_str.lower()
                    if any(k in lower_m for k in ["filament", "runout", "jam", "clog"]):
                        # Only handle filament popups/warnings if printer is actually in PAUSED state
                        if self.state == "paused" and not self.is_resuming:
                            if any(k in lower_m for k in ["inserted", "ready"]):
                                if self.filament_warning_active:
                                    self.filament_warning_active = False
                                    self._screen.close_popup_message()
                                    self._screen.show_popup_message(msg_str, level=1)
                            else:
                                self.is_manual_pause = False
                                self.filament_warning_active = True
                            self.pause_reason = msg_str
                            self.update_status_display()

            # 2. Update M117 display messages immediately
            if "display_status" in data and "message" in data["display_status"]:
                disp_msg = data["display_status"]["message"]
                if disp_msg:
                    clean_disp = str(disp_msg).strip()
                    lower_d = clean_disp.lower()
                    if any(k in lower_d for k in ["filament", "runout", "jam", "clog"]):
                        # Only handle filament popups/warnings if printer is actually in PAUSED state
                        if self.state == "paused" and not self.is_resuming:
                            if not any(k in lower_d for k in ["inserted", "ready"]):
                                self.is_manual_pause = False
                                self.pause_reason = clean_disp
                                self.filament_warning_active = True
                            else:
                                # Filament resolved! Dismiss warning popup and show info popup
                                if self.filament_warning_active:
                                    self.filament_warning_active = False
                                    self._screen.close_popup_message()
                                    self._screen.show_popup_message(clean_disp, level=1)
                                self.pause_reason = clean_disp
                self.update_status_display()

    def format_short_time(self, seconds):
        if seconds is None or seconds < 1:
            return "--:--"
        hours = int(seconds // 3600)
        minutes = int(round((seconds % 3600) / 60))
        if minutes >= 60:
            hours += 1
            minutes = 0
        if hours > 0:
            return f"{hours}h {minutes}m"
        else:
            return f"{minutes}m"

    def estimate_time(self, progress, print_duration, file_time, filament_time, slicer_time, last_time):
        estimate_above = 0.3
        slicer_time /= sqrt(self.speed_factor) if self.speed_factor > 0 else 1.0
        if progress <= estimate_above:
            return last_time or slicer_time or filament_time or file_time
        objects = self._printer.get_stat("exclude_object", "objects")
        objects = objects if isinstance(objects, list) else []
        excluded_objects = self._printer.get_stat("exclude_object", "excluded_objects")
        excluded_objects = excluded_objects if isinstance(excluded_objects, list) else []
        exclude_compensation = 3 * (len(excluded_objects) / len(objects)) if len(objects) > 0 else 0
        weight_last = 4.0 - exclude_compensation if print_duration < last_time else 0
        weight_slicer = 1.0 + estimate_above - progress - exclude_compensation if print_duration < slicer_time else 0
        weight_filament = min(progress - estimate_above, 0.33) if print_duration < filament_time else 0
        weight_file = progress - estimate_above
        total_weight = weight_last + weight_slicer + weight_filament + weight_file
        if total_weight == 0:
            return 0
        return (
            (
                last_time * weight_last
                + slicer_time * weight_slicer
                + filament_time * weight_filament
                + file_time * weight_file
            )
            / total_weight
        )

    def update_time_left(self):
        progress = (
            max(self._printer.get_stat('virtual_sdcard', 'file_position') - self.file_metadata['gcode_start_byte'], 0)
            / (self.file_metadata['gcode_end_byte'] - self.file_metadata['gcode_start_byte'])
        ) if ("gcode_start_byte" in self.file_metadata and "gcode_end_byte" in self.file_metadata) else self._printer.get_stat('virtual_sdcard', 'progress')

        if not isinstance(progress, (int, float)):
            progress = 0.0

        last_time = self.file_metadata.get('last_time', 0)
        slicer_time = self.file_metadata.get('estimated_time', 0)
        print_duration = float(self._printer.get_stat('print_stats', 'print_duration') or 0)
        if print_duration < 1:
            if last_time:
                print_duration = last_time * progress
            elif slicer_time:
                print_duration = slicer_time * progress
            else:
                print_duration = float(self._printer.get_stat('print_stats', 'total_duration') or 0)

        fila_used = float(self._printer.get_stat('print_stats', 'filament_used') or 0)
        filament_total = self.file_metadata.get('filament_total', 0)
        if filament_total and filament_total >= fila_used > 0:
            filament_time = (print_duration / (fila_used / filament_total))
        else:
            filament_time = 0

        if progress > 0:
            file_time = (print_duration / progress)
        else:
            file_time = 0

        estimated = self.estimate_time(
            progress, print_duration, file_time, filament_time, slicer_time, last_time
        )
        if estimated > 1:
            progress = min(max(print_duration / estimated, 0), 1)
            time_left_seconds = max(0, estimated - print_duration)
            time_left_str = self.format_short_time(time_left_seconds)
        else:
            time_left_seconds = 0
            time_left_str = "--:--"

        self.update_progress(progress)

        # Layer numbers calculation
        info = self._printer.get_stat("print_stats", "info")
        info = info if isinstance(info, dict) else {}
        current_layer = info.get("current_layer") or self._printer.get_stat("print_stats", "layer") or 0
        total_layers = info.get("total_layer") or self._printer.get_stat("print_stats", "total_layers") or 0
        
        gcode_pos = self._printer.get_stat("gcode_move", "gcode_position") or self._printer.get_stat("toolhead", "position")
        if isinstance(gcode_pos, (list, tuple)) and len(gcode_pos) > 2:
            self.pos_z = float(gcode_pos[2])

        # If printer is preparing/homing/probing (duration < 1s or progress == 0), force layer 0
        if print_duration < 1 or progress <= 0.0001:
            current_layer = 0
        elif not current_layer and self.pos_z > 0 and self.file_metadata:
            try:
                lh = float(self.file_metadata.get('layer_height', 0.2))
                first_lh = float(self.file_metadata.get('first_layer_height', lh))
                if lh > 0:
                    if self.pos_z <= (first_lh + (lh * 0.5)):
                        current_layer = 1
                    else:
                        current_layer = max(1, int(round((self.pos_z - first_lh) / lh)) + 1)
            except Exception:
                pass

        if not total_layers and self.file_metadata:
            try:
                oh = float(self.file_metadata.get('object_height', 0))
                lh = float(self.file_metadata.get('layer_height', 0.2))
                first_lh = float(self.file_metadata.get('first_layer_height', lh))
                if oh > 0 and lh > 0:
                    total_layers = max(1, int(round((oh - first_lh) / lh)) + 1)
            except Exception:
                pass

        if self.state == "complete":
            self.labels['when'].set_label(_("Finished"))
            self.labels['details_info'].set_label("")
        elif time_left_str == "--:--":
            self.labels['when'].set_label(_("Estimating…"))
            self.labels['details_info'].set_label("")
        else:
            self.labels['when'].set_label(f"{time_left_str} {_('left')}")
            done = datetime.now() + timedelta(seconds=time_left_seconds)
            fmt = "%H:%M" if self._config.get_main_config().getboolean("24htime", True) else "%I:%M %p"
            self.labels['details_info'].set_label(f"{_('Done at')} {done.strftime(fmt)}")
        if total_layers:
            self.labels['layer'].set_label(f"{_('Layer')} {current_layer} {_('of')} {total_layers}")
        else:
            self.labels['layer'].set_label("")

    def update_progress(self, progress: float):
        self.progress = progress
        self.labels['progress_text'].set_label(f"{trunc(progress * 100)}%")
        self.ring.set_fraction(progress)

    def periodic_update(self):
        # 1. Filename & Metadata sync from printer
        filename = self._printer.get_stat("print_stats", "filename")
        if isinstance(filename, str) and filename and filename != self.filename:
            self.update_filename(filename)
        elif self.filename and not self.file_metadata:
            self.get_file_metadata()

        # 2. Stats: nozzle, bed, fan, speed, flow, Z offset
        current_ext = self.current_extruder if isinstance(self.current_extruder, str) and self.current_extruder else "extruder"

        def num(v):
            return float(v) if isinstance(v, (int, float)) else 0.0

        for dev, key in ((current_ext, "noz"), ("heater_bed", "bed")):
            if dev in self._printer.get_temp_devices():
                self.labels[f"{key}_v"].set_label(f"{num(self._printer.get_stat(dev, 'temperature')):.0f}\u00b0")
                tgt = num(self._printer.get_stat(dev, "target"))
                self.labels[f"{key}_u"].set_label(f"/ {tgt:.0f}\u00b0" if tgt else _("off"))
        fan = self._printer.get_fan_speed("fan") if "fan" in self._printer.get_config_section_list() else None
        self.labels['fan_v'].set_label(f"{num(fan) * 100:.0f}%" if fan is not None else "--")

        homing = self._printer.get_stat("gcode_move", "homing_origin")
        if isinstance(homing, (list, tuple)) and len(homing) > 2:
            self.zoffset = float(homing[2])
            self.labels['z_v'].set_label(m3d.fmt_offset(self.zoffset))
            self.labels['z_u'].set_label("mm")

        speed_factor = self._printer.get_stat("gcode_move", "speed_factor")
        if isinstance(speed_factor, (int, float)):
            self.speed_factor = float(speed_factor)
            self.speed = round(self.speed_factor * 100)
        self.vel = num(self._printer.get_stat("motion_report", "live_velocity"))
        self.labels['spd_k'].set_label(f"{_('Speed')} {self.speed}%")
        self.labels['spd_v'].set_label(f"{self.vel:.0f}")
        self.labels['spd_u'].set_label(self.mms)
        flow = num(self._printer.get_stat("gcode_move", "extrude_factor")) or 1.0
        e_vel = max(0.0, num(self._printer.get_stat("motion_report", "live_extruder_velocity")))
        ext_cfg = self._printer.get_config_section(current_ext) or {}
        try:
            fil_d = float(ext_cfg.get("filament_diameter", 1.75))
        except (TypeError, ValueError):
            fil_d = 1.75
        self.labels['flow_k'].set_label(f"{_('Flow')} {flow * 100:.0f}%")
        self.labels['flow_v'].set_label(f"{e_vel * pi * (fil_d / 2) ** 2:.1f}")
        self.labels['flow_u'].set_label("mm\u00b3/s")
        self.update_speed_button()
        self.update_objects_button()

        # Update numpad_temp if numpad is open
        if self.numpad_visible and self.active_heater and "numpad_temp" in self.labels:
            actual = self._printer.get_stat(self.active_heater, "temperature")
            target = self._printer.get_stat(self.active_heater, "target")
            actual = float(actual) if isinstance(actual, (int, float)) else 0.0
            target = float(target) if isinstance(target, (int, float)) else 0.0
            if target > 0:
                self.labels["numpad_temp"].set_label(f"{actual:.0f} / {target:.0f} \u00b0C")
            else:
                self.labels["numpad_temp"].set_label(f"{actual:.0f} \u00b0C")

        # 5. Update State & Status Display
        klipper_state = self._printer.get_stat("print_stats", "state")
        if isinstance(klipper_state, str) and klipper_state:
            klipper_msg = str(self._printer.get_stat("print_stats", "message") or "")
            self._check_and_update_state(klipper_state, msg=klipper_msg)

        # Check nozzle reheating status during resume
        if self.is_resuming:
            if (time() - getattr(self, "_resume_start_time", 0)) > 180:
                logging.warning("Resume safety timeout reached, resetting is_resuming")
                self.is_resuming = False
                self._screen.close_popup_message()
            else:
                current_ext = self.current_extruder if isinstance(self.current_extruder, str) and self.current_extruder else "extruder"
                actual = self._printer.get_stat(current_ext, "temperature")
                target = self._printer.get_stat(current_ext, "target")
                actual = float(actual) if isinstance(actual, (int, float)) else 0.0
                target = float(target) if isinstance(target, (int, float)) else 0.0
                if target > 0 and actual >= (target - 2):
                    # Target temperature reached: close heating popup cleanly,
                    # but keep is_resuming = True while Klipper finishes BASE_RESUME
                    self._screen.close_popup_message()
                elif self._screen.popup_message is not None and target > 0:
                    child = self._screen.popup_message.get_child()
                    if isinstance(child, Gtk.Button):
                        child.set_label(f"Heating nozzle ({actual:.0f}/{target:.0f} °C)...")

        self.update_status_display()

        # 6. Update Time Left & Layer
        self.update_time_left()
        return True

    def activate(self):
        filename = self._printer.get_stat("print_stats", "filename")
        if isinstance(filename, str) and filename and filename != self.filename:
            self.update_filename(filename)
        elif self.filename and not self.file_metadata:
            self.get_file_metadata()

        # Make3D: no scrolling filename (it is cut with "…"), so no 0.5 s redraw timer
        if self.update_timeout is None:
            self.update_timeout = GLib.timeout_add_seconds(1, self.periodic_update)
            self.periodic_update()

    def deactivate(self):
        if self.animation_timeout is not None:
            GLib.source_remove(self.animation_timeout)
            self.animation_timeout = None
        if self.update_timeout is not None:
            GLib.source_remove(self.update_timeout)
            self.update_timeout = None

    def new_print(self):
        self._screen.screensaver.close()
        self._screen.close_popup_message()
        self.is_manual_pause = False
        self.is_resuming = False
        self.filament_warning_active = False
        self.pause_reason = ""
        if "virtual_sdcard" in self._printer.data:
            self._printer.data["virtual_sdcard"]["progress"] = 0
        self.update_progress(0.0)
        self.set_state("printing")

    def enable_button(self, *args):
        for arg in args:
            if arg in self.buttons:
                self.buttons[arg].set_sensitive(True)

    def disable_button(self, *args):
        for arg in args:
            if arg in self.buttons:
                self.buttons[arg].set_sensitive(False)

    def set_state(self, state, msg=""):
        prev_state = self.state
        if state == "printing":
            self._screen.set_panel_title(_("Printing") if self._printer.extrudercount > 0 else _("Working"))
            if prev_state == "paused":
                self.pause_reason = ""
                self.is_manual_pause = False
                self.filament_warning_active = False
                self._screen.close_popup_message()
        elif state == "complete":
            self.update_progress(1)
            self._screen.set_panel_title(_("Complete"))
            self.pause_reason = ""
            self.is_manual_pause = False
            self.is_resuming = False
            self.filament_warning_active = False
            self._screen.close_popup_message()
            self._add_timeout(self._config.get_main_config().getint("job_complete_timeout", 0))
        elif state == "error":
            self._screen.set_panel_title(_("Error"))
            self._screen.show_popup_message(msg or _("Print Error"))
            self._add_timeout(self._config.get_main_config().getint("job_error_timeout", 0))
        elif state == "cancelling":
            self._screen.set_panel_title(_("Cancelling"))
            self.pause_reason = ""
            self.is_manual_pause = False
            self.is_resuming = False
            self.filament_warning_active = False
            self._screen.close_popup_message()
        elif state == "cancelled" or (state == "standby" and self.state == "cancelled"):
            self._screen.set_panel_title(_("Cancelled"))
            self.pause_reason = ""
            self.is_manual_pause = False
            self.is_resuming = False
            self.filament_warning_active = False
            self._screen.close_popup_message()
            self._add_timeout(self._config.get_main_config().getint("job_cancelled_timeout", 0))
        elif state == "paused":
            self._screen.set_panel_title(_("Paused"))
            if prev_state in ("complete", "cancelled", "cancelling", "standby"):
                return
            if not self.is_manual_pause and not self.is_resuming:
                reason = msg or self._printer.get_stat("display_status", "message") or self._printer.get_stat("print_stats", "message") or self.pause_reason
                if reason:
                    clean_r = str(reason).strip()
                    lower_r = clean_r.lower()
                    if any(k in lower_r for k in ["filament", "runout", "jam", "clog", "error"]):
                        self.pause_reason = clean_r
                        self.filament_warning_active = True
                        if prev_state != "paused":
                            clean_popup = clean_r if clean_r.lower().startswith("paused") else f"Paused: {clean_r}"
                            self._screen.show_popup_message(clean_popup, level=2)
                            # Keep warning on screen until resolved - do not autoclose
                            if self._screen.popup_timeout is not None:
                                GLib.source_remove(self._screen.popup_timeout)
                                self._screen.popup_timeout = None
        elif state == "standby":
            self._screen.set_panel_title(_("Standby"))
            self.pause_reason = ""
            self.is_manual_pause = False
            self.is_resuming = False
            self.filament_warning_active = False
            self._screen.close_popup_message()
        self.state = state
        self.show_buttons_for_state()
        self.update_status_display()

    def _add_timeout(self, timeout):
        self._screen.screensaver.close()
        if timeout != 0:
            GLib.timeout_add_seconds(timeout, self.close_panel)

    def close_panel(self, widget=None):
        if self.can_close:
            self._screen.state_ready(wait=False)

    def cancel(self, widget):
        self._screen.close_popup_message()
        buttons = [
            {"name": _("Cancel Print"), "response": Gtk.ResponseType.OK, "style": 'dialog-error'},
            {"name": _("Go Back"), "response": Gtk.ResponseType.CANCEL, "style": 'dialog-info'}
        ]
        objects = self._printer.get_stat("exclude_object", "objects")
        objects = objects if isinstance(objects, list) else []
        if len(objects) > 1:
            buttons.insert(0, {"name": _("Exclude Object"), "response": Gtk.ResponseType.APPLY})
        label = Gtk.Label(hexpand=True, vexpand=True, wrap=True)
        label.set_markup(_("Are you sure you wish to cancel this print?"))
        self._gtk.Dialog(_("Cancel"), buttons, label, self.cancel_confirm)

    def cancel_confirm(self, dialog, response_id):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.APPLY:
            self.menu_item_clicked(None, {"panel": "exclude"})
            return
        if response_id == Gtk.ResponseType.CANCEL:
            self.enable_button("pause", "cancel")
            return
        logging.debug("Canceling print")
        self.is_resuming = False
        self.filament_warning_active = False
        self.pause_reason = ""
        self._screen.close_popup_message()
        self._pending_state = "cancelling"
        self._pending_state_time = time()
        self.set_state("cancelling")
        self.disable_button("pause", "resume", "cancel")
        self._screen._ws.klippy.print_cancel()

    def pause(self, widget):
        logging.info("Sending PAUSE macro (manual pause)")
        self.is_manual_pause = True
        self.is_resuming = False
        self.filament_warning_active = False
        self._screen.close_popup_message()
        self._pending_state = "paused"
        self._pending_state_time = time()
        self.pause_reason = ""
        self.set_state("paused", msg="")
        self._screen._ws.klippy.gcode_script("PAUSE")

    def resume(self, widget):
        logging.info("Sending RESUME macro")
        self.is_manual_pause = False
        self.filament_warning_active = False
        self.is_resuming = True
        self._resume_start_time = time()
        self._screen.close_popup_message()
        self._pending_state = "printing"
        self._pending_state_time = time()
        self.pause_reason = ""
        self.set_state("printing")

        # Show heating popup if nozzle needs reheating
        current_ext = self.current_extruder if isinstance(self.current_extruder, str) and self.current_extruder else "extruder"
        actual = self._printer.get_stat(current_ext, "temperature")
        target = self._printer.get_stat(current_ext, "target")
        actual = float(actual) if isinstance(actual, (int, float)) else 0.0
        target = float(target) if isinstance(target, (int, float)) else 0.0
        if (target > 0 and actual < (target - 3)) or actual < 180:
            msg_text = f"Heating nozzle ({actual:.0f}/{target:.0f} °C)..." if target > 0 else "Heating nozzle to print temperature..."
            self._screen.show_popup_message(msg_text, level=1)
            if self._screen.popup_timeout is not None:
                GLib.source_remove(self._screen.popup_timeout)
                self._screen.popup_timeout = None

        self._screen._ws.klippy.gcode_script("RESUME")

    def restart(self, widget):
        if self.filename:
            self.disable_button("restart")
            if self.state == "error":
                self._screen._ws.klippy.gcode_script("SDCARD_RESET_FILE")
            self._screen._ws.klippy.print_start(self.filename)
            self.new_print()

    def show_file_thumbnail(self):
        size = max(64, int(self.ring.get_size_request()[0] * .8))
        self.ring.set_thumb(self.get_file_image(self.filename, size, size) if self.filename else None)

    def update_filename(self, filename):
        if not filename or filename == self.filename:
            return

        self.filename = filename
        logging.debug(f"Updating filename to {filename}")
        self.labels["file"].set_label(os.path.splitext(self.filename)[0])
        self.filename_label = {
            "complete": self.labels['file'].get_label(),
            "current": self.labels['file'].get_label(),
        }
        self.get_file_metadata()

    def animate_label(self):
        if ellipsized := self.labels['file'].get_layout().is_ellipsized():
            self.filename_label['current'] = self.filename_label['current'][1:]
            self.labels['file'].set_label(self.filename_label['current'] + " " * 6)
        else:
            self.filename_label['current'] = self.filename_label['complete']
            self.labels['file'].set_label(self.filename_label['complete'])
        return True

    def get_file_metadata(self, response=False):
        if self._files.file_metadata_exists(self.filename):
            self._update_file_metadata()
        elif not response:
            logging.debug("Cannot find file metadata. Listening for updated metadata")
            self._files.request_metadata(self.filename)
        else:
            logging.debug("Cannot load file metadata")
        self.show_file_thumbnail()

    def _update_file_metadata(self):
        self.file_metadata = self._files.get_file_info(self.filename)
        logging.info(f"Update Metadata. File: {self.filename} Size: {self.file_metadata.get('size', 0)}")
        if "object_height" in self.file_metadata:
            self.oheight = float(self.file_metadata['object_height'])
