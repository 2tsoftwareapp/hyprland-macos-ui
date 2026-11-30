#!/usr/bin/python3
"""Compact calendar popover anchored below the right edge of Waybar."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, timedelta

THEME_DIR = os.path.expanduser("~/.config/hypr-ui/theme/current")
_LIGHT = os.path.realpath(THEME_DIR).endswith("/light")
os.environ["GTK_THEME"] = "Adwaita" if _LIGHT else "Adwaita:dark"

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell  # noqa: E402

APP_ID = "org.waybar.Calendar"
PID_PATH = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "waybar-calendar.pid")
POPOVER_W = 320
POPOVER_H = 400
WEEKDAYS = ("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa")

CSS = b"""
window, window.background {
  background-color: rgba(17, 23, 32, 0.78);
  background-image: none;
  color: #ffffff;
  font-family: "Ubuntu Sans", "Noto Sans", sans-serif;
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 20px;
}
.cal-card {
  /* no second surface: content sits on the window background */
  background-color: transparent;
  border: none;
  padding: 0;
}
.cal-time {
  font-size: 28px;
  font-weight: 600;
  letter-spacing: -0.5px;
  color: #ffffff;
}
.cal-date {
  font-size: 11px;
  font-weight: 500;
  color: #b5c0cf;
}
.cal-nav-title {
  font-size: 14px;
  font-weight: 600;
  color: #ffffff;
}
.cal-nav-btn {
  background: rgba(255, 255, 255, 0.06);
  background-image: none;
  box-shadow: none;
  color: #ffffff;
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 999px;
  padding: 0;
  min-width: 28px;
  min-height: 28px;
}
.cal-nav-btn:hover {
  background: rgba(255, 255, 255, 0.14);
}
.cal-dow {
  font-size: 11px;
  font-weight: 600;
  color: #9baabd;
  min-width: 36px;
  min-height: 24px;
}
.cal-day {
  background: transparent;
  background-image: none;
  box-shadow: none;
  color: #e9eef5;
  border: none;
  border-radius: 999px;
  min-width: 36px;
  min-height: 32px;
  font-size: 12px;
  padding: 0;
}
.cal-day:hover {
  background: rgba(255, 255, 255, 0.12);
}
.cal-day.other {
  color: #8391a3;
}
.cal-day.today {
  background: #b5e7ff;
  color: #102433;
  font-weight: 700;
}
.cal-day.selected:not(.today) {
  background: rgba(181, 231, 255, 0.10);
  box-shadow: inset 0 0 0 1px rgba(181, 231, 255, 0.60);
}
.cal-selected {
  font-size: 11px;
  color: #b5c0cf;
  padding-top: 4px;
}
.cal-today-btn {
  background: rgba(255, 255, 255, 0.06);
  background-image: none;
  box-shadow: none;
  color: #ffffff;
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 999px;
  padding: 5px 12px;
  min-height: 18px;
  font-size: 11px;
  font-weight: 600;
}
.cal-today-btn:hover {
  background: rgba(255, 255, 255, 0.14);
}
.cal-nav-btn, .cal-day, .cal-today-btn {
  transition: background-color 160ms ease, color 160ms ease, box-shadow 160ms ease;
}
.cal-nav-btn:focus, .cal-day:focus, .cal-today-btn:focus {
  outline: 1px solid rgba(181, 231, 255, 0.65);
  outline-offset: -2px;
}
"""


def _write_pid() -> None:
    with open(PID_PATH, "w", encoding="utf-8") as fh:
        fh.write(str(os.getpid()))


def _clear_pid() -> None:
    try:
        os.remove(PID_PATH)
    except FileNotFoundError:
        pass


def _cursor_monitor() -> dict:
    raw = subprocess.check_output(["hyprctl", "cursorpos"], text=True).strip().replace(" ", "")
    cx, cy = (int(p) for p in raw.split(","))
    monitors = json.loads(subprocess.check_output(["hyprctl", "-j", "monitors"], text=True))
    for mon in monitors:
        if mon["x"] <= cx < mon["x"] + mon["width"] and mon["y"] <= cy < mon["y"] + mon["height"]:
            return mon
    focused = next((m for m in monitors if m.get("focused")), None)
    return focused or monitors[0]


def _anchor_panel(win: Gtk.Window) -> None:
    monitor = _cursor_monitor()
    display = Gdk.Display.get_default()
    target = next(
        (display.get_monitor(i) for i in range(display.get_n_monitors())
         if (display.get_monitor(i).get_geometry().x, display.get_monitor(i).get_geometry().y)
         == (monitor["x"], monitor["y"])),
        None,
    )
    if target is None:
        raise RuntimeError("Calendar monitor is not available in GDK")
    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_namespace(win, "waybar-calendar")
    GtkLayerShell.set_monitor(win, target)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.TOP, True)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.RIGHT, True)
    GtkLayerShell.set_margin(win, GtkLayerShell.Edge.TOP, 6)
    GtkLayerShell.set_margin(win, GtkLayerShell.Edge.RIGHT, 14)
    GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.ON_DEMAND)


class CalendarPopup(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self._win: Gtk.Window | None = None
        self._time_lbl: Gtk.Label | None = None
        self._date_lbl: Gtk.Label | None = None
        self._month_lbl: Gtk.Label | None = None
        self._sel_lbl: Gtk.Label | None = None
        self._day_buttons: list[Gtk.Button] = []
        self._view = date.today().replace(day=1)
        self._selected = date.today()

    def do_activate(self) -> None:  # noqa: N802
        if self._win is not None:
            self._win.present()
            return

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            1000,
        )
        override = os.path.join(THEME_DIR, "calendar.css")
        if os.path.exists(override):
            mode_provider = Gtk.CssProvider()
            mode_provider.load_from_path(override)
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(),
                mode_provider,
                1001,
            )

        win = Gtk.ApplicationWindow(application=self, title="Calendar")
        _anchor_panel(win)
        win.set_default_size(POPOVER_W, POPOVER_H)
        win.set_size_request(POPOVER_W, POPOVER_H)
        win.set_resizable(False)
        win.set_decorated(False)
        win.set_skip_taskbar_hint(True)
        win.set_keep_above(True)
        visual = win.get_screen().get_rgba_visual()
        if visual is not None:
            win.set_visual(visual)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.get_style_context().add_class("cal-card")
        root.set_margin_top(16)
        root.set_margin_bottom(16)
        root.set_margin_start(16)
        root.set_margin_end(16)
        root.set_halign(Gtk.Align.FILL)

        self._time_lbl = Gtk.Label(label="")
        self._time_lbl.get_style_context().add_class("cal-time")
        self._date_lbl = Gtk.Label(label="")
        self._date_lbl.get_style_context().add_class("cal-date")
        self._time_lbl.set_xalign(0)
        self._date_lbl.set_xalign(0)
        heading = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        heading.pack_start(self._time_lbl, False, False, 0)
        heading.pack_start(self._date_lbl, False, False, 0)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.pack_start(heading, True, True, 0)

        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        prev_btn = Gtk.Button.new_from_icon_name("pan-start-symbolic", Gtk.IconSize.BUTTON)
        next_btn = Gtk.Button.new_from_icon_name("pan-end-symbolic", Gtk.IconSize.BUTTON)
        for btn in (prev_btn, next_btn):
            btn.set_size_request(28, 28)
            btn.set_valign(Gtk.Align.CENTER)
            btn.set_halign(Gtk.Align.CENTER)
        prev_btn.get_style_context().add_class("cal-nav-btn")
        next_btn.get_style_context().add_class("cal-nav-btn")
        prev_btn.connect("clicked", lambda *_: self._shift_month(-1))
        next_btn.connect("clicked", lambda *_: self._shift_month(1))
        self._month_lbl = Gtk.Label(label="")
        self._month_lbl.get_style_context().add_class("cal-nav-title")
        self._month_lbl.set_hexpand(True)
        self._month_lbl.set_xalign(0)
        nav.pack_start(self._month_lbl, True, True, 0)
        nav.pack_start(prev_btn, False, False, 0)
        nav.pack_start(next_btn, False, False, 0)

        grid = Gtk.Grid()
        grid.set_column_homogeneous(True)
        grid.set_row_spacing(2)
        grid.set_column_spacing(2)
        grid.set_halign(Gtk.Align.CENTER)
        for i, name in enumerate(WEEKDAYS):
            lab = Gtk.Label(label=name)
            lab.get_style_context().add_class("cal-dow")
            grid.attach(lab, i, 0, 1, 1)
        for row in range(6):
            for col in range(7):
                btn = Gtk.Button()
                btn.get_style_context().add_class("cal-day")
                btn.connect("clicked", self._on_day_clicked)
                self._day_buttons.append(btn)
                grid.attach(btn, col, row + 1, 1, 1)

        self._sel_lbl = Gtk.Label(label="")
        self._sel_lbl.get_style_context().add_class("cal-selected")
        self._sel_lbl.set_line_wrap(True)
        self._sel_lbl.set_max_width_chars(36)
        today_btn = Gtk.Button(label="Today")
        today_btn.get_style_context().add_class("cal-today-btn")
        today_btn.set_valign(Gtk.Align.CENTER)
        today_btn.connect("clicked", self._go_today)

        header.pack_start(today_btn, False, False, 0)
        root.pack_start(header, False, False, 0)
        root.pack_start(nav, False, False, 4)
        root.pack_start(grid, False, False, 0)
        root.pack_start(self._sel_lbl, False, False, 0)
        win.add(root)

        self._tick()
        self._rebuild_grid()
        win.connect("key-press-event", self._on_key)
        win.connect("destroy", lambda *_: self.quit())
        self._win = win
        win.show_all()
        win.present()
        GLib.timeout_add_seconds(1, self._tick)

    def _tick(self) -> bool:
        now = GLib.DateTime.new_now_local()
        if self._time_lbl is not None:
            self._time_lbl.set_text(now.format("%H:%M"))
        if self._date_lbl is not None:
            self._date_lbl.set_text(now.format("%A, %-d %B %Y"))
        return True

    def _shift_month(self, delta: int) -> None:
        month = self._view.month - 1 + delta
        year = self._view.year + month // 12
        month = month % 12 + 1
        self._view = date(year, month, 1)
        self._rebuild_grid()

    def _go_today(self, _btn: Gtk.Button) -> None:
        today = date.today()
        self._view = today.replace(day=1)
        self._selected = today
        self._rebuild_grid()

    def _on_day_clicked(self, btn: Gtk.Button) -> None:
        day = btn.get_name()
        if not day:
            return
        self._selected = date.fromisoformat(day)
        if self._selected.month != self._view.month:
            self._view = self._selected.replace(day=1)
        self._rebuild_grid()

    def _rebuild_grid(self) -> None:
        if self._month_lbl is not None:
            self._month_lbl.set_text(self._view.strftime("%B %Y"))
        today = date.today()
        first = self._view.replace(day=1)
        start = first - timedelta(days=(first.weekday() + 1) % 7)
        for i, btn in enumerate(self._day_buttons):
            cell = start + timedelta(days=i)
            btn.set_label(str(cell.day))
            btn.set_name(cell.isoformat())
            ctx = btn.get_style_context()
            ctx.remove_class("today")
            ctx.remove_class("other")
            ctx.remove_class("selected")
            if cell.month != self._view.month:
                ctx.add_class("other")
            if cell == today:
                ctx.add_class("today")
            if cell == self._selected:
                ctx.add_class("selected")
        self._update_selected_caption()

    def _update_selected_caption(self) -> None:
        if self._sel_lbl is None:
            return
        today = date.today()
        picked = self._selected
        if picked == today:
            self._sel_lbl.set_text("")
            return
        delta = (picked - today).days
        when = f"in {delta} days" if delta > 0 else f"{-delta} days ago"
        self._sel_lbl.set_text(f"{picked.strftime('%A, %-d %B %Y')}  ·  {when}")

    def _on_key(self, _win, event) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self.quit()
            return True
        if event.keyval == Gdk.KEY_Left:
            self._shift_month(-1)
            return True
        if event.keyval == Gdk.KEY_Right:
            self._shift_month(1)
            return True
        return False

    def do_shutdown(self) -> None:  # noqa: N802
        _clear_pid()
        Gtk.Application.do_shutdown(self)


def main() -> int:
    os.environ.setdefault("XDG_SESSION_TYPE", "wayland")
    GLib.set_prgname(APP_ID)
    Gdk.set_program_class(APP_ID)
    _write_pid()
    app = CalendarPopup()
    try:
        return app.run(sys.argv)
    finally:
        _clear_pid()


if __name__ == "__main__":
    raise SystemExit(main())
