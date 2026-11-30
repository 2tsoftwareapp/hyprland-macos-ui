#!/usr/bin/env bash
# Install hyprland-macos-ui into the current user's XDG config directories.
# Existing targets are moved into a timestamped backup before the new files are copied.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP_ROOT="$HOME/.local/share/hyprland-macos-ui/backups/$STAMP"
WRITE_HYPRLAND=0

for arg in "$@"; do
    case "$arg" in
        --write-hyprland) WRITE_HYPRLAND=1 ;;
        -h|--help)
            cat <<USAGE
Usage: ./install.sh [--write-hyprland]

Installs hypr-ui, the Eww island, and the hypridle/hyprlock/hyprpaper examples.
The machine-specific hyprland.conf example is only installed when --write-hyprland
is passed. Existing targets are moved to:
  $BACKUP_ROOT
USAGE
            exit 0
            ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

need_dir() {
    [ -d "$1" ] || { echo "Missing repository directory: $1" >&2; exit 1; }
}

backup_path() {
    local target=$1 name=$2
    if [ -e "$target" ] || [ -L "$target" ]; then
        mkdir -p "$(dirname "$BACKUP_ROOT/$name")"
        mv "$target" "$BACKUP_ROOT/$name"
        echo "backed up $target -> $BACKUP_ROOT/$name"
    fi
}

copy_tree() {
    local src=$1 dst=$2 name=$3
    need_dir "$src"
    backup_path "$dst" "$name"
    mkdir -p "$(dirname "$dst")"
    cp -a "$src" "$dst"
}

render_home() {
    local root=$1
    find "$root" -type f -print0 | while IFS= read -r -d '' file; do
        if grep -q '@HOME@' "$file" 2>/dev/null; then
            sed -i "s|@HOME@|$HOME|g" "$file"
        fi
    done
}

mkdir -p "$BACKUP_ROOT"

copy_tree "$ROOT/config/hypr-ui" "$HOME/.config/hypr-ui" "config/hypr-ui"
mkdir -p "$HOME/.config/eww"
copy_tree "$ROOT/config/eww/island" "$HOME/.config/eww/island" "config/eww/island"

for ver in gtk-3.0 gtk-4.0; do
    mkdir -p "$HOME/.config/$ver"
    for file in gtk.css gtk-dark.css; do
        backup_path "$HOME/.config/$ver/$file" "config/$ver/$file"
        cp "$ROOT/config/$ver/$file" "$HOME/.config/$ver/$file"
    done
done

mkdir -p "$HOME/.config/xdg-desktop-portal"
backup_path "$HOME/.config/xdg-desktop-portal/hyprland-portals.conf" "config/xdg-desktop-portal/hyprland-portals.conf"
cp "$ROOT/config/xdg-desktop-portal/hyprland-portals.conf" "$HOME/.config/xdg-desktop-portal/hyprland-portals.conf"

mkdir -p "$HOME/.config/hypr"
for file in hypridle.conf hyprlock.conf hyprpaper.conf; do
    backup_path "$HOME/.config/hypr/$file" "config/hypr/$file"
    cp "$ROOT/config/hypr/$file" "$HOME/.config/hypr/$file"
done

if [ "$WRITE_HYPRLAND" -eq 1 ]; then
    backup_path "$HOME/.config/hypr/hyprland.conf" "config/hypr/hyprland.conf"
    cp "$ROOT/config/hypr/hyprland.conf.example" "$HOME/.config/hypr/hyprland.conf"
else
    echo "kept existing ~/.config/hypr/hyprland.conf; merge config/hypr/hyprland.conf.example manually or rerun with --write-hyprland"
fi

# Waybar and the themed launchers expect their conventional config paths.
mkdir -p "$HOME/.config/waybar"
backup_path "$HOME/.config/waybar/config" "config/waybar/config"
backup_path "$HOME/.config/waybar/style.css" "config/waybar/style.css"
ln -sfn "$HOME/.config/hypr-ui/bar/config" "$HOME/.config/waybar/config"
ln -sfn "$HOME/.config/hypr-ui/bar/style.css" "$HOME/.config/waybar/style.css"

backup_path "$HOME/.config/rofi" "config/rofi"
ln -sfn "$HOME/.config/hypr-ui/spotlight" "$HOME/.config/rofi"
backup_path "$HOME/.config/swaync" "config/swaync"
ln -sfn "$HOME/.config/hypr-ui/notifications" "$HOME/.config/swaync"

render_home "$HOME/.config/hypr-ui"
render_home "$HOME/.config/eww/island"
render_home "$HOME/.config/hypr"
render_home "$HOME/.config/gtk-3.0"
render_home "$HOME/.config/gtk-4.0"

# Restore executable bits because archives and some filesystems do not preserve them.
chmod +x \
    "$HOME/.config/hypr-ui/audio/toggle.sh" \
    "$HOME/.config/hypr-ui/bin/minimize-toggle.sh" \
    "$HOME/.config/hypr-ui/bin/outside-click.py" \
    "$HOME/.config/hypr-ui/bin/reduced-motion.sh" \
    "$HOME/.config/hypr-ui/bin/theme-toggle.sh" \
    "$HOME/.config/hypr-ui/calendar/calendar-popup.py" \
    "$HOME/.config/hypr-ui/calendar/calendar-toggle.sh" \
    "$HOME/.config/hypr-ui/clipboard/clip.sh" \
    "$HOME/.config/hypr-ui/dock/dock.sh" \
    "$HOME/.config/hypr-ui/files/settings.sh" \
    "$HOME/.config/hypr-ui/notifications/run.sh" \
    "$HOME/.config/hypr-ui/notifications/toggle.sh" \
    "$HOME/.config/hypr-ui/sakura/listener.sh" \
    "$HOME/.config/hypr-ui/sakura/sakura.py" \
    "$HOME/.config/hypr-ui/spotlight/spotlight.sh" \
    "$HOME/.config/hypr-ui/spotlight/scripts/calc.sh" \
    "$HOME/.config/hypr-ui/spotlight/scripts/files.sh" \
    "$HOME/.config/hypr-ui/spotlight/scripts/spotlight.py" \
    "$HOME/.config/eww/island/run.sh"

cat <<DONE
Installed hyprland-macos-ui.
Backup: $BACKUP_ROOT

Next steps:
  1. Install the runtime dependencies listed in README.md.
  2. Merge or install the Hyprland example, then run: hyprctl reload
  3. Restart the shell components or log out and back in.
DONE
