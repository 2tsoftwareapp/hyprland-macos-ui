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

buttons = []


def run_action(button, command):
    subprocess.Popen(command, shell=True)
    Gtk.main_quit()


def key_press(window, event):
    if event.keyval == Gdk.KEY_Escape:
        Gtk.main_quit()
        return True
    if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
        current = window.get_focus()
        index = buttons.index(current) if current in buttons else -1
        step = -1 if event.keyval == Gdk.KEY_Up else 1
        buttons[(index + step) % len(buttons)].grab_focus()
        return True
    return False


def main():
    config = json.loads((ROOT / 'notifications/config.json').read_text())
    provider = Gtk.CssProvider()
    provider.load_from_path(str(ROOT / 'bar/style.css'))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, 800)
    window = Gtk.Window()
    window.set_default_size(1, 1)
    GtkLayerShell.init_for_window(window)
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
            GtkLayerShell.set_monitor(window, display.get_monitor(i))
            break
    GtkLayerShell.set_namespace(window, 'hypr-ui-power-anchor')
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.TOP, True)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.RIGHT, True)
    # SwayNC applies its margin below the workspace reserved by Waybar.
    top = monitor['reserved'][1] + config['control-center-margin-top']
    GtkLayerShell.set_margin(window, GtkLayerShell.Edge.TOP, top)
    GtkLayerShell.set_margin(window, GtkLayerShell.Edge.RIGHT, config['control-center-margin-right'])
    GtkLayerShell.set_exclusive_zone(window, -1)
    window.set_name('power-menu')
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.ON_DEMAND)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for edge in ['top', 'bottom', 'start', 'end']:
        getattr(box, 'set_margin_' + edge)(5)
    for label, command in [('Log out', 'hyprctl dispatch exit'),
                           ('Restart', 'systemctl reboot'),
                           ('Power off', 'systemctl poweroff')]:
        button = Gtk.Button(label=label)
        button.get_child().set_xalign(0)
        button.connect('clicked', run_action, command)
        box.pack_start(button, False, False, 0)
        buttons.append(button)
    window.add(box)
    window.connect('key-press-event', key_press)
    window.connect('destroy', Gtk.main_quit)
    window.show_all()
    window.set_focus(None)
    Gtk.main()


main()
