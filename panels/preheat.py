# -*- coding: utf-8 -*-
import logging
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
from ks_includes.screen_panel import ScreenPanel
from ks_includes.widgets.keypad import Keypad

class Panel(ScreenPanel):

    def __init__(self, screen, title):
        title = title or _("Preheat Presets")
        super().__init__(screen, title)
        self.preheat_options = self._screen._config.get_preheat_options()
        self.labels = {}
        self.numpad_visible = False
        self.construct_ui()

    def construct_ui(self):
        self.main_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.main_vbox.set_margin_left(15)
        self.main_vbox.set_margin_right(15)
        self.main_vbox.set_margin_top(15)
        self.main_vbox.set_margin_bottom(15)

        self.build_preset_list()

        self.content.add(self.main_vbox)
        self.content.show_all()

    def build_preset_list(self):
        for child in self.main_vbox.get_children():
            self.main_vbox.remove(child)

        grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=15, column_spacing=15)
        grid.set_hexpand(True)
        grid.set_vexpand(False)
        grid.set_valign(Gtk.Align.START)

        cols = 2 if self._screen.vertical_mode else 3

        i = 0
        for option in self.preheat_options:
            if option == "cooldown":
                continue
            
            row_btn = Gtk.Button()
            row_btn.get_style_context().add_class("home-card")
            row_btn.set_size_request(160, 100)
            row_btn.connect("clicked", self.apply_preset, option)
            
            card_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card_vbox.set_valign(Gtk.Align.CENTER)
            card_vbox.set_halign(Gtk.Align.CENTER)
            card_vbox.set_hexpand(True)
            card_vbox.set_vexpand(True)
            
            # Preset Name (Large, Bold)
            name_lbl = Gtk.Label(label=option.upper())
            name_lbl.get_style_context().add_class("preheat-card-title")
            name_lbl.set_halign(Gtk.Align.CENTER)
            card_vbox.pack_start(name_lbl, False, False, 0)
            
            # Temperatures (Subtitle with icons)
            targets = self.preheat_options[option]
            
            extruder_temp = None
            for k, v in targets.items():
                if k == "extruder" or k.startswith("extruder"):
                    try:
                        extruder_temp = int(float(v))
                    except ValueError:
                        extruder_temp = v
                    break
            
            try:
                bed_temp = int(float(targets.get("bed"))) if targets.get("bed") is not None else None
            except ValueError:
                bed_temp = targets.get("bed")
                
            temp_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            temp_hbox.set_halign(Gtk.Align.CENTER)
            temp_hbox.set_valign(Gtk.Align.CENTER)
            
            if extruder_temp is not None:
                nozzle_icon = self._gtk.Image("extruder", 20, 20)
                nozzle_icon.set_valign(Gtk.Align.CENTER)
                temp_hbox.pack_start(nozzle_icon, False, False, 0)
                
                nozzle_lbl = Gtk.Label(label=f"{extruder_temp}\u00b0")
                nozzle_lbl.get_style_context().add_class("preheat-card-sub")
                nozzle_lbl.set_valign(Gtk.Align.CENTER)
                temp_hbox.pack_start(nozzle_lbl, False, False, 0)
                
            if bed_temp is not None:
                if extruder_temp is not None:
                    spacer = Gtk.Label(label="   ")
                    temp_hbox.pack_start(spacer, False, False, 0)
                    
                bed_icon = self._gtk.Image("bed", 20, 20)
                bed_icon.set_valign(Gtk.Align.CENTER)
                temp_hbox.pack_start(bed_icon, False, False, 0)
                
                bed_lbl = Gtk.Label(label=f"{bed_temp}\u00b0")
                bed_lbl.get_style_context().add_class("preheat-card-sub")
                bed_lbl.set_valign(Gtk.Align.CENTER)
                temp_hbox.pack_start(bed_lbl, False, False, 0)
                
            card_vbox.pack_start(temp_hbox, False, False, 0)
            
            row_btn.add(card_vbox)
            
            # Attach to grid
            grid.attach(row_btn, i % cols, i // cols, 1, 1)
            i += 1
            
        scroll = self._gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(grid)
        self.main_vbox.pack_start(scroll, True, True, 0)
        
        # Right aligned Add and Delete Filament buttons (Enlarged)
        bottom_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        bottom_hbox.set_size_request(-1, 45)
        bottom_hbox.set_halign(Gtk.Align.END)
        
        btn_add = self._gtk.Button(None, _("ADD FILAMENT"), "color3")
        btn_add.set_hexpand(False)
        btn_add.set_vexpand(False)
        btn_add.set_size_request(150, 42)
        btn_add.connect("clicked", self.start_add_filament_flow)
        
        btn_delete = self._gtk.Button(None, _("DELETE FILAMENT"), "color2")
        btn_delete.set_hexpand(False)
        btn_delete.set_vexpand(False)
        btn_delete.set_size_request(150, 42)
        btn_delete.connect("clicked", self.start_delete_filament_flow)
        
        bottom_hbox.pack_start(btn_delete, False, False, 0)
        bottom_hbox.pack_start(btn_add, False, False, 0)
        self.main_vbox.pack_end(bottom_hbox, False, False, 0)
        
        self.main_vbox.show_all()

    def rebuild_ui(self):
        self.build_preset_list()

    def apply_preset(self, widget, preset):
        targets = self.preheat_options[preset]
        for key, target in targets.items():
            if key == "gcode":
                self._screen._send_action(widget, "printer.gcode.script", {"script": target})
            elif key == "extruder" or key.startswith("extruder"):
                self._screen._ws.klippy.set_tool_temp(0, float(target))
            elif key == "bed":
                self._screen._ws.klippy.set_bed_temp(float(target))
            else:
                self._screen._ws.klippy.set_heater_temp(key, float(target))
        self._screen.show_panel("temperature")

    def start_add_filament_flow(self, widget):
        self.new_preset_name = ""
        self.new_preset_nozzle = 0.0
        self.new_preset_bed = 0.0
        
        # High-compact direct input layout
        self.entry_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.entry_vbox.set_margin_left(15)
        self.entry_vbox.set_margin_right(15)
        self.entry_vbox.set_margin_top(5)
        self.entry_vbox.set_margin_bottom(5)
        self.entry_vbox.set_vexpand(False)
        self.entry_vbox.set_hexpand(True)
        
        lbl = Gtk.Label(label="Enter new filament name (e.g. ASA):")
        lbl.set_halign(Gtk.Align.START)
        
        self.name_entry = Gtk.Entry()
        self.name_entry.set_hexpand(True)
        self.name_entry.connect("button-press-event", self._screen.show_keyboard)
        self.name_entry.connect("touch-event", self._screen.show_keyboard)
        self.name_entry.connect("activate", self.on_name_entered)
        
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=15)
        btn_box.set_halign(Gtk.Align.CENTER)
        
        btn_ok = self._gtk.Button(None, _("OK"), "color3")
        btn_ok.set_size_request(85, 36)
        btn_ok.set_hexpand(False)
        btn_ok.set_vexpand(False)
        btn_ok.connect("clicked", self.on_name_entered)
        
        btn_cancel = self._gtk.Button(None, _("Cancel"), "color2")
        btn_cancel.set_size_request(85, 36)
        btn_cancel.set_hexpand(False)
        btn_cancel.set_vexpand(False)
        btn_cancel.connect("clicked", self.cancel_add_flow)
        
        btn_box.pack_start(btn_ok, False, False, 0)
        btn_box.pack_start(btn_cancel, False, False, 0)
        
        self.entry_vbox.pack_start(lbl, False, False, 0)
        self.entry_vbox.pack_start(self.name_entry, False, False, 0)
        self.entry_vbox.pack_start(btn_box, False, False, 0)
        
        self.content.remove(self.main_vbox)
        self.content.add(self.entry_vbox)
        self.content.show_all()
        
        self.name_entry.grab_focus()
        GLib.idle_add(self._screen.show_keyboard, self.name_entry)

    def on_name_entered(self, widget):
        self._screen.remove_keyboard()
        name = self.name_entry.get_text().strip()
        if not name:
            return
            
        self.new_preset_name = name
        
        if self.entry_vbox in self.content.get_children():
            self.content.remove(self.entry_vbox)
            
        # Progress to keypad to input temperatures
        self.new_preset_step = "nozzle"
        self._screen.base_panel.set_title(f"{name.upper()} - Nozzle Temp")
        self.keypad = Keypad(self._screen, self.new_preset_temp_entered, None, self.hide_numpad)
        self.keypad.show_pid(False)
        self.keypad.clear()
        
        self.show_preheat_numpad()
        self.numpad_visible = True

    def cancel_add_flow(self, widget):
        self._screen.remove_keyboard()
        if self.entry_vbox in self.content.get_children():
            self.content.remove(self.entry_vbox)
        self.rebuild_ui()
        self.content.add(self.main_vbox)
        self.content.show_all()

    def show_preheat_numpad(self):
        # Determine icon and label on left side based on current step
        if self.new_preset_step == "nozzle":
            icon_name = "extruder"
            label_text = f"Nozzle\n{self.new_preset_name.upper()}"
        else:
            icon_name = "bed"
            label_text = f"Bed\n{self.new_preset_name.upper()}"
            
        # If the layout is already built and displayed, just swap the icon and label inside left box!
        if hasattr(self, "keypad_hbox") and self.keypad_hbox in self.content.get_children():
            for child in self.preheat_left_box.get_children():
                self.preheat_left_box.remove(child)
            
            large_icon = self._gtk.Image(icon_name, 120, 120)
            large_icon.set_halign(Gtk.Align.CENTER)
            self.preheat_left_box.pack_start(large_icon, False, False, 0)
            
            large_lbl = Gtk.Label(label=label_text)
            large_lbl.get_style_context().add_class("keypad-left-lbl")
            large_lbl.set_halign(Gtk.Align.CENTER)
            large_lbl.set_justify(Gtk.Justification.CENTER)
            self.preheat_left_box.pack_start(large_lbl, False, False, 0)
            
            self.content.show_all()
            return
            
        # Otherwise, build the split layout for the first time
        # Left container box
        self.preheat_left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        self.preheat_left_box.set_valign(Gtk.Align.CENTER)
        self.preheat_left_box.set_halign(Gtk.Align.CENTER)
        self.preheat_left_box.set_hexpand(True)
        self.preheat_left_box.set_vexpand(True)
        
        # Large icon (120x120 pixels)
        large_icon = self._gtk.Image(icon_name, 120, 120)
        large_icon.set_halign(Gtk.Align.CENTER)
        self.preheat_left_box.pack_start(large_icon, False, False, 0)
        
        # Large text label
        large_lbl = Gtk.Label(label=label_text)
        large_lbl.get_style_context().add_class("keypad-left-lbl")
        large_lbl.set_halign(Gtk.Align.CENTER)
        large_lbl.set_justify(Gtk.Justification.CENTER)
        self.preheat_left_box.pack_start(large_lbl, False, False, 0)
        
        # Horizontal split container
        self.keypad_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=25)
        self.keypad_hbox.set_hexpand(True)
        self.keypad_hbox.set_vexpand(True)
        self.keypad_hbox.set_margin_left(20)
        self.keypad_hbox.set_margin_right(20)
        self.keypad_hbox.set_margin_top(15)
        self.keypad_hbox.set_margin_bottom(15)
        
        self.keypad_hbox.pack_start(self.preheat_left_box, True, True, 0)
        
        # Pack keypad on right side
        self.keypad.set_hexpand(True)
        self.keypad.set_vexpand(True)
        self.keypad_hbox.pack_start(self.keypad, True, True, 0)
        
        self.content.add(self.keypad_hbox)
        self.content.show_all()

    def new_preset_temp_entered(self, temp):
        try:
            val = float(temp)
        except ValueError:
            return
            
        if self.new_preset_step == "nozzle":
            self.new_preset_nozzle = max(0.0, min(300.0, val))
            self.new_preset_step = "bed"
            self.keypad.clear()
            self._screen.base_panel.set_title(f"{self.new_preset_name.upper()} - Bed Temp")
            self.show_preheat_numpad()
        elif self.new_preset_step == "bed":
            self.new_preset_bed = max(0.0, min(120.0, val))
            
            # Save the new filament to configuration memory
            self.preheat_options[self.new_preset_name.lower()] = {
                "extruder": self.new_preset_nozzle,
                "bed": self.new_preset_bed
            }
            
            # Hide numpad and reload UI
            self.hide_numpad()
            self.rebuild_ui()

    def hide_numpad(self, widget=None):
        if hasattr(self, "keypad") and hasattr(self, "keypad_hbox"):
            if self.keypad in self.keypad_hbox.get_children():
                self.keypad_hbox.remove(self.keypad)
        if hasattr(self, "keypad_hbox") and self.keypad_hbox in self.content.get_children():
            self.content.remove(self.keypad_hbox)
        elif hasattr(self, "keypad") and self.keypad in self.content.get_children():
            self.content.remove(self.keypad)
        self._screen.base_panel.set_title(self.title)
        self.content.add(self.main_vbox)
        self.content.show_all()
        self.numpad_visible = False

    def start_delete_filament_flow(self, widget):
        self.entry_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.entry_vbox.set_margin_left(15)
        self.entry_vbox.set_margin_right(15)
        self.entry_vbox.set_margin_top(15)
        self.entry_vbox.set_margin_bottom(15)

        lbl = Gtk.Label(label="Select a filament preset to delete:")
        lbl.set_halign(Gtk.Align.START)
        self.entry_vbox.pack_start(lbl, False, False, 0)

        list_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        list_vbox.set_hexpand(True)
        list_vbox.set_vexpand(False)

        i = 0
        for option in self.preheat_options:
            if option == "cooldown":
                continue
            
            row_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row_hbox.get_style_context().add_class("frame-item")
            
            # Preset Name
            name_lbl = Gtk.Label(label=option.upper())
            name_lbl.set_halign(Gtk.Align.START)
            name_lbl.set_hexpand(True)
            row_hbox.pack_start(name_lbl, True, True, 10)
            
            # Delete Button
            btn_del = self._gtk.Button("delete", None, "color2")
            btn_del.set_hexpand(False)
            btn_del.set_vexpand(False)
            btn_del.set_size_request(40, 30)
            btn_del.connect("clicked", self.on_delete_preset, option)
            row_hbox.pack_end(btn_del, False, False, 10)
            
            list_vbox.pack_start(row_hbox, False, False, 2)
            i += 1

        scroll = self._gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(list_vbox)
        self.entry_vbox.pack_start(scroll, True, True, 0)

        bottom_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        bottom_hbox.set_size_request(-1, 30)
        bottom_hbox.set_halign(Gtk.Align.END)

        btn_cancel = self._gtk.Button(None, _("Done"), "color3")
        btn_cancel.set_hexpand(False)
        btn_cancel.set_vexpand(False)
        btn_cancel.set_size_request(100, 30)
        btn_cancel.connect("clicked", self.cancel_add_flow)
        bottom_hbox.pack_start(btn_cancel, False, False, 0)
        self.entry_vbox.pack_end(bottom_hbox, False, False, 0)

        self.content.remove(self.main_vbox)
        self.content.add(self.entry_vbox)
        self.content.show_all()

    def on_delete_preset(self, widget, option):
        self.preheat_options.pop(option, None)
        if self.entry_vbox in self.content.get_children():
            self.content.remove(self.entry_vbox)
        self.start_delete_filament_flow(widget)
