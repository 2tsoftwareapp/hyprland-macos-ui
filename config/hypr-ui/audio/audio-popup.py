#!/usr/bin/python3
"""Waybar audio panel using the current WirePlumber output and microphone."""
import concurrent.futures
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIGHT = (Path.home() / ".config/hypr-ui/theme/current").resolve().name == "light"
os.environ["GTK_THEME"] = "Adwaita" if LIGHT else "Adwaita:dark"

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell, Pango

PID = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "hypr-ui-audio.pid"
CHANNELS = {"output": "@DEFAULT_AUDIO_SINK@", "input": "@DEFAULT_AUDIO_SOURCE@"}


def command(*args):
    result = subprocess.run(["wpctl", *map(str, args)], capture_output=True, text=True,
                            timeout=2, env=dict(os.environ, LC_ALL="C"))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "WirePlumber command failed")
    return result.stdout


def read_channel(alias):
    details = command("inspect", alias)
    match = re.search(r"^id (\d+),", details)
    if match is None:
        raise ValueError("Cannot identify the default audio device")
    node = int(match[1])
    name = re.search(r'\bnode\.description = "(.*)"', details)
    if name is None:
        name = re.search(r'\bnode\.nick = "(.*)"', details)
    volume = command("get-volume", node)
    level = re.fullmatch(r"Volume:\s+([0-9]+(?:\.[0-9]+)?)\s*(\[MUTED\])?\s*", volume)
    if level is None:
        raise ValueError("Cannot read the audio volume")
    return {"id": node, "name": name[1] if name else alias,
            "volume": float(level[1]) * 100, "muted": bool(level[2])}


def anchor(window):
    cx, cy = map(int, subprocess.check_output(["hyprctl", "cursorpos"], text=True).replace(" ", "").split(","))
    display = Gdk.Display.get_default()
    monitor = display.get_monitor_at_point(cx, cy)
    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, "hypr-ui-audio")
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_monitor(window, monitor)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.TOP, True)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.RIGHT, True)
    GtkLayerShell.set_margin(window, GtkLayerShell.Edge.TOP, 6)
    GtkLayerShell.set_margin(window, GtkLayerShell.Edge.RIGHT, 14)
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.ON_DEMAND)


