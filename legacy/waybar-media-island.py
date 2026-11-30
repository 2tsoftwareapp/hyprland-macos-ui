#!/usr/bin/python3
"""Waybar JSON stream and actions, following the most recently playing MPRIS player."""
import argparse
import datetime
import html
import json
import os
import sys
import time
import unicodedata
from pathlib import Path

from gi.repository import Gio, GLib

PREFIX = "org.mpris.MediaPlayer2."
INTERFACE = "org.mpris.MediaPlayer2.Player"
PATH = "/org/mpris/MediaPlayer2"
PAUSE_GRACE = 20
STATE = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "hypr-ui-island-player.json"


def compact(text, width=32):
    text = " ".join(str(text).split())
    result, used = "", 0
    for char in text:
        size = 0 if unicodedata.combining(char) else (2 if unicodedata.east_asian_width(char) in "WF" else 1)
        if used + size > width:
            return result + "…"
        result += char
        used += size
    return result


class Island:
    def __init__(self, part):
        self.part = part
        self.players = {}
        self.changed = {}
        self.last_playing = {}
        self.previous_output = None
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.bus.signal_subscribe(
            "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
            "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE,
            self.owner_changed, None,
        )
        names = self.bus.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
            "ListNames", None, GLib.VariantType.new("(as)"),
            Gio.DBusCallFlags.NONE, 1000, None,
        ).unpack()[0]
        for name in sorted(names):
            if name.startswith(PREFIX) and name != PREFIX + "playerctld":
                self.add(name)

    def add(self, name):
        try:
            proxy = Gio.DBusProxy.new_sync(
                self.bus, Gio.DBusProxyFlags.DO_NOT_AUTO_START | Gio.DBusProxyFlags.GET_INVALIDATED_PROPERTIES, None,
                name, PATH, INTERFACE, None,
            )
        except GLib.Error as error:
            print(f"island: cannot attach {name}: {error.message}", file=sys.stderr)
            return
        self.players[name] = proxy
        self.changed[name] = time.monotonic()
        proxy.connect("g-properties-changed", self.properties_changed, name)

    def owner_changed(self, connection, sender, path, interface, signal, parameters, data):
        name, old, new = parameters.unpack()
        if not name.startswith(PREFIX) or name == PREFIX + "playerctld":
            return
        self.players.pop(name, None)
        self.last_playing.pop(name, None)
        self.changed.pop(name, None)
        if new:
            self.add(name)
        self.emit()

    def properties_changed(self, proxy, properties, invalidated, name):
        if name not in self.players:
            return
        # Position updates must not steal priority from another playing player.
        if "PlaybackStatus" in properties.unpack():
            self.changed[name] = time.monotonic()
        self.emit()

    @staticmethod
    def prop(proxy, name, default=None):
        value = proxy.get_cached_property(name)
        return default if value is None else value.unpack()

    def selected(self, include_paused=False):
        now = time.monotonic()
        playing, paused = [], []
        for name, proxy in self.players.items():
            status = self.prop(proxy, "PlaybackStatus", "Stopped")
            if status == "Playing":
                self.last_playing[name] = now
                playing.append(name)
            elif status == "Paused" and (include_paused or now - self.last_playing.get(name, -float("inf")) < PAUSE_GRACE):
                paused.append(name)
        choices = playing or paused
        return max(choices, key=lambda name: self.changed[name]) if choices else None

    def record(self):
        name = self.selected()
        if name is None:
            if self.part != "main":
                return {"text": "", "class": "idle"}
            now = datetime.datetime.now()
            return {"text": "󰥔  " + now.strftime("%a %d %b   %H:%M"), "class": "idle",
                    "tooltip": now.strftime("%A, %d %B %Y") + "\nClick to open the calendar"}
        proxy = self.players[name]
        status = self.prop(proxy, "PlaybackStatus", "Stopped")
        state = "playing" if status == "Playing" else "paused"
        metadata = self.prop(proxy, "Metadata", {})
        title = metadata.get("xesam:title") or "Media playing"
        artists = metadata.get("xesam:artist", [])
        artist = ", ".join(artists) if isinstance(artists, (list, tuple)) else str(artists)
        if self.part != "main":
            icons = {"previous": "󰒮", "toggle": "󰏤" if state == "playing" else "󰐊", "next": "󰒭"}
            capabilities = {"previous": "CanGoPrevious", "toggle": "CanPause" if state == "playing" else "CanPlay", "next": "CanGoNext"}
            enabled = self.prop(proxy, "CanControl", False) and self.prop(proxy, capabilities[self.part], False)
            return {"text": icons[self.part] if enabled else "", "class": state,
                    "tooltip": {"previous": "Previous track", "toggle": "Play / Pause", "next": "Next track"}[self.part]}
        icon = "󰎈" if state == "playing" else "󰏤"
        tooltip = html.escape(str(title))
        if artist:
            tooltip += "\n" + html.escape(artist)
        tooltip += "\n" + html.escape(name[len(PREFIX):])
        tooltip += "\nClick: Play / Pause · Right-click: Calendar\nHover: controls · Scroll: previous / next track"
        return {"text": icon + "  " + html.escape(compact(title)), "class": state, "tooltip": tooltip}

    def emit(self):
        output = json.dumps(self.record(), ensure_ascii=False)
        if output != self.previous_output:
            if self.part == "main":
                # Actions run in a separate process; keep them on the displayed player.
                temporary = STATE.with_suffix(f".{os.getpid()}.tmp")
                temporary.write_text(json.dumps({"player": self.selected()}))
                temporary.replace(STATE)
            print(output, flush=True)
            self.previous_output = output
        return GLib.SOURCE_CONTINUE

    def action(self, action):
        try:
            name = json.loads(STATE.read_text())["player"]
        except FileNotFoundError:
            name = self.selected(include_paused=True)
        if name not in self.players:
            name = None
        if action == "calendar" or (action == "toggle" and name is None):
            import subprocess
            subprocess.Popen([str(Path.home() / ".config/hypr-ui/calendar/calendar-toggle.sh")])
            return
        if name:
            method = {"toggle": "PlayPause", "previous": "Previous", "next": "Next"}[action]
            self.players[name].call_sync(method, None, Gio.DBusCallFlags.NONE, 1000, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", choices=["main", "previous", "toggle", "next"], default="main")
    parser.add_argument("--action", choices=["toggle", "previous", "next", "calendar"])
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    island = Island(args.part)
    if args.action:
        island.action(args.action)
    else:
        island.emit()
        if not args.once:
            GLib.timeout_add_seconds(1, island.emit)
            GLib.MainLoop().run()


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except GLib.Error as error:
        print(f"island: {error.message}", file=sys.stderr)
        sys.exit(1)
