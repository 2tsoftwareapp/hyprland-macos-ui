#!/bin/sh
set -eu
pidfile="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/hypr-ui-audio.pid"
script="$HOME/.config/hypr-ui/audio/audio-popup.py"
if [ -f "$pidfile" ]; then
  pid=$(cat "$pidfile")
  case "$pid" in
    ''|*[!0-9]*) ;;
    *)
      if [ "$pid" -gt 1 ] && kill -0 "$pid" 2>/dev/null &&
         tr '\0' '\n' <"/proc/$pid/cmdline" | grep -Fxq "$script"; then
        kill "$pid"
        exit 0
      fi
      ;;
  esac
  rm -f "$pidfile"
fi
export GDK_BACKEND=wayland
export XDG_SESSION_TYPE=wayland
exec /usr/bin/python3 "$script"
