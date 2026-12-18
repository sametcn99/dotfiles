# Glassy Black for Omarchy

Glassy Black includes [Misty Valley Between Shadowed Spruce](glassy-black/backgrounds/0-misty-valley-between-shadowed-spruce.png) as the default wallpaper. Run `omarchy theme bg next` to switch to the solid black background.

The theme uses a grayscale palette with dark yellow (`#856900`) text selection, and thin gray window borders. A lone visible tiled window has no border. Hyprland uses 12 px window corners, an inner gap of 3, and an outer gap of 0. Floating window title bars, menus, widget panels, tooltips, and notifications use translucent black surfaces with blur where the compositor supports it. The Original icon set gives apps their own icons.

With Omarchy's window opacity set to `transparent`, terminals and TUIs use 70% opacity, Folio and Nautilus use 80%, and VS Code and ChatGPT use 90%. These values stay the same when focus changes. Chrome keeps its default 100% opacity.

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