class AudioPanel(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.hyprui.Audio", flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.widgets = {}
        self.devices = {}
        self.generation = 0
        self.read_pending = False
        self.updating = False
        self.closing = False
        self.error = None

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        provider = Gtk.CssProvider()
        provider.load_from_path(str(ROOT / "style.css"))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, 1000)
        if LIGHT:
            provider = Gtk.CssProvider()
            provider.load_from_path(str(ROOT / "light.css"))
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, 1001)
        window = Gtk.ApplicationWindow(application=self, title="Audio")
        anchor(window)
        window.set_decorated(False)
        window.set_resizable(False)
        window.set_default_size(320, 1)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("top", "bottom", "start", "end"):
            getattr(root, "set_margin_" + side)(16)
        header = Gtk.Box(spacing=8)
        title = Gtk.Label(label="Sound", xalign=0)
        title.get_style_context().add_class("title")
        header.pack_start(title, True, True, 0)
        close = Gtk.Button(label="×")
        close.get_style_context().add_class("close")
        close.set_tooltip_text("Close")
        close.connect("clicked", lambda *_: self.quit())
        header.pack_end(close, False, False, 0)
        root.pack_start(header, False, False, 0)
        for key, caption in (("output", "Output"), ("input", "Microphone")):
            root.pack_start(self.channel_widget(key, caption), False, False, 0)
        self.error = Gtk.Label(xalign=0)
        self.error.set_line_wrap(True)
        self.error.set_max_width_chars(40)
        self.error.get_style_context().add_class("error")
        self.error.set_no_show_all(True)
        root.pack_start(self.error, False, False, 0)
        window.add(root)
        window.connect("key-press-event", self.on_key)
        window.connect("destroy", lambda *_: self.quit())
        self.window = window
        window.show_all()
        window.present()
        self.refresh()
        GLib.timeout_add(500, self.refresh)

    def channel_widget(self, key, caption):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.get_style_context().add_class("channel")
        row = Gtk.Box(spacing=8)
        heading = Gtk.Label(label=caption, xalign=0)
        heading.get_style_context().add_class("heading")
        row.pack_start(heading, True, True, 0)
        percent = Gtk.Label(label="—")
        percent.get_style_context().add_class("percent")
        row.pack_end(percent, False, False, 0)
        box.pack_start(row, False, False, 0)
        name = Gtk.Label(label="Reading devices…", xalign=0)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_max_width_chars(34)
        name.get_style_context().add_class("device-name")
        box.pack_start(name, False, False, 0)
        controls = Gtk.Box(spacing=10)
        mute = Gtk.Button(label="󰝟" if key == "output" else "󰍭")
        mute.get_style_context().add_class("mute")
        mute.set_sensitive(False)
        mute.connect("clicked", self.toggle_mute, key)
        controls.pack_start(mute, False, False, 0)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        scale.set_draw_value(False)
        scale.set_sensitive(False)
        scale.set_hexpand(True)
        scale.set_tooltip_text("Drag or click to adjust volume")
        scale.connect("value-changed", self.volume_changed, key)
        scale.connect("button-press-event", self.drag_start, key)
        scale.connect("button-release-event", self.drag_end, key)
        controls.pack_start(scale, True, True, 0)
        box.pack_start(controls, False, False, 0)
        self.widgets[key] = {"name": name, "percent": percent, "mute": mute, "scale": scale,
                             "dragging": False, "timer": 0, "pending": 0}
        return box

    def refresh(self):
        if self.closing:
            return GLib.SOURCE_REMOVE
        if self.read_pending:
            return GLib.SOURCE_CONTINUE
        self.read_pending = True
        generation = self.generation
        def read():
            result = {}
            for key, alias in CHANNELS.items():
                try:
                    result[key] = read_channel(alias)
                except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
                    result[key] = {"error": str(error)}
            return result
        future = self.pool.submit(read)
        future.add_done_callback(lambda result: GLib.idle_add(self.apply_read, result, generation))
        return GLib.SOURCE_CONTINUE

    def apply_read(self, future, generation):
        self.read_pending = False
        if self.closing:
            return GLib.SOURCE_REMOVE
        result = future.result()
        if generation != self.generation:
            return GLib.SOURCE_REMOVE
        self.updating = True
        try:
            for key, device in result.items():
                widgets = self.widgets[key]
                if widgets["dragging"] or widgets["pending"] or widgets["timer"]:
                    continue
                if "error" in device:
                    self.devices.pop(key, None)
                    widgets["name"].set_text("No device available")
                    widgets["name"].set_tooltip_text(device["error"])
                    widgets["percent"].set_text("—")
                    widgets["mute"].set_sensitive(False)
                    widgets["scale"].set_sensitive(False)
                    continue
                self.devices[key] = device
                widgets["name"].set_text(device["name"])
                widgets["name"].set_tooltip_text(device["name"])
                widgets["percent"].set_text(f'{device["volume"]:.0f}%')
                widgets["scale"].set_value(min(100, device["volume"]))
                widgets["scale"].set_sensitive(True)
                widgets["mute"].set_sensitive(True)
                muted = device["muted"]
                widgets["mute"].set_label(("󰝟" if muted else "") if key == "output" else ("󰍭" if muted else "󰍬"))
                widgets["mute"].set_tooltip_text(("Unmute" if muted else "Mute") if key == "output" else ("Unmute microphone" if muted else "Mute microphone"))
                context = widgets["mute"].get_style_context()
                context.add_class("muted") if muted else context.remove_class("muted")
        finally:
            self.updating = False
        return GLib.SOURCE_REMOVE

    def volume_changed(self, scale, key):
        if self.updating or key not in self.devices:
            return
        widgets = self.widgets[key]
        widgets["percent"].set_text(f"{scale.get_value():.0f}%")
        if widgets["timer"]:
            GLib.source_remove(widgets["timer"])
        self.generation += 1
        node = self.devices[key]["id"]
        widgets["timer"] = GLib.timeout_add(40, self.write_volume, key, node, scale.get_value())

    def write_volume(self, key, node, value):
        self.widgets[key]["timer"] = 0
        self.submit(key, "set-volume", "--limit", "1.0", node, f"{max(0, min(100, value)):.0f}%")
        return GLib.SOURCE_REMOVE

    def toggle_mute(self, button, key):
        if key in self.devices:
            self.generation += 1
            self.submit(key, "set-mute", self.devices[key]["id"], "toggle")

    def submit(self, key, *args):
        self.widgets[key]["pending"] += 1
        future = self.pool.submit(command, *args)
        future.add_done_callback(lambda result: GLib.idle_add(self.write_finished, key, result))

    def write_finished(self, key, future):
        self.widgets[key]["pending"] -= 1
        if self.closing:
            return GLib.SOURCE_REMOVE
        try:
            future.result()
            self.error.hide()
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            self.error.set_text("Unable to adjust sound: " + str(error))
            self.error.show()
        self.refresh()
        return GLib.SOURCE_REMOVE

    def drag_start(self, scale, event, key):
        self.widgets[key]["dragging"] = True
        return False

    def drag_end(self, scale, event, key):
        self.widgets[key]["dragging"] = False
        return False

    def on_key(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.quit()
            return True
        return False

    def do_shutdown(self):
        self.closing = True
        # Flush the last slider value if the panel closes during its 40ms debounce.
        for key, widgets in self.widgets.items():
            if widgets["timer"]:
                GLib.source_remove(widgets["timer"])
                self.write_volume(key, self.devices[key]["id"], widgets["scale"].get_value())
        self.pool.shutdown(wait=True)
        PID.unlink(missing_ok=True)
        Gtk.Application.do_shutdown(self)


def main():
    GLib.set_prgname("dev.hyprui.Audio")
    Gdk.set_program_class("dev.hyprui.Audio")
    app = AudioPanel()
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    PID.write_text(str(os.getpid()))
    try:
        return app.run(sys.argv)
    finally:
        PID.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
