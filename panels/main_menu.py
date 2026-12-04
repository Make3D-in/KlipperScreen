# -*- coding: utf-8 -*-
"""Home (idle): printer photo, nozzle + bed, Preheat, and the last G-code with Print again."""
import glob
import logging
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402


def safe_float(val):
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


class Panel(ScreenPanel):
    def __init__(self, screen, title, items=None):
        super().__init__(screen, title)
        self.labels = {}
        self._thumbnail_filename = None
        s = lambda k: m3d.S(screen, k)  # noqa: E731
        fs = m3d.fs(screen)
        portrait = screen.vertical_mode
        compact = screen.width <= 520 and screen.height <= 360

        # space left between header and tabs
        avail_h = screen.height - fs * 2.6 - fs * (2.4 if compact else 4.5) - s(1.1)

        root = m3d.box(portrait, s(.9), "m3d-home")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # ---- printer photo
        if portrait:
            ph_h, ph_w = int(avail_h * .36), screen.width - s(2)
        else:
            ph_h, ph_w = int(avail_h), int(screen.width * (.34 if compact else .42))
        # same printer photo in every theme (light themes ship a different one)
        m3d_photo = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                 "styles", "_make3d", "images", "printer.png")
        pb = self._gtk.PixbufFromFile(m3d_photo, ph_w, ph_h) if os.path.exists(m3d_photo) else None
        photo = Gtk.Image.new_from_pixbuf(pb) if pb is not None else self._gtk.Image("printer", ph_w, ph_h)
        photo.set_valign(Gtk.Align.CENTER)
        photo.set_halign(Gtk.Align.CENTER)
        root.pack_start(photo, False, False, 0)

        right = m3d.box(True, s(.7))
        right.set_hexpand(True)
        right.set_size_request(1, -1)  # never wider than what is left of the screen
        right.set_valign(Gtk.Align.CENTER if not portrait else Gtk.Align.FILL)

        # ---- nozzle + bed readings (tap -> Temps)
        readings = m3d.box(False, s(.6), homogeneous=True)
        for key, icon, name in (("extruder", "nozzle", _("Nozzle")), ("heater_bed", "bed", _("Bed"))):
            btn = Gtk.Button(can_focus=False)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            m3d.cls(btn, "m3d-btn", "ghost", "m3d-reading")
            inner = m3d.box(False, s(.5))
            inner.pack_start(m3d.image(screen, icon, s(1.6 if compact else 2.1)), False, False, 0)
            txt = m3d.box(True, 0)
            txt.set_valign(Gtk.Align.CENTER)
            # name and target share the small top line, the big reading sits alone below:
            # setting a target never makes the card wider
            top = m3d.box(False, s(.35))
            top.pack_start(m3d.label(name, "m3d-name", xalign=0), False, False, 0)
            self.labels[f"{key}_tgt"] = m3d.label("", "m3d-target", xalign=0, ellipsize=True)
            top.pack_start(self.labels[f"{key}_tgt"], True, True, 0)
            txt.pack_start(top, False, False, 0)
            self.labels[f"{key}_cur"] = m3d.label("--°", "m3d-big", xalign=0)
            txt.pack_start(self.labels[f"{key}_cur"], False, False, 0)
            txt.set_size_request(1, -1)
            inner.pack_start(txt, True, True, 0)
            btn.add(inner)
            btn.connect("clicked", self.open_temps)
            readings.pack_start(btn, True, True, 0)
        right.pack_start(readings, False, False, 0)

        preheat = m3d.button(screen, "heat-up", _("Preheat"), "m3d-preheat", icon_size=1.3)
        preheat.set_halign(Gtk.Align.START)
        preheat.connect("clicked", self.show_preheat)
        right.pack_start(preheat, False, False, 0)

        # ---- last G-code card
        file_card = m3d.card("m3d-lastfile", vertical=False, spacing=s(.8))
        self.thumb_size = s(3.6 if compact else 4.8)
        self.labels['thumbnail'] = Gtk.Image()
        self.labels['thumbnail'].set_size_request(self.thumb_size, self.thumb_size)
        thumb_frame = m3d.box(False, 0, "m3d-thumb")
        thumb_frame.pack_start(self.labels['thumbnail'], True, True, 0)
        thumb_frame.set_valign(Gtk.Align.CENTER)
        file_card.pack_start(thumb_frame, False, False, 0)
        col = m3d.box(True, s(.3))
        col.set_valign(Gtk.Align.CENTER)
        col.set_hexpand(True)
        self.labels['file_hint'] = m3d.label(_("Last file"), "m3d-sub", xalign=0, ellipsize=True)
        self.labels['file_name'] = m3d.label(_("No G-code yet"), "m3d-fname", xalign=0, ellipsize=True)
        col.pack_start(self.labels['file_hint'], False, False, 0)
        col.pack_start(self.labels['file_name'], False, False, 0)
        btns = m3d.box(False, s(.5))
        self.labels['print_again'] = m3d.button(screen, "resume", _("Print again"), "primary", icon_size=1.2,
                                                color="#ffffff", callback=self.print_again)
        browse = m3d.button(screen, "files", None if compact else _("Files"), icon_size=1.2,
                            callback=lambda w: self._screen.base_panel.tab_clicked(w, "print"))
        btns.pack_start(self.labels['print_again'], False, False, 0)
        btns.pack_start(browse, False, False, 0)
        col.pack_start(btns, False, False, 0)
        file_card.pack_start(col, True, True, 0)
        right.pack_start(file_card, False, False, 0)

        root.pack_start(right, True, True, 0)
        self.content.add(root)
        self.update_temps()

    # ------------------------------------------------------------------ temps
    def update_temps(self):
        for key in ("extruder", "heater_bed"):
            dev = key
            if key == "extruder":
                tools = self._printer.get_tools() if self._printer else []
                dev = tools[0] if tools else "extruder"
            cur = safe_float(self._printer.get_stat(dev, "temperature")) if self._printer else None
            tgt = safe_float(self._printer.get_stat(dev, "target")) if self._printer else None
            self.labels[f"{key}_cur"].set_text(f"{cur:.0f}°" if cur is not None else "--°")
            self.labels[f"{key}_tgt"].set_text(f"→ {tgt:.0f}°" if tgt else _("off"))

    def open_temps(self, widget):
        self._screen.base_panel.tab_clicked(widget, "temperature")

    def show_preheat(self, widget):
        presets = m3d.load_presets(self._screen)
        s = lambda k: m3d.S(self._screen, k)  # noqa: E731
        grid = Gtk.Grid(row_spacing=s(.5), column_spacing=s(.5), column_homogeneous=True)
        cols = 2 if self._screen.vertical_mode or len(presets) <= 4 else 3
        for i, p in enumerate(presets):
            b = self._preset_button(p)
            b.connect("clicked", self._preheat_pick, p)
            grid.attach(b, i % cols, i // cols, 1, 1)
        buttons = [{"name": _("Cool down"), "response": Gtk.ResponseType.REJECT},
                   {"name": _("Close"), "response": Gtk.ResponseType.CANCEL}]
        self._preheat_dialog = m3d.sheet(self._screen, _("Preheat"), grid, buttons, self._preheat_response)

    def _preset_button(self, p):
        s = lambda k: m3d.S(self._screen, k)  # noqa: E731
        b = Gtk.Button(can_focus=False)
        m3d.cls(b, "m3d-btn", "m3d-chip")
        inner = m3d.box(True, s(.15))
        inner.pack_start(m3d.label(p["name"], "m3d-chipname"), False, False, 0)
        inner.pack_start(m3d.label(f"{p['extruder']:.0f}° / {p['bed']:.0f}°", "m3d-chiptemps"),
                         False, False, 0)
        b.add(inner)
        b.set_size_request(-1, s(3.4))
        return b

    def _preheat_pick(self, widget, preset):
        m3d.apply_preset(self._screen, preset)
        self._gtk.remove_dialog(self._preheat_dialog)
        self._screen.show_popup_message(f"{_('Preheating')} {preset['name']}", 1)

    def _preheat_response(self, dialog, response_id):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.REJECT:
            m3d.apply_preset(self._screen, {"extruder": 0, "bed": 0})

    # ------------------------------------------------------------------ last file
    def activate(self):
        self.update_temps()
        self.show_file_thumbnail()

    def _gcode_dirs(self):
        dirs = []
        vsd = self._printer.get_config_section("virtual_sdcard") if self._printer else None
        if vsd and "path" in vsd:
            dirs.append(os.path.expanduser(vsd["path"]))
        dirs += [os.path.expanduser("~/printer_data/gcodes"), "/home/pi/printer_data/gcodes",
                 "/home/biqu/printer_data/gcodes"]
        return [d for d in dirs if os.path.isdir(d)]

    def _get_latest_filename(self):
        """The file being printed, else the most recently changed G-code."""
        filename = self._printer.get_stat("print_stats", "filename") if self._printer else None
        if filename:
            return filename
        for d in self._gcode_dirs():
            files = glob.glob(os.path.join(d, "**", "*.gcode"), recursive=True)
            if files:
                return os.path.relpath(max(files, key=os.path.getmtime), d).replace("\\", "/")
        # fall back to Moonraker's file list (works when the G-code folder is not local)
        try:
            files = getattr(self._files, "files", {})
            if files:
                return max(files, key=lambda f: (files[f] or {}).get("modified", 0))
        except Exception as e:
            logging.debug(f"file list: {e}")
        return None

    def show_file_thumbnail(self, filename=None):
        filename = filename or self._get_latest_filename()
        self._thumbnail_filename = filename
        has = bool(filename)
        self.labels['print_again'].set_sensitive(has)
        if not has:
            self.labels['file_name'].set_text(_("No G-code yet"))
            self.labels['file_hint'].set_text(_("Upload from your slicer"))
            self._placeholder()
            return
        self.labels['file_hint'].set_text(_("Last file"))
        self.labels['file_name'].set_text(os.path.splitext(os.path.basename(filename))[0])
        pb = m3d.thumb_pixbuf(self, filename, self.thumb_size)
        if pb is not None:
            self.labels['thumbnail'].set_from_pixbuf(pb)
        else:
            # ask Moonraker once per file; a G-code without thumbnails would otherwise loop forever
            asked = getattr(self, "_meta_asked", set())
            if filename not in asked:
                asked.add(filename)
                self._meta_asked = asked
                self._files.request_metadata(filename)
            self._placeholder()

    def _placeholder(self):
        pb = m3d.file_icon_pixbuf(self._screen, int(self.thumb_size * .55))
        if pb is not None:
            self.labels['thumbnail'].set_from_pixbuf(pb)

    def print_again(self, widget):
        filename = self._thumbnail_filename
        if not filename:
            return
        name = os.path.splitext(os.path.basename(filename))[0]
        buttons = [{"name": _("Print"), "response": Gtk.ResponseType.OK, "style": "dialog-primary"},
                   {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL}]
        m3d.sheet(self._screen, f"{_('Print')} {name}?",
                  None, buttons, self._print_confirm, filename)

    def _print_confirm(self, dialog, response_id, filename):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.OK:
            self._screen._ws.klippy.print_start(filename)

    # ------------------------------------------------------------------ updates
    def process_update(self, action, data):
        if action == "notify_status_update":
            self.update_temps()
        elif action == "notify_metadata_update":
            fname = data.get("filename") if isinstance(data, dict) else None
            if fname and fname == self._thumbnail_filename:
                GLib.idle_add(self.show_file_thumbnail, fname)
        elif action == "notify_filelist_changed" and isinstance(data, dict):
            act = data.get("action")
            if act in ("create_file", "move_file"):
                GLib.idle_add(self.show_file_thumbnail, data.get("item", {}).get("path"))
            elif act in ("delete_file", "delete_directory"):
                GLib.idle_add(self.show_file_thumbnail, None)
