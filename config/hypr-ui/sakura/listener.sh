#!/usr/bin/env bash
# Fires the sakura overlay whenever SwayNC's notification count goes up.
# Disable:  touch ~/.config/hypr-ui/sakura/disabled     Re-enable: rm that file.
set -u
dir="$(cd "$(dirname "$0")" && pwd)"
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/hypr-ui-sakura.lock"
flock -n 9 || exit 0

while true; do
  prev=-1
  while IFS= read -r line; do
    count=$(printf '%s' "$line" | grep -o '"count": *[0-9]*' | grep -o '[0-9]*$')
    [ -n "$count" ] || continue
    if [ "$prev" -ge 0 ] && [ "$count" -gt "$prev" ] \
       && [ ! -e "$dir/disabled" ] && ! printf '%s' "$line" | grep -q '"dnd": *true'; then
      /usr/bin/python3 "$dir/sakura.py" 3 >/dev/null 2>&1 &
    fi
    prev=$count
  done < <(swaync-client -s 2>/dev/null)
  sleep 2   # swaync restarted or not up yet
done
