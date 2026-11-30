#!/usr/bin/python3
"""MPRIS, artwork cache and interaction state for the Eww Island."""
import concurrent.futures
import datetime
import fcntl
import hashlib
import json
import math
import os
import signal
import socket
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GdkPixbuf, Gio, GLib, Pango, PangoCairo

PREFIX = "org.mpris.MediaPlayer2."
IFACE = "org.mpris.MediaPlayer2.Player"
PATH = "/org/mpris/MediaPlayer2"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "hypr-ui-island/art"
MAX_COVER_BYTES = 8 * 1024 * 1024
PREFERENCES = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "hypr-ui-island/state.json"


def clean(text):
    return " ".join(str(text).split())


def duration(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def marquee(width, viewport, elapsed):
    distance = max(0, width - viewport)
    if distance == 0:
        return 0
    travel = distance / 24
    phase = elapsed % (travel * 2 + 3)
    offset = max(0, min(distance, (phase - 1.5) * 24))
    if phase > travel + 3:
        offset = max(0, distance - (phase - travel - 3) * 24)
    return -round(offset, 1)


def cover(url, key):
    """Only decoded images enter the cache; never interpolate MPRIS data in shell/CSS."""
    destination = CACHE / (hashlib.sha256(key.encode()).hexdigest() + ".png")
    if destination.exists():
        return str(destination)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "file" and parsed.netloc in ("", "localhost"):
        with Path(urllib.request.url2pathname(parsed.path)).open("rb") as stream:
            data = stream.read(MAX_COVER_BYTES + 1)
    elif parsed.scheme in ("http", "https"):
        request = urllib.request.Request(url, headers={"User-Agent": "HyprUI-Island/1"})
        with urllib.request.urlopen(request, timeout=6) as response:
            if urllib.parse.urlparse(response.url).scheme not in ("http", "https"):
                raise ValueError("unsupported artwork redirect")
            data = response.read(MAX_COVER_BYTES + 1)
    else:
        raise ValueError("unsupported artwork scheme")
    if len(data) > MAX_COVER_BYTES:
        raise ValueError("artwork exceeds 8 MiB")
    loader = GdkPixbuf.PixbufLoader.new()
    loader.set_size(256, 256)
    loader.write(data)
    loader.close()
    image = loader.get_pixbuf()
    if image is None:
        raise ValueError("artwork is not an image")
    temporary = destination.with_suffix(".tmp")
    image.savev(str(temporary), "png", [], [])
    temporary.replace(destination)
    # Bound only this widget's own generated image cache.
    for old in sorted(CACHE.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[128:]:
        old.unlink(missing_ok=True)
    return str(destination)


class Island:
    def __init__(self):
        CACHE.mkdir(parents=True, exist_ok=True)
        self.lock = (RUNTIME / "hypr-ui-island.lock").open("w")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.socket_path = RUNTIME / "hypr-ui-island.sock"
        self.socket_path.unlink(missing_ok=True)
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.socket.bind(str(self.socket_path))
        self.socket.setblocking(False)
        GLib.io_add_watch(self.socket.fileno(), GLib.IO_IN, self.receive)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.players = {}
        self.recency = {}
        self.statuses = {}
        preferences = self.load_preferences()
        self.dismissed = preferences.get("dismissed", False)
        self.last_player = preferences.get("last_player", "")
        self.pinned = bool(preferences.get("pinned_monitor", "")) and not self.dismissed
        self.name = None
        self.track = ""
        self.track_path = ""
        self.art_key = ""
        self.art = ""
        self.title = ""
        self.title_width = 0
        self.marquee_start = time.monotonic()
        self.position = 0.0
        self.position_time = time.monotonic()
        self.position_pending = False
        self.expanded = preferences.get("pinned_monitor", "") if self.pinned else ""
        self.hover_timer = 0
        self.leave_timer = 0
        self.error = ""
        self.error_until = 0
        self.previous = None
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        self.loop = GLib.MainLoop()
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE, self.owner_changed, None)
        names = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                   "ListNames", None, GLib.VariantType.new("(as)"), Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        for name in sorted(names):
            self.add(name)
        GLib.timeout_add(40, self.tick)
        GLib.timeout_add_seconds(2, self.refresh_position)
        signal.signal(signal.SIGTERM, lambda *_: self.stop())
        signal.signal(signal.SIGINT, lambda *_: self.stop())

    @staticmethod
    def load_preferences():
        try:
            value = json.loads(PREFERENCES.read_text())
            if (not isinstance(value, dict) or value.get("version") != 1
                    or type(value.get("dismissed")) is not bool
                    or not isinstance(value.get("pinned_monitor"), str)
                    or not isinstance(value.get("last_player"), str)):
                raise ValueError("invalid state schema")
            return value
        except FileNotFoundError:
            return {}
        except (ValueError, OSError) as error:
            # Preferences may be discarded without sending any media commands.
            print(f"Island: cannot restore saved UI state: {error}", file=sys.stderr)
            return {}

    def save_preferences(self):
        PREFERENCES.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = PREFERENCES.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps({
                "version": 1, "dismissed": self.dismissed,
                "pinned_monitor": self.expanded if self.pinned else "",
                "last_player": self.last_player,
            }))
            temporary.chmod(0o600)
            temporary.replace(PREFERENCES)
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def prop(proxy, name, default=None):
        value = proxy.get_cached_property(name)
        return default if value is None else value.unpack()

    def add(self, name):
        if not name.startswith(PREFIX) or name == PREFIX + "playerctld":
            return
        try:
            proxy = Gio.DBusProxy.new_sync(self.bus, Gio.DBusProxyFlags.DO_NOT_AUTO_START |
                                           Gio.DBusProxyFlags.GET_INVALIDATED_PROPERTIES,
                                           None, name, PATH, IFACE, None)
        except GLib.Error as error:
            print(f"Island: player unavailable: {error.message}", file=sys.stderr)
            return
        self.players[name] = proxy
        self.recency[name] = time.monotonic()
        self.statuses[name] = self.prop(proxy, "PlaybackStatus", "Stopped")
        proxy.connect("g-properties-changed", self.properties_changed, name)
        proxy.connect("g-signal", self.player_signal, name)

    def owner_changed(self, connection, sender, path, interface, signal_name, parameters, data):
        name, old, new = parameters.unpack()
        if not name.startswith(PREFIX):
            return
        self.players.pop(name, None)
        self.statuses.pop(name, None)
        self.recency.pop(name, None)
        if new:
            self.add(name)
        self.tick()

    def properties_changed(self, proxy, changed, invalidated, name):
        status = self.prop(proxy, "PlaybackStatus", "Stopped")
        if self.statuses.get(name) != status:
            self.recency[name] = time.monotonic()
            self.statuses[name] = status
        if self.name == name and ("PlaybackStatus" in changed.unpack() or "Metadata" in changed.unpack()):
            self.refresh_position()
        self.tick()

    def player_signal(self, proxy, sender, signal_name, params, name):
        if name == self.name and signal_name == "Seeked":
            self.position = max(0, params.unpack()[0] / 1_000_000)
            self.position_time = time.monotonic()

    def select(self):
        playing, paused = [], []
        for name, proxy in self.players.items():
            status = self.prop(proxy, "PlaybackStatus", "Stopped")
            if status == "Playing":
                playing.append(name)
            elif status == "Paused":
                paused.append(name)
        choices = playing or paused
        if self.last_player in choices and (self.name is None or not playing):
            return self.last_player
        return max(choices, key=lambda name: self.recency[name]) if choices else None

    def refresh_position(self):
        name = self.name
        if name and not self.position_pending:
            track = self.track
            self.position_pending = True
            def received(connection, result):
                self.position_pending = False
                try:
                    value = connection.call_finish(result).unpack()[0]
                    if name == self.name and track == self.track:
                        self.position = max(0, value / 1_000_000)
                        self.position_time = time.monotonic()
                except GLib.Error as error:
                    print(f"Island: position unavailable: {error.message}", file=sys.stderr)
            self.bus.call(name, PATH, "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", (IFACE, "Position")), GLib.VariantType.new("(v)"),
                          Gio.DBusCallFlags.NONE, 1000, None, received)
        return GLib.SOURCE_CONTINUE

    def set_art(self, url, track):
        key = url + "\n" + track
        if key == self.art_key:
            return
        self.art_key = key
        self.art = ""
        if not url:
            return
        future = self.pool.submit(cover, url, key)
        def done(result):
            try:
                path = result.result()
            except (OSError, ValueError, GLib.Error) as error:
                print(f"Island: artwork unavailable ({type(error).__name__})", file=sys.stderr)
                return
            def apply():
                if key == self.art_key:
                    self.art = path
                return GLib.SOURCE_REMOVE
            GLib.idle_add(apply)
        future.add_done_callback(done)

    def measure(self, title):
        layout = Pango.Layout.new(PangoCairo.FontMap.get_default().create_context())
        font = Pango.FontDescription.new()
        font.set_family("Ubuntu Sans")
        font.set_absolute_size(13 * Pango.SCALE)
        font.set_weight(Pango.Weight.SEMIBOLD)
        layout.set_font_description(font)
        layout.set_text(title, -1)
        return layout.get_pixel_size()[0]

    def tick(self):
        now = time.monotonic()
        name = self.select()
        if name != self.name:
            self.name = name
            self.track = ""
            self.position = 0
            self.position_time = now
            if name and name != self.last_player:
                self.last_player = name
                self.save_preferences()
            if name is None and not self.pinned:
                self.expanded = ""
        proxy = self.players.get(name)
        meta = self.prop(proxy, "Metadata", {}) if proxy else {}
        title = clean(meta.get("xesam:title") or "Media playing")
        track_path = meta.get("mpris:trackid", "")
        track = hashlib.sha256(f"{name}\n{track_path}\n{title}".encode()).hexdigest()[:16] if name else ""
        if track != self.track:
            self.track = track
            self.track_path = track_path
            self.position = 0
            self.position_time = now
            self.marquee_start = now
            self.refresh_position()
        if title != self.title:
            self.title = title
            self.title_width = self.measure(title)
            self.marquee_start = now
        artists = meta.get("xesam:artist", [])
        artist = clean(", ".join(artists) if isinstance(artists, (list, tuple)) else artists)
        playing = proxy is not None and self.prop(proxy, "PlaybackStatus", "Stopped") == "Playing"
        length = max(0, meta.get("mpris:length", 0) / 1_000_000)
        position = self.position + ((now - self.position_time) * self.prop(proxy, "Rate", 1) if playing else 0)
        position = max(0, min(position, length)) if length else max(0, position)
        self.set_art(meta.get("mpris:artUrl", "") if proxy else "", track)
        control = self.prop(proxy, "CanControl", False) if proxy else False
        theme = "light" if (Path.home()/".config/hypr-ui/theme/current").resolve().name == "light" else "dark"
        clock = datetime.datetime.now()
        data = {"expanded": self.expanded, "dismissed": self.dismissed, "pinned": self.pinned, "theme": theme,
                "clock": clock.strftime("%a %d %b   %H:%M"), "date": clock.strftime("%A, %d %B %Y"),
                "error": self.error if now < self.error_until else "",
                "media": {"available": proxy is not None, "playing": playing, "title": title,
                          "artist": artist or (name[len(PREFIX):] if name else ""),
                          "source": name[len(PREFIX):].split(".")[0].capitalize() if name else "",
                          "track": track, "cover": self.art,
                          "cover_style": f'background-image: url("file://{self.art}");' if self.art else "background-image: none;",
                          "length": length,
                          "elapsed": duration(position), "total": duration(length) if length else "LIVE",
                          "percent": round(position / length * 100, 2) if length else 0,
                          "can_seek": bool(control and length and track_path.startswith("/") and self.prop(proxy, "CanSeek", False)),
                          "can_previous": bool(control and self.prop(proxy, "CanGoPrevious", False)),
                          "can_next": bool(control and self.prop(proxy, "CanGoNext", False)),
                          "can_toggle": bool(control and self.prop(proxy, "CanPause" if playing else "CanPlay", False)),
                          "offset": marquee(self.title_width, 200, now-self.marquee_start) if proxy else 0,
                          "offset_big": marquee(self.title_width, 252, now-self.marquee_start) if proxy else 0}}
        encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if encoded != self.previous:
            print(encoded, flush=True)
            self.previous = encoded
        return GLib.SOURCE_CONTINUE

    def fail(self, message):
        self.error, self.error_until = message, time.monotonic() + 4
        print("Island: " + message, file=sys.stderr)

    def call(self, method, parameters=None):
        proxy = self.players.get(self.name)
        if proxy is None:
            return
        def finished(source, result):
            try:
                source.call_finish(result)
                self.refresh_position()
            except GLib.Error as error:
                self.fail(error.message)
        proxy.call(method, parameters, Gio.DBusCallFlags.NONE, 1000, None, finished)

    def expand(self, monitor):
        self.expanded = monitor
        self.hover_timer = 0
        self.tick()
        return GLib.SOURCE_REMOVE

    def collapse(self, monitor=None, force=False):
        if self.pinned and not force:
            self.leave_timer = 0
            return GLib.SOURCE_REMOVE
        if monitor is None or self.expanded == monitor:
            self.expanded = ""
        self.leave_timer = 0
        self.tick()
        return GLib.SOURCE_REMOVE

    def cancel_timers(self):
        for timer in (self.hover_timer, self.leave_timer):
            if timer:
                GLib.source_remove(timer)
        self.hover_timer = self.leave_timer = 0

    def receive(self, fd, condition):
        try:
            action, *args = json.loads(self.socket.recv(8192))
            if action == "enter" and len(args) == 1:
                self.cancel_timers()
                if not self.dismissed and not self.pinned:
                    self.hover_timer = GLib.timeout_add(140, self.expand, args[0])
            elif action == "leave" and len(args) == 1:
                self.cancel_timers()
                if not self.pinned:
                    self.leave_timer = GLib.timeout_add(320, self.collapse, args[0])
            elif action == "toggle" and len(args) == 1:
                self.cancel_timers()
                if self.dismissed:
                    self.dismissed = False
                    self.expand(args[0])
                    self.save_preferences()
                elif self.expanded == args[0]:
                    self.pinned = False
                    self.collapse(force=True)
                    self.save_preferences()
                else:
                    self.expand(args[0])
                    if self.pinned:
                        self.save_preferences()
            elif action == "close":
                self.cancel_timers()
                self.collapse()
            elif action == "dismiss":
                self.cancel_timers()
                self.dismissed = True
                self.pinned = False
                self.collapse(force=True)
                self.save_preferences()
            elif action == "restore" and len(args) == 1:
                self.cancel_timers()
                self.dismissed = False
                self.expand(args[0])
                self.save_preferences()
            elif action == "pin" and len(args) == 1:
                self.cancel_timers()
                self.dismissed = False
                self.pinned = not self.pinned
                self.expand(args[0])
                self.save_preferences()
            elif action in ("previous", "play-pause", "next"):
                self.call({"previous": "Previous", "play-pause": "PlayPause", "next": "Next"}[action])
            elif action == "seek" and len(args) == 2:
                track, value = args
                percent = float(value)
                proxy = self.players.get(self.name)
                if track != self.track or not math.isfinite(percent) or proxy is None:
                    return GLib.SOURCE_CONTINUE
                meta = self.prop(proxy, "Metadata", {})
                length = max(0, meta.get("mpris:length", 0))
                if length and self.track_path.startswith("/") and self.prop(proxy, "CanControl", False) and self.prop(proxy, "CanSeek", False):
                    target = int(length * max(0, min(percent, 100)) / 100)
                    self.call("SetPosition", GLib.Variant("(ox)", (self.track_path, target)))
        except (ValueError, TypeError, OSError) as error:
            self.fail(f"Invalid Island command: {error}")
        return GLib.SOURCE_CONTINUE

    def stop(self):
        self.loop.quit()
        return GLib.SOURCE_REMOVE

    def run(self):
        try:
            self.tick()
            self.loop.run()
        finally:
            self.socket.close()
            self.socket_path.unlink(missing_ok=True)
            self.pool.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    try:
        Island().run()
    except BrokenPipeError:
        pass
