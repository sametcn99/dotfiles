# Spaces workspace indicator

Each monitor’s bar lists its own workspaces starting at `1` and shows app icons on every occupied workspace. Spaces sits beside the Omarchy menu and replaces the built-in workspace indicator.

## Apply on Omarchy

Install Spaces if needed.

```sh
omarchy plugin add https://github.com/tornikegomareli/omarchy-spaces.git --enable
```

Apply the bar placement and widget preferences.

```sh
omarchy plugin enable tornikegomareli.spaces
omarchy bar move tornikegomareli.spaces --after omarchy.menu
omarchy bar set tornikegomareli.spaces showApps all
omarchy bar set tornikegomareli.spaces perMonitor true --json
omarchy plugin disable omarchy.workspaces
```
