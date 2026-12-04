import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from ks_includes.screen_panel import ScreenPanel


class Panel(ScreenPanel):
    def __init__(self, screen, title):
        title = title or _("Settings")
        super().__init__(screen, title)
        self.printers = self.settings = self.langs = {}
        
        # 1. Initialize submenus (Printers, Language, Display) to preserve functions
        options = self._config.get_configurable_options().copy()
        options.append({"printers": {
            "name": _("Printer Connections"),
            "type": "menu",
            "menu": "printers"
        }})
        options.append({"lang": {
            "name": _("Language"),
            "type": "menu",
            "menu": "lang"
        }})
        
        self.labels['settings_menu'] = self._gtk.ScrolledWindow()
        self.labels['settings'] = Gtk.Grid()
        self.labels['settings_menu'].add(self.labels['settings'])
        for option in options:
            name = list(option)[0]
            self.add_option('settings', self.settings, name, option[name])

        self.labels['lang_menu'] = self._gtk.ScrolledWindow()
        self.labels['lang'] = Gtk.Grid()
        self.labels['lang_menu'].add(self.labels['lang'])
        for lang in ["system_lang", *self._config.lang_list]:
            self.langs[lang] = {
                "name": lang,
                "type": "button",
                "callback": self._screen.change_language,
            }
            self.add_option("lang", self.langs, lang, self.langs[lang])

        self.labels['printers_menu'] = self._gtk.ScrolledWindow()
        self.labels['printers'] = Gtk.Grid()
        self.labels['printers_menu'].add(self.labels['printers'])
        for printer in self._config.get_printers():
            pname = list(printer)[0]
            self.printers[pname] = {
                "name": pname,
                "section": f"printer {pname}",
                "type": "printer",
                "moonraker_host": printer[pname]['moonraker_host'],
                "moonraker_port": printer[pname]['moonraker_port'],
            }
            self.add_option("printers", self.printers, pname, self.printers[pname])

        # 2. Main Grid Layout
        main_grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=10, column_spacing=10)
        main_grid.set_margin_left(15)
        main_grid.set_margin_right(15)
        main_grid.set_margin_top(15)
        main_grid.set_margin_bottom(15)

        buttons_data = [
            ("Network", "network", lambda w: self._screen.show_panel("network")),
            ("Klipper Screen", "settings", lambda w: self.load_menu(w, 'settings', _('Klipper Screen'))),
            ("Maintenance", "maintenance", lambda w: self._screen.show_panel("maintenance")),
            ("About", "info", lambda w: self._screen.show_panel("system")),
        ]

        for i, (name, icon, cb) in enumerate(buttons_data):
            btn = self._gtk.Button(icon, name, f"color{(i % 4) + 1}")
            btn.connect("clicked", cb)
            row = i // 2
            col = i % 2
            main_grid.attach(btn, col, row, 1, 1)

        self.labels['settings_main'] = main_grid
        # Make3D: More > Settings opens the KlipperScreen settings directly
        self.menu = ['settings_menu']
        self.content.add(self.labels['settings_menu'])
