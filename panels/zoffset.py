# -*- coding: utf-8 -*-
"""Z offset (babystepping) - opened from the Z offset button while printing."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402

STEPS = ["0.01", "0.05", "0.1", "0.2"]


class Panel(ScreenPanel):
    step = "0.01"

    def __init__(self, screen, title=None, **kwargs):
        super().__init__(screen, title or _("Z offset"))
        sc = screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        portrait = sc.vertical_mode
        self.z = self._current()
        if getattr(sc, "m3d_z_saved", None) is None or getattr(sc, "m3d_z_file", None) != self._file():
            sc.m3d_z_saved = self.z
            sc.m3d_z_file = self._file()

        root = m3d.box(True, S(.6), "m3d-zo")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # top bar
        top = m3d.box(False, S(.6), "m3d-topbar")
        back = m3d.button(sc, "back", _("Back"), "m3d-back", "primary", icon_size=1.2, color="#ffffff", callback=lambda w: sc._menu_go_back())
        top.pack_start(back, False, False, 0)
        top.pack_start(m3d.label(_("Z offset"), "m3d-h2", xalign=0), True, True, 0)
        top.pack_end(m3d.label("● " + _("Applied live while printing"), "m3d-note"), False, False, 0)
        root.pack_start(top, False, False, 0)

        # Lower | view | Raise
        lower = self._zbtn("z-closer", _("Lower"), _("closer to bed"), "-")
        raise_ = self._zbtn("z-farther", _("Raise"), _("away from bed"), "+")
        view = m3d.box(True, S(.3), "m3d-zo-view")
        view.set_hexpand(True)
        numrow = m3d.box(False, S(.25))
        numrow.set_halign(Gtk.Align.CENTER)
        self.num = m3d.label("", "m3d-zo-num")
        numrow.pack_start(self.num, False, False, 0)
        unit = m3d.label("mm", "m3d-zo-unit")
        unit.set_valign(Gtk.Align.END)
        unit.set_margin_bottom(S(.45))
        numrow.pack_start(unit, False, False, 0)
        view.pack_start(numrow, False, False, 0)
        gap = m3d.box(True, 0)
        gap.set_vexpand(True)
        gap.set_valign(Gtk.Align.END)
        self.nozzle = m3d.image(sc, "nozzle", S(2.3))
        self.nozzle.set_halign(Gtk.Align.CENTER)
        gap.pack_start(self.nozzle, False, False, 0)
        bed = Gtk.DrawingArea()
        bed.set_size_request(S(7), S(.35))
        bed.set_halign(Gtk.Align.CENTER)
        bed.connect("draw", self._draw_bed)
        gap.pack_start(bed, False, False, 0)
        view.pack_start(gap, True, True, 0)
        self.saved = m3d.label("", "m3d-zo-saved")
        view.pack_start(self.saved, False, False, 0)

        if portrait:
            main = m3d.box(True, S(.6))
            main.pack_start(view, True, True, 0)
            row = m3d.box(False, S(.6), homogeneous=True)
            row.pack_start(lower, True, True, 0)
            row.pack_start(raise_, True, True, 0)
            row.set_size_request(-1, S(6))
            main.pack_start(row, False, False, 0)
        else:
            main = Gtk.Grid(column_spacing=S(.6), column_homogeneous=False)
            main.set_vexpand(True)
            for w in (lower, raise_):
                w.set_size_request(int(sc.width * .26), -1)
            main.attach(lower, 0, 0, 1, 1)
            main.attach(view, 1, 0, 1, 1)
            main.attach(raise_, 2, 0, 1, 1)
        root.pack_start(main, True, True, 0)

        # step + undo + save
        foot = m3d.box(portrait, S(.6))
        seg = m3d.box(False, S(.2), "m3d-seg", homogeneous=True)
        seg.set_hexpand(True)
        self.step_btns = {}
        for st in STEPS:
            b = m3d.button(sc, None, f"{st} mm", "m3d-segbtn", callback=self.set_step, args=(st,))
            self.step_btns[st] = b
            seg.pack_start(b, True, True, 0)
        foot.pack_start(seg, True, True, 0)
        acts = m3d.box(False, S(.4))
        self.undo = m3d.button(sc, "refresh", None, icon_size=1.4, callback=self.do_undo)
        self.save = m3d.button(sc, "complete", _("Save"), "primary", icon_size=1.3, color="#ffffff",
                               callback=self.ask_save)
        self.save.set_size_request(S(6.5), S(2.8))
        self.undo.set_size_request(S(3), S(2.8))
        acts.pack_start(self.undo, False, False, 0)
        acts.pack_start(self.save, True, True, 0)
        foot.pack_start(acts, False, False, 0)
        root.pack_start(foot, False, False, 0)

        self.content.add(root)
        self.set_step(None, Panel.step)
        self.refresh()

    # ---------------------------------------------------------------- helpers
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
        b.connect("clicked", self.adjust, direction)
        return b

    def _draw_bed(self, widget, cr):
        p = m3d.pal(self._screen)["muted"].lstrip("#")
        cr.set_source_rgb(*(int(p[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        r = h / 2
        cr.arc(r, r, r, 1.5708, 4.7124)
        cr.arc(w - r, r, r, -1.5708, 1.5708)
        cr.fill()

    def _current(self):
        origin = self._printer.get_stat("gcode_move", "homing_origin")
        return float(origin[2]) if isinstance(origin, (list, tuple)) and len(origin) > 2 else 0.0

    def _file(self):
        return self._printer.get_stat("print_stats", "filename") or ""

    def refresh(self):
        sc = self._screen
        self.num.set_text(m3d.fmt_offset(self.z))
        changed = abs(self.z - sc.m3d_z_saved) > 1e-6
        self.saved.set_text(f"{_('Saved')}: {m3d.fmt_offset(sc.m3d_z_saved)} mm" if changed else _("Saved"))
        self.undo.set_sensitive(changed)
        self.save.set_sensitive(changed)
        lift = max(-.6, min(2.2, .6 + self.z * 6))
        self.nozzle.set_margin_bottom(max(0, int(m3d.fs(sc) * lift)))

    # ---------------------------------------------------------------- actions
    def set_step(self, widget, step):
        Panel.step = step
        for st, b in self.step_btns.items():
            ctx = b.get_style_context()
            (ctx.add_class if st == step else ctx.remove_class)("selected")

    def adjust(self, widget, direction):
        self.z += float(Panel.step) * (1 if direction == "+" else -1)
        self.refresh()
        self._screen._ws.klippy.gcode_script(f"SET_GCODE_OFFSET Z_ADJUST={direction}{Panel.step} MOVE=1")

    def do_undo(self, widget):
        self.z = self._screen.m3d_z_saved
        self.refresh()
        self._screen._ws.klippy.gcode_script(f"SET_GCODE_OFFSET Z={self.z:.4f} MOVE=1")

    def _apply_cmd(self):
        cmds = self._printer.available_commands
        if "Z_OFFSET_APPLY_ENDSTOP" in cmds and "Z_OFFSET_APPLY_PROBE" not in cmds:
            return "Z_OFFSET_APPLY_ENDSTOP", _("endstop")
        return "Z_OFFSET_APPLY_PROBE", _("probe")

    def ask_save(self, widget):
        cmd, target = self._apply_cmd()
        printing = self._printer.state in ("printing", "paused")
        text = (_("It is kept as a change to printer.cfg and written when the print ends.") if printing
                else _("It is written to printer.cfg and Klipper restarts."))
        buttons = [{"name": _("Save"), "response": Gtk.ResponseType.OK, "style": "dialog-primary"},
                   {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL}]
        m3d.sheet(self._screen, f"{_('Save')} {m3d.fmt_offset(self.z)} mm {_('to the')} {target}?", text,
                  buttons, self.save_confirm, cmd, printing)

    def save_confirm(self, dialog, response_id, cmd, printing):
        self._gtk.remove_dialog(dialog)
        if response_id != Gtk.ResponseType.OK:
            return
        self._screen._ws.klippy.gcode_script(cmd)
        if printing:
            # SAVE_CONFIG restarts Klipper, so the print-finished screen offers it instead
            self._screen.m3d_pending_save = True
        else:
            self._screen._ws.klippy.gcode_script("SAVE_CONFIG")
        self._screen.m3d_z_saved = self.z
        self.refresh()
        self._screen.show_popup_message(_("Z offset saved"), 1)

    def process_update(self, action, data):
        if action == "notify_status_update" and isinstance(data, dict) and "gcode_move" in data \
                and "homing_origin" in data["gcode_move"]:
            self.z = float(data["gcode_move"]["homing_origin"][2])
            self.refresh()

    def activate(self):
        self.z = self._current()
        self.refresh()
