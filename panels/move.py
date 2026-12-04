import logging
import re
import math
import cairo
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib
from ks_includes.KlippyGcodes import KlippyGcodes
from ks_includes.screen_panel import ScreenPanel
from ks_includes import make3d_ui as m3d

def parse_hex_color(hex_str, alpha=1.0):  
    hex_str = hex_str.lstrip('#')
    if len(hex_str) == 3:
        hex_str = ''.join(c*2 for c in hex_str)
    r = int(hex_str[0:2], 16) / 255.0
    g = int(hex_str[2:4], 16) / 255.0
    b = int(hex_str[4:6], 16) / 255.0
    return (r, g, b, alpha)

def draw_rounded_polygon(cr, points, radius):
    if len(points) < 3:
        return
    n = len(points)
    path_commands = []
    for i in range(n):
        P = points[i]
        A = points[(i - 1) % n]
        B = points[(i + 1) % n]
        v1 = (A[0] - P[0], A[1] - P[1])
        v2 = (B[0] - P[0], B[1] - P[1])
        len1 = math.sqrt(v1[0]**2 + v1[1]**2)
        len2 = math.sqrt(v2[0]**2 + v2[1]**2)
        if len1 == 0 or len2 == 0:
            continue
        u1 = (v1[0]/len1, v1[1]/len1)
        u2 = (v2[0]/len2, v2[1]/len2)
        cos_theta = max(-1.0, min(1.0, u1[0]*u2[0] + u1[1]*u2[1]))
        theta = math.acos(cos_theta)
        d = radius / math.tan(theta / 2)
        T1 = (P[0] + d * u1[0], P[1] + d * u1[1])
        T2 = (P[0] + d * u2[0], P[1] + d * u2[1])
        ub = (u1[0] + u2[0], u1[1] + u2[1])
        len_b = math.sqrt(ub[0]**2 + ub[1]**2)
        if len_b == 0:
            continue
        ub = (ub[0]/len_b, ub[1]/len_b)
        h = radius / math.sin(theta / 2)
        C = (P[0] + h * ub[0], P[1] + h * ub[1])
        ang1 = math.atan2(T1[1] - C[1], T1[0] - C[0])
        ang2 = math.atan2(T2[1] - C[1], T2[0] - C[0])
        cross = u1[0]*u2[1] - u1[1]*u2[0]
        is_clockwise = (cross < 0)
        path_commands.append((C, T1, T2, ang1, ang2, is_clockwise))
        
    for i, cmd in enumerate(path_commands):
        C, T1, T2, ang1, ang2, is_clockwise = cmd
        if i == 0:
            cr.move_to(T1[0], T1[1])
        else:
            cr.line_to(T1[0], T1[1])
        if is_clockwise:
            cr.arc(C[0], C[1], radius, ang1, ang2)
        else:
            cr.arc_negative(C[0], C[1], radius, ang1, ang2)
    cr.close_path()

