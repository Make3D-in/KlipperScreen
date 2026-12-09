# -*- coding: utf-8 -*-
"""Macros: one card per macro with a readable name and a Run button.
Macros that take parameters get a small field per parameter (the default is shown greyed).
"Show / hide" picks which macros appear here."""
import logging
import re

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402

PARAM_RE = re.compile(r'params\.(?P<param>[a-zA-Z0-9_]+)'
                      r'(?:\s*\|\s*default\(\s*(?P<default>[^\)]+)\s*\))?'
                      r'(?:\s*\|\s*(?P<type_hint>[a-zA-Z]+))?')
GCODE_RE = re.compile(r'^[GM]\d{1,4}$')
KNOWN = {"M600": "Filament change", "G28": "Home all axes", "G29": "Bed leveling", "M84": "Motors off"}


class Panel(ScreenPanel):
    def __init__(self, screen, title):
        super().__init__(screen, title or _("Macros"))
        sc = screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        self.sort_reverse = False
        self.options = {}
        self.macros = {}
        self.menu = ['macros_menu']
        self.cols = 1 if (sc.vertical_mode or sc.width < 600) else 2

        # ---- top bar: count, sort, show / hide
        top = m3d.box(False, S(.5), "m3d-macrohead")
        self.count = m3d.label("", "m3d-note", xalign=0, ellipsize=True)
        self.count.set_hexpand(True)
        self.count.set_size_request(1, -1)
        self.sort_btn = m3d.button(sc, None, "A–Z", "m3d-headbtn", callback=self.change_sort)
        show = m3d.button(sc, "settings", _("Show / hide"), "m3d-headbtn", icon_size=1.0,
                          callback=self.load_menu, args=('options', _("Show / hide")))
        for b in (self.sort_btn, show):
            b.set_size_request(-1, S(2.3))
        top.pack_start(self.count, True, True, 0)
        top.pack_start(self.sort_btn, False, False, 0)
        top.pack_start(show, False, False, 0)

        self.labels['macros'] = Gtk.Grid(row_spacing=S(.45), column_spacing=S(.45), column_homogeneous=True)
        self.labels['macros'].set_valign(Gtk.Align.START)
        self.labels['macros_list'] = self._gtk.ScrolledWindow()
        self.labels['macros_list'].set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.labels['macros_list'].add(self.labels['macros'])

        self.labels['macros_menu'] = m3d.box(True, S(.4), "m3d-macros")
        self.labels['macros_menu'].set_vexpand(True)
        self.labels['macros_menu'].pack_start(top, False, False, 0)
        self.labels['macros_menu'].pack_start(self.labels['macros_list'], True, True, 0)
        self.content.add(self.labels['macros_menu'])

        self.labels['options'] = Gtk.Grid(row_spacing=S(.45), column_spacing=S(.45), column_homogeneous=True)
        self.labels['options'].set_valign(Gtk.Align.START)
        self.labels['options_menu'] = self._gtk.ScrolledWindow()
        self.labels['options_menu'].set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        m3d.cls(self.labels['options_menu'], "m3d-macros")
        self.labels['options_menu'].add(self.labels['options'])

    def activate(self):
        self.reload_macros()

    # ------------------------------------------------------------ build
    @staticmethod
    def pretty(macro):
        if GCODE_RE.match(macro):
            return macro
        return macro.replace("_", " ").strip().capitalize()

    def add_gcode_macro(self, macro):
        section = self._printer.get_macro(macro)
        if not section:
            logging.debug(f"Couldn't load {macro}\n{section}")
            return
        if "rename_existing" in section:
            return
        if "gcode" not in section:
            logging.error(f"gcode not found in {macro}\n{section}")
            return
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731

        card = m3d.box(True, S(.45), "m3d-macro")
        card.set_valign(Gtk.Align.START)
        top = m3d.box(False, S(.6))
        icon = m3d.image(sc, "macros", S(1.3), m3d.pal(sc)["accent"])
        icon_bg = m3d.box(False, 0, "m3d-macro-ic")
        icon_bg.set_valign(Gtk.Align.CENTER)
        icon_bg.pack_start(icon, True, True, 0)
        top.pack_start(icon_bg, False, False, 0)

        txt = m3d.box(True, 0)
        txt.set_valign(Gtk.Align.CENTER)
        txt.set_size_request(1, -1)
        nice = self.pretty(macro)
        txt.pack_start(m3d.label(nice, "m3d-nm", xalign=0, ellipsize=True), False, False, 0)
        sub = KNOWN.get(macro) if nice == macro else macro
        if sub:
            txt.pack_start(m3d.label(sub, "m3d-sub", xalign=0, ellipsize=True), False, False, 0)
        top.pack_start(txt, True, True, 0)

        run = m3d.button(sc, "play", _("Run"), "m3d-run", icon_size=1.15, color="#ffffff",
                         callback=self.run_gcode_macro, args=(macro,))
        run.set_valign(Gtk.Align.CENTER)
        run.set_size_request(S(5.2), S(2.5))
        top.pack_end(run, False, False, 0)
        card.pack_start(top, False, False, 0)

        params = {}
        for line in section["gcode"].split("\n"):
            line = line.strip()
            if not (line.startswith("{") and "params." in line):
                continue
            found = PARAM_RE.search(line)
            if not found or found["param"] in params:
                continue
            params[found["param"]] = self.param_entry(found["default"] or "", found["type_hint"] or "")

        if params:
            fields = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                 column_spacing=S(.4), row_spacing=S(.3), min_children_per_line=2,
                                 max_children_per_line=3 if self.cols == 1 else 2)
            for name, entry in params.items():
                fld = m3d.box(True, S(.15))
                fld.pack_start(m3d.label(name.replace("_", " ").lower(), "m3d-pname", xalign=0, ellipsize=True),
                               False, False, 0)
                fld.pack_start(entry, False, False, 0)
                fields.add(fld)
            card.pack_start(fields, False, False, 0)

        self.macros[macro] = {"row": card, "params": params}

    def param_entry(self, default, type_hint):
        entry = Gtk.Entry(placeholder_text=default.strip("'\" "))
        entry.set_width_chars(4)
        m3d.cls(entry, "m3d-param")
        if type_hint == "int":
            entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
            entry.set_input_hints(Gtk.InputHints.NO_EMOJI)
            entry.get_style_context().add_class("active")
        elif type_hint == "float":
            entry.set_input_purpose(Gtk.InputPurpose.NUMBER)
            entry.set_input_hints(Gtk.InputHints.EMOJI)
            entry.get_style_context().add_class("active")
        else:
            entry.set_input_purpose(Gtk.InputPurpose.ALPHA)
            entry.set_input_hints(Gtk.InputHints.NONE)
        icon = self._gtk.PixbufFromIcon("hashtag")
        entry.set_icon_from_pixbuf(Gtk.EntryIconPosition.SECONDARY, icon)
        entry.connect("icon-press", self.on_icon_pressed)
        entry.connect("touch-event", self.show_keyboard)
        entry.connect("button-press-event", self.show_keyboard)
        entry.connect("focus-out-event", self._screen.remove_keyboard)
        return entry

    # ------------------------------------------------------------ keyboard
    def show_keyboard(self, entry, event):
        self._screen.show_keyboard(entry, event)
        GLib.timeout_add(100, self.scroll_to_entry, entry)

    def scroll_to_entry(self, entry):
        y = entry.translate_coordinates(self.labels['macros'], 0, 0)
        if y:
            self.labels['macros_list'].get_vadjustment().set_value(max(0, y[1] - 50))
        return False

    def on_icon_pressed(self, entry, icon_pos, event):
        entry.grab_focus()
        self._screen.remove_keyboard()
        if entry.get_input_purpose() == Gtk.InputPurpose.ALPHA:
            if entry.get_input_hints() in (Gtk.InputHints.NONE, Gtk.InputHints.EMOJI):
                entry.set_input_purpose(Gtk.InputPurpose.NUMBER)
            else:
                entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
            entry.get_style_context().add_class("active")
        else:
            entry.set_input_purpose(Gtk.InputPurpose.ALPHA)
            entry.get_style_context().remove_class("active")
        self.show_keyboard(entry, event)

    # ------------------------------------------------------------ actions
    def run_gcode_macro(self, widget, macro):
        params = ""
        for param, entry in self.macros[macro]["params"].items():
            entry.set_sensitive(False)  # move focus away so the keyboard does not reopen
            entry.set_sensitive(True)
            value = entry.get_text()
            if value:
                params += f' {param}{value}' if GCODE_RE.match(macro) else f' {param}={value}'
        self._screen.show_popup_message(f"{macro}{params}", 1)
        self._screen._send_action(widget, "printer.gcode.script", {"script": f"{macro}{params}"})

    def change_sort(self, widget):
        self.sort_reverse ^= True
        m3d.set_button_text(self.sort_btn, "Z–A" if self.sort_reverse else "A–Z")
        GLib.idle_add(self.reload_macros)

    # ------------------------------------------------------------ list
    def reload_macros(self):
        for grid in (self.labels['macros'], self.labels['options']):
            for child in grid.get_children():
                grid.remove(child)
        self.macros = {}
        self.options = {}
        self.load_gcode_macros()
        return False

    def load_gcode_macros(self):
        section = f"displayed_macros {self._screen.connected_printer}"
        all_macros = self._printer.get_gcode_macros()
        for macro in all_macros:
            self.options[macro] = {"name": macro, "section": section, "type": "binary"}
            show = self._config.get_config().getboolean(section, macro.lower(), fallback=True)
            if macro not in self.macros and show:
                self.add_gcode_macro(macro)

        for i, macro in enumerate(sorted(self.options, key=str.casefold)):
            self.labels['options'].attach(self.option_row(macro, section), i % self.cols, i // self.cols, 1, 1)

        macros = sorted(self.macros, reverse=self.sort_reverse, key=str.casefold)
        hidden = len(all_macros) - len(macros)
        text = _("%d macros") % len(macros) if len(macros) != 1 else _("1 macro")
        if hidden > 0:
            text += "  ·  " + _("%d hidden") % hidden
        self.count.set_text(text)

        grid = self.labels['macros']
        if not macros:
            grid.attach(m3d.label(_("No macros to show. Use Show / hide to pick some."), "m3d-muted"), 0, 0, 1, 1)
        # simple macros fill the columns; a macro with parameters gets a full-width row of its own
        row = col = 0
        for macro in macros:
            wide = bool(self.macros[macro]["params"]) and self.cols > 1
            if wide and col:
                row, col = row + 1, 0
            grid.attach(self.macros[macro]["row"], col, row, self.cols if wide else 1, 1)
            col = 0 if wide else col + 1
            if wide or col >= self.cols:
                row, col = row + 1, 0
        grid.show_all()

    def option_row(self, macro, section):
        S = lambda k: m3d.S(self._screen, k)  # noqa: E731
        row = m3d.box(False, S(.6), "m3d-macro")
        txt = m3d.box(True, 0)
        txt.set_valign(Gtk.Align.CENTER)
        txt.set_size_request(1, -1)
        nice = self.pretty(macro)
        txt.pack_start(m3d.label(nice, "m3d-nm", xalign=0, ellipsize=True), False, False, 0)
        sub = KNOWN.get(macro) if nice == macro else macro
        if sub:
            txt.pack_start(m3d.label(sub, "m3d-sub", xalign=0, ellipsize=True), False, False, 0)
        row.pack_start(txt, True, True, 0)
        switch = Gtk.Switch(active=self._config.get_config().getboolean(section, macro.lower(), fallback=True))
        switch.set_valign(Gtk.Align.CENTER)
        switch.connect("notify::active", self.switch_config_option, section, macro.lower())
        row.pack_end(switch, False, False, 0)
        row.set_size_request(-1, S(3.0))
        return row

    def back(self):
        if len(self.menu) > 1:
            self.unload_menu()
            self.reload_macros()
            return True
        return False
