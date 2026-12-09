# -*- coding: utf-8 -*-
"""Bed mesh: colour map of the bed, how flat it is, saved profiles, Calibrate / Clear / Save as."""
import logging
import math

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.KlippyGcodes import KlippyGcodes  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402
from ks_includes.widgets.bedmap import BedMap  # noqa: E402


def _rgb(hexs):
    hexs = hexs.lstrip("#")
    return [int(hexs[i:i + 2], 16) / 255 for i in (0, 2, 4)]


LOW, FLAT, HIGH = _rgb("#3b82f6"), _rgb("#2fb36b"), _rgb("#ef6b4a")


def mesh_color(value, scale):
    """Blue (low) -> green (flat) -> orange/red (high)."""
    t = max(-1.0, min(1.0, value / scale)) if scale else 0.0
    end = HIGH if t > 0 else LOW
    t = abs(t) ** .8
    return [FLAT[i] + (end[i] - FLAT[i]) * t for i in range(3)]


class MeshMap(BedMap):
    """BedMap (same data handling, rotation and inversion) drawn in the Make3D style."""

    def __init__(self, screen, bm):
        super().__init__(screen.gtk.font_size, bm)
        self.screen = screen

    def values(self):
        if not self.bm:
            return []
        return [v for row in self.bm for v in row]

    def draw_graph(self, da, ctx):
        sc = self.screen
        p = m3d.pal(sc)
        fs = m3d.fs(sc)
        width, height = da.get_allocated_width(), da.get_allocated_height()
        ctx.select_font_face("sans-serif")
        ctx.set_font_size(fs * .8)

        if not self.bm:
            ctx.set_source_rgb(*_rgb(p["muted"]))
            text = _("No mesh loaded. Press Calibrate to probe the bed.")
            ext = ctx.text_extents(text)
            ctx.move_to(max(0, (width - ext.width) / 2), height / 2)
            ctx.show_text(text)
            return

        rows, cols = len(self.bm), len(self.bm[0])
        left, bottom = fs * 2.2, fs * 1.4  # room for the axis numbers
        avail_w, avail_h = width - left, height - bottom
        cell = min(avail_w / cols, avail_h / rows)
        gw, gh = cell * cols, cell * rows
        ox = left + (avail_w - gw) / 2
        oy = (avail_h - gh) / 2
        gap = max(1.5, cell * .06)
        radius = min(cell * .18, fs * .5)
        vals = self.values()
        scale = max(max(abs(v) for v in vals), .05)

        # axis numbers
        ctx.set_source_rgb(*_rgb(p["muted"]))
        for text, y in ((f"{self.mesh_max[1]:.0f}", oy + fs * .8), (f"{self.mesh_min[1]:.0f}", oy + gh)):
            ctx.move_to(ox - ctx.text_extents(text).x_advance - fs * .35, y)
            ctx.show_text(text)
        ctx.move_to(ox, oy + gh + fs * 1.1)
        ctx.show_text(f"{self.mesh_min[0]:.0f}")
        t = f"{self.mesh_max[0]:.0f}"
        ctx.move_to(ox + gw - ctx.text_extents(t).width, oy + gh + fs * 1.1)
        ctx.show_text(t)

        show_numbers = cell >= fs * 2.6
        ctx.set_font_size(min(fs * .82, cell * .28))
        for i, row in enumerate(self.bm):
            for j, v in enumerate(row):
                if self.mesh_radius > 0 and self.round_bed_skip(i, j, row, rows, cols):
                    continue
                x, y = ox + j * cell + gap / 2, oy + i * cell + gap / 2
                w = h = cell - gap
                ctx.new_sub_path()
                ctx.arc(x + w - radius, y + radius, radius, -math.pi / 2, 0)
                ctx.arc(x + w - radius, y + h - radius, radius, 0, math.pi / 2)
                ctx.arc(x + radius, y + h - radius, radius, math.pi / 2, math.pi)
                ctx.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
                ctx.close_path()
                ctx.set_source_rgb(*mesh_color(v, scale))
                ctx.fill()
                if show_numbers:
                    text = f"{v:+.2f}" if v else "0.00"
                    ext = ctx.text_extents(text)
                    ctx.set_source_rgb(1, 1, 1)
                    ctx.move_to(x + (w - ext.width) / 2 - ext.x_bearing, y + (h - ext.height) / 2 - ext.y_bearing)
                    ctx.show_text(text)


