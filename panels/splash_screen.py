import logging
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango
from ks_includes.screen_panel import ScreenPanel


class Panel(ScreenPanel):

    def __init__(self, screen, title):
        super().__init__(screen, title)
        
        # Calculate image size safely with fallbacks (max 140px square)
        sh = self._screen.height if getattr(self._screen, 'height', 0) > 0 else 480
        img_size = max(80, min(140, int(sh * 0.40)))
        
        # Try loading logo image with fallbacks to prevent missing/corrupt image crashes
        image = self._gtk.Image("make3d", img_size, img_size)
        if image.get_pixbuf() is None:
            image = self._gtk.Image("printer", img_size, img_size)
            if image.get_pixbuf() is None:
                image = self._gtk.Image("klipper", img_size, img_size)

        image.set_hexpand(False)
        image.set_vexpand(False)
        image.set_halign(Gtk.Align.CENTER)
        image.set_valign(Gtk.Align.CENTER)

        self.labels["text"] = Gtk.Label(
            label=_("Initializing printer..."),
            wrap=True,
            wrap_mode=Pango.WrapMode.WORD_CHAR,
        )
        self.labels["text"].set_xalign(0.0)
        self.labels["text"].set_yalign(0.0)

        self.labels["menu"] = self._gtk.Button("settings", _("Menu"), "color4")
        self.labels["menu"].connect("clicked", self._screen._go_to_submenu, "")
        self.labels["restart"] = self._gtk.Button(
            "refresh", _("Klipper Restart"), "color1"
        )
        self.labels["restart"].connect("clicked", self.restart_klipper)
        self.labels["firmware_restart"] = self._gtk.Button(
            "refresh", _("Firmware Restart"), "color2"
        )
        self.labels["firmware_restart"].connect("clicked", self.firmware_restart)
        self.labels["restart_system"] = self._gtk.Button(
            "refresh", _("System Restart"), "color1"
        )
        self.labels["restart_system"].connect("clicked", self.reboot_poweroff, "reboot")
        self.labels["shutdown"] = self._gtk.Button(
            "shutdown", _("System Shutdown"), "color2"
        )
        self.labels["shutdown"].connect("clicked", self.reboot_poweroff, "shutdown")
        self.labels["retry"] = self._gtk.Button("load", _("Retry"), "color3")
        self.labels["retry"].connect("clicked", self.retry)

        self.labels["actions"] = Gtk.Box(hexpand=True, vexpand=False, homogeneous=True)

        # Scrolled window for error messages on left side expanding rightward
        self.labels["error_scroll"] = self._gtk.ScrolledWindow()
        self.labels["error_scroll"].set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.labels["error_scroll"].add(self.labels["text"])
        self.labels["error_scroll"].set_hexpand(True)
        self.labels["error_scroll"].set_vexpand(True)
        self.labels["error_scroll"].set_no_show_all(True)

        # Blue animated loading spinner circle
        self.spinner = Gtk.Spinner()
        self.spinner.set_size_request(45, 45)
        self.spinner.set_halign(Gtk.Align.START)
        self.spinner.set_valign(Gtk.Align.CENTER)
        self.spinner.start()

        # Left Column: Logo Image (make3d.svg)
        left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left_box.set_hexpand(False)
        left_box.set_vexpand(True)
        left_box.set_valign(Gtk.Align.CENTER)
        left_box.set_halign(Gtk.Align.CENTER)
        left_box.pack_start(image, False, False, 0)

        # Right Column: Spinner & Error Text area (expands across screen)
        right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right_box.set_hexpand(True)
        right_box.set_vexpand(True)
        right_box.pack_start(self.spinner, False, False, 0)
        right_box.pack_start(self.labels["error_scroll"], True, True, 0)

        # Horizontal layout container (Left: Logo, Right: Errors)
        info = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        info.set_hexpand(True)
        info.set_vexpand(True)
        info.set_margin_left(15)
        info.set_margin_right(15)
        info.set_margin_top(10)
        info.set_margin_bottom(10)
        info.pack_start(left_box, False, False, 0)
        info.pack_start(right_box, True, True, 0)

        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        main.pack_start(info, True, True, 0)
        main.pack_end(self.labels["actions"], False, False, 0)

        self.show_restart_buttons()

        self.content.add(main)

    def update_text(self, text):
        self.labels["text"].set_label(f"{text}")
        
        # Check if text is a real error or just normal initialization
        is_normal_init = "initializing" in text.lower() and not ("error" in text.lower() or "shutdown" in text.lower() or "lost" in text.lower())
        
        if is_normal_init:
            self.labels["error_scroll"].hide()
            self.spinner.show()
            self.spinner.start()
        else:
            # Real error (e.g. CAN bus error, shutdown, connection lost)
            self.spinner.stop()
            self.spinner.hide()
            self.labels["error_scroll"].set_no_show_all(False)
            self.labels["error_scroll"].show_all()
            
        self.show_restart_buttons()

    def clear_action_bar(self):
        for child in self.labels["actions"].get_children():
            self.labels["actions"].remove(child)

    def safe_add_action(self, widget):
        if widget is not None:
            parent = widget.get_parent()
            if parent is not None:
                parent.remove(widget)
            self.labels["actions"].add(widget)

    def show_restart_buttons(self):
        self.clear_action_bar()
        if self.ks_printer_cfg is not None and self._screen._ws.connected:
            power_devices = self.ks_printer_cfg.get("power_devices", "")
            if power_devices and self._printer.get_power_devices():
                logging.info(f"Associated power devices: {power_devices}")
                self.add_power_button(power_devices)

        if self._screen.initialized:
            self.safe_add_action(self.labels["restart"])
            self.safe_add_action(self.labels["firmware_restart"])
        else:
            self.safe_add_action(self.labels["restart_system"])
            self.safe_add_action(self.labels["shutdown"])
        self.safe_add_action(self.labels["menu"])
        if (
            self._screen._ws
            and not self._screen._ws.connecting
            or self._screen.reinit_count > self._screen.max_retries
        ):
            self.safe_add_action(self.labels["retry"])
        self.labels["actions"].show_all()

    def add_power_button(self, powerdevs):
        self.labels["power"] = self._gtk.Button(
            "shutdown", _("Power On Printer"), "color3"
        )
        self.labels["power"].connect(
            "clicked", self._screen.power_devices, powerdevs, True
        )
        self.check_power_status()
        self.safe_add_action(self.labels["power"])

    def activate(self):
        self.check_power_status()

    def check_power_status(self):
        if "power" in self.labels:
            devices = self._printer.get_power_devices()
            if devices is not None:
                for device in devices:
                    if self._printer.get_power_device_status(device) == "off":
                        self.labels["power"].set_sensitive(True)
                        break
                    elif self._printer.get_power_device_status(device) == "on":
                        self.labels["power"].set_sensitive(False)

    def firmware_restart(self, widget):
        self._screen._ws.klippy.restart_firmware()

    def restart_klipper(self, widget):
        self._screen._ws.klippy.restart()

    def retry(self, widget):
        logging.debug("User retrying connection")
        self._screen.connect_printer(self._screen.connecting_to_printer)
        self.show_restart_buttons()

    def reboot_poweroff(self, widget, method):
        label = Gtk.Label(wrap=True, hexpand=True, vexpand=True)
        if method == "reboot":
            label.set_label(_("Are you sure you wish to reboot the system?"))
            title = _("Restart")
        else:
            label.set_label(_("Are you sure you wish to shutdown the system?"))
            title = _("Shutdown")
        buttons = [
            {
                "name": _("Host"),
                "response": Gtk.ResponseType.OK,
                "style": "dialog-info",
            },
            {
                "name": _("Cancel"),
                "response": Gtk.ResponseType.CANCEL,
                "style": "dialog-error",
            },
        ]
        if self._screen._ws.connected:
            buttons.insert(
                1,
                {
                    "name": _("Printer"),
                    "response": Gtk.ResponseType.APPLY,
                    "style": "dialog-warning",
                },
            )
        self._gtk.Dialog(title, buttons, label, self.reboot_poweroff_confirm, method)

    def reboot_poweroff_confirm(self, dialog, response_id, method):
        self._gtk.remove_dialog(dialog)
        if response_id == Gtk.ResponseType.OK:
            if method == "reboot":
                os.system("systemctl reboot -i")
            else:
                os.system("systemctl poweroff -i")
        elif response_id == Gtk.ResponseType.APPLY:
            if method == "reboot":
                self._screen._ws.send_method("machine.reboot")
            else:
                self._screen._ws.send_method("machine.shutdown")
