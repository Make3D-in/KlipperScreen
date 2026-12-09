import logging

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402


class Panel(ScreenPanel):
    widgets = {}
    distances = ['.01', '.05', '.1', '.5', '1', '5']
    distance = distances[-2]

    def __init__(self, screen, title):
        title = title or _("Z Calibrate")
        super().__init__(screen, title)
        self.initialize_mesh_params()
        self.initialize_probe_params()
        self.setup_ui()

    def initialize_mesh_params(self):
        self.mesh_min = []
        self.mesh_max = []
        self.mesh_radius = None
        self.mesh_origin = [0, 0]
        self.zero_ref = []
        if "BED_MESH_CALIBRATE" not in self._printer.available_commands:
            return
        mesh = self._printer.get_config_section("bed_mesh")
        if 'mesh_radius' in mesh:
            self.mesh_radius = float(mesh['mesh_radius'])
            if 'mesh_origin' in mesh:
                self.mesh_origin = self._csv_to_array(mesh['mesh_origin'])
        elif 'mesh_min' in mesh and 'mesh_max' in mesh:
            self.mesh_min = self._csv_to_array(mesh['mesh_min'])
            self.mesh_max = self._csv_to_array(mesh['mesh_max'])
        elif 'min_x' in mesh and 'min_y' in mesh and 'max_x' in mesh and 'max_y' in mesh:
            self.mesh_min = [float(mesh['min_x']), float(mesh['min_y'])]
            self.mesh_max = [float(mesh['max_x']), float(mesh['max_y'])]
        if 'zero_reference_position' in self._printer.get_config_section("bed_mesh"):
            self.zero_ref = self._csv_to_array(mesh['zero_reference_position'])

    def initialize_probe_params(self):
        self.z_hop_speed = 15.0
        self.z_hop = 5.0
        self.probe = self._printer.get_probe()
        if self.probe:
            self.x_offset = float(self.probe.get('x_offset', 0.0))
            self.y_offset = float(self.probe.get('y_offset', 0.0))
            self.z_offset = float(self.probe['z_offset'])
            if "sample_retract_dist" in self.probe:
                self.z_hop = float(self.probe['sample_retract_dist'])
            if "speed" in self.probe:
                self.z_hop_speed = float(self.probe['speed'])
        else:
            self.x_offset = 0.0
            self.y_offset = 0.0
            self.z_offset = 0.0
        logging.info(f"Offset X:{self.x_offset} Y:{self.y_offset} Z:{self.z_offset}")

    def setup_ui(self):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        portrait = sc.vertical_mode
        self.commands = self.set_commands()
        self.command = self.commands[0] if self.commands else None

        root = m3d.box(True, S(.5), "m3d-zo", "m3d-zc")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # ---- method + start
        top = m3d.box(False, S(.5))
        self.method_btn = m3d.button(sc, "z-calibrate", self.command or _("No calibration available"),
                                     "m3d-zc-method", icon_size=1.2, callback=self.choose_method)
        self.method_btn.get_child().set_halign(Gtk.Align.START)
        self.method_btn.m3d_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.method_btn.set_hexpand(True)
        self.buttons = {}
        self.buttons['start'] = m3d.button(sc, "play", _("Start"), "primary", icon_size=1.1, color="#ffffff",
                                           callback=self.start_calibration)
        self.buttons['start'].set_size_request(S(6.5), S(2.5))
        self.method_btn.set_size_request(1, S(2.5))
        top.pack_start(self.method_btn, True, True, 0)
        top.pack_start(self.buttons['start'], False, False, 0)
        root.pack_start(top, False, False, 0)

        # ---- Lower | position | Raise
        self.buttons['zneg'] = self._zbtn("z-closer", _("Lower"), _("closer to bed"), "-")
        self.buttons['zpos'] = self._zbtn("z-farther", _("Raise"), _("away from bed"), "+")
        view = m3d.box(True, S(.2), "m3d-zo-view")
        view.set_hexpand(True)
        inner = m3d.box(True, S(.15))
        inner.set_valign(Gtk.Align.CENTER)
        inner.set_vexpand(True)
        inner.pack_start(m3d.label(_("Nozzle height"), "m3d-zo-saved"), False, False, 0)
        numrow = m3d.box(False, S(.25))
        numrow.set_halign(Gtk.Align.CENTER)
        self.widgets['zposition'] = m3d.label("?", "m3d-zo-num")
        numrow.pack_start(self.widgets['zposition'], False, False, 0)
        unit = m3d.label("mm", "m3d-zo-unit")
        unit.set_valign(Gtk.Align.END)
        unit.set_margin_bottom(S(.45))
        numrow.pack_start(unit, False, False, 0)
        inner.pack_start(numrow, False, False, 0)
        self.widgets['zoffset'] = m3d.label("?", "m3d-zc-val")
        if self.probe:
            offs = m3d.box(False, S(1.4))
            offs.set_halign(Gtk.Align.CENTER)
            for name, val in ((_("Saved offset"), m3d.label(f"{self.z_offset:.3f}", "m3d-zc-val")),
                              (_("New offset"), self.widgets['zoffset'])):
                col = m3d.box(True, 0)
                col.pack_start(m3d.label(name, "m3d-zo-saved"), False, False, 0)
                col.pack_start(val, False, False, 0)
                offs.pack_start(col, False, False, 0)
            inner.pack_start(offs, False, False, 0)
        view.pack_start(inner, True, True, 0)
        self.hint = m3d.label("", "m3d-zc-hint")
        self.hint.set_line_wrap(True)
        self.hint.set_justify(Gtk.Justification.CENTER)
        view.pack_start(self.hint, False, False, 0)

        if portrait:
            main = m3d.box(True, S(.5))
            main.pack_start(view, True, True, 0)
            row = m3d.box(False, S(.5), homogeneous=True)
            row.pack_start(self.buttons['zneg'], True, True, 0)
            row.pack_start(self.buttons['zpos'], True, True, 0)
            row.set_size_request(-1, S(6))
            main.pack_start(row, False, False, 0)
        else:
            main = Gtk.Grid(column_spacing=S(.5))
            main.set_vexpand(True)
            for w in (self.buttons['zneg'], self.buttons['zpos']):
                w.set_size_request(int(sc.width * .24), -1)
            main.attach(self.buttons['zneg'], 0, 0, 1, 1)
            main.attach(view, 1, 0, 1, 1)
            main.attach(self.buttons['zpos'], 2, 0, 1, 1)
        root.pack_start(main, True, True, 0)

        # ---- step + abort / accept
        foot = m3d.box(portrait, S(.5))
        seg = m3d.box(False, S(.2), "m3d-seg", homogeneous=True)
        seg.set_hexpand(True)
        for d in self.distances:
            b = m3d.button(sc, None, d, "m3d-segbtn", callback=self.change_distance, args=(d,))
            self.widgets[d] = b
            seg.pack_start(b, True, True, 0)
        foot.pack_start(seg, True, True, 0)
        acts = m3d.box(False, S(.4), homogeneous=portrait)
        self.buttons['cancel'] = m3d.button(sc, "cancel", _("Abort"), "m3d-zc-abort", icon_size=1.0,
                                            callback=self.abort)
        self.buttons['complete'] = m3d.button(sc, "complete", _("Accept"), "primary", icon_size=1.1,
                                              callback=self.accept)
        for b in (self.buttons['cancel'], self.buttons['complete']):
            b.set_size_request(S(5.6), S(2.6))
            acts.pack_start(b, True, True, 0)
        foot.pack_start(acts, False, False, 0)
        root.pack_start(foot, False, False, 0)

        self.content.add(root)
        self.change_distance(None, self.distance)

    def _zbtn(self, icon, title, sub, direction):
        sc = self._screen
        b = Gtk.Button(can_focus=False)
        m3d.cls(b, "m3d-btn", "m3d-zo-btn")
        inner = m3d.box(True, m3d.S(sc, .3))
        inner.set_valign(Gtk.Align.CENTER)
        inner.pack_start(m3d.image(sc, icon, m3d.S(sc, 2.9)), False, False, 0)
        inner.pack_start(m3d.label(title, "m3d-b"), False, False, 0)
        inner.pack_start(m3d.label(sub, "m3d-small"), False, False, 0)
        b.add(inner)
        b.set_vexpand(True)
        b.connect("clicked", self.move, direction)
        b.connect("clicked", sc.screensaver.reset_timeout)
        return b

    def choose_method(self, widget):
        if len(self.commands) < 2:
            return
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        lst = m3d.box(True, S(.4))
        lst.set_valign(Gtk.Align.CENTER)
        lst.set_vexpand(True)
        for cmd in self.commands:
            b = m3d.button(sc, None, cmd, "m3d-mode-btn", "selected" if cmd == self.command else None)
            b.set_size_request(-1, S(2.8))
            b.connect("clicked", self.set_method, cmd)
            lst.pack_start(b, False, False, 0)
        buttons = [{"name": _("Close"), "response": Gtk.ResponseType.CANCEL}]
        self._method_dialog = m3d.sheet(sc, _("Calibration method"), lst, buttons,
                                        lambda d, r: self._gtk.remove_dialog(d))

    def set_method(self, widget, cmd):
        self.command = cmd
        m3d.set_button_text(self.method_btn, cmd)
        if getattr(self, "_method_dialog", None):
            self._gtk.remove_dialog(self._method_dialog)
            self._method_dialog = None

    def abort(self, widget):
        self._screen._confirm_send_action(widget, _("Are you sure you want to stop the calibration?"),
                                          "printer.gcode.script", {"script": "ABORT"})

    def set_commands(self):
        commands = []
        available = self._printer.available_commands
        if "PROBE_CALIBRATE" in available:
            commands.append("PROBE_CALIBRATE")
        if "Z_ENDSTOP_CALIBRATE" in available:
            commands.append("Z_ENDSTOP_CALIBRATE")
        if "BED_MESH_CALIBRATE" in available:
            commands.append("BED_MESH_CALIBRATE METHOD=manual")
        if "DELTA_CALIBRATE" in available:
            commands.append("DELTA_CALIBRATE")
            commands.append("DELTA_CALIBRATE METHOD=manual")
        if "AXIS_TWIST_COMPENSATION_CALIBRATE" in available:
            commands.append("AXIS_TWIST_COMPENSATION_CALIBRATE")

        # Custom commands
        if self.ks_printer_cfg is not None:
            if custom_config := self.ks_printer_cfg.get("zcalibrate_custom_commands", None):
                commands.extend(str(i.strip()) for i in custom_config.split(','))

        logging.info(f"Available commands for calibration: {commands}")
        return commands

    @staticmethod
    def _csv_to_array(string):
        return [float(i.strip()) for i in string.split(',')]

    def start_calibration(self, widget):
        command = self.command
        if not command:
            self._screen.show_popup_message(_("No calibration method available"))
            return

        self.buttons['start'].set_sensitive(False)
        self.method_btn.set_sensitive(False)

        self._screen._ws.klippy.gcode_script("SET_GCODE_OFFSET Z=0")
        if self._printer.config_section_exists("bed_mesh"):
            self._screen._ws.klippy.gcode_script("BED_MESH_CLEAR")
        if self._printer.get_stat("toolhead", "homed_axes") != "xyz":
            self._screen._ws.klippy.gcode_script("G28")
        self._move_to_position(*self._get_calibration_location())
        self._screen._ws.klippy.gcode_script(command)

    def _move_to_position(self, x, y):
        if not x or not y:
            self._screen.show_popup_message(_("Error: Couldn't get a position to probe"))
            return
        logging.info(f"Lifting Z: {self.z_hop}mm {self.z_hop_speed}mm/s")
        self._screen._ws.klippy.gcode_script(f"G91\nG0 Z{self.z_hop} F{self.z_hop_speed * 60}")
        logging.info(f"Moving to X:{x} Y:{y}")
        self._screen._ws.klippy.gcode_script(f'G90\nG0 X{x} Y{y} F3000')

    def _get_calibration_location(self):
        if self.ks_printer_cfg is not None:
            x = self.ks_printer_cfg.getfloat("calibrate_x_position", None)
            y = self.ks_printer_cfg.getfloat("calibrate_y_position", None)
            if x and y:
                logging.debug(f"Using KS configured position: {x}, {y}")
                return x, y

        if self.zero_ref:
            logging.debug(f"Using zero reference position: {self.zero_ref}")
            return self.zero_ref[0] - self.x_offset, self.zero_ref[1] - self.y_offset

        if ("safe_z_home" in self._printer.get_config_section_list() and
                "Z_ENDSTOP_CALIBRATE" not in self._printer.available_commands):
            return self._get_safe_z()
        if self.mesh_radius or "delta" in self._printer.get_config_section("printer")['kinematics']:
            logging.info(f"Round bed calibrating at {self.mesh_origin}")
            return self.mesh_origin[0] - self.x_offset, self.mesh_origin[1] - self.y_offset

        x, y = self._calculate_position()
        return x, y

    def _get_safe_z(self):
        safe_z = self._printer.get_config_section("safe_z_home")
        safe_z_xy = self._csv_to_array(safe_z['home_xy_position'])
        logging.debug(f"Using safe_z {safe_z_xy[0]}, {safe_z_xy[1]}")
        if 'z_hop' in safe_z:
            self.z_hop = float(safe_z['z_hop'])
        if 'z_hop_speed' in safe_z:
            self.z_hop_speed = float(safe_z['z_hop_speed'])
        return safe_z_xy[0], safe_z_xy[1]

    def _calculate_position(self):
        if self.mesh_max and self.mesh_min:
            mesh_mid_x = (self.mesh_min[0] + self.mesh_max[0]) / 2
            mesh_mid_y = (self.mesh_min[1] + self.mesh_max[1]) / 2
            logging.debug(f"Probe in the mesh center X:{mesh_mid_x} Y:{mesh_mid_y}")
            return mesh_mid_x - self.x_offset, mesh_mid_y - self.y_offset
        try:
            mid_x = float(self._printer.get_config_section("stepper_x")['position_max']) / 2
            mid_y = float(self._printer.get_config_section("stepper_y")['position_max']) / 2
        except KeyError:
            logging.error("Couldn't get max position from stepper_x and stepper_y")
            return None, None
        logging.debug(f"Probe in the center X:{mid_x} Y:{mid_y}")
        return mid_x - self.x_offset, mid_y - self.y_offset

    def activate(self):
        if self._printer.get_stat("manual_probe", "is_active"):
            self.buttons_calibrating()
        else:
            self.buttons_not_calibrating()

    def process_update(self, action, data):
        if action == "notify_status_update":
            if self._printer.get_stat("toolhead", "homed_axes") != "xyz":
                self.widgets['zposition'].set_text("?")
            elif "gcode_move" in data and "gcode_position" in data['gcode_move']:
                self.update_position(data['gcode_move']['gcode_position'])
            if "manual_probe" in data:
                if data["manual_probe"]["is_active"]:
                    self.buttons_calibrating()
                else:
                    self.buttons_not_calibrating()
        elif action == "notify_gcode_response":
            if "out of range" in data.lower():
                self._screen.show_popup_message(data)
                logging.info(data)
            elif "fail" in data.lower() and "use testz" in data.lower():
                self._screen.show_popup_message(_("Failed, adjust position first"))
                logging.info(data)
        return

    def update_position(self, position):
        self.widgets['zposition'].set_text(f"{position[2]:.3f}")
        self.widgets['zoffset'].set_text(f"{abs(position[2] - self.z_offset):.3f}")

    def change_distance(self, widget, distance):
        logging.info(f"### Distance {distance}")
        for d in self.distances:
            ctx = self.widgets[d].get_style_context()
            (ctx.add_class if d == distance else ctx.remove_class)("selected")
        self.distance = distance

    def move(self, widget, direction):
        self._screen._ws.klippy.gcode_script(f"TESTZ Z={direction}{self.distance}")

    def accept(self, widget):
        logging.info("Accepting Z position")
        self._screen._ws.klippy.gcode_script("ACCEPT")

    def buttons_calibrating(self):
        self.buttons['start'].set_sensitive(False)
        self.method_btn.set_sensitive(False)
        for key in ('zpos', 'zneg', 'complete', 'cancel'):
            self.buttons[key].set_sensitive(True)
        self.hint.set_text(_("Move the nozzle until a sheet of paper just drags, then press Accept."))

    def buttons_not_calibrating(self):
        self.buttons['start'].set_sensitive(bool(self.command))
        self.method_btn.set_sensitive(len(self.commands) > 1)
        for key in ('zpos', 'zneg', 'complete', 'cancel'):
            self.buttons[key].set_sensitive(False)
        self.hint.set_text(_("Choose a method and press Start."))
