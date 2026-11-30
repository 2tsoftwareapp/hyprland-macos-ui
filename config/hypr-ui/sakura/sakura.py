#!/usr/bin/python3
"""Full-screen sakura petal overlay (GTK4 + layer-shell). Click-through, auto-closes.

Usage: sakura.py [duration_seconds]
Re-running while active restarts the effect instead of stacking windows.
No pycairo-gi bridge needed: petals are drawn with Gsk paths.
"""
import ctypes
import math
import os
import random
import sys

LAYER_LIB = "/usr/lib/x86_64-linux-gnu/libgtk4-layer-shell.so"
# layer-shell must be loaded before libwayland-client; re-exec once with LD_PRELOAD.
if LAYER_LIB not in os.environ.get("LD_PRELOAD", ""):
    os.environ["LD_PRELOAD"] = (os.environ.get("LD_PRELOAD", "") + " " + LAYER_LIB).strip()
    os.execv(sys.executable, [sys.executable] + sys.argv)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk, Gtk4LayerShell  # noqa: E402

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
FADE = 0.8
PETALS = 70
COLORS = [(1.0, 0.72, 0.80), (1.0, 0.80, 0.86), (0.98, 0.62, 0.74), (1.0, 0.88, 0.92)]


def make_petal_path():
    """Unit petal (size 1) as a Gsk path; scaled per petal at draw time."""
    b = Gsk.PathBuilder.new()
    b.move_to(0, -1)
    b.cubic_to(0.9, -0.6, 0.7, 0.5, 0, 1)
    b.cubic_to(-0.7, 0.5, -0.9, -0.6, 0, -1)
    b.close()
    return b.to_path()


PETAL_PATH = make_petal_path()


def make_input_transparent(surface):
    """Give the Wayland surface an empty input region so clicks pass through."""
    gtk = ctypes.CDLL("libgtk-4.so.1")
    cairo_lib = ctypes.CDLL("libcairo.so.2")
    cairo_lib.cairo_region_create.restype = ctypes.c_void_p
    cairo_lib.cairo_region_destroy.argtypes = [ctypes.c_void_p]
    gtk.gdk_surface_set_input_region.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    ctypes.pythonapi.PyCapsule_GetPointer.restype = ctypes.c_void_p
    ctypes.pythonapi.PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
    ptr = ctypes.pythonapi.PyCapsule_GetPointer(surface.__gpointer__, None)
    region = cairo_lib.cairo_region_create()
    gtk.gdk_surface_set_input_region(ptr, region)
    cairo_lib.cairo_region_destroy(region)


class Petal:
    def __init__(self, w, h):
        self.x = random.uniform(0, w)
        self.y = random.uniform(-h * 0.5, 0)
        self.size = random.uniform(9, 18)
        self.vy = random.uniform(h / 5.5, h / 3.2)
        self.sway = random.uniform(20, 60)
        self.phase = random.uniform(0, math.tau)
        self.rot = random.uniform(0, 360)
        self.vrot = random.uniform(-140, 140)
        c = random.choice(COLORS)
        self.color = Gdk.RGBA()
        self.color.red, self.color.green, self.color.blue, self.color.alpha = c[0], c[1], c[2], 0.9


class Canvas(Gtk.Widget):
    def __init__(self, w, h):
        super().__init__()
        self.w, self.h = w, h
        self.petals = [Petal(w, h) for _ in range(PETALS)]
        self.elapsed = 0.0

    def do_snapshot(self, snap):
        alpha = 1.0 if self.elapsed < DURATION - FADE else max(0.0, (DURATION - self.elapsed) / FADE)
        snap.push_opacity(alpha)
        pt = Graphene.Point()
        for p in self.petals:
            snap.save()
            pt.init(p.x + math.sin(p.y / 90 + p.phase) * p.sway, p.y)
            snap.translate(pt)
            snap.rotate(p.rot)
            snap.scale(p.size, p.size)
            snap.append_fill(PETAL_PATH, Gsk.FillRule.WINDING, p.color)
            snap.restore()
        snap.pop()


class Overlay(Gtk.Window):
    def __init__(self, app, monitor):
        super().__init__(application=app)
        geo = monitor.get_geometry()
        self.canvas = Canvas(geo.width, geo.height)
        self.t0 = self.last = None

        Gtk4LayerShell.init_for_window(self)
        Gtk4LayerShell.set_namespace(self, "sakura")
        Gtk4LayerShell.set_layer(self, Gtk4LayerShell.Layer.OVERLAY)
        Gtk4LayerShell.set_monitor(self, monitor)
        for edge in (Gtk4LayerShell.Edge.TOP, Gtk4LayerShell.Edge.BOTTOM,
                     Gtk4LayerShell.Edge.LEFT, Gtk4LayerShell.Edge.RIGHT):
            Gtk4LayerShell.set_anchor(self, edge, True)
        Gtk4LayerShell.set_exclusive_zone(self, -1)
        Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.NONE)

        self.set_child(self.canvas)
        self.add_css_class("sakura")
        self.connect("map", lambda *_: make_input_transparent(self.get_surface()))
        self.add_tick_callback(self.tick)

    def restart(self):
        self.t0 = None
        self.canvas.petals = [Petal(self.canvas.w, self.canvas.h) for _ in range(PETALS)]

    def tick(self, _w, clock):
        now = clock.get_frame_time() / 1e6
        if self.t0 is None:
            self.t0 = self.last = now
        dt, self.last = now - self.last, now
        for p in self.canvas.petals:
            p.y += p.vy * dt
            p.rot += p.vrot * dt
        self.canvas.elapsed = now - self.t0
        self.canvas.queue_draw()
        if self.canvas.elapsed >= DURATION:
            self.get_application().quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.hypr_ui.sakura", flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.overlays = []

    def do_activate(self):
        if self.overlays:
            for o in self.overlays:
                o.restart()
            return
        css = Gtk.CssProvider()
        css.load_from_string("window.sakura { background: transparent; }")
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        mons = Gdk.Display.get_default().get_monitors()
        for i in range(mons.get_n_items()):
            o = Overlay(self, mons.get_item(i))
            self.overlays.append(o)
            o.present()
        self.hold()


if __name__ == "__main__":
    App().run([sys.argv[0]])
