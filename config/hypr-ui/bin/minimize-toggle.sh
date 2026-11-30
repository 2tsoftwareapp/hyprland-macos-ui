#!/usr/bin/env bash
# Toggle hiding the focused window into Hyprland's special:minimized scratchpad,
# or restoring it back to the active workspace when focused inside special:minimized.
set -euo pipefail

win=$(hyprctl -j activewindow)
addr=$(python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("address",""))' <<<"$win")
[ -n "$addr" ] || exit 0

ws_name=$(python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("workspace",{}).get("name",""))' <<<"$win")
if [ "$ws_name" = "special:minimized" ]; then
    target_ws=$(hyprctl -j monitors | python3 -c 'import json,sys
mons=json.load(sys.stdin)
focused=[m for m in mons if m.get("focused")] or mons
print(focused[0]["activeWorkspace"]["id"])')
    hyprctl --batch "dispatch movetoworkspacesilent ${target_ws},address:${addr}; dispatch togglespecialworkspace minimized; dispatch focuswindow address:${addr}" >/dev/null
else
    hyprctl dispatch movetoworkspacesilent "special:minimized,address:${addr}" >/dev/null
fi
