# -*- coding: utf-8 -*-
"""Shared look and building blocks for the Make3D layout.

Everything visual lives in two places so it is easy to change later:
  styles/_make3d/make3d.css   sizes, spacing, colours of every Make3D widget
  styles/_make3d/icons/       the extra line icons (white strokes, recoloured here)
Sizes in the CSS are written as S(1.5): 1.5 x the screen's base font size, so the
same file scales from 3.5" 480x320 up to 7" 1280x800 and portrait screens.
"""
import json
import logging
import math
import os
import pathlib
import re

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk, Pango  # noqa: E402

KS_DIR = pathlib.Path(__file__).resolve().parent.parent
M3D_DIR = KS_DIR / "styles" / "_make3d"

PALETTES = {
    "dark": {"bg": "#0c0f12", "surface": "#1d232b", "press": "#2b303c", "text": "#f1f3f5", "muted": "#8b95a1",
             "accent": "#007acc", "err": "#e5484d", "ok": "#2fb36b", "warn": "#f57c00", "line": "#232a33"},
    "light": {"bg": "#f4f6f8", "surface": "#ffffff", "press": "#e6e9ee", "text": "#111827", "muted": "#6b7280",
              "accent": "#007acc", "err": "#dc2626", "ok": "#16a34a", "warn": "#d97706", "line": "#e2e5ea"},
}

SPEED_MODES = [  # (key, label, percent, icon)
    ("slow", "Slow", 50, "spd-slow"),
    ("normal", "Normal", 100, "spd-normal"),
    ("fast", "Fast", 125, "spd-fast"),
    ("turbo", "Turbo", 150, "spd-turbo"),
]

_provider = None


def is_light(screen):
    theme = (getattr(screen, "theme", "") or screen._config.get_main_config().get("theme", "")).lower()
    return "light" in theme


def pal(screen):
    return PALETTES["light" if is_light(screen) else "dark"]


def fs(screen):
    """Base size (px) the whole layout scales from."""
    return max(11.0, min(float(screen.gtk.font_size), 26.0))


def S(screen, k):
    return int(round(fs(screen) * k))


def load_css(screen):
    """(Re)install the Make3D stylesheet above the theme."""
    global _provider
    try:
        css = (M3D_DIR / "make3d.css").read_text(encoding="utf-8")
    except OSError as e:
        logging.error(f"make3d.css missing: {e}")
        return
    p = pal(screen)
    defs = "".join(f"@define-color m3d_{k} {v};\n" for k, v in p.items())
    base = fs(screen)
    css = re.sub(r"S\(([-0-9.]+)\)", lambda m: f"{max(0, round(base * float(m.group(1))))}px", css)
    gscreen = Gdk.Screen.get_default()
    if gscreen is None:
        return
    if _provider is not None:
        Gtk.StyleContext.remove_provider_for_screen(gscreen, _provider)
    _provider = Gtk.CssProvider()
    try:
        _provider.load_from_data((defs + css).encode())
    except Exception as e:  # keep running with the theme alone
        logging.error(f"make3d.css parse error: {e}")
        return
    Gtk.StyleContext.add_provider_for_screen(gscreen, _provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


# ------------------------------------------------------------------ icons
_icon_cache = {}


def pixbuf(screen, name, size, color=None):
    """Make3D line icon (recoloured) if we have one, else the theme's icon."""
    size = int(size)
    path = M3D_DIR / "icons" / f"{name}.svg"
    if path.exists():
        color = color or pal(screen)["text"]
        key = (name, size, color)
        if key not in _icon_cache:
            data = path.read_text(encoding="utf-8").replace("#ffffff", color).replace("#fff\"", f"{color}\"")
            loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
            try:
                loader.set_size(size, size)
                loader.write(data.encode())
                loader.close()
                _icon_cache[key] = loader.get_pixbuf()
            except Exception as e:
                logging.error(f"icon {name}: {e}")
                _icon_cache[key] = None
        return _icon_cache[key]
    return screen.gtk.PixbufFromIcon(name, size, size)


def image(screen, name, size, color=None):
    pb = pixbuf(screen, name, size, color)
    return Gtk.Image.new_from_pixbuf(pb) if pb is not None else Gtk.Image()


# ------------------------------------------------------------------ widgets
def cls(widget, *names):
    ctx = widget.get_style_context()
    for n in names:
        if n:
            ctx.add_class(n)
    return widget


def label(text="", *names, xalign=None, ellipsize=False, markup=False):
    lbl = Gtk.Label()
    if markup:
        lbl.set_markup(text)
    else:
        lbl.set_text(text)
    if xalign is not None:
        lbl.set_xalign(xalign)
        lbl.set_halign(Gtk.Align.START if xalign == 0 else Gtk.Align.END if xalign == 1 else Gtk.Align.CENTER)
    if ellipsize:
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
    return cls(lbl, *names)


def box(vertical=False, spacing=0, *names, homogeneous=False):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                spacing=spacing, homogeneous=homogeneous)
    return cls(b, *names)