class VectorButton(Gtk.Button):
    def __init__(self, shape, label, action_type=None, color=None, icon_color=None, size=(80, 80)):
        super().__init__()
        self.shape = shape
        self.label = label
        self.action_type = action_type  # "home_xy", "home_z", "home_all", "motor_disable"
        
        # Theme color scheme: red for homing buttons, grey for movement and other controls
        if self.action_type in ("home_xy", "home_z", "home_all"):
            self.stroke_color = "#ab0e2c"  # Theme Red
            self.active_fill_color = "#ab0e2c"
        else:
            self.stroke_color = "#8394a1"  # Theme Grey
            self.active_fill_color = "#8394a1"
            
        self.icon_color = icon_color or "#ab0e2c"
        self.set_size_request(size[0], size[1])
        
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class("draw-btn")
        self.connect("draw", self.on_draw)

    def on_draw(self, widget, cr):
        w = widget.get_allocated_width()
        h = widget.get_allocated_height()
        
        state = widget.get_state_flags()
        is_active = state & Gtk.StateFlags.ACTIVE
        is_hover = state & Gtk.StateFlags.PRELIGHT
        
        stroke_rgb = parse_hex_color(self.stroke_color)
        active_fill_rgb = parse_hex_color(self.active_fill_color)
        
        if is_active:
            fill_color = active_fill_rgb
            stroke_color = stroke_rgb
            text_color = (1.0, 1.0, 1.0, 1.0)
            icon_col_to_draw = "#ffffff"  # Draw white icon when button is pressed solid red
        elif is_hover:
            fill_color = (stroke_rgb[0], stroke_rgb[1], stroke_rgb[2], 0.15)
            stroke_color = stroke_rgb
            text_color = (1.0, 1.0, 1.0, 1.0)
            icon_col_to_draw = self.icon_color
        else:
            fill_color = (0, 0, 0, 0)
            stroke_color = stroke_rgb
            text_color = (1.0, 1.0, 1.0, 1.0)
            icon_col_to_draw = self.icon_color
            
        cr.save()
        
        padding = 6
        cr.set_line_width(2.5)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        
        if self.shape == "up_triangle":
            pts = [(w / 2, padding), (w - padding, h - padding), (padding, h - padding)]
            draw_rounded_polygon(cr, pts, 8)
        elif self.shape == "down_triangle":
            pts = [(padding, padding), (w - padding, padding), (w / 2, h - padding)]
            draw_rounded_polygon(cr, pts, 8)
        elif self.shape == "left_triangle":
            pts = [(w - padding, padding), (w - padding, h - padding), (padding, h / 2)]
            draw_rounded_polygon(cr, pts, 8)
        elif self.shape == "right_triangle":
            pts = [(padding, padding), (w - padding, h / 2), (padding, h - padding)]
            draw_rounded_polygon(cr, pts, 8)
        elif self.shape in ("square", "rectangle"):
            radius = 8
            cr.new_sub_path()
            cr.arc(w - padding - radius, padding + radius, radius, -math.pi/2, 0)
            cr.arc(w - padding - radius, h - padding - radius, radius, 0, math.pi/2)
            cr.arc(padding + radius, h - padding - radius, radius, math.pi/2, math.pi)
            cr.arc(padding + radius, padding + radius, radius, math.pi, 3*math.pi/2)
            cr.close_path()
        elif self.shape == "circle":
            r = min(w, h) / 2 - padding
            cr.arc(w / 2, h / 2, r, 0, 2 * math.pi)
            
        if fill_color[3] > 0:
            cr.set_source_rgba(*fill_color)
            cr.fill_preserve()
            
        cr.set_source_rgba(*stroke_color)
        cr.stroke()
        
        cx, cy = w / 2, h / 2
        
        if self.action_type in ("home_xy", "home_z", "home_all"):
            cr.set_source_rgba(*parse_hex_color(icon_col_to_draw))
            cr.set_line_width(2.0)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            
            # Extra Large house icon
            cr.move_to(cx, cy - 23)
            cr.line_to(cx + 20, cy - 4)
            cr.line_to(cx - 20, cy - 4)
            cr.close_path()
            cr.fill()
            
            cr.move_to(cx - 14, cy - 4)
            cr.line_to(cx - 14, cy + 14)
            cr.line_to(cx + 14, cy + 14)
            cr.line_to(cx + 14, cy - 4)
            cr.stroke()
            
            # Text inside
            cr.set_source_rgba(1, 1, 1, 1)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(17)
            extents = cr.text_extents(self.label)
            cr.move_to(cx - extents.width / 2 - extents.x_bearing, cy + 5 - extents.y_bearing / 2)
            cr.show_text(self.label)
            
        elif self.action_type == "motor_disable":
            # Scale dynamically based on button size
            scale_factor = min(w, h) / 60.0
            
            cr.set_source_rgba(1, 1, 1, 1)
            cr.set_line_width(2.0)
            
            # Stepper motor body
            rw = 24 * scale_factor
            rh = 20 * scale_factor
            cr.rectangle(cx - rw/2, cy - rh/2, rw, rh)
            cr.stroke()
            
            # Center circle
            cr.arc(cx, cy, 5 * scale_factor, 0, 2 * math.pi)
            cr.stroke()
            
            # Shaft / lines
            cr.move_to(cx - rw/2, cy - rh/2)
            cr.line_to(cx - 8 * scale_factor, cy - rh/2)
            cr.stroke()
            cr.move_to(cx + rw/2, cy - rh/2)
            cr.line_to(cx + 8 * scale_factor, cy - rh/2)
            cr.stroke()
            
            # Red X
            cr.set_source_rgba(1, 0, 0, 1)
            cr.set_line_width(2.5)
            x_size = 14 * scale_factor
            cr.move_to(cx - x_size, cy - x_size)
            cr.line_to(cx + x_size, cy + x_size)
            cr.stroke()
            cr.move_to(cx + x_size, cy - x_size)
            cr.line_to(cx - x_size, cy + x_size)
            cr.stroke()
            
        else:
            cr.set_source_rgba(*text_color)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(20)  # Larger text for arrow labels (font size 20)
            extents = cr.text_extents(self.label)
            
            offset_x = 0
            offset_y = 0
            if self.shape == "up_triangle":
                offset_y = 8
            elif self.shape == "down_triangle":
                offset_y = -8
            elif self.shape == "left_triangle":
                offset_x = 8
            elif self.shape == "right_triangle":
                offset_x = -8
                
            cr.move_to(cx + offset_x - extents.width / 2 - extents.x_bearing, cy + offset_y - extents.y_bearing / 2)
            cr.show_text(self.label)
            
        cr.restore()
        return True

