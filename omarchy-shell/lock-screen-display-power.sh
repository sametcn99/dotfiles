#!/usr/bin/env bash
set -euo pipefail
umask 077

mode=$1
hdmi_output=$2
brightness_file="${XDG_RUNTIME_DIR:?}/omarchy-samsung-lock-brightness"
monitor=(--mfg SAM --model LF27T450F)

restore_brightness() {
  [[ -s $brightness_file ]] || return 0
  local brightness
  read -r brightness < "$brightness_file"
  if [[ $brightness =~ ^[0-9]{1,3}$ ]] &&
     timeout 3s ddcutil "${monitor[@]}" setvcp 10 "$brightness"; then
    unlink "$brightness_file"
  fi
}

dim_monitor() {
  local brightness
  if [[ ! -s $brightness_file ]]; then
    brightness=$(timeout 3s ddcutil "${monitor[@]}" --brief getvcp 10 |
      awk '$1 == "VCP" && $2 == "10" && $3 == "C" && $4 ~ /^[0-9]+$/ { print $4 }') || return
    [[ $brightness =~ ^[0-9]{1,3}$ && $brightness != 0 ]] || return 0
    printf '%s\n' "$brightness" > "$brightness_file"
  fi
  timeout 3s ddcutil "${monitor[@]}" setvcp 10 0
}

case "$mode" in
  wake)
    omarchy-system-wake
    restore_brightness
    ;;
  restore-brightness)
    restore_brightness
    ;;
  blank)
    omarchy-brightness-keyboard off || true
    omarchy-brightness-display off
    ;;
  blank-with-hdmi)
    omarchy-brightness-keyboard off || true
    outputs=$(hyprctl -j monitors | jq -r --arg keep "$hdmi_output" '
      .[] | select(.dpmsStatus and .name != $keep and (.name | test("^[A-Za-z0-9_-]+$"))) | .name
    ')
    while IFS= read -r output; do
      [[ -n $output ]] || continue
      hyprctl dispatch "hl.dsp.dpms({ action = \"disable\", monitor = \"$output\" })" >/dev/null
    done <<< "$outputs"
    dim_monitor
    ;;
esac
