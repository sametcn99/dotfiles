# Hyprland

## Window borders and mouse pointer

Merge [these settings](looknfeel.lua) into `~/.config/hypr/looknfeel.lua`. They keep the pointer visible while typing and override the theme's window borders. On the laptop at 160% scaling, disabling borders stopped windows from leaving lines behind when dragged with Super + left click.

Run `hyprctl reload` and check `hyprctl configerrors`. Confirm that `hyprctl getoption general:border_size` reports `0` and `hyprctl getoption cursor:hide_on_key_press` reports `false`.

## Tiling after fullscreen

Omarchy reapplies the saved workspace mode when a window leaves fullscreen. On workspace 11, the saved floating mode made Chrome float after leaving fullscreen even when it started tiled.

Focus workspace 11 on the external display and run this to return it to tiling.

```sh
omarchy hyprland workspace layout toggle dwindle
```

When the default layout is `dwindle`, Omarchy clears the workspace override so it follows the default again. Confirm the active layout, then enter and leave fullscreen in Chrome. The window should stay tiled.

```sh
omarchy hyprland workspace layout current 11
```

## Floating window stacking

On an Omarchy floating workspace, focusing a maximized window brings it in front of the windows Omarchy floated for that workspace. Selecting an ordinary floating window also brings it forward. Moving the pointer across ordinary floating windows preserves their stacking order.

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

## Fathom Alt+Tab

Fathom shows recent windows and a workspace overview while you hold Alt. Alt+Tab advances, Alt+Shift+Tab goes back, and releasing Alt focuses the selected window.

Run these commands from the root of this repository. The Fathom block goes at the end of your personal bindings so it loads after any other window switcher.

```sh
omarchy plugin add https://github.com/mtolhuys/fathom --enable

bindings="$HOME/.config/hypr/bindings.lua"
if ! grep -qF 'io.github.mtolhuys.fathom/hypr/fathom.lua' "$bindings"; then
  printf '\n' >> "$bindings"
  cat hyprland/fathom-bindings.lua >> "$bindings"
fi

fathom="$HOME/.config/omarchy/plugins/io.github.mtolhuys.fathom"
bash "$fathom/bin/load-bindings" --fresh
bash "$fathom/bin/load-bindings" --check
```

Omarchy's window-switching shortcuts return on the next Hyprland reload when Fathom is disabled. [Fathom documentation](https://github.com/mtolhuys/fathom#install)

## WatchOut notifications

WatchOut provides the desktop notification service and a drawer on the right side of the bar. Install the plugin, then disable Omarchy's built-in notification service so WatchOut can receive desktop notifications.

```sh
omarchy plugin add https://github.com/owainharris/omarchy-notifications.git
omarchy plugin disable omarchy.notifications
omarchy plugin enable kudos.notifications --section right
```

If the old Notification Center plugin is installed, remove it with `omarchy plugin remove jankeesvw.notification-center`.

In `~/.config/hypr/bindings.lua`, update the existing Super+Delete binding or add it if absent.

```lua
o.bind("SUPER + Delete", "Notification center", "omarchy-shell shell toggle kudos.notifications")
```

Run `hyprctl reload` and `hyprctl configerrors` after updating the binding.
