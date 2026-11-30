#!/usr/bin/env bash
# rofi script mode: list files/folders under $HOME, open the chosen one.
set -u

if [ "${ROFI_RETV:-0}" -ne 0 ] && [ -n "${1:-}" ]; then
    path="${ROFI_INFO:-$HOME/$1}"
    setsid -f xdg-open "$path" >/dev/null 2>&1
    exit 0
fi

printf '\0no-custom\x1ftrue\n'

fd_bin=$(command -v fdfind || command -v fd)
"$fd_bin" . "$HOME" --max-depth 4 --exclude node_modules --exclude .git \
    --exclude snap --exclude '.cache' 2>/dev/null |
    head -n 4000 |
    while IFS= read -r p; do
        rel="${p#"$HOME"/}"
        rel="${rel%/}"
        if [ -d "$p" ]; then icon=folder; else icon=text-x-generic; fi
        printf '%s\0icon\x1f%s\x1finfo\x1f%s\n' "~/$rel" "$icon" "$p"
    done