def button(screen, icon=None, text=None, *names, icon_size=1.6, vertical=False, color=None, callback=None,
           args=()):
    """Flat button: optional icon + optional text (side by side, or stacked)."""
    b = Gtk.Button(can_focus=False)
    b.set_relief(Gtk.ReliefStyle.NONE)
    inner = box(vertical, S(screen, .45 if not vertical else .3))
    inner.set_halign(Gtk.Align.CENTER)
    inner.set_valign(Gtk.Align.CENTER)
    if icon:
        img = image(screen, icon, S(screen, icon_size), color)
        inner.pack_start(img, False, False, 0)
        b.m3d_icon = img
    if text is not None:
        lbl = label(text, "m3d-btn-label")
        lbl.set_line_wrap(False)
        inner.pack_start(lbl, False, False, 0)
        b.m3d_label = lbl
    b.add(inner)
    cls(b, "m3d-btn", *names)
    b.connect("clicked", screen.screensaver.reset_timeout)
    if callback:
        b.connect("clicked", callback, *args)
    return b


def set_button_text(btn, text):
    if hasattr(btn, "m3d_label"):
        btn.m3d_label.set_text(text)


def set_button_icon(screen, btn, icon, size, color=None):
    if hasattr(btn, "m3d_icon"):
        pb = pixbuf(screen, icon, S(screen, size), color)
        if pb is not None:
            btn.m3d_icon.set_from_pixbuf(pb)


def card(*names, vertical=True, spacing=0):
    return box(vertical, spacing, "m3d-card", *names)


def thumb_pixbuf(panel, filename, size):
    """G-code thumbnail scaled to fit size x size, or None."""
    if not filename:
        return None
    try:
        return panel.get_file_image(filename, size, size)
    except Exception as e:
        logging.debug(f"thumbnail {filename}: {e}")
        return None


def file_icon_pixbuf(screen, size):
    return screen.gtk.PixbufFromIcon("file", size, size) or screen.gtk.PixbufFromIcon("files", size, size)


def fmt_offset(z):
    return f"{'+' if z >= 0 else '−'}{abs(z):.3f}"


def sheet(screen, title, body, buttons, callback, *args):
    """Full-screen confirmation / chooser dialog in the Make3D style."""
    wrap = box(True, S(screen, .6), "m3d-sheet")
    question = body is None or isinstance(body, str)  # a plain question: centre it
    if title:
        t = label(title, "m3d-sheet-title", xalign=.5 if question else 0)
        t.set_line_wrap(True)
        if question:
            t.set_justify(Gtk.Justification.CENTER)
        wrap.pack_start(t, False, False, 0)
    if isinstance(body, str):
        body = label(body, "m3d-sheet-text", xalign=.5)
        body.set_line_wrap(True)
        body.set_justify(Gtk.Justification.CENTER)
        wrap.pack_start(body, False, False, 0)
    elif body is not None:
        wrap.pack_start(body, True, True, 0)
    if question:
        wrap.set_valign(Gtk.Align.CENTER)
        wrap.set_vexpand(True)
    dialog = screen.gtk.Dialog(title or "", buttons, wrap, callback, *args)
    cls(dialog, "m3d-dialog")
    return dialog


