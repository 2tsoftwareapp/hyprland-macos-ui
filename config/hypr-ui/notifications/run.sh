#!/bin/sh
# Isolate swaync from WhiteSur's ~/.config/gtk-4.0/gtk.css.
# swaync is GTK4; that user CSS otherwise makes the panel a transparent overlay.
set -eu
RUNTIME="${XDG_RUNTIME_DIR:-/tmp}/swaync-xdg"
mkdir -p "$RUNTIME/swaync"
ln -sfn "$HOME/.config/hypr-ui/notifications/config.json" "$RUNTIME/swaync/config.json"
ln -sfn "$HOME/.config/hypr-ui/notifications/style.css" "$RUNTIME/swaync/style.css"
export XDG_CONFIG_HOME="$RUNTIME"
unset GTK_THEME
unset GSK_RENDERER
export XDG_SESSION_TYPE="${XDG_SESSION_TYPE:-wayland}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}"
export DISPLAY="${DISPLAY:-:0}"
exec /usr/bin/swaync
