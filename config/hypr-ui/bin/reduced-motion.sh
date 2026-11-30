#!/usr/bin/env bash
# Toggle reduced motion for the shell: compositor animations and Island spectrum.
set -euo pipefail
flag="$HOME/.config/hypr-ui/reduced-motion"
if [ -e "$flag" ]; then
    rm -f "$flag"
    hyprctl keyword animations:enabled true >/dev/null 2>&1 || true
    notify-send "Reduced motion off" "Shell animations enabled" 2>/dev/null || true
else
    touch "$flag"
    hyprctl keyword animations:enabled false >/dev/null 2>&1 || true
    notify-send "Reduced motion on" "Shell animations minimized" 2>/dev/null || true
fi
