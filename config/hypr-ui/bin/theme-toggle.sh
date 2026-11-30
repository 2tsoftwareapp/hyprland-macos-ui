#!/usr/bin/env bash
# Switch the macOS-style hypr-ui between dark and light.
# Usage: theme-toggle.sh [toggle|dark|light|status]   (Super+Shift+T = toggle)
# Rollback: ~/.local/share/hypr-ui/backups/*_B-light-mode/
set -euo pipefail

THEME="$HOME/.config/hypr-ui/theme"
cur=$(basename "$(readlink -f "$THEME/current")")

case "${1:-toggle}" in
  status) echo "$cur"; exit 0 ;;
  dark|light) want=$1 ;;
  toggle) [ "$cur" = dark ] && want=light || want=dark ;;
  *) echo "usage: $0 [toggle|dark|light|status]" >&2; exit 2 ;;
esac

# shellcheck source=/dev/null
. "$THEME/$want/vars.sh"
ln -sfn "$want" "$THEME/current"

# GTK apps, portals (Electron/Chromium follow color-scheme), icons
gsettings set org.gnome.desktop.interface color-scheme "$SCHEME"
gsettings set org.gnome.desktop.interface gtk-theme "$GTK"
gsettings set org.gnome.desktop.interface icon-theme "$ICONS"

# Compositor: env for apps launched from now on + Mission Control background.
# (theme/current/hypr.conf makes the same values survive a config reload / relogin.)
hyprctl --batch "keyword env GTK_THEME,$GTK ; keyword plugin:hyprexpo:bg_col $EXPO_BG" >/dev/null || true

# Running surfaces
# waybar: restart (not SIGUSR2) so its GTK_THEME — used by tray menus — matches the mode
if pgrep -x waybar >/dev/null; then
  pkill -x waybar || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -x waybar >/dev/null || break; sleep 0.1; done
  hyprctl dispatch exec waybar >/dev/null
fi
swaync-client -rs >/dev/null 2>&1 || true
if pgrep -x swayosd-server >/dev/null; then
  pkill -x swayosd-server || true
  hyprctl dispatch exec "swayosd-server --style $HOME/.config/hypr-ui/osd/style.css" >/dev/null
fi
if pgrep -x nwg-dock >/dev/null; then
  hyprctl dispatch exec "$HOME/.config/hypr-ui/dock/dock.sh" >/dev/null
fi
# Calendar popup and Spotlight read the theme when they open.

command -v notify-send >/dev/null && notify-send -a hypr-ui -t 1500 "Appearance" "${MODE^} mode" || true
echo "$want"
