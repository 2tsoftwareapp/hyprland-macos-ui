#!/bin/bash
# Toggle screen recording (wf-recorder). Super+Shift+R → pick a screen → start;
# press again to stop and open the recordings folder.
DIR="$HOME/Videos/Recordings"
STATE="$XDG_RUNTIME_DIR/screen-record-start"
mkdir -p "$DIR"

if pgrep -x wf-recorder >/dev/null; then
    pkill -INT -x wf-recorder
    for _ in $(seq 1 40); do pgrep -x wf-recorder >/dev/null || break; sleep 0.2; done
    rm -f "$STATE"
    pkill -RTMIN+8 waybar 2>/dev/null || true
    notify-send "Screen recording" "Screen recording stopped"
    xdg-open "$DIR" >/dev/null 2>&1 &
    exit 0
fi

TS=$(date +%Y-%m-%d_%H-%M-%S)
# Build picker rows: label = physical position + output name.
rows=$(mktemp)
hyprctl -j monitors | python3 -c "
import sys, json
ms = sorted(json.load(sys.stdin), key=lambda m: m['x'])
n = len(ms)
for i, m in enumerate(ms):
    if n == 1: pos = 'Display'
    elif i == 0: pos = 'Left'
    elif i == n-1: pos = 'Right'
    else: pos = f'Middle {i+1}/{n}'
    print(f\"{m['name']}|{pos} — {m['width']}x{m['height']}\")
" | while IFS='|' read -r name label; do
    printf '%s\t%s\n' "$name" "$label" >> "$rows"
done
printf 'ALL\t— all displays\n' >> "$rows"
printf 'CANCEL\t— close menu\n' >> "$rows"

pick=$(wofi -d -p "Record screen" < "$rows" | cut -f1)
rm -f "$rows"
case "$pick" in ""|CANCEL) exit 0 ;; esac

printf '%s\n' "$(date +%s)" > "$STATE"
start_one() { setsid wf-recorder -o "$1" -f "$DIR/rec-$TS-$1.mp4" >/dev/null 2>&1 & }
if [ "$pick" = ALL ]; then
    while read -r m; do start_one "$m"; done < <(hyprctl -j monitors | python3 -c "import sys,json; [print(m['name']) for m in json.load(sys.stdin)]")
else
    start_one "$pick"
fi
sleep 0.8
n=$(pgrep -xc wf-recorder || true)
if [ "$n" -gt 0 ]; then
    pkill -RTMIN+8 waybar 2>/dev/null || true
    notify-send "Screen recording" "Recording: $pick"
else
    rm -f "$STATE"
    notify-send "Screen recording" "Failed to start recording"
fi
