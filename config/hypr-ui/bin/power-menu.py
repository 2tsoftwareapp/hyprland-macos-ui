#!/usr/bin/python3
"""Anchor the native power menu below Waybar, at the notification panel offset."""
import json
from pathlib import Path
import subprocess

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gtk, GtkLayerShell

ROOT = Path(__file__).resolve().parents[1]


class PowerMenu(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='org.hyprui.PowerMenu')
        self.window = None

    def do_activate(self):
        if self.window is not None:
            self.quit()
            return
        config = json.loads((ROOT / 'notifications/config.json').read_text())
        provider = Gtk.CssProvider()
        provider.load_from_path(str(ROOT / 'bar/style.css'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, 800)
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_default_size(1, 1)
        GtkLayerShell.init_for_window(self.window)
        monitors = json.loads(subprocess.check_output(['hyprctl', '-j', 'monitors'], text=True))
        cursor = json.loads(subprocess.check_output(['hyprctl', '-j', 'cursorpos'], text=True))
        monitor = next(m for m in monitors
                       if m['x'] <= cursor['x'] < m['x'] + m['width'] / m['scale']
                       and m['y'] <= cursor['y'] < m['y'] + m['height'] / m['scale'])
        focused = monitor['name']
        display = Gdk.Display.get_default()
        screen = Gdk.Screen.get_default()
        for i in range(display.get_n_monitors()):
            if screen.get_monitor_plug_name(i) == focused:
                GtkLayerShell.set_monitor(self.window, display.get_monitor(i))
                break
        GtkLayerShell.set_namespace(self.window, 'hypr-ui-power-anchor')
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.RIGHT, True)
        # SwayNC applies its margin below the workspace reserved by Waybar.
        top = monitor['reserved'][1] + config['control-center-margin-top']
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.TOP, top)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.RIGHT, config['control-center-margin-right'])
        GtkLayerShell.set_exclusive_zone(self.window, -1)
        self.window.set_name('power-menu')
        GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.ON_DEMAND)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for edge in ['top', 'bottom', 'start', 'end']:
            getattr(box, 'set_margin_' + edge)(5)
        self.buttons = []
        for label, command in [('Restart', 'reboot'), ('Power off', 'poweroff')]:
            button = Gtk.Button(label=label)
            button.get_child().set_xalign(0)
            button.connect('clicked', self.run_action, command)
            box.pack_start(button, False, False, 0)
            self.buttons.append(button)
        self.window.add(box)
        self.window.connect('key-press-event', self.key_press)
        self.window.show_all()
        self.window.set_focus(None)

    def key_press(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.quit()
            return True
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            current = self.window.get_focus()
            index = self.buttons.index(current) if current in self.buttons else -1
            step = -1 if event.keyval == Gdk.KEY_Up else 1
            self.buttons[(index + step) % len(self.buttons)].grab_focus()
            return True
        return False

    def run_action(self, item, command):
        subprocess.Popen(['systemctl', command])
        self.quit()


PowerMenu().run()
