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
