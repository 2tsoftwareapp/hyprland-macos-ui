#!/usr/bin/env bash
# rofi script mode: type an expression, Enter shows the result, Enter on the result copies it.
set -u

printf '\0prompt\x1fCalc\n'

input="${1:-}"
if [ "${ROFI_RETV:-0}" -eq 1 ] && [ -n "${ROFI_INFO:-}" ]; then
    printf '%s' "$ROFI_INFO" | wl-copy
    notify-send -t 1500 "Copied" "$ROFI_INFO" 2>/dev/null
    exit 0
fi

if [ -z "$input" ]; then
    printf '\0message\x1fType a calculation or conversion, e.g. 12*7, 5 km to mi, 100 USD to VND\n'
    exit 0
fi

result=$(qalc -t -- "$input" 2>/dev/null | tail -n 1)
printf '\0message\x1f<b>%s</b>  =  <b>%s</b>\n' "$input" "$result"
printf '\0markup-rows\x1ffalse\n'
printf '%s\0icon\x1faccessories-calculator\x1finfo\x1f%s\n' "= $result   (Enter to copy)" "$result"
