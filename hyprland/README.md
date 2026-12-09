# Hyprland floating window stacking

On an Omarchy floating workspace, focusing a maximized window brings it in front of the windows Omarchy floated for that workspace. Selecting an ordinary floating window also brings it forward. Moving the pointer across ordinary floating windows preserves their stacking order.

## Install on Omarchy

Tested on Omarchy 4.6.0 with Hyprland 0.57.2. From the root of this repository, copy the Lua module into your Hyprland config directory.

```sh
install -Dm644 hyprland/floating-window-stacking.lua \
  "$HOME/.config/hypr/floating-window-stacking.lua"
```

Add this line at the end of `~/.config/hypr/hyprland.lua`. If you already added the floating window stacking handler directly to that file, replace that handler with this line to load it once.

```lua
require("hypr.floating-window-stacking")
```

Reload Hyprland and check for configuration errors.

```sh
hyprctl reload
hyprctl configerrors
```
