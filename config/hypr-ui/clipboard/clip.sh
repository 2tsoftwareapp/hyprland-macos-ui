#!/usr/bin/env bash
# Clipboard history picker (Super+Shift+V): cliphist → rofi (Spotlight theme) → wl-copy.
if pgrep -x rofi >/dev/null; then pkill -x rofi; exit 0; fi
sel=$(cliphist list | rofi -dmenu -i -no-custom \
  -display-columns 2 -display-column-separator '\t' \
  -theme "$HOME/.config/hypr-ui/spotlight/spotlight.rasi" \
  -theme-str 'entry { placeholder: "Clipboard History"; }') || exit 0
[ -n "$sel" ] && printf '%s' "$sel" | cliphist decode | wl-copy
