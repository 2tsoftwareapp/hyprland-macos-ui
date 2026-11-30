#!/usr/bin/env bash
# macOS-style Dock launcher for Hyprland using nwg-dock
pkill -x nwg-dock 2>/dev/null || true

export GDK_WAYLAND_DISABLE=zwp_linux_dmabuf_v1

exec ~/.cargo/bin/nwg-dock \
    -d \
    -i 48 \
    -p bottom \
    -a center \
    --mb 8 \
    --hide-timeout 400 \
    --hotspot-delay 20 \
    --launch-animation \
    --launcher-pos start \
    -c "$HOME/.config/hypr-ui/spotlight/spotlight.sh" \
    -s "$HOME/.config/hypr-ui/dock/style.css"
