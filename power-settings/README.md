# Power and idle settings

| Setting | Behavior |
| --- | --- |
| Plugged in | Balanced power profile |
| On battery | Power Saver profile |
| Idle lock | Locks after 5 minutes of inactivity |
| Display blanking | After about 5 more seconds without input, the built-in panel turns off and the Samsung monitor goes black while HDMI audio continues. See [the lock screen setup](../omarchy-shell/README.md#keep-hdmi-audio-playing-while-locked). |
| Screensaver | Disabled on idle |
| Automatic suspend | Disabled on inactivity and on lid close, including on battery, on AC, and while docked |
| Manual suspend | Available from the system menu |

Omarchy still handles the lid for display switching and locking. Closing the lid without an external display can lock the session without suspending it.

## Dim the laptop panel while using an external monitor

The [panel dimmer](panel-dimmer/panel_dimmer.py) waits five minutes while the pointer and focus stay on a physical external monitor. It then gradually dims the laptop panel to 1% over two seconds if it was brighter. If the panel is already at or below 1%, the first step keeps that setting.

After ten more minutes at the dim level, the panel fades to zero over two seconds. A [black Quickshell overlay](panel-dimmer/black.qml) covers only the built-in screen and passes input through. The display stays connected, so windows stay in place and the external monitor keeps working. A panel manually set to zero stays untouched.

Moving the pointer, focus, or a window back to the laptop gradually restores the previous brightness over 1.2 seconds. If you return while the panel is dimming, it brightens from its current level. Disconnecting the external monitor or stopping the service also restores it. If you change the brightness manually during a fade, while dimmed or while black, the service keeps your new setting. The idle lock runs independently.

This setup uses Hyprland, Quickshell (`qs`), Python 3, `brightnessctl`, and a systemd user session. Check `hyprctl monitors` and `brightnessctl -l` before installing on another laptop. Adjust `PANEL` and `DEVICE` in the Python script and `ConditionPathExists` in the [service unit](panel-dimmer/panel-dimmer.service) if the device names differ from `eDP-1` and `intel_backlight`.

Run from the repository root inside the graphical session.

```sh
install -Dm644 power-settings/panel-dimmer/panel_dimmer.py \
  "$HOME/.local/lib/panel-dimmer/panel_dimmer.py"
install -Dm644 power-settings/panel-dimmer/black.qml \
  "$HOME/.local/lib/panel-dimmer/black.qml"
install -Dm644 power-settings/panel-dimmer/panel-dimmer.service \
  "$HOME/.config/systemd/user/panel-dimmer.service"
systemctl --user daemon-reload
systemctl --user enable panel-dimmer.service
systemctl --user restart panel-dimmer.service
systemctl --user status panel-dimmer.service
```

Run the tests with a simulated backlight using `python3 -B -m unittest discover -s power-settings/panel-dimmer`. To disable the automation, run `systemctl --user disable --now panel-dimmer.service`.

## Apply on Omarchy

Run these commands from the repository root. The last power-profile command applies the profile for the current power source.

```sh
omarchy powerprofiles set ac balanced
omarchy powerprofiles set battery power-saver
omarchy powerprofiles init
```

Merge the idle settings into the existing shell configuration. The shell reloads them automatically. Turn off Stay Awake so the idle lock can run.

```sh
shell_config="$HOME/.config/omarchy/shell.json"
updated_config=$(mktemp "${shell_config}.XXXXXX")
jq -s '.[0] * .[1]' "$shell_config" power-settings/omarchy-idle.json > "$updated_config" &&
  chmod --reference="$shell_config" "$updated_config" &&
  mv -- "$updated_config" "$shell_config"
omarchy toggle idle allow-idle
```

Install the logind drop-in to keep suspend manual.

```sh
sudo install -Dm644 power-settings/logind.conf.d/90-manual-sleep.conf \
  /etc/systemd/logind.conf.d/90-manual-sleep.conf
sudo systemctl reload systemd-logind.service
```
