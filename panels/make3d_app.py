"""
KlipperScreen panel: "Connect app"

Shows a QR code that the make3D phone app scans to connect to this printer,
plus the printer's IP address for typing in by hand.

Install: copy to ~/KlipperScreen/panels/make3d_app.py (install.sh does this),
then add to ~/printer_data/config/KlipperScreen.conf:

    [menu __main more make3d_app]
    name: Connect app
    icon: network
    panel: make3d_app

Needs the pure-Python `qrcode` package in KlipperScreen's virtualenv:
    ~/.KlipperScreen-env/bin/pip install qrcode
"""

import logging
import socket
import urllib.parse

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from ks_includes.screen_panel import ScreenPanel  # noqa: E402

try:
    import qrcode
except ImportError:  # shown as a message on the panel instead of crashing
    qrcode = None

MOONRAKER_PORT = 7125
REFRESH_SECONDS = 10  # re-check the IP so the code stays right if Wi-Fi changes


def lan_ip():
    """IP address phones on the network use to reach this printer, or None if offline."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No packet is sent; this asks the OS which interface would be used.
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if ip.startswith("127.") or ip == "0.0.0.0" else ip


def pairing_link(ip, name, port=MOONRAKER_PORT):
    """Link format understood by the make3D app (see src/qr.ts in the app)."""
    query = {"url": f"http://{ip}:{port}"}
    if name:
        query["name"] = name
    return "make3d://connect?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote)


def qr_matrix(text):
    """QR modules as rows of booleans, including a 4-module quiet zone."""
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4)
    qr.add_data(text)
    qr.make(fit=True)
    return qr.get_matrix()


class Panel(ScreenPanel):
    def __init__(self, screen, title):
        super().__init__(screen, title or "Connect app")
        self.matrix = None
        self.ip = None
        self.timer = None

        self.qr_area = Gtk.DrawingArea()
        self.qr_area.connect("draw", self.on_draw)
        side = self._qr_side()
        self.qr_area.set_size_request(side, side)

        title_label = Gtk.Label()
        title_label.set_markup("<big><b>Connect the make3D app</b></big>")
        title_label.set_halign(Gtk.Align.START)

        steps = Gtk.Label(
            label="1. Install make3D on your phone.\n"
            "2. Connect the phone to the same Wi-Fi as this printer.\n"
            "3. In the app, tap \u201cScan printer QR code\u201d."
        )
        steps.set_halign(Gtk.Align.START)
        steps.set_line_wrap(True)
        steps.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)

        self.ip_label = Gtk.Label()
        self.ip_label.set_halign(Gtk.Align.START)
        self.ip_label.set_selectable(False)

        self.status_label = Gtk.Label()
        self.status_label.set_halign(Gtk.Align.START)
        self.status_label.set_line_wrap(True)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        info.set_valign(Gtk.Align.CENTER)
        info.set_hexpand(True)
        for widget in (title_label, steps, self.ip_label, self.status_label):
            info.pack_start(widget, False, False, 0)

        vertical = getattr(self._screen, "vertical_mode", False)
        layout = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
            spacing=24,
        )
        layout.set_margin_start(16)
        layout.set_margin_end(16)
        layout.set_valign(Gtk.Align.CENTER)
        layout.set_halign(Gtk.Align.CENTER)
        layout.pack_start(self.qr_area, False, False, 0)
        layout.pack_start(info, True, True, 0)

        self.content.add(layout)
        self.refresh()

    # ------------------------------------------------------------ lifecycle

    def activate(self):
        self.refresh()
        if self.timer is None:
            self.timer = GLib.timeout_add_seconds(REFRESH_SECONDS, self.refresh)

    def deactivate(self):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None

    # ------------------------------------------------------------ content

    def _qr_side(self):
        height = getattr(self._gtk, "content_height", 0) or 360
        width = getattr(self._gtk, "content_width", 0) or 640
        if getattr(self._screen, "vertical_mode", False):
            return int(min(width * 0.8, height * 0.55))
        return int(min(height * 0.85, width * 0.45))

    def _printer_name(self):
        name = getattr(self._screen, "connected_printer", None)
        return name if name and name != "Printer" else socket.gethostname()

    def refresh(self):
        if qrcode is None:
            self.matrix = None
            self.ip_label.set_markup("")
            self.status_label.set_markup(
                "<b>QR code library missing.</b>\nRun: ~/.KlipperScreen-env/bin/pip install qrcode"
            )
            self.qr_area.queue_draw()
            return True

        ip = lan_ip()
        if ip != self.ip or self.matrix is None:
            self.ip = ip
            if ip:
                try:
                    self.matrix = qr_matrix(pairing_link(ip, self._printer_name()))
                except Exception as e:  # never take the screen down over a QR code
                    logging.exception("make3d_app: QR generation failed")
                    self.matrix = None
                    self.status_label.set_text(f"Could not create QR code: {e}")
            else:
                self.matrix = None
            self.qr_area.queue_draw()

        if ip:
            self.ip_label.set_markup(f"Printer IP: <big><b>{ip}</b></big>")
            self.status_label.set_text("Or type this IP address in the app.")
        else:
            self.ip_label.set_markup("<b>Not connected to a network</b>")
            self.status_label.set_text("Connect the printer to Wi-Fi or Ethernet first.")
        return True  # keep the GLib timer running

    def on_draw(self, widget, cr):
        alloc = widget.get_allocation()
        side = min(alloc.width, alloc.height)
        if not self.matrix:
            return False
        n = len(self.matrix)
        cell = max(1, side // n)
        total = cell * n
        ox = (alloc.width - total) // 2
        oy = (alloc.height - total) // 2

        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(ox, oy, total, total)
        cr.fill()

        cr.set_source_rgb(0, 0, 0)
        for y, row in enumerate(self.matrix):
            for x, dark in enumerate(row):
                if dark:
                    cr.rectangle(ox + x * cell, oy + y * cell, cell, cell)
        cr.fill()
        return False
