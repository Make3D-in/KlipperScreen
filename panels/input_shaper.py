# -*- coding: utf-8 -*-
"""Input shaper: automatic calibration with the accelerometer, or set the X / Y shaper by hand."""
import re

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ks_includes import make3d_ui as m3d  # noqa: E402
from ks_includes.screen_panel import ScreenPanel  # noqa: E402

# X and Y frequencies
XY_FREQ = [
    {'name': 'X', 'config': 'shaper_freq_x', 'min': 0, 'max': 133},
    {'name': 'Y', 'config': 'shaper_freq_y', 'min': 0, 'max': 133},
]
SHAPERS = ['zv', 'mzv', 'zvd', 'ei', '2hump_ei', '3hump_ei']


class Panel(ScreenPanel):
    def __init__(self, screen, title):
        super().__init__(screen, title or _("Input Shaper"))
        sc = screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        self.freq_xy_adj = {}
        self.freq_lbl = {}
        self.type_btn = {}
        self.shaper_type = {'shaper_type_x': SHAPERS[0], 'shaper_type_y': SHAPERS[0]}
        self.calibrating_axis = None

        root = m3d.box(True, S(.5), "m3d-is")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # ---- automatic
        auto = m3d.box(sc.vertical_mode, S(.6), "m3d-is-card")
        head = m3d.box(False, S(.6))
        ic = m3d.box(False, 0, "m3d-macro-ic")
        ic.set_valign(Gtk.Align.CENTER)
        ic.pack_start(m3d.image(sc, "input-shaper", S(1.4), m3d.pal(sc)["accent"]), True, True, 0)
        head.pack_start(ic, False, False, 0)
        txt = m3d.box(True, 0)
        txt.set_valign(Gtk.Align.CENTER)
        txt.set_size_request(1, -1)
        txt.pack_start(m3d.label(_("Automatic calibration"), "m3d-nm", xalign=0, ellipsize=True), False, False, 0)
        self.auto_state = m3d.label(_("Looking for the accelerometer..."), "m3d-sub", xalign=0, ellipsize=True)
        txt.pack_start(self.auto_state, False, False, 0)
        head.pack_start(txt, True, True, 0)
        auto.pack_start(head, True, True, 0)
        btns = m3d.box(False, S(.4), homogeneous=True)
        self.auto_btns = []
        for text, method in ((_("Measure X"), "x"), (_("Measure Y"), "y"), (_("Both"), "both")):
            b = m3d.button(sc, None, text, "primary" if method == "both" else None,
                           callback=self.start_calibration, args=(method,))
            b.set_size_request(S(5.2), S(2.5))
            b.set_sensitive(False)
            self.auto_btns.append(b)
            btns.pack_start(b, True, True, 0)
        btns.set_valign(Gtk.Align.CENTER)
        auto.pack_start(btns, False, False, 0)
        root.pack_start(auto, False, False, 0)

        # ---- manual
        cap = m3d.box(False, S(.5))
        cap.pack_start(m3d.label(_("Manual"), "m3d-bm-cap", xalign=0), False, False, 0)
        note = m3d.label(_("Applied now; edit printer.cfg to keep it after a restart."), "m3d-sub",
                         xalign=1, ellipsize=True)
        note.set_size_request(1, -1)
        cap.pack_start(note, True, True, 0)
        root.pack_start(cap, False, False, 0)

        for dim in XY_FREQ:
            axis = dim['name'].lower()
            row = m3d.box(False, S(.5), "m3d-is-row")
            badge = m3d.label(dim['name'], "m3d-is-axis", f"m3d-axis-{axis}")
            badge.set_valign(Gtk.Align.CENTER)
            row.pack_start(badge, False, False, 0)

            self.freq_xy_adj[dim['config']] = Gtk.Adjustment(0, dim['min'], dim['max'], 0.1)
            self.freq_xy_adj[dim['config']].connect("value-changed", self.show_freq, dim['config'])
            minus = m3d.button(sc, "sub", None, "m3d-fanstep", icon_size=1.0,
                               callback=self.nudge, args=(dim['config'], -1))
            plus = m3d.button(sc, "add", None, "m3d-fanstep", icon_size=1.0,
                              callback=self.nudge, args=(dim['config'], 1))
            scale = Gtk.Scale(adjustment=self.freq_xy_adj[dim['config']], digits=1, hexpand=True,
                              draw_value=False, has_origin=True)
            m3d.cls(scale, "m3d-is-scale")
            scale.set_valign(Gtk.Align.CENTER)
            scale.connect("button-release-event", self.set_opt_value, dim['config'])
            self.freq_lbl[dim['config']] = m3d.label("--", "m3d-is-freq")
            self.freq_lbl[dim['config']].set_size_request(S(5.2), -1)
            self.show_freq(self.freq_xy_adj[dim['config']], dim['config'])
            for b in (minus, plus):
                b.set_size_request(S(2.4), S(2.4))
                b.set_valign(Gtk.Align.CENTER)

            slug = dim['config'].replace('_freq_', '_type_')
            self.type_btn[slug] = m3d.button(sc, None, SHAPERS[0].upper(), "m3d-is-type",
                                             callback=self.choose_type, args=(slug,))
            self.type_btn[slug].set_size_request(S(5.4), S(2.4))
            self.type_btn[slug].set_valign(Gtk.Align.CENTER)

            row.pack_start(minus, False, False, 0)
            row.pack_start(self.freq_lbl[dim['config']], False, False, 0)
            row.pack_start(plus, False, False, 0)
            if not sc.vertical_mode and sc.width >= 600:
                row.pack_start(scale, True, True, 0)
            else:
                self.freq_lbl[dim['config']].set_hexpand(True)
            row.pack_end(self.type_btn[slug], False, False, 0)
            root.pack_start(row, False, False, 0)

        self.status = m3d.label("", "m3d-sub", xalign=0, ellipsize=True)
        self.status.set_size_request(1, -1)
        root.pack_start(self.status, False, False, 0)
        self.content.add(root)

    # ------------------------------------------------------------ manual
    def show_freq(self, adj, config):
        self.freq_lbl[config].set_text(f"{adj.get_value():.1f} Hz")

    def nudge(self, widget, config, delta):
        adj = self.freq_xy_adj[config]
        adj.set_value(round(adj.get_value() + delta))
        self.set_opt_value(widget, config)

    def choose_type(self, widget, slug):
        sc = self._screen
        S = lambda k: m3d.S(sc, k)  # noqa: E731
        grid = Gtk.Grid(row_spacing=S(.5), column_spacing=S(.5), column_homogeneous=True, row_homogeneous=True)
        grid.set_vexpand(True)
        cols = 2 if sc.vertical_mode else 3
        for i, shaper in enumerate(SHAPERS):
            b = m3d.button(sc, None, shaper.upper(), "m3d-mode-btn",
                           "selected" if shaper == self.shaper_type[slug] else None)
            b.set_size_request(-1, S(3))
            b.connect("clicked", self.set_type, slug, shaper)
            grid.attach(b, i % cols, i // cols, 1, 1)
        buttons = [{"name": _("Close"), "response": Gtk.ResponseType.CANCEL}]
        axis = slug[-1].upper()
        self._type_dialog = m3d.sheet(sc, _("Shaper type") + f" {axis}", grid, buttons,
                                      lambda d, r: self._gtk.remove_dialog(d))

    def set_type(self, widget, slug, shaper, send=True):
        self.shaper_type[slug] = shaper
        m3d.set_button_text(self.type_btn[slug], shaper.upper())
        if getattr(self, "_type_dialog", None):
            self._gtk.remove_dialog(self._type_dialog)
            self._type_dialog = None
        if send:
            self.set_opt_value(widget, slug)

    def set_opt_value(self, widget, opt, *args):
        shaper_freq_x = self.freq_xy_adj['shaper_freq_x'].get_value()
        shaper_freq_y = self.freq_xy_adj['shaper_freq_y'].get_value()
        self._screen._ws.klippy.gcode_script(
            f'SET_INPUT_SHAPER '
            f'SHAPER_FREQ_X={shaper_freq_x} '
            f'SHAPER_TYPE_X={self.shaper_type["shaper_type_x"]} '
            f'SHAPER_FREQ_Y={shaper_freq_y} '
            f'SHAPER_TYPE_Y={self.shaper_type["shaper_type_y"]}'
        )

    # ------------------------------------------------------------ automatic
    def set_auto(self, text, ready):
        self.auto_state.set_text(text)
        for b in self.auto_btns:
            b.set_sensitive(ready)

    def start_calibration(self, widget, method):
        if self._printer.get_stat("toolhead", "homed_axes") != "xyz":
            self._screen._ws.klippy.gcode_script("G28")
        self.calibrating_axis = method
        script = {"x": 'SHAPER_CALIBRATE AXIS=X', "y": 'SHAPER_CALIBRATE AXIS=Y', "both": 'SHAPER_CALIBRATE'}[method]
        self._screen._send_action(widget, "printer.gcode.script", {"script": script})
        self.set_auto(_('Calibrating') + '... ' + _("the printer will shake, this takes a few minutes"), False)

    def save_config(self):
        script = {"script": "SAVE_CONFIG"}
        self._screen._confirm_send_action(
            None,
            _("Save configuration?") + "\n\n" + _("Klipper will reboot"),
            "printer.gcode.script",
            script
        )

    def activate(self):
        # This will return the current values
        self._screen._ws.klippy.gcode_script('SET_INPUT_SHAPER')
        # Check for the accelerometer
        self._screen._ws.klippy.gcode_script('ACCELEROMETER_QUERY')
        # Send at least two commands, with my accelerometer the first command after a reboot will fail
        self._screen._ws.klippy.gcode_script('MEASURE_AXES_NOISE')

    def process_update(self, action, data):
        if action != "notify_gcode_response":
            return
        self.status.set_text(f"{data.replace('shaper_', '').replace('damping_', '')}")
        data = data.lower()
        if 'got 0' in data:
            self.set_auto(_('Check the accelerometer wiring'), False)
        if 'unknown command:"accelerometer_query"' in data:
            self.set_auto(_('No accelerometer configured'), False)
        if 'adxl345 values' in data or 'axes noise' in data:
            self.set_auto(_('Accelerometer found, ready'), True)
        # Recommended shaper_type_y = ei, shaper_freq_y = 48.4 Hz
        if 'recommended shaper_type_' in data:
            results = re.search(r'shaper_type_(?P<axis>[xy])\s*=\s*(?P<shaper_type>.*?), shaper_freq_.\s*=\s*('
                                r'?P<shaper_freq>[0-9.]+)', data)
            if results:
                self.apply_result(results)
                if self.calibrating_axis == results['axis'] or (
                        self.calibrating_axis == "both" and results['axis'] == 'y'):
                    self.set_auto(_('Calibrated'), True)
                    self.save_config()
        # shaper_type_y:ei shaper_freq_y:48.400 damping_ratio_y:0.100000
        if 'shaper_type_' in data:
            if results := re.search(
                r'shaper_type_(?P<axis>[xy]):(?P<shaper_type>.*?) shaper_freq_.:('
                r'?P<shaper_freq>[0-9.]+)',
                data,
            ):
                self.apply_result(results)

    def apply_result(self, results):
        axis = results['axis']
        self.freq_xy_adj['shaper_freq_' + axis].set_value(float(results['shaper_freq']))
        if results['shaper_type'] in SHAPERS:
            self.set_type(None, 'shaper_type_' + axis, results['shaper_type'], send=False)
