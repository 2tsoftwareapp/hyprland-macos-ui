#!/usr/bin/env bash
# Toggle the Spotlight launcher (Super+Space).
if pgrep -x rofi >/dev/null; then
    pkill -x rofi
    exit 0
fi

export PATH="$HOME/.local/bin:$PATH"
export XDG_CURRENT_DESKTOP="GNOME:Hyprland"

exec rofi -show All -show-icons -theme "$HOME/.config/hypr-ui/spotlight/spotlight.rasi"
