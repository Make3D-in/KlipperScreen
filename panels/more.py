# -*- coding: utf-8 -*-
"""More: Printer / Maintenance / System tabs of plain icon tiles."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402

# tab -> [(icon, label, action, condition)]
#   action "panel:<name>" opens a panel, "gcode:<script>" asks then runs it
#   icon: a Make3D line icon from styles/_make3d/icons, or a theme icon name
TABS = [
    ("printer", "Printer", [
        ("filament", "Filament", "panel:extrude", "extruder"),
        ("fine-tune", "Fine tune", "panel:fine_tune", None),
        ("fans", "Fans", "panel:fan", "fans"),
        ("console", "Console", "panel:console", None),
        ("macros", "Macros", "panel:gcode_macros", "macros"),
        ("camera", "Camera", "panel:camera", "cameras"),
        ("leds", "LEDs", "panel:led", "leds"),
        ("app", "Connect app", "panel:make3d_app", None),
    ]),
    ("maintenance", "Maintenance", [
        ("bed-mesh", "Bed mesh", "panel:bed_mesh", "bed_mesh"),
        ("z-tilt", "Z tilt", "ztilt", "ztilt"),
        ("z-calibrate", "Z calibrate", "panel:zcalibrate", None),
        ("input-shaper", "Input shaper", "panel:input_shaper", "input_shaper"),
    ]),
    ("system", "System", [
        ("network", "Network", "panel:network", None),
        ("system", "System", "panel:system", None),
        ("settings", "Settings", "panel:settings", None),
        ("power", "Power", "panel:shutdown", None),
    ]),
]


class Panel(ScreenPanel):
    tab = "printer"

    def __init__(self, screen, title=None, **kwargs):
        super().__init__(screen, title or _("More"))
        s = lambda k: m3d.S(screen, k)  # noqa: E731
        self.root = m3d.box(True, s(.6), "m3d-more")
        self.root.set_hexpand(True)
        self.root.set_vexpand(True)

        self.seg = m3d.box(False, s(.2), "m3d-seg", homogeneous=True)
        self.seg_btns = {}
        for key, name, _items in TABS:
            b = m3d.button(screen, None, _(name), "m3d-segbtn", callback=self.set_tab, args=(key,))
            self.seg_btns[key] = b
            self.seg.pack_start(b, True, True, 0)
        self.root.pack_start(self.seg, False, False, 0)

        self.grid_holder = m3d.box(True, 0)
        self.grid_holder.set_vexpand(True)
        self.root.pack_start(self.grid_holder, True, True, 0)
        self.content.add(self.root)
        self.build()

    def _available(self, cond):
        if cond is None:
            return True
        p = self._printer
        if p is None:
            return False
        data = p.get_printer_status_data().get("printer", {})
        sections = p.get_config_section_list()
        if cond == "extruder":
            return p.extrudercount > 0
        if cond == "fans":
            return data.get("fans", {}).get("count", 0) > 0
        if cond == "macros":
            return data.get("gcode_macros", {}).get("count", 0) > 0
        if cond == "cameras":
            return len(p.cameras) > 0
        if cond == "leds":
            return data.get("leds", {}).get("count", 0) > 0
        if cond == "ztilt":
            return any(x in sections for x in ("z_tilt", "quad_gantry_level", "screws_tilt_adjust", "bed_screws"))
        return cond in sections

    def set_tab(self, widget, key):
        Panel.tab = key
        self.build()

    def build(self):
        s = lambda k: m3d.S(self._screen, k)  # noqa: E731
        for key, b in self.seg_btns.items():
            ctx = b.get_style_context()
            (ctx.add_class if key == Panel.tab else ctx.remove_class)("selected")
        for child in self.grid_holder.get_children():
            self.grid_holder.remove(child)
        items = [i for i in dict((k, it) for k, _n, it in TABS)[Panel.tab] if self._available(i[3])]
        portrait = self._screen.vertical_mode
        if len(items) <= 4:
            cols = 2
        else:
            cols = 2 if portrait else 4
        rows = (len(items) + cols - 1) // cols
        grid = Gtk.Grid(row_spacing=s(.5), column_spacing=s(.5), row_homogeneous=True, column_homogeneous=True)
        grid.set_vexpand(True)
        icon = 2.4 if len(items) <= 4 else 2.0
        if self._screen.height <= 360:
            icon *= .85
        for i, (ic, name, action, _cond) in enumerate(items):
            b = m3d.button(self._screen, ic, _(name), "m3d-tool", icon_size=icon, vertical=True,
                           callback=self.open, args=(action, name))
            b.set_hexpand(True)
            b.set_vexpand(True)
            grid.attach(b, i % cols, i // cols, 1, 1)
        # keep tiles the same height even when the last row is short
        for r in range(rows):
            for c in range(cols):
                if r * cols + c >= len(items):
                    grid.attach(Gtk.Box(), c, r, 1, 1)
        self.grid_holder.pack_start(grid, True, True, 0)
        self.grid_holder.show_all()

    def open(self, widget, action, name):
        if action.startswith("panel:"):
            self._screen.show_panel(action[6:], _(name))
        elif action == "ztilt":
            sections = self._printer.get_config_section_list()
            if "z_tilt" in sections:
                script = "Z_TILT_ADJUST"
            elif "quad_gantry_level" in sections:
                script = "QUAD_GANTRY_LEVEL"
            else:
                self._screen.show_panel("bed_level", _(name))
                return
            homed = self._printer.get_stat("toolhead", "homed_axes") or ""
            if "xyz" not in homed:
                script = "G28\n" + script
            self._screen._confirm_send_action(widget, _("Run Z tilt now? The printer will home and probe."),
                                              "printer.gcode.script", {"script": script})
