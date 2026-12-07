# Flatpak app menu integration

Load Flatpak’s desktop entry and icon search paths when Omarchy starts.

With Flatpak installed, run these commands from the repository root.

```sh
install -Dm644 flatpak/env.d/60-flatpak "${XDG_CONFIG_HOME:-$HOME/.config}/uwsm/env.d/60-flatpak"
mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/flatpak/exports/share/applications"
```

On a fresh setup, create the system export directory if it is missing so the menu can watch it as soon as the session starts.

```sh
if [ ! -d /var/lib/flatpak/exports/share/applications ]; then
  sudo install -d -m 0755 /var/lib/flatpak/exports/share/applications
fi
```

Log out and back in once to load the search paths. The menu picks up new application shortcuts from both Flatpak installations during the session.
