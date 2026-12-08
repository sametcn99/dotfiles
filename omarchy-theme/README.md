# Glassy Black for Omarchy

Glassy Black uses a solid `#000000` desktop, a grayscale palette, and thin gray window borders. A lone visible tiled window has no border. Hyprland uses 12 px window corners, an inner gap of 3, and an outer gap of 0. Menus, widget panels, tooltips, and notifications use translucent black surfaces with blur where the compositor supports it. The Original icon set gives apps their own icons.

## Install the theme

Tested on Omarchy 4.6.0. Run these commands from the root of this repository. Copying the theme into the local themes directory lets Omarchy load its Hyprland Lua settings.

```sh
theme_dir="$HOME/.config/omarchy/themes/glassy-black"
mkdir -p "$HOME/.config/omarchy/themes"
mkdir "$theme_dir" && cp -r omarchy-theme/glassy-black/. "$theme_dir/"
omarchy theme set 'Glassy Black'
omarchy icons set Original
```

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
