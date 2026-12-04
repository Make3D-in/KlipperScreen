# -*- coding: utf-8 -*-
import logging

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango
from jinja2 import Environment
from datetime import datetime
from math import log
from ks_includes.screen_panel import ScreenPanel
from ks_includes import make3d_ui as m3d

try:
    import psutil
    psutil_available = True
except ImportError:
    psutil_available = False
    logging.debug("psutil is not installed. Unable to do battery check.")


class BasePanel(ScreenPanel):
    # Bottom tabs: control name -> (icon, label, panel it opens)
    TABS = [
        ("home", "home_sidebar", "Home", None),
        ("move", "move", "Move", "move"),
        ("temperature", "heat-up", "Temps", "temperature"),
        ("print", "files", "Files", "gcodes"),
        ("more", "more", "More", "more"),
    ]
    # Panels that are a tab's own screen: they show the Make3D brand instead of Back + title
    ROOT_PANELS = {"main_menu", "job_status", "move", "temperature", "gcodes", "more", "splash_screen",
                   "printer_select"}
    # Screens that draw their own Back + title bar inside the content
    OWN_TOPBAR = {"zoffset", "exclude"}

    def __init__(self, screen, title=None):
        super().__init__(screen, title)
        self.current_panel = None
        self.time_min = -1
        self.time_format = self._config.get_main_config().getboolean("24htime", True)
        self.time_update = None
        self.battery_update = None
        self.titlebar_items = []
        self.titlebar_name_type = None
        self.current_extruder = None
        self.last_usage_report = datetime.now()
        self.usage_report = 0
        self.ip_tick = 0
        self.abscale = self.bts * 1.1
        m3d.load_css(screen)
        fs = m3d.fs(screen)
        self.compact = screen.width <= 520 and screen.height <= 360

        # ---- bottom tabs
        self.action_bar = m3d.box(False, m3d.S(screen, .2), "m3d-tabs", homogeneous=True)
        self.action_bar.set_hexpand(True)
        tab_icon = 1.9 if self.compact else 2.1  # icon-only tabs, so the icons can be bigger
        if m3d.is_light(screen):  # z-bolt-light's home_sidebar.svg is white (made for a dark sidebar)
            self.TABS = [("home", "home", "Home", None)] + self.TABS[1:]
        for name, icon, text, _panel in self.TABS:
            btn = m3d.button(screen, icon, None, "m3d-tab", icon_size=tab_icon, vertical=True)
            btn.set_tooltip_text(_(text))
            btn.set_name(icon)
            btn.set_hexpand(True)
            btn.connect("clicked", self.tab_clicked, name)
            self.control[name] = btn
            self.action_bar.pack_start(btn, True, True, 0)

        # ---- controls other code still expects to exist
        self.control['back'] = m3d.button(screen, "back", _("Back"), "m3d-back", "primary", icon_size=1.2,
                                          color="#ffffff")
        self.control['back'].connect("clicked", self.back)
        self.control['back'].get_child().show_all()
        self.control['back'].set_no_show_all(True)
        self.control['back'].set_visible(False)
        self.control['estop'] = m3d.button(screen, "emergency", None, "m3d-estop", icon_size=1.55)
        self.control['estop'].connect("clicked", self.emergency_stop)
        self.shutdown = {"panel": "shutdown"}
        self.control['shutdown'] = Gtk.Button()
        self.control['shutdown'].set_no_show_all(True)
        self.control['printer_select'] = Gtk.Button()
        self.control['printer_select'].connect("clicked", self._screen.show_printer_select)
        self.control['printer_select'].set_no_show_all(True)
        self.shorcut = {"panel": "gcode_macros", "icon": "custom-script"}
        self.control['shortcut'] = Gtk.Button()
        self.control['shortcut'].set_no_show_all(True)
        self.control['macros'] = Gtk.Button()
        self.control['macros'].set_no_show_all(True)
        for item in self.control:
            if isinstance(self.control[item], Gtk.Button):
                self.control[item].connect("clicked", self._screen.remove_keyboard)

        # ---- header: [Back title | logo Make3D * state] ........ wifi IP  E-stop
        self.control['temp_box'] = Gtk.Box(spacing=10)  # kept for compatibility, not shown
        self.titlelbl = m3d.label("", "m3d-title", xalign=0, ellipsize=True)
        self.titlelbl.set_no_show_all(True)

        self.brand = m3d.box(False, m3d.S(screen, .4))
        logo = self._gtk.Image("make3d", fs * 1.35, fs * 1.35)
        self.brand.pack_start(logo, False, False, 0)
        self.brand.pack_start(m3d.label("Make3D", "m3d-brand"), False, False, 0)
        self.state_dot = m3d.label("\u25cf", "m3d-dot")
        self.state_lbl = m3d.label("", "m3d-state")
        self.brand.pack_start(self.state_dot, False, False, m3d.S(screen, .15))
        self.brand.pack_start(self.state_lbl, False, False, 0)
        self.brand.set_no_show_all(True)
        for w in self.brand.get_children():
            w.show()

        self.wifi_icons = self.load_wifi_icons()
        self.control['wifi_icon'] = self._gtk.Image()
        self.control['wifi_icon'].set_from_pixbuf(self.wifi_icons['excellent'])
        self.control['time'] = m3d.label("", "m3d-ip")
        self.control['time_box'] = m3d.box(False, m3d.S(screen, .35))
        self.control['time_box'].pack_start(self.control['wifi_icon'], False, False, 0)
        self.control['time_box'].pack_start(self.control['time'], False, False, 0)

        self.battery_icons = self.load_battery_icons()
        self.labels['battery'] = Gtk.Label()
        self.labels['battery_icon'] = self._gtk.Image()
        self.labels['battery_icon'].set_from_pixbuf(self.battery_icons['unknown'])
        self.control['battery_box'] = Gtk.Box()
        self.control['battery_box'].set_no_show_all(True)
        self.control['battery_box'].add(self.labels['battery'])
        self.control['battery_box'].add(self.labels['battery_icon'])
        for widget in self.control['battery_box']:
            widget.show()

        self.titlebar = m3d.box(False, m3d.S(screen, .5), "m3d-header", "title_bar")
        left = m3d.box(False, m3d.S(screen, .3))
        left.pack_start(self.control['back'], False, False, 0)
        left.pack_start(self.brand, False, False, 0)
        left.pack_start(self.titlelbl, True, True, 0)
        right = m3d.box(False, m3d.S(screen, .6))
        right.pack_start(self.control['battery_box'], False, False, 0)
        right.pack_start(self.control['time_box'], False, False, 0)
        right.pack_start(self.control['estop'], False, False, 0)
        self.titlebar.pack_start(left, True, True, 0)
        self.titlebar.pack_end(right, False, False, 0)
        self.set_title(title)

        # ---- layout: header / content / tabs (same in landscape and portrait)
        self.main_grid = Gtk.Grid()
        m3d.cls(self.main_grid, "m3d-root", "m3d-compact" if self.compact else None)
        self.titlebar.set_hexpand(True)
        self.content.set_hexpand(True)
        self.content.set_vexpand(True)
        self.main_grid.attach(self.titlebar, 0, 0, 1, 1)
        # the middle area can never push the tab bar down: content that is too tall scrolls instead
        self.content_scroll = Gtk.ScrolledWindow()
        self.content_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content_scroll.set_shadow_type(Gtk.ShadowType.NONE)
        self.content_scroll.set_hexpand(True)
        self.content_scroll.set_vexpand(True)
        m3d.cls(self.content_scroll, "m3d-contentscroll")
        self.content_scroll.add(self.content)
        self.main_grid.attach(self.content_scroll, 0, 1, 1, 1)
        self.main_grid.attach(self.action_bar, 0, 2, 1, 1)

        self.update_time()
        self.show_header_for("main_menu")
        self.highlight_sidebar("main_menu")

    def tab_clicked(self, widget, name):
        panel = dict((t[0], t[3]) for t in self.TABS)[name]
        cur = self._screen._cur_panels[-1] if self._screen._cur_panels else ""
        if name == "home":
            if len(self._screen._cur_panels) > 1:
                self._screen._menu_go_back(home=True)
            return
        if cur == panel:
            return
        # leave the current tab first so the stack never grows tab after tab
        while len(self._screen._cur_panels) > 1:
            self._screen._remove_current_panel()
            del self._screen._cur_panels[-1]
        self._screen.show_panel(panel)

    def show_header_for(self, panel_name):
        root = panel_name in self.ROOT_PANELS or panel_name in self.OWN_TOPBAR or not panel_name
        self.brand.set_visible(root)
        self.control['back'].set_visible(not root and len(self._screen._cur_panels) > 1)
        self.titlelbl.set_visible(not root)

    def update_state(self):
        printer = self._printer
        state = printer.state if printer else "disconnected"
        ps = printer.get_stat("print_stats", "state") if printer else ""
        text, dot = {
            "ready": (_("Ready"), "ok"),
            "printing": (_("Printing"), "busy"),
            "paused": (_("Paused"), "warn"),
            "error": (_("Error"), "err"),
            "shutdown": (_("Shutdown"), "err"),
            "startup": (_("Starting"), "warn"),
        }.get(state, (_("Offline"), "err"))
        if state == "ready" and ps == "complete":
            text = _("Done")
        self.state_lbl.set_text(text)
        ctx = self.state_dot.get_style_context()
        for c in ("ok", "busy", "warn", "err"):
            ctx.remove_class(c)
        ctx.add_class(dot)

    def load_wifi_icons(self):
        img_size = m3d.fs(self._screen) * 1.2
        return {
            'excellent': self._gtk.PixbufFromIcon('wifi_excellent', img_size, img_size),
            'good': self._gtk.PixbufFromIcon('wifi_good', img_size, img_size),
            'fair': self._gtk.PixbufFromIcon('wifi_fair', img_size, img_size),
            'weak': self._gtk.PixbufFromIcon('wifi_weak', img_size, img_size),
            'warning': self._gtk.PixbufFromIcon('warning', img_size, img_size),          
        }

    def load_battery_icons(self):
        img_size = self._gtk.img_scale * self.bts
        return {
            'charging': self._gtk.PixbufFromIcon('battery-charging', img_size, img_size),
            '100': self._gtk.PixbufFromIcon('battery-100', img_size, img_size),
            '75': self._gtk.PixbufFromIcon('battery-75', img_size, img_size),
            '50': self._gtk.PixbufFromIcon('battery-50', img_size, img_size),
            '25': self._gtk.PixbufFromIcon('battery-25', img_size, img_size),
            '0': self._gtk.PixbufFromIcon('battery-0', img_size, img_size),
            'unknown': self._gtk.PixbufFromIcon('battery-unknown', img_size, img_size),
        }

    def reload_icons(self):
        m3d.load_css(self._screen)
        tab_icon = 1.9 if self.compact else 2.1  # icon-only tabs, so the icons can be bigger
        for name, icon, _text, _panel in self.TABS:
            m3d.set_button_icon(self._screen, self.control[name], icon, tab_icon)
        m3d.set_button_icon(self._screen, self.control['back'], "back", 1.2, "#ffffff")
        m3d.set_button_icon(self._screen, self.control['estop'], "emergency", 1.55)
        self.wifi_icons = self.load_wifi_icons()
        self.battery_icons = self.load_battery_icons()
        self.battery_percentage()

    def show_heaters(self, show=True):
        for child in self.control['temp_box'].get_children():
            self.control['temp_box'].remove(child)
        return

    def get_icon(self, device, img_size):
        if device.startswith("extruder"):
            if self._printer.extrudercount > 1:
                if device == "extruder":
                    device = "extruder0"
                return self._gtk.Image(f"extruder-{device[8:]}", img_size, img_size)
            return self._gtk.Image("extruder", img_size, img_size)
        elif device.startswith("heater_bed"):
            return self._gtk.Image("bed", img_size, img_size)
        # Extra items
        elif self.titlebar_name_type is not None:
            # The item has a name, do not use an icon
            return None
        elif device.startswith("temperature_fan"):
            return self._gtk.Image("fan", img_size, img_size)
        elif device.startswith("heater_generic"):
            return self._gtk.Image("heater", img_size, img_size)
        else:
            return self._gtk.Image("heat-up", img_size, img_size)

    def activate(self):
        if self.time_update is None:
            self.time_update = GLib.timeout_add_seconds(1, self.update_time)
        if self.battery_update is None:
            self.battery_update = GLib.timeout_add_seconds(60, self.battery_percentage)

    def add_content(self, panel):
        connected = self._printer and self._printer.state not in {'disconnected', 'startup', 'shutdown', 'error'}
        printer_select = 'printer_select' not in self._screen._cur_panels
        self.show_shortcut(False)
        self.show_heaters(connected and printer_select)
        self.show_printer_select(False)
        self.current_panel = panel
        panel_name = self._screen._cur_panels[-1] if self._screen._cur_panels else ""
        for name, *_rest in self.TABS:
            self.control[name].set_sensitive(connected or name == "home")
        self.set_title(panel.title)
        self.show_header_for(panel_name)
        self.update_state()
        self.content.add(panel.content)
        self.highlight_sidebar(panel_name)

    def highlight_sidebar(self, panel_name):
        tab = {
            'main_menu': 'home', 'job_status': 'home', 'zoffset': 'home', 'exclude': 'home',
            'move': 'move',
            'temperature': 'temperature', 'preheat': 'temperature',
            'gcodes': 'print',
        }.get(panel_name, 'more' if panel_name else 'home')
        for name, icon, *_rest in self.TABS:
            ctx = self.control[name].get_style_context()
            ctx.remove_class("m3d-on")
            if name == tab:
                ctx.add_class("m3d-on")

    def back(self, widget=None):
        if self.current_panel is None:
            return
        self._screen.remove_keyboard()
        if hasattr(self.current_panel, "back") \
                and not self.current_panel.back() \
                or not hasattr(self.current_panel, "back"):
            self._screen._menu_go_back()

    def settings_clicked(self, widget):
        self.tab_clicked(widget, "more")

    def macros_clicked(self, widget):
        self._screen._go_to_submenu(widget, "my_custom_macros")

    def process_update(self, action, data):
        if action == "notify_proc_stat_update":
            cpu = data["system_cpu_usage"]["cpu"]
            memory = (data["system_memory"]["used"] / data["system_memory"]["total"]) * 100
            error = "m3d-alert"
            ctx = self.titlebar.get_style_context()
            msg = f"CPU: {cpu:2.0f}%    RAM: {memory:2.0f}%"
            if cpu > 80 or memory > 85:
                if self.usage_report < 3:
                    self.usage_report += 1
                    return
                self.last_usage_report = datetime.now()
                if not ctx.has_class(error):
                    ctx.add_class(error)
                self._screen.log_notification(f"{self._screen.connecting_to_printer}: {msg}", 2)
                self.titlelbl.set_label(msg)
                self.titlelbl.show()
            elif ctx.has_class(error):
                if (datetime.now() - self.last_usage_report).seconds < 5:
                    self.titlelbl.set_label(msg)
                    return
                self.usage_report = 0
                ctx.remove_class(error)
                self.titlelbl.set_label(f"{self._screen.connecting_to_printer}")
            return

        if action == "notify_update_response":
            if self.update_dialog is None:
                self.show_update_dialog()
            if 'message' in data:
                self.labels['update_progress'].set_text(
                    f"{self.labels['update_progress'].get_text().strip()}\n"
                    f"{data['message']}\n")
            if 'complete' in data and data['complete']:
                logging.info("Update complete")
                if self.update_dialog is not None:
                    try:
                        self.update_dialog.set_response_sensitive(Gtk.ResponseType.OK, True)
                        self.update_dialog.get_widget_for_response(Gtk.ResponseType.OK).show()
                    except AttributeError:
                        logging.error("error trying to show the updater button the dialog might be closed")
                        self._screen.updating = False
                        for dialog in self._screen.dialogs:
                            self._gtk.remove_dialog(dialog)
            return
        if action != "notify_status_update" or self._screen.printer is None:
            return
        devices = self._printer.get_temp_devices()
        if not devices:
            return
        for device in devices:
            temp = self._printer.get_stat(device, "temperature")
            if temp and device in self.labels:
                name = ""
                if not (device.startswith("extruder") or device.startswith("heater_bed")):
                    if self.titlebar_name_type == "full":
                        name = device.split()[1] if len(device.split()) > 1 else device
                        name = f'{self.prettify(name)}: '
                    elif self.titlebar_name_type == "short":
                        name = device.split()[1] if len(device.split()) > 1 else device
                        name = f"{name[:1].upper()}: "
                self.labels[device].set_label(f"{name}{temp:.0f}\u00b0")

        if (self.current_extruder and 'toolhead' in data and 'extruder' in data['toolhead']
                and data["toolhead"]["extruder"] != self.current_extruder):
            self.control['temp_box'].remove(self.labels[f"{self.current_extruder}_box"])
            self.current_extruder = data["toolhead"]["extruder"]
            self.control['temp_box'].pack_start(self.labels[f"{self.current_extruder}_box"], True, True, 3)
            self.control['temp_box'].reorder_child(self.labels[f"{self.current_extruder}_box"], 0)
            self.control['temp_box'].show_all()

        return False

    def remove(self, widget):
        self.content.remove(widget)

    def set_control_sensitive(self, value=True, control='shortcut'):
        self.control[control].set_sensitive(value)

    def show_shortcut(self, show=True):
        show = (
            show
            and self._config.get_main_config().getboolean('side_macro_shortcut', True)
            and self._printer.get_printer_status_data()["printer"]["gcode_macros"]["count"] > 0
            and self._screen._cur_panels[-1] != 'printer_select'
        )
        self.control['shortcut'].set_visible(show)
        self.set_control_sensitive(self._screen._cur_panels[-1] != self.shorcut['panel'])
        self.set_control_sensitive(self._screen._cur_panels[-1] != self.shutdown['panel'], control='shutdown')

    def show_printer_select(self, show=True):
        self.control['printer_select'].set_visible(
            show and 'printer_select' not in self._screen._cur_panels
        )

    def set_title(self, title):
        self.titlebar.get_style_context().remove_class("m3d-alert")
        if not title:
            self.titlelbl.set_label("")
            return
        try:
            env = Environment(extensions=["jinja2.ext.i18n"], autoescape=True)
            env.install_gettext_translations(self._config.get_lang())
            title = env.from_string(title).render()
        except Exception as e:
            logging.debug(f"Error parsing jinja for title: {title}\n{e}")
        self.titlelbl.set_label(title)

    #def update_time(self):
    #    now = datetime.now()
    #    confopt = self._config.get_main_config().getboolean("24htime", True)
    #    if now.minute != self.time_min or self.time_format != confopt:
    #        if confopt:
    #            self.control['time'].set_text(f'{now:%H:%M }')
    #        else:
    #            self.control['time'].set_text(f'{now:%I:%M %p}')
    #        self.time_min = now.minute
    #        self.time_format = confopt
    #    return True

    @staticmethod
    def _lan_ip():
        """This printer's LAN IP without starting a process (no packet is sent)."""
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
        except OSError:
            return None
        finally:
            sock.close()
        return None if ip.startswith("127.") or ip == "0.0.0.0" else ip

    def update_time(self):
        self.update_state()
        self.ip_tick = (self.ip_tick + 1) % 5
        if self.ip_tick != 1 and self.control['time'].get_text():
            return True
        
        # 1. Get the IP Address
        ip = self._lan_ip() or "Disconnected"
            
        # 2. Get the Live Wi-Fi Signal Strength
        icon_name = 'warning'
        if ip != "Disconnected":
            try:
                import os
                if os.path.exists('/proc/net/wireless'):
                    with open('/proc/net/wireless', 'r') as f:
                        lines = f.readlines()
                    if len(lines) > 2:
                        wifi_line = None
                        for line in lines[2:]:
                            if ':' in line:
                                wifi_line = line
                                break
                        
                        if wifi_line:
                            data = wifi_line.split()
                            # Strip trailing dot safely to avoid decimating decimal values (e.g. 53.5 -> 535)
                            q_str = data[2].rstrip('.')
                            quality = float(q_str)
                            
                            # Standard max link quality is 70 in Linux Wireless Extensions. Convert to percentage.
                            pct = (quality / 70.0) * 100
                            if pct >= 75:
                                icon_name = 'excellent'
                            elif pct >= 50:
                                icon_name = 'good'
                            elif pct >= 25:
                                icon_name = 'fair'
                            else:
                                icon_name = 'weak'
                        else:
                            icon_name = 'excellent' # Fallback for wired ethernet
                    else:
                        icon_name = 'excellent'
                else:
                    icon_name = 'excellent'
            except Exception as e:
                logging.error(f"Error parsing wifi signal strength: {e}")
                icon_name = 'excellent'
                
        # 3. Update the Screen
        # only touch the widgets when something changed (no needless redraws)
        if self.control['time'].get_text() != ip:
            self.control['time'].set_text(ip)
        if getattr(self, "_wifi_shown", None) != icon_name:
            self._wifi_shown = icon_name
            self.control['wifi_icon'].set_from_pixbuf(self.wifi_icons[icon_name])
        return True

    def get_battery_icon(self, charge: float, plugged: bool):
        if plugged:
            return self.battery_icons['charging']
        elif charge > 75:
            return self.battery_icons['100']
        elif charge > 50:
            return self.battery_icons['75']
        elif charge > 25:
            return self.battery_icons['50']
        elif charge > 10:
            return self.battery_icons['25']
        elif charge >= 0:
            return self.battery_icons['0']
        else:
            return self.battery_icons['unknown']

    def battery_percentage(self):
        if not psutil_available:
            return False
        battery = psutil.sensors_battery()
        if battery and battery.percent:
            self.labels['battery_icon'].set_from_pixbuf(
                self.get_battery_icon(battery.percent, battery.power_plugged)
            )
            self.labels['battery'].set_text(f'{battery.percent:.0f}%')
            self.control['battery_box'].show()
            return True
        else:
            logging.debug("Battery information not available.")
            self.control['battery_box'].hide()
            return False

    def set_ks_printer_cfg(self, printer):
        ScreenPanel.ks_printer_cfg = self._config.get_printer_config(printer)
        if self.ks_printer_cfg is not None:
            self.titlebar_name_type = self.ks_printer_cfg.get("titlebar_name_type", None)
            titlebar_items = self.ks_printer_cfg.get("titlebar_items", None)
            if titlebar_items is not None:
                self.titlebar_items = [str(i.strip()) for i in titlebar_items.split(',')]
                logging.info(f"Titlebar name type: {self.titlebar_name_type} items: {self.titlebar_items}")
            else:
                self.titlebar_items = []

    def show_update_dialog(self):
        if self.update_dialog is not None:
            return
        button = [{"name": _("Finish"), "response": Gtk.ResponseType.OK}]
        self.labels['update_progress'] = Gtk.Label(hexpand=True, vexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.labels['update_scroll'] = self._gtk.ScrolledWindow(steppers=False)
        self.labels['update_scroll'].set_property("overlay-scrolling", True)
        self.labels['update_scroll'].add(self.labels['update_progress'])
        self.labels['update_scroll'].connect("size-allocate", self._autoscroll)
        dialog = self._gtk.Dialog(_("Updating"), button, self.labels['update_scroll'], self.finish_updating)
        dialog.connect("delete-event", self.close_update_dialog)
        dialog.set_response_sensitive(Gtk.ResponseType.OK, False)
        dialog.get_widget_for_response(Gtk.ResponseType.OK).hide()
        self.update_dialog = dialog
        self._screen.updating = True

    def finish_updating(self, dialog, response_id):
        if response_id != Gtk.ResponseType.OK:
            return
        logging.info("Finishing update")
        self._screen.updating = False
        self._gtk.remove_dialog(dialog)
        self._screen._menu_go_back(home=True)

    def close_update_dialog(self, *args):
        logging.info("Closing update dialog")
        if self.update_dialog in self._screen.dialogs:
            self._screen.dialogs.remove(self.update_dialog)
        self.update_dialog = None
        self._screen._menu_go_back(home=True)
