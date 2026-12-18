# Glassy Black for Omarchy

The wallpaper is [Oleksii Piekhov’s forest photograph on Unsplash](https://unsplash.com/photos/a-forest-with-tall-trees-zeb5kFelAQ8). Download the photo from Unsplash and keep it in your local Omarchy backgrounds folder. This repository stores only the link.

The theme uses a grayscale palette with dark yellow (`#856900`) text selection, and thin gray window borders. A lone visible tiled window has no border. Hyprland uses 12 px window corners, an inner gap of 3, and an outer gap of 0. Floating window title bars, menus, widget panels, tooltips, and notifications use translucent black surfaces with blur where the compositor supports it. The Original icon set gives apps their own icons.

Application windows, floating title bars, the top bar, menus, and popups share 70% opacity and Omarchy's glass blur. Google Chrome stays fully opaque with background blur disabled. Focus changes leave the opacity unchanged. The bar and notification settings below let them follow the theme.

## Install the theme

Tested on Omarchy 4.6.0. Run these commands from the root of this repository. Copying the theme into the local themes directory lets Omarchy load its Hyprland Lua settings.

```sh
theme_dir="$HOME/.config/omarchy/themes/glassy-black"
mkdir -p "$HOME/.config/omarchy/themes"
mkdir "$theme_dir" && cp -r omarchy-theme/glassy-black/. "$theme_dir/"
omarchy theme set 'Glassy Black'
omarchy icons set Original
```

The theme gives VS Code colored syntax highlighting on the black editor and workbench.

## Set the wallpaper

After downloading the photo, run these commands to keep a local copy with the theme.

```sh
photo="oleksii-piekhov-zeb5kFelAQ8-unsplash.jpg"
wallpaper="$HOME/.config/omarchy/backgrounds/glassy-black/$photo"
install -Dm644 "$HOME/Downloads/$photo" "$wallpaper" &&
  omarchy theme bg set "$wallpaper"
```

## Use the same glass on windows and the bar

Use Omarchy's normal window mode so its global presets leave the theme's rule in control. The built-in glassy bar caps its opacity at 35%. This patch makes a local bar clone use the menu background when the theme opts in with `glass-bar = true`. Other themes keep the stock behavior.

```sh
bar="$HOME/.config/omarchy/plugins/$(id -un).bar"
test -d "$bar" || omarchy plugin clone omarchy.bar
patch_file="$PWD/omarchy-theme/bar-glass.patch"
if ! git -C "$bar" apply --reverse --check "$patch_file" 2>/dev/null; then
  git -C "$bar" apply "$patch_file"
fi
omarchy plugin validate "$bar"
omarchy bar use "$(id -un).bar"
omarchy hyprland window transparency transparent
omarchy bar background glassy
```

For a glassy top bar with Bar Autohide, also apply the [closing animation patch](../omarchy-shell/README.md#hide-the-glassy-top-bar).

If you use WatchOut, run `omarchy-shell kudos.notifications.settings cardStyle system` to use the theme's notification colors.

To adjust the whole theme, edit `glass_opacity` in [hyprland.lua](glassy-black/hyprland.lua) and run `python omarchy-theme/sync-glass.py` before copying the theme. The script writes the numeric alpha values Omarchy requires for each shell surface. The bar reads the menu color directly. The blur comes from `default.hypr.glass`.

## Install the standard mouse cursor

Bibata Modern Classic uses its original opaque black fill and white outline. The install script verifies the upstream checksums and installs both cursor formats into one local icon theme. [XCursor release](https://github.com/ful1e5/Bibata_Cursor/releases/tag/v2.0.7) · [Hyprcursor release](https://github.com/LOSEARDES77/Bibata-Cursor-hyprcursor/releases/tag/v1.1)

Run these commands from the repository root with Python 3.12 or newer.

```sh
python omarchy-theme/cursor/build.py
cursor_env="$HOME/.config/uwsm/env.d/70-cursor"
install -Dm644 omarchy-theme/cursor/70-cursor "$cursor_env"
. "$cursor_env"
gsettings set org.gnome.desktop.interface cursor-theme "$XCURSOR_THEME"
gsettings set org.gnome.desktop.interface cursor-size "$XCURSOR_SIZE"
dbus-update-activation-environment --systemd HYPRCURSOR_THEME HYPRCURSOR_SIZE XCURSOR_THEME XCURSOR_SIZE
hyprctl setcursor "$HYPRCURSOR_THEME" "$HYPRCURSOR_SIZE"
```

UWSM reapplies the 24 px cursor at login. Some running apps pick up the theme when reopened.

## Match Google Chrome

Chrome generates a gray toolbar from Omarchy's black theme color to distinguish the active tab. The included Chrome theme keeps the tab strip and toolbar at `#000000` and adds a thin gray line to the top edge of the active tab.

```sh
chrome_theme_dir="$HOME/.config/omarchy/chrome-themes/glassy-black"
install -Dm644 omarchy-theme/chrome/glassy-black/manifest.json "$chrome_theme_dir/manifest.json"
install -Dm644 omarchy-theme/chrome/glassy-black/toolbar.png "$chrome_theme_dir/toolbar.png"
```

1. Run `sudoedit /etc/opt/chrome/policies/managed/color.json` and remove the `BrowserThemeColor` entry from the JSON. Keep `BrowserColorScheme` set to `device`.
2. Open `chrome://policy` and select **Reload policies**.
3. Open `chrome://extensions`, enable **Developer mode** if needed, and select **Load unpacked**. Choose the `glassy-black` directory from the command above.

Applying or refreshing an Omarchy theme restores Chrome's managed color. Repeat the policy edit and reload to let the installed Glassy Black theme take effect again.

## Add the frosted volume and brightness overlay

Omarchy 4.6.0 draws its on-screen display with a fixed opacity. The included patch makes a local clone read its background from the active theme and keeps the stock opacity for themes without an `[osd]` override.

```sh
omarchy plugin clone omarchy.osd
osd_file="$HOME/.config/omarchy/plugins/$(id -un).osd/Osd.qml"
patch --forward "$osd_file" < omarchy-theme/osd-glass.patch
omarchy restart shell
```

If you already have an OSD clone, use the existing `Osd.qml` as the patch target. Bar tooltips follow Hyprland's corner rounding. Some built-in panel buttons use square tooltips defined in their QML.

The palette is based on Omarchy's Vantablack theme. See the [Omarchy license](LICENSE-OMARCHY).