class Panel(ScreenPanel):
    distances = ["0.1", "1", "10", "100"]
    distance = distances[1]

    def __init__(self, screen, title):
        title = title or _("Move Control")
        super().__init__(screen, title)

        if self.ks_printer_cfg is not None:
            dis = self.ks_printer_cfg.get("move_distances", "")
            if re.match(r"^[0-9,\.\s]+$", dis):
                dis = [str(i.strip()) for i in dis.split(",")]
                if 1 < len(dis) <= 6:
                    self.distances = dis
                    self.distance = self.distances[1]

        # Read XY and Z move speed configuration or default to safe 50mm/s for XY
        speed_xy = 50
        speed_z = 10
        if self.ks_printer_cfg is not None:
            try:
                s_xy = self.ks_printer_cfg.get("move_speed_xy", "")
                if s_xy:
                    speed_xy = int(float(s_xy))
                s_z = self.ks_printer_cfg.get("move_speed_z", "")
                if s_z:
                    speed_z = int(float(s_z))
            except Exception:
                pass

        printer_cfg = self._printer.get_config_section("printer")
        if printer_cfg:
            max_v = int(float(printer_cfg.get("max_velocity", 50)))
            max_z_v = int(float(printer_cfg.get("max_z_velocity", 10)))
            self.max_velocity = min(speed_xy, max_v)
            self.max_z_velocity = min(speed_z, max_z_v)
        else:
            self.max_velocity = speed_xy
            self.max_z_velocity = speed_z

        self.construct_ui()

    def update_position(self, pos):
        if not pos or len(pos) < 3:
            return
        if 'pos_x' in self.labels:
            self.labels['pos_x'].set_label(f"{float(pos[0]):.1f}")
        if 'pos_y' in self.labels:
            self.labels['pos_y'].set_label(f"{float(pos[1]):.1f}")
        if 'pos_z' in self.labels:
            self.labels['pos_z'].set_label(f"{float(pos[2]):.2f}")

    def process_update(self, action, data):
        if action != "notify_status_update":
            return
        if "gcode_move" in data and "gcode_position" in data["gcode_move"]:
            self.update_position(data["gcode_move"]["gcode_position"])

    def change_distance(self, widget, distance):
        for dist in self.distances:
            if f"dist_{dist}" in self.labels:
                self.labels[f"dist_{dist}"].get_style_context().remove_class("selected")
        self.labels[f"dist_{distance}"].get_style_context().add_class("selected")
        self.distance = distance

    def move(self, widget, axis, direction):
        if self._printer.state == "printing": return
        dist = f"{direction}{self.distance}"
        speed = 60 * self.max_velocity
        script = f"{KlippyGcodes.MOVE_RELATIVE}\nG0 {axis}{dist} F{speed}"
        self._screen._send_action(widget, "printer.gcode.script", {"script": script})
        if self._printer.get_stat("gcode_move", "absolute_coordinates"):
            self._screen._ws.klippy.gcode_script("G90")

    def move_z(self, widget, direction):
        if self._printer.state == "printing": return
        dist = f"{direction}{self.distance}"
        speed = 60 * self.max_z_velocity
        script = f"{KlippyGcodes.MOVE_RELATIVE}\nG0 Z{dist} F{speed}"
        self._screen._send_action(widget, "printer.gcode.script", {"script": script})
        if self._printer.get_stat("gcode_move", "absolute_coordinates"):
            self._screen._ws.klippy.gcode_script("G90")

    def home_all(self, widget):
        if self._printer.state not in ("printing", "paused"):
            self._screen._send_action(widget, "printer.gcode.script", {"script": "G28"})

    def home_x(self, widget):
        if self._printer.state not in ("printing", "paused"):
            self._screen._send_action(widget, "printer.gcode.script", {"script": "G28 X"})

    def home_y(self, widget):
        if self._printer.state not in ("printing", "paused"):
            self._screen._send_action(widget, "printer.gcode.script", {"script": "G28 Y"})

    def home_xy(self, widget):
        if self._printer.state not in ("printing", "paused"):
            self._screen._send_action(widget, "printer.gcode.script", {"script": "G28 X Y"})

    def home_z(self, widget):
        if self._printer.state not in ("printing", "paused"):
            self._screen._send_action(widget, "printer.gcode.script", {"script": "G28 Z"})

    def motor_disable(self, widget):
        if self._printer.state not in ("printing", "paused"):
            self._screen._send_action(widget, "printer.gcode.script", {"script": "M84"})

    def construct_ui(self):
        """Same layout as the old Move panel: position | XY pad | Z | distance, homing row below."""
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        portrait = sc.vertical_mode
        compact = sc.height <= 360
        root = m3d.box(True, S(.6), "m3d-move")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # position read-outs
        pos = m3d.box(not portrait, S(.5), homogeneous=True)
        pos.set_valign(Gtk.Align.CENTER)
        for axis in ("x", "y", "z"):
            # axis tag on top, big value below: readable without being tall
            card = m3d.box(True, S(.1), "m3d-pos")
            card.set_size_request(-1, S(3.1 if not compact else 2.9))
            card.set_valign(Gtk.Align.CENTER)
            card.pack_start(m3d.label(axis.upper(), "m3d-axis", f"m3d-axis-{axis}", xalign=0), False, False, 0)
            self.labels[f"pos_{axis}"] = m3d.label("--", "m3d-val", xalign=0)
            card.pack_start(self.labels[f"pos_{axis}"], False, False, 0)
            pos.pack_start(card, True, True, 0)

        # round XY pad, Home in the middle
        avail_h = sc.height - m3d.fs(sc) * (10.2 if not compact else 7.4)
        pad_d = int(min(avail_h if not portrait else sc.width * .58, sc.width * (.33 if not portrait else .58)))
        cell = int(pad_d / 3)
        pad = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=S(.25), column_spacing=S(.25))
        pad.set_halign(Gtk.Align.CENTER)
        pad.set_valign(Gtk.Align.CENTER)

        def pbtn(icon, cb, *args, home=False):
            b = m3d.button(sc, icon, None, "m3d-pad-home" if home else "m3d-pad",
                           icon_size=(cell / m3d.fs(sc)) * (.44 if home else .5), callback=cb, args=args,
                           color="#ffffff" if home else None)
            if home:  # a bit smaller than the arrow circles, centred in its cell
                side = int(cell * .78)
                b.set_size_request(side, side)
                b.set_halign(Gtk.Align.CENTER)
                b.set_valign(Gtk.Align.CENTER)
            else:
                b.set_size_request(cell, cell)
            return b
        pad.attach(pbtn("up", self.move, "Y", "+"), 1, 0, 1, 1)
        pad.attach(pbtn("left", self.move, "X", "-"), 0, 1, 1, 1)
        pad.attach(pbtn("home-all", self.home_all, home=True), 1, 1, 1, 1)
        pad.attach(pbtn("right", self.move, "X", "+"), 2, 1, 1, 1)
        pad.attach(pbtn("down", self.move, "Y", "-"), 1, 2, 1, 1)

        # Z buttons
        zcol = m3d.box(True, S(.4), homogeneous=True)
        zup = m3d.button(sc, "z-farther", "Z+", "m3d-zbtn", icon_size=2.2, vertical=True,
                         callback=self.move_z, args=("+",))
        zdn = m3d.button(sc, "z-closer", "Z\u2212", "m3d-zbtn", icon_size=2.2, vertical=True,
                         callback=self.move_z, args=("-",))
        zcol.pack_start(zdn, True, True, 0)  # Z- on top, Z+ below
        zcol.pack_start(zup, True, True, 0)

        # distance
        if not hasattr(self, "distances") or not self.distances:
            self.distances = ["0.1", "1", "10", "100"]
            self.distance = "1"
        dist = m3d.box(not portrait, S(.3), "m3d-seg", homogeneous=True)
        for d in self.distances:
            b = m3d.button(sc, None, f"{d}mm" if not d.endswith("mm") else d, "m3d-dist",
                           callback=self.change_distance, args=(d,))
            if d == self.distance:
                b.get_style_context().add_class("selected")
            self.labels[f"dist_{d}"] = b
            dist.pack_start(b, True, True, 0)

        if portrait:
            root.pack_start(pos, False, False, 0)
            mid = m3d.box(False, S(.6))
            mid.pack_start(pad, True, True, 0)
            zcol.set_size_request(int(sc.width * .26), int(sc.width * .5))
            zcol.set_valign(Gtk.Align.CENTER)
            mid.pack_start(zcol, False, False, 0)
            root.pack_start(mid, True, True, 0)
            root.pack_start(dist, False, False, 0)
        else:
            row = m3d.box(False, S(.7))
            row.set_vexpand(True)
            pos.set_size_request(int(sc.width * .17), -1)
            zcol.set_size_request(int(sc.width * .15), -1)
            dist.set_size_request(int(sc.width * .13), -1)
            row.pack_start(pos, False, False, 0)
            row.pack_start(pad, True, True, 0)
            row.pack_start(zcol, False, False, 0)
            row.pack_start(dist, False, False, 0)
            root.pack_start(row, True, True, 0)

        # homing row
        bar = Gtk.Grid(row_spacing=S(.4), column_spacing=S(.4), column_homogeneous=True, row_homogeneous=True)
        bar_cols = 2 if portrait else 4
        for n, (icon, text, cb) in enumerate( (("home-x", _("Home X"), self.home_x), ("home-y", _("Home Y"), self.home_y),
                               ("home-xy", _("Home XY"), self.home_xy), ("motor-off", _("Motor off"), self.motor_disable))):
            b = m3d.button(sc, icon, text, icon_size=1.4, callback=cb)
            b.set_size_request(-1, S(2.3 if not compact else 2.1))
            b.set_hexpand(True)
            bar.attach(b, n % bar_cols, n // bar_cols, 1, 1)
        root.pack_start(bar, False, False, 0)

        self.content.add(root)
        self.update_position(self._printer.get_stat("gcode_move", "gcode_position"))
