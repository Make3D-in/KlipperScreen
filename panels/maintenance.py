import logging
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from ks_includes.screen_panel import ScreenPanel

class Panel(ScreenPanel):

    def __init__(self, screen, title):
        title = title or _("Maintenance")
        super().__init__(screen, title)
        
        self.items = [
            {"name": _("Auto Home"), "action": "home", "icon": "home"},
            {"name": _("Z Tilt"), "action": "z_tilt", "icon": "z-tilt"},
            # {"name": _("Level Bed"), "action": "level_bed", "icon": "bed"},
            {"name": _("Bed Mesh"), "action": "bed_mesh", "icon": "bed-mesh"},
            {"name": _("Z Calibrate"), "action": "z_calibrate", "icon": "bed-level"},
            {"name": _("Input Shaper"), "action": "input_shaper", "icon": "move"},
            # {"name": _("Clean Nozzle"), "action": "clean_nozzle", "icon": "extruder"},
            # {"name": _("Motor Off"), "action": "motor_off", "icon": "motor-off"},  
            {"name": _("Factory Reset"), "action": "reboot", "icon": "shutdown"}
        ]
        
        self.construct_ui()

    def construct_ui(self):
        # Grid container matching Settings card grid style
        main_grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=10, column_spacing=10)
        main_grid.set_margin_left(15)
        main_grid.set_margin_right(15)
        main_grid.set_margin_top(15)
        main_grid.set_margin_bottom(15)

        for i, item in enumerate(self.items):
            color_class = f"color{(i % 4) + 1}"
            btn = self._gtk.Button(item["icon"], item["name"], color_class)
            btn.connect("clicked", self.item_clicked, item["action"])
            row = i // 2
            col = i % 2
            main_grid.attach(btn, col, row, 1, 1)

        self.labels['maintenance_main'] = main_grid
        self.content.add(self.labels['maintenance_main'])
        self.content.show_all()

    def item_clicked(self, widget, action):
        if action == "home":
            self._screen._send_action(widget, "printer.gcode.script", {"script": "G28"})
        elif action == "z_tilt":
            self._screen._send_action(widget, "printer.gcode.script", {"script": "Z_TILT_ADJUST"})
        elif action == "level_bed":
            self._screen.show_panel("bed_level")
        elif action == "bed_mesh":
            self._screen.show_panel("bed_mesh")
        elif action == "z_calibrate":
            self._screen.show_panel("zcalibrate")
        elif action == "input_shaper":
            self._screen.show_panel("input_shaper")
        elif action == "clean_nozzle":
            self._screen._send_action(widget, "printer.gcode.script", {"script": "CLEAN_NOZZLE"})
        elif action == "motor_off":
            self._screen._send_action(widget, "printer.gcode.script", {"script": "M84"})
        elif action == "reboot":
            self._screen._confirm_send_action(
                widget,
                _("Are you sure you want to reboot the printer host?"),
                "machine.reboot",
                {}
            )
