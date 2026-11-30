#!/bin/sh
# Re-apply the Finder-style Files (Nautilus) settings.
# Theme files stay where GTK loads them; the symlinks in this folder point there.
#   ./settings.sh         apply Finder look (WhiteSur + column view)
#   ./settings.sh undo    back to Yaru + Nautilus' own views
set -eu
SCHEMA=io.github.yannmasoch.nautilus-my-computer
if [ "${1:-}" = "undo" ]; then
  gsettings set org.gnome.desktop.interface gtk-theme 'Yaru-dark'
  gsettings set org.gnome.desktop.interface icon-theme 'Yaru-dark'
  gsettings set "$SCHEMA" default-view native
  echo "Undone. Also set 'env = GTK_THEME,Yaru-dark' in ~/.config/hypr/hyprland.conf and restart Files."
  exit 0
fi
gsettings set org.gnome.desktop.interface gtk-theme 'WhiteSur-Dark'
gsettings set org.gnome.desktop.interface icon-theme 'WhiteSur-dark'
gsettings set "$SCHEMA" default-view column
gsettings set "$SCHEMA" start-on-disks false
nautilus -q 2>/dev/null || true
echo "Applied. Open Files again (Super+E)."
