# -*- coding: utf-8 -*-
import logging
import re

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango
from ks_includes.KlippyGcodes import KlippyGcodes
from ks_includes.screen_panel import ScreenPanel
from ks_includes.widgets.autogrid import AutoGrid
from ks_includes.KlippyGtk import find_widget


class Panel(ScreenPanel):

    def __init__(self, screen, title):
        title = title or _("Extrude")
        super().__init__(screen, title)
        self.current_extruder = self._printer.get_stat("toolhead", "extruder")
        macros = self._printer.get_config_section_list("gcode_macro ")
        self.load_filament = any("LOAD_FILAMENT" in macro.upper() for macro in macros)
        self.unload_filament = any("UNLOAD_FILAMENT" in macro.upper() for macro in macros)

        self.speeds = ['1', '2', '5', '10', '15']
        self.distances = ['5', '10', '30', '50', '100']
        if self.ks_printer_cfg is not None:
            dis = self.ks_printer_cfg.get("extrude_distances", '')
            if re.match(r'^[0-9\.,\s]+$', dis):
                dis = [str(i.strip()) for i in dis.split(',')]
                if 1 < len(dis) < 8:
                    self.distances = dis
            vel = self.ks_printer_cfg.get("extrude_speeds", '')
            if re.match(r'^[0-9\.,\s]+$', vel):
                vel = [str(i.strip()) for i in vel.split(',')]
                if 1 < len(vel) < 8:
                    self.speeds = vel
        self.distance = float(self.distances[1])
        self.speed = float(self.speeds[1])
        self.buttons = {
            'load': self._gtk.Button("extrude", _("EXTRUDE"), "color3"),
            'unload': self._gtk.Button("retract", _("RETRACT"), "color2"),
            'load_macro': self._gtk.Button("arrow-down", _("LOAD"), "color3"),
            'unload_macro': self._gtk.Button("arrow-up", _("UNLOAD"), "color2"),
            'temperature': self._gtk.Button("heat-up", _("Temperature"), "color4"),
        }
        self.buttons['load'].connect("clicked", self.check_min_temp, "extrude", "")
        self.buttons['unload'].connect("clicked", self.check_min_temp, "extrude", "-")
        self.buttons['load_macro'].connect("clicked", self.check_min_temp, "load_unload", "+")
        self.buttons['unload_macro'].connect("clicked", self.check_min_temp, "load_unload", "-")
        self.buttons['temperature'].connect("clicked", self.menu_item_clicked, {"panel": "temperature"})

        # Left Column: Steps and Speed
        left_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        left_vbox.set_hexpand(True)
        left_vbox.set_vexpand(True)

        self.labels = {}

        # SizeGroup to align Distance (mm): and Speed (mm/s): labels perfectly
        label_size_group = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        # Distance step row
        dist_label = Gtk.Label(label="Distance (mm):")
        dist_label.set_halign(Gtk.Align.START)
        label_size_group.add_widget(dist_label)

        distgrid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, column_spacing=5)
        for j, i in enumerate(self.distances):
            val = float(i)
            self.labels[f"dist{val}"] = self._gtk.Button(label=i)
            self.labels[f"dist{val}"].connect("clicked", self.change_distance, val)
            ctx = self.labels[f"dist{val}"].get_style_context()
            if val == self.distance:
                ctx.add_class("active")
            distgrid.attach(self.labels[f"dist{val}"], j, 0, 1, 1)
        dist_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        dist_row.set_hexpand(True)
        dist_row.set_vexpand(True)
        dist_row.pack_start(dist_label, False, False, 0)
        dist_row.pack_start(distgrid, True, True, 0)
        left_vbox.pack_start(dist_row, True, True, 0)

        # Speed step row
        speed_label = Gtk.Label(label="Speed (mm/s):")
        speed_label.set_halign(Gtk.Align.START)
        label_size_group.add_widget(speed_label)

        speedgrid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, column_spacing=5)
        for j, i in enumerate(self.speeds):
            val = float(i)
            self.labels[f"speed{val}"] = self._gtk.Button(label=i)
            self.labels[f"speed{val}"].connect("clicked", self.change_speed, val)
            ctx = self.labels[f"speed{val}"].get_style_context()
            if val == self.speed:
                ctx.add_class("active")
            speedgrid.attach(self.labels[f"speed{val}"], j, 0, 1, 1)
        speed_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        speed_row.set_hexpand(True)
        speed_row.set_vexpand(True)
        speed_row.pack_start(speed_label, False, False, 0)
        speed_row.pack_start(speedgrid, True, True, 0)
        left_vbox.pack_start(speed_row, True, True, 0)


        # Filament Sensors list and switches
        filament_sensors = self._printer.get_filament_sensors()
        sensors = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
        sensors.set_hexpand(True)
        sensors.set_vexpand(False)
        sensors.set_valign(Gtk.Align.END)
        sensors.set_size_request(-1, 42)
        sensors.set_margin_top(4)
        sensors.set_margin_bottom(2)
        with_switches = len(filament_sensors) < 4
        for s, x in enumerate(filament_sensors):
            if s > 8:
                break
            name = x.split(" ", 1)[1].strip()
            
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            box.set_hexpand(True)
            box.set_vexpand(True)
            box.get_style_context().add_class("filament_sensor")
            
            label = Gtk.Label(
                label=self.prettify(name), hexpand=True, halign=Gtk.Align.CENTER,
                ellipsize=Pango.EllipsizeMode.START)
            label.set_valign(Gtk.Align.CENTER)
            box.pack_start(label, True, True, 10)
            
            self.labels[x] = {
                'label': label,
                'box': box
            }
            
            if with_switches:
                switch = Gtk.Switch()
                switch.set_valign(Gtk.Align.CENTER)
                switch.set_halign(Gtk.Align.END)
                switch.set_margin_right(10)
                switch.connect("notify::active", self.enable_disable_fs, name, x)
                box.pack_start(switch, False, False, 0)
                self.labels[x]['switch'] = switch

            enabled = self._printer.get_stat(x, "enabled")
            detected = self._printer.get_stat(x, "filament_detected")
            if enabled:
                if detected:
                    box.get_style_context().add_class("filament_sensor_detected")
                else:
                    box.get_style_context().add_class("filament_sensor_empty")
            else:
                box.get_style_context().add_class("filament_sensor_off")
            
            if with_switches:
                self.labels[x]['switch'].set_active(enabled)
                
            sensors.pack_start(box, True, True, 0)

        # Action buttons arranged in a clean single homogeneous row
        bottom_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
        bottom_hbox.set_size_request(-1, 65)
        bottom_hbox.set_hexpand(True)
        bottom_hbox.set_vexpand(True)
        bottom_hbox.set_margin_top(12)
        bottom_hbox.set_margin_bottom(6)
        bottom_hbox.pack_start(self.buttons['load_macro'], True, True, 0)
        bottom_hbox.pack_start(self.buttons['unload_macro'], True, True, 0)
        bottom_hbox.pack_start(self.buttons['load'], True, True, 0)
        bottom_hbox.pack_start(self.buttons['unload'], True, True, 0)

        # Combine into top-level vbox
        layout_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        layout_box.set_margin_left(8)
        layout_box.set_margin_right(8)
        layout_box.set_margin_top(6)
        layout_box.set_margin_bottom(6)
        layout_box.pack_start(left_vbox, True, True, 0)
        layout_box.pack_start(bottom_hbox, True, True, 0)

        if filament_sensors:
            layout_box.pack_start(sensors, False, False, 0)

        self.labels['extrude_menu'] = layout_box
        self.content.add(self.labels['extrude_menu'])

    def enable_buttons(self, enable):
        for button in self.buttons:
            if button in ("pressure", "retraction", "spoolman", "temperature"):
                continue
            self.buttons[button].set_sensitive(enable)

    def activate(self):
        self.enable_buttons(self._printer.state in ("ready", "paused"))

    def process_update(self, action, data):
        if action == "notify_gcode_response":
            if "action:cancel" in data or "action:paused" in data:
                self.enable_buttons(True)
            elif "action:resumed" in data:
                self.enable_buttons(False)
            return
        if action != "notify_status_update":
            return
        for x in self._printer.get_tools():
            if x in data:
                self.update_temp(
                    x,
                    self._printer.get_stat(x, "temperature"),
                    self._printer.get_stat(x, "target"),
                    self._printer.get_stat(x, "power"),
                )
        if "current_extruder" in self.labels:
            self.labels["current_extruder"].set_label(self.labels[self.current_extruder].get_label())

        if ("toolhead" in data and "extruder" in data["toolhead"] and
                data["toolhead"]["extruder"] != self.current_extruder):
            for extruder in self._printer.get_tools():
                self.labels[extruder].get_style_context().remove_class("button_active")
            self.current_extruder = data["toolhead"]["extruder"]
            self.labels[self.current_extruder].get_style_context().add_class("button_active")
            if "current_extruder" in self.labels:
                n = self._printer.get_tool_number(self.current_extruder)
                self.labels["current_extruder"].set_image(self._gtk.Image(f"extruder-{n}"))

        for x in self._printer.get_filament_sensors():
            if x in data and x in self.labels:
                ctx = self.labels[x]['box'].get_style_context()
                if 'enabled' in data[x] and 'switch' in self.labels[x]:
                    self.labels[x]['switch'].set_active(data[x]['enabled'])
                
                enabled = self._printer.get_stat(x, "enabled")
                detected = self._printer.get_stat(x, "filament_detected")
                
                ctx.remove_class("filament_sensor_detected")
                ctx.remove_class("filament_sensor_empty")
                ctx.remove_class("filament_sensor_off")
                
                if enabled:
                    if detected:
                        ctx.add_class("filament_sensor_detected")
                    else:
                        ctx.add_class("filament_sensor_empty")
                else:
                    ctx.add_class("filament_sensor_off")

    def change_distance(self, widget, distance):
        logging.info(f"### Distance {distance}")
        if f"dist{self.distance}" in self.labels:
            self.labels[f"dist{self.distance}"].get_style_context().remove_class("active")
        if f"dist{distance}" in self.labels:
            self.labels[f"dist{distance}"].get_style_context().add_class("active")
        self.distance = distance

    def change_extruder(self, widget, extruder):
        logging.info(f"Changing extruder to {extruder}")
        for tool in self._printer.get_tools():
            if tool in self.labels:
                self.labels[tool].get_style_context().remove_class("button_active")
        if extruder in self.labels:
            self.labels[extruder].get_style_context().add_class("button_active")
        self._screen._send_action(widget, "printer.gcode.script",
                                  {"script": f"T{self._printer.get_tool_number(extruder)}"})

    def change_speed(self, widget, speed):
        logging.info(f"### Speed {speed}")
        if f"speed{self.speed}" in self.labels:
            self.labels[f"speed{self.speed}"].get_style_context().remove_class("active")
        if f"speed{speed}" in self.labels:
            self.labels[f"speed{speed}"].get_style_context().add_class("active")
        self.speed = speed

    def check_min_temp(self, widget, method, direction):
        temp = float(self._printer.get_stat(self.current_extruder, 'temperature'))
        target = float(self._printer.get_stat(self.current_extruder, 'target'))
        min_extrude_temp = float(self._printer.config[self.current_extruder].get('min_extrude_temp', 170))
        if temp < min_extrude_temp:
            if target > min_extrude_temp:
                self._screen._send_action(
                    widget, "printer.gcode.script",
                    {"script": f"M109 S{target}"}
                )
        if method == "extrude":
            self.extrude(widget, direction)
        elif method == "load_unload":
            self.load_unload(widget, direction)

    def extrude(self, widget, direction):
        self._screen._ws.klippy.gcode_script(KlippyGcodes.EXTRUDE_REL)
        self._screen._send_action(widget, "printer.gcode.script",
                                  {"script": f"G1 E{direction}{self.distance} F{self.speed * 60}"})

    def load_unload(self, widget, direction):
        if direction == "-":
            if not self.unload_filament:
                self._screen.show_popup_message("Macro UNLOAD_FILAMENT not found")
            else:
                self._screen._send_action(widget, "printer.gcode.script",
                                          {"script": f"UNLOAD_FILAMENT SPEED={self.speed * 60}"})
        if direction == "+":
            if not self.load_filament:
                self._screen.show_popup_message("Macro LOAD_FILAMENT not found")
            else:
                self._screen._send_action(widget, "printer.gcode.script",
                                          {"script": f"LOAD_FILAMENT SPEED={self.speed * 60}"})

    def enable_disable_fs(self, switch, gparams, name, x):
        ctx = self.labels[x]['box'].get_style_context()
        ctx.remove_class("filament_sensor_detected")
        ctx.remove_class("filament_sensor_empty")
        ctx.remove_class("filament_sensor_off")
        if switch.get_active():
            self._screen._ws.klippy.gcode_script(f"SET_FILAMENT_SENSOR SENSOR={name} ENABLE=1")
            if self._printer.get_stat(x, "filament_detected"):
                ctx.add_class("filament_sensor_detected")
            else:
                ctx.add_class("filament_sensor_empty")
        else:
            self._screen._ws.klippy.gcode_script(f"SET_FILAMENT_SENSOR SENSOR={name} ENABLE=0")
            ctx.add_class("filament_sensor_off")

    def update_temp(self, extruder, temp, target, power):
        if temp is None or extruder not in self.labels:
            return
        n = self._printer.get_tool_number(extruder)
        new_label_text = f"{temp:.0f}"
        if target:
            new_label_text += f"/{target:.0f}"
        new_label_text += "\u00b0C"
        if len(self._printer.get_tools()) > 1:
            new_label_text = f"E{n+1}: {new_label_text}"
        self.labels[extruder].set_label(new_label_text)
