#!/bin/sh
# Toggle SwayNC. swaync runs with layer-shell, so the panel is anchored
# top-right of the focused output by config.json margins (no window moving).
exec swaync-client -t -sw
