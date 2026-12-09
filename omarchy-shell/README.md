# Omarchy shell

The top bar is 32 logical pixels high and the dock is off.

## Apply on Omarchy

Merge [`shell.toml`](shell.toml) into `~/.config/omarchy/shell.toml`. With the 11 px base font size, Omarchy scales the configured horizontal bar size of 35 to 32 logical pixels.

```sh
omarchy dock visibility off
```

## Keep HDMI audio playing while locked

After five seconds without input on the lock screen, the Samsung LF27T450F on `HDMI-A-1` shows a black screen at minimum brightness. HDMI stays active so speakers connected to the monitor can keep playing. Keyboard or mouse input restores the lock screen and the previous brightness. You still have to unlock the session.

The patch targets Omarchy 4.6.0's lock screen. The brightness helper uses `ddcutil` with DDC/CI access to the monitor. To apply the patch to a local clone, run this from the repository root while the session is unlocked.

```sh
(
  set -e
  lock_patch="$PWD/omarchy-shell/lock-screen-hdmi.patch"
  plugin_id="$(id -un).lock"
  plugin_dir="$HOME/.config/omarchy/plugins/$plugin_id"

  if [ ! -d "$plugin_dir" ]; then
    omarchy plugin clone omarchy.lock
  fi

  if git -C "$plugin_dir" apply --reverse --check "$lock_patch" 2>/dev/null; then
    printf '%s\n' "The lock screen patch is already applied."
  else
    git -C "$plugin_dir" apply "$lock_patch"
  fi

  install -m 644 omarchy-shell/lock-screen-display-power.sh "$plugin_dir/display-power.sh"
  omarchy plugin enable "$plugin_id"
  omarchy restart shell
)
```

After an Omarchy update, check the patch against the updated built-in lock screen before refreshing the clone. To switch back, enable `omarchy.lock` and restart the shell while the session is unlocked.