class Legend(Gtk.DrawingArea):
    def __init__(self, screen):
        super().__init__()
        self.screen = screen
        self.set_size_request(-1, m3d.S(screen, .45))
        self.connect("draw", self.draw)

    def draw(self, da, ctx):
        w, h = da.get_allocated_width(), da.get_allocated_height()
        steps = 40
        for k in range(steps):
            ctx.set_source_rgb(*mesh_color((k / (steps - 1)) * 2 - 1, 1))
            ctx.rectangle(w * k / steps, 0, w / steps + 1, h)
            ctx.fill()


class Panel(ScreenPanel):

    def __init__(self, screen, title):
        super().__init__(screen, title or _("Bed Mesh"))
        sc = screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        portrait = sc.vertical_mode
        self.show_create = False
        self.active_mesh = None
        section = self._printer.get_config_section("bed_mesh")
        self.mesh_radius = section['mesh_radius'] if 'mesh_radius' in section else None
        self.profiles = {}

        root = m3d.box(portrait, S(.6), "m3d-bm")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # ---- map card
        mapcard = m3d.box(True, S(.35), "m3d-bm-map")
        self.labels['map'] = MeshMap(sc, self.active_mesh)
        mapcard.pack_start(self.labels['map'], True, True, 0)
        leg = m3d.box(False, S(.4))
        leg.pack_start(m3d.label(_("Low"), "m3d-bm-leg"), False, False, 0)
        legend = Legend(sc)
        legend.set_valign(Gtk.Align.CENTER)
        leg.pack_start(legend, True, True, 0)
        leg.pack_start(m3d.label(_("High"), "m3d-bm-leg"), False, False, 0)
        mapcard.pack_start(leg, False, False, 0)
        if portrait:
            mapcard.set_size_request(-1, int(sc.height * .38))
        else:
            mapcard.set_size_request(int(sc.width * .44), -1)
        root.pack_start(mapcard, portrait is False, True, 0)

        # ---- side: summary, profiles, actions
        side = m3d.box(True, S(.5))
        side.set_hexpand(True)
        side.set_size_request(1, -1)  # never wider than the space left by the map
        # every label here can shrink (ellipsize), so wide fonts can't push the panel off screen
        stats = m3d.box(True, 0, "m3d-bm-stats")
        head = m3d.box(False, S(.5))
        head.pack_start(m3d.label(_("Flatness"), "m3d-bm-cap", xalign=0), False, False, 0)
        self.verdict = m3d.label("", "m3d-bm-verdict", xalign=1, ellipsize=True)
        self.verdict.set_size_request(1, -1)
        head.pack_start(self.verdict, True, True, 0)
        stats.pack_start(head, False, False, 0)
        self.range_lbl = m3d.label("--", "m3d-bm-range", xalign=0, ellipsize=True)
        self.range_lbl.set_size_request(1, -1)
        stats.pack_start(self.range_lbl, False, False, 0)
        self.minmax = m3d.label("", "m3d-bm-cap", xalign=0, ellipsize=True)
        self.minmax.set_size_request(1, -1)
        stats.pack_start(self.minmax, False, False, 0)
        side.pack_start(stats, False, False, 0)

        side.pack_start(m3d.label(_("Profiles"), "m3d-bm-cap", xalign=0), False, False, 0)
        self.labels['profiles'] = m3d.box(True, S(.35))
        self.labels['profiles'].set_valign(Gtk.Align.START)
        scroll = self._gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.labels['profiles'])
        side.pack_start(scroll, True, True, 0)

        acts = m3d.box(False, S(.4))
        self.buttons = {
            'add': m3d.button(sc, "increase", _("Save as"), icon_size=1.0, callback=self.show_create_profile),
            'clear': m3d.button(sc, "cancel", _("Clear"), icon_size=1.0, callback=self.send_clear_mesh),
            'calib': m3d.button(sc, "bed-mesh", _("Calibrate"), "primary", icon_size=1.15, color="#ffffff",
                                callback=self.calibrate_mesh),
        }
        for key in ('clear', 'add', 'calib'):
            self.buttons[key].set_size_request(1, S(2.7))
            self.buttons[key].m3d_label.set_ellipsize(Pango.EllipsizeMode.END)
            self.buttons[key].get_child().set_size_request(1, -1)
            acts.pack_start(self.buttons[key], True, True, 0)
        side.pack_start(acts, False, False, 0)
        root.pack_start(side, True, True, 0)

        self.labels['main_grid'] = root
        self.load_meshes()
        self.content.add(root)

    # ------------------------------------------------------------ state
    def activate(self):
        self.load_meshes()
        profile_name = self._printer.get_stat("bed_mesh", "profile_name")
        if isinstance(profile_name, str) and profile_name:
            self.activate_mesh(profile_name)
        else:
            self._clear_profile()
            if "default" in self.profiles:
                self.update_graph(profile="default")

    def activate_mesh(self, profile):
        if not profile or not isinstance(profile, str):
            logging.info("Clearing active profile")
            self._clear_profile()
            if "default" in self.profiles:
                self.update_graph(profile="default")
            return
        if profile not in self.profiles:
            self.add_profile(profile)
        if self.active_mesh != profile:
            logging.info(f"Active {self.active_mesh} changing to {profile}")
        self.active_mesh = profile
        self.mark_active()
        self.update_graph(profile=profile)
        self.buttons['clear'].set_sensitive(True)

    def mark_active(self):
        for name, prof in self.profiles.items():
            on = name == self.active_mesh
            ctx = prof['row'].get_style_context()
            (ctx.add_class if on else ctx.remove_class)("selected")
            prof['sub'].set_text(_("Active") if on else _("Tap to load"))

    def retrieve_bm(self, profile):
        if not profile or not isinstance(profile, str):
            return None
        if profile == self.active_mesh:
            bm = self._printer.get_stat("bed_mesh")
            if bm and ("probed_matrix" in bm or "points" in bm):
                return bm
        return self._printer.get_config_section(f"bed_mesh {profile}")

    def update_graph(self, widget=None, profile=None):
        if self.ks_printer_cfg is not None:
            invert_x = self._config.get_config()['main'].getboolean("invert_x", False)
            invert_y = self._config.get_config()['main'].getboolean("invert_y", False)
            self.labels['map'].set_inversion(x=invert_x, y=invert_y)
            rotation = self.ks_printer_cfg.getint("screw_rotation", 0)
            if rotation not in (0, 90, 180, 270):
                rotation = 0
            self.labels['map'].set_rotation(rotation)
            logging.info(f"Inversion X: {invert_x} Y: {invert_y} Rotation: {rotation}")
        self.labels['map'].update_bm(self.retrieve_bm(profile), self.mesh_radius)
        self.labels['map'].queue_draw()
        self.update_stats()

    def update_stats(self):
        vals = self.labels['map'].values()
        ctx = self.verdict.get_style_context()
        for c in ("good", "ok", "bad"):
            ctx.remove_class(c)
        if not vals:
            self.range_lbl.set_text("--")
            self.verdict.set_text(_("No mesh"))
            self.minmax.set_text("")
            return
        lo, hi = min(vals), max(vals)
        spread = hi - lo
        self.range_lbl.set_text(f"{spread:.3f} mm")
        if spread <= .1:
            verdict, c = _("Very flat"), "good"
        elif spread <= .25:
            verdict, c = _("Good"), "ok"
        else:
            verdict, c = _("Uneven"), "bad"
        self.verdict.set_text(verdict)
        ctx.add_class(c)
        self.minmax.set_text(f"{_('Low')} {lo:+.3f}   {_('High')} {hi:+.3f}")

    # ------------------------------------------------------------ profiles
    def add_profile(self, profile):
        logging.debug(f"Adding Profile: {profile}")
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        row = m3d.box(False, S(.3), "m3d-bm-prof")
        name = Gtk.Button(can_focus=False)
        name.set_relief(Gtk.ReliefStyle.NONE)
        m3d.cls(name, "m3d-btn", "m3d-bm-load")
        txt = m3d.box(True, 0)
        txt.pack_start(m3d.label(profile, "m3d-nm", xalign=0, ellipsize=True), False, False, 0)
        sub = m3d.label(_("Tap to load"), "m3d-sub", xalign=0)
        txt.pack_start(sub, False, False, 0)
        name.add(txt)
        name.set_size_request(1, -1)
        name.connect("clicked", self.send_load_mesh, profile)
        name.connect("clicked", self.update_graph, profile)
        name.connect("clicked", sc.screensaver.reset_timeout)
        row.pack_start(name, True, True, 0)

        save = m3d.button(sc, "complete", None, "m3d-bm-icon", icon_size=1.1,
                          callback=self.send_save_mesh, args=(profile,))
        delete = m3d.button(sc, "delete", None, "m3d-bm-icon", icon_size=1.1,
                            callback=self.ask_remove, args=(profile,))
        for b in (save, delete):
            b.set_size_request(S(2.4), S(2.4))
            b.set_valign(Gtk.Align.CENTER)
        if profile != "default":
            row.pack_start(save, False, False, 0)
        row.pack_start(delete, False, False, 0)

        self.profiles[profile] = {"row": row, "name": name, "sub": sub, "save": save, "delete": delete}
        self.labels['profiles'].pack_start(row, False, False, 0)
        self.labels['profiles'].reorder_child(row, self._get_position(profile))
        self.labels['profiles'].show_all()
        self.mark_active()

    def load_meshes(self):
        bm_profiles = self._printer.get_stat("bed_mesh", "profiles")
        if not isinstance(bm_profiles, dict):
            bm_profiles = {}
        for prof in bm_profiles:
            if prof not in self.profiles:
                self.add_profile(prof)
        for prof in list(self.profiles.keys()):
            if prof not in bm_profiles:
                self.remove_profile(prof)
        if not self.profiles and not self.labels['profiles'].get_children():
            self.labels['profiles'].pack_start(m3d.label(_("No saved profiles yet."), "m3d-sub", xalign=0),
                                               False, False, 0)
            self.labels['profiles'].show_all()
        elif self.profiles:
            for child in self.labels['profiles'].get_children():
                if isinstance(child, Gtk.Label):
                    self.labels['profiles'].remove(child)

    def remove_profile(self, profile):
        if profile not in self.profiles:
            return
        self.labels['profiles'].remove(self.profiles[profile]['row'])
        del self.profiles[profile]
        if not self.profiles:
            self._clear_profile()

    def _clear_profile(self):
        self.active_mesh = None
        self.mark_active()
        self.update_graph()
        self.buttons['clear'].set_sensitive(False)

    def _get_position(self, profile):
        pl = [p for p in self.profiles if p != "default"]
        if profile == "default":
            return 0
        return sorted(pl + ([profile] if profile not in pl else [])).index(profile) + ("default" in self.profiles)

    def process_update(self, action, data):
        if action != "notify_status_update":
            return
        if 'bed_mesh' in data:
            if 'profiles' in data['bed_mesh']:
                self.load_meshes()
            if 'profile_name' in data['bed_mesh']:
                prof = data['bed_mesh']['profile_name']
                if isinstance(prof, str) and prof:
                    self.activate_mesh(prof)
                else:
                    self._clear_profile()
                    if "default" in self.profiles:
                        self.update_graph(profile="default")
            elif 'probed_matrix' in data['bed_mesh'] and self.active_mesh:
                self.update_graph(profile=self.active_mesh)

    # ------------------------------------------------------------ save as
    def back(self):
        if self.show_create is True:
            self.remove_create()
            return True
        return False

    def show_create_profile(self, widget):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        for child in self.content.get_children():
            self.content.remove(child)

        if "create_profile" not in self.labels:
            self.labels['profile_name'] = Gtk.Entry(hexpand=True, text='')
            m3d.cls(self.labels['profile_name'], "m3d-bm-entry")
            self.labels['profile_name'].connect("activate", self.create_profile)
            self.labels['profile_name'].connect("touch-event", self._screen.show_keyboard)
            self.labels['profile_name'].connect("button-press-event", self._screen.show_keyboard)

            save = m3d.button(sc, "complete", _("Save"), "primary", icon_size=1.1, callback=self.create_profile)
            save.set_size_request(S(6.5), S(2.7))
            cancel = m3d.button(sc, None, _("Cancel"), callback=lambda w: self.remove_create())
            cancel.set_size_request(S(6), S(2.7))

            row = m3d.box(False, S(.5))
            row.pack_start(self.labels['profile_name'], True, True, 0)
            row.pack_start(cancel, False, False, 0)
            row.pack_start(save, False, False, 0)

            box = m3d.box(True, S(.5), "m3d-bm")
            box.set_valign(Gtk.Align.START)
            box.pack_start(m3d.label(_("Save the current mesh as a profile"), "m3d-h2", xalign=0), False, False, 0)
            box.pack_start(m3d.label(_("Name it, for example after the build plate."), "m3d-sub", xalign=0),
                           False, False, 0)
            box.pack_start(row, False, False, 0)
            self.labels['create_profile'] = box

        self.content.add(self.labels['create_profile'])
        self.content.show_all()
        self.labels['profile_name'].grab_focus_without_selecting()
        self.show_create = True

    def remove_create(self):
        if self.show_create is False:
            return
        self._screen.remove_keyboard()
        for child in self.content.get_children():
            self.content.remove(child)
        self.show_create = False
        self.content.add(self.labels['main_grid'])
        self.content.show_all()

    def create_profile(self, widget):
        name = self.labels['profile_name'].get_text().strip().replace(" ", "_")
        if not name:
            self._screen.show_popup_message(_("Enter a name first"))
            return
        if self.active_mesh is None:
            self.calibrate_mesh(widget)
        self._screen._send_action(widget, "printer.gcode.script", {"script": f"BED_MESH_PROFILE SAVE={name}"})
        self.labels['profile_name'].set_text("")
        self.remove_create()

    # ------------------------------------------------------------ actions
    def calibrate_mesh(self, widget):
        widget.set_sensitive(False)  # re-enabled when Klipper answers (calibration finished)
        self._screen.show_popup_message(_("Calibrating"), level=1)
        if self._printer.get_stat("toolhead", "homed_axes") != "xyz":
            self._screen._ws.klippy.gcode_script("G28")
        if (
            "Z_TILT_ADJUST" in self._printer.available_commands
            and not bool(self._printer.get_stat("z_tilt", "applied"))
        ):
            self._screen._ws.klippy.gcode_script("Z_TILT_ADJUST")
        if (
            "QUAD_GANTRY_LEVEL" in self._printer.available_commands
            and not bool(self._printer.get_stat("quad_gantry_level", "applied"))
        ):
            self._screen._ws.klippy.gcode_script("QUAD_GANTRY_LEVEL")
        self._screen._send_action(widget, "printer.gcode.script", {"script": "BED_MESH_CALIBRATE"})

    def send_clear_mesh(self, widget):
        self._screen._send_action(widget, "printer.gcode.script", {"script": "BED_MESH_CLEAR"})

    def send_load_mesh(self, widget, profile):
        self._screen._send_action(widget, "printer.gcode.script", {"script": KlippyGcodes.bed_mesh_load(profile)})

    def send_save_mesh(self, widget, profile):
        self._screen._send_action(widget, "printer.gcode.script", {"script": KlippyGcodes.bed_mesh_save(profile)})

    def ask_remove(self, widget, profile):
        buttons = [
            {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL},
            {"name": _("Delete"), "response": Gtk.ResponseType.OK, "style": "dialog-error"},
        ]
        m3d.sheet(self._screen, _("Delete profile %s?") % profile,
                  _("The saved mesh is removed. Save the printer config afterwards to make it permanent."),
                  buttons, self._remove_response, profile)

    def _remove_response(self, dialog, response_id, profile):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.OK:
            self._screen._send_action(None, "printer.gcode.script",
                                      {"script": KlippyGcodes.bed_mesh_remove(profile)})
            self.remove_profile(profile)
