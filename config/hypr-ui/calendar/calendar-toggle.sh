#!/bin/sh
# Toggle the Waybar calendar popover. Click the clock again to close.
set -eu
pidfile="${XDG_RUNTIME_DIR:-/tmp}/waybar-calendar.pid"
if [ -f "$pidfile" ]; then
  pid=$(cat "$pidfile")
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || true
    rm -f "$pidfile"
    exit 0
  fi
  rm -f "$pidfile"
fi
# A click on the clock also fires the outside-click closer; don't reopen right after it.
closed="${XDG_RUNTIME_DIR:-/tmp}/waybar-calendar.closed"
if [ -f "$closed" ]; then
  now=$(date +%s%N); then_=$(cat "$closed"); rm -f "$closed"
  [ $(( (now - then_) / 1000000 )) -lt 500 ] && exit 0
fi
export XDG_SESSION_TYPE="${XDG_SESSION_TYPE:-wayland}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}"
export DISPLAY="${DISPLAY:-:0}"
unset GSK_RENDERER
exec /usr/bin/python3 "$HOME/.config/hypr-ui/calendar/calendar-popup.py"