# ------------------------------------------------------------------ progress ring
class Ring(Gtk.DrawingArea):
    """Progress ring with the G-code thumbnail shown inside it."""

    def __init__(self, screen):
        super().__init__()
        self.screen = screen
        self.fraction = 0.0
        self.thumb = None
        self.paused = False
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.connect("draw", self._draw)

    def set_fraction(self, f):
        f = max(0.0, min(1.0, float(f or 0)))
        if abs(f - self.fraction) > 1e-4:
            self.fraction = f
            self.queue_draw()

    def set_thumb(self, pb):
        self.thumb = pb
        self.queue_draw()

    def set_paused(self, paused):
        if paused != self.paused:
            self.paused = paused
            self.queue_draw()

    @staticmethod
    def _rgb(hexs):
        h = hexs.lstrip("#")
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))

    def _draw(self, widget, cr):
        p = pal(self.screen)
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        d = min(w, h)
        if d < 10:
            return False
        cx, cy = w / 2, h / 2
        lw = max(4.0, d * 0.06)
        r = d / 2 - lw / 2 - 1
        cr.set_line_width(lw)
        cr.set_source_rgb(*self._rgb(p["press"]))
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()
        if self.fraction > 0:
            cr.set_source_rgb(*self._rgb(p["warn"] if self.paused else p["accent"]))
            cr.set_line_cap(1)  # round
            cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * self.fraction)
            cr.stroke()
        inner = r - lw / 2 - max(3.0, d * 0.035)
        cr.set_source_rgb(*self._rgb(p["surface"]))
        cr.arc(cx, cy, inner, 0, 2 * math.pi)
        cr.fill()
        if self.thumb is not None:
            side = inner * 1.5
            pb = self.thumb
            scale = side / max(pb.get_width(), pb.get_height())
            pw, ph = pb.get_width() * scale, pb.get_height() * scale
            cr.save()
            cr.arc(cx, cy, inner, 0, 2 * math.pi)
            cr.clip()
            cr.translate(cx - pw / 2, cy - ph / 2)
            cr.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
            cr.restore()
        return False


# ------------------------------------------------------------------ filament presets
def presets_path(screen):
    cfg = getattr(screen._config, "config_path", None)
    base = os.path.dirname(cfg) if cfg and os.path.isdir(os.path.dirname(cfg)) else os.path.expanduser("~")
    return os.path.join(base, "make3d_presets.json")


def load_presets(screen):
    """[{name, extruder, bed}] - saved list, or the [preheat ...] sections the first time."""
    path = presets_path(screen)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return [{"name": str(p["name"]), "extruder": float(p["extruder"]), "bed": float(p["bed"])} for p in data]
    except FileNotFoundError:
        pass
    except Exception as e:
        logging.error(f"presets file {path}: {e}")
    out = []
    for name, opt in screen._config.get_preheat_options().items():
        if name == "cooldown" or not opt:
            continue
        ext = next((v for k, v in opt.items() if k.startswith("extruder") and v is not None), 0)
        out.append({"name": name.upper(), "extruder": float(ext or 0), "bed": float(opt.get("bed") or 0)})
    return out or [{"name": "PLA", "extruder": 215, "bed": 60}, {"name": "PETG", "extruder": 240, "bed": 80},
                   {"name": "ABS", "extruder": 250, "bed": 100}]


def save_presets(screen, presets):
    path = presets_path(screen)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(presets, f, indent=2)
    except Exception as e:
        logging.error(f"Could not save presets to {path}: {e}")
        screen.show_popup_message(f"Could not save presets: {e}")


def apply_preset(screen, preset):
    printer = screen.printer
    for tool in printer.get_tools():
        screen._ws.klippy.set_tool_temp(printer.get_tool_number(tool), preset["extruder"])
        break
    if printer.config_section_exists("heater_bed"):
        screen._ws.klippy.set_bed_temp(preset["bed"])
