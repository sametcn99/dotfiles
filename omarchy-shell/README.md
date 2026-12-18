# Omarchy shell

The top bar is 40 logical pixels high, with a 12 px base font size, and the dock is off.

## Apply on Omarchy

Merge [`shell.toml`](shell.toml) into `~/.config/omarchy/shell.toml`. The 12 px base size sets the scale for standard bar labels and icons and is shared by shell panels.

```sh
omarchy dock visibility off
```

## Scroll at the top edge

[Bar Autohide](https://github.com/ericvrp/omarchy-bar-autohide) uses a one-pixel strip to reveal the bar. In version 1.6.0 the strip keeps receiving wheel events after the bar opens. The [edge scroll patch](bar-autohide-edge-scroll.patch) removes the strip 50 ms after reveal so the bar has time to move under a stationary pointer. The strip returns when the bar hides.

The patch applies to Bar Autohide [`cf2f9df`](https://github.com/ericvrp/omarchy-bar-autohide/commit/cf2f9dfc577ad421fdabeb0a76245386f0ace3f6). It works with unmodified [Bar Scroll v1.0.5](https://github.com/sametcn99/omarchy-bar-scroll/tree/v1.0.5). With both plugins installed and enabled, run this from the dotfiles root while the desktop is unlocked.

```sh
(
  set -e
  plugin="$HOME/.config/omarchy/plugins/ericvrp.bar-autohide"
  patch="$PWD/omarchy-shell/bar-autohide-edge-scroll.patch"
  if git -C "$plugin" apply --reverse --check "$patch" 2>/dev/null; then
    echo "Edge scroll patch already applied"
    exit 0
  fi
  git -C "$plugin" apply --check "$patch"
  git -C "$plugin" apply "$patch"
  omarchy plugin validate "$plugin"
  omarchy restart shell
)
```

Move the pointer to the very top of an empty part of the bar. Once the bar appears, turn the wheel without moving the pointer. With the default volume binding, the first notch should change the volume. Move away and check that the bar hides again. Repeat on each display.

To undo the patch before a plugin update, run `git -C "$HOME/.config/omarchy/plugins/ericvrp.bar-autohide" apply --reverse "$PWD/omarchy-shell/bar-autohide-edge-scroll.patch"` from the dotfiles root and restart the shell. Test the updated plugin before reapplying the patch.

## Hide the glassy top bar

The [closing animation patch](bar-glass-retraction.patch) releases the bar’s reserved space immediately and slides the glass surface up over 230 ms while tiled windows expand underneath. This keeps the wallpaper covered without adding a dark strip. The bar stops accepting clicks as soon as it starts closing and skips the animation when reduced motion is enabled.

After setting up the [local glassy bar](../omarchy-theme/README.md#use-the-same-glass-on-windows-and-the-bar), run this from the dotfiles root. The patch belongs to the bar clone. Leave Bar Autohide’s transition background unchanged.

```sh
(
  set -e
  bar="$HOME/.config/omarchy/plugins/$(id -un).bar"
  patch="$PWD/omarchy-shell/bar-glass-retraction.patch"
  if ! git -C "$bar" apply --reverse --check "$patch" 2>/dev/null; then
    git -C "$bar" apply "$patch"
  fi
  omarchy plugin validate "$bar"
  omarchy restart shell
)
```

Reveal the bar, then move the pointer away. Check that the window reaches the top edge without a wallpaper flash or a black strip. Repeat on each display.

## Keep the bar background on double-click

The [double-click patch](bar-disable-background-cycle.patch) removes the background switch from empty space on the bar. You can still change the background with `omarchy bar background`. The patch leaves widget clicks, dragging and wheel bindings alone.

Run from the dotfiles root with the local bar clone installed and the session unlocked.

```sh
(
  set -e
  bar="$HOME/.config/omarchy/plugins/$(id -un).bar"
  patch="$PWD/omarchy-shell/bar-disable-background-cycle.patch"
  if ! git -C "$bar" apply --reverse --check "$patch" 2>/dev/null; then
    git -C "$bar" apply "$patch"
  fi
  omarchy plugin validate "$bar"
  omarchy restart shell
)
```

Double-click an empty part of the bar. Check that `omarchy bar background` still prints the same mode.

## Ports bar widget

Install and enable Ports from its upstream repository. The radar icon in the right section shows local listening ports and their owners.

```sh
omarchy plugin add https://github.com/RohitKaushal7/omarchy-ports --enable
```

Place the widget immediately after the system tray with `omarchy bar move dev.reuk.ports --after omarchy.tray`.

## Shake to find the cursor

[Wiggle](https://github.com/sanjyay/wiggle) runs as an Omarchy shell service. Shake the mouse to magnify the pointer. Keep shaking to enlarge it further, then stop to return to normal size.

```sh
omarchy plugin add https://github.com/sanjyay/wiggle --enable
```

If Wiggle is already installed, run `omarchy plugin enable io.github.sanjyay.wiggle`. Check that `omarchy plugin list` shows it as enabled, then shake the mouse to test it. Wiggle can use Hyprland cursor positions without direct access to input devices.

## Keep media playing when the lock screen turns off

The [lock screen patch](lock-screen-quiet.patch) runs [a Python 3 helper](lock-screen-quiet.py) that serializes blank and wake requests. It turns off the keyboard backlight and displays using Omarchy commands. Waking the displays preserves the session lock. Neither operation changes playback, volume, mute settings or Bluetooth power. System suspend still interrupts playback.

## Unlock without pressing Enter

The [auto-submit patch](lock-screen-auto-submit.patch) checks the password once with the existing `omarchy-lock-password` PAM service after 700 ms without an edit. If the field still contains the verified password, the session unlocks automatically. A background failure leaves the masked input in place and shows no error or shake. You can keep typing and press Enter to submit manually.

Pausing partway through the password can use the automatic attempt for that lock session. The PAM failure limit still applies and includes any rejected automatic submission. Clearing the field, pressing Enter, blanking the display or requesting suspend cancels a pending automatic check.

### Apply both lock screen customizations

Run from the repository root while the session is unlocked. This intentionally replaces `Service.qml` and `LockView.qml` in your lock clone with stock files plus the small patch. Back up any additional custom edits first. Keep the session unlocked until installation finishes; changing plugin files reloads the service.

```sh
(
  set -e
  omarchy-shell lock status | python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(any(s.get(k, False) for k in ("locked", "requested", "pending", "sessionLocked")))'
  plugin_dir="$HOME/.config/omarchy/plugins/$(id -un).lock"
  if [ ! -d "$plugin_dir" ]; then
    omarchy plugin clone omarchy.lock
  fi
  backup_dir="$HOME/.local/state/omarchy/lock-before-quiet/$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$backup_dir"
  cp -a "$plugin_dir/." "$backup_dir/"
  if [ -f "$plugin_dir/display-power.sh" ]; then
    bash "$plugin_dir/display-power.sh" restore-brightness HDMI-A-1
  fi
  staging_dir=$(mktemp -d)
  trap 'rm -rf "$staging_dir"' EXIT
  cp /usr/share/omarchy/shell/plugins/lock/{Service,LockView}.qml "$staging_dir/"
  git -C "$staging_dir" apply "$PWD/omarchy-shell/lock-screen-quiet.patch"
  git -C "$staging_dir" apply "$PWD/omarchy-shell/lock-screen-auto-submit.patch"
  install -m 644 omarchy-shell/lock-screen-quiet.py "$plugin_dir/lock-screen-quiet.py"
  install -m 644 "$staging_dir/Service.qml" "$staging_dir/LockView.qml" "$plugin_dir/"
  rm -f "$plugin_dir/display-power.sh"
  omarchy plugin validate "$plugin_dir"
  omarchy plugin enable "$(id -un).lock"
  omarchy restart shell
)
```

After an Omarchy update, recheck both patches against the updated stock plugin before refreshing the clone. To restore Enter-only behavior while keeping the display helper, skip the auto-submit patch when installing. To return to fully stock behavior, enable `omarchy.lock` while unlocked.

### Verification

```sh
python3 -B omarchy-shell/tests/test-lock-quiet.py
```

The tests verify the exact command sequence for repeated blanking and wake, keyboard backlight failures and invalid requests without changing the desktop.

For an end-to-end check, play audio through a Bluetooth speaker, lock the session and let the displays turn off. Playback should continue through the same speaker while blanked and after unlocking. Repeat with muted audio and confirm it stays muted.

To check auto-submit, lock the session and type the password without pressing Enter. On a fresh lock, pause after a few characters and allow the check to finish. The existing dots should stay in the field. Finish typing and press Enter to unlock.
