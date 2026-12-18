# Dotfiles

I use this repository to set up and maintain my Omarchy desktop with coding agents. The directory index below links to the configuration files, patches, and setup notes for each part of the system.

For a fresh setup or a day-to-day change, I tell the agent what I want and point it to the relevant instructions. The agent checks what is already in place, applies the requested changes, and verifies the result.

```text
~ ❯ fastfetch

  ███████████████████████████████████████      ┌──────────────────────Hardware──────────────────────┐
  ███               ███               ███       PC: 83JK (IdeaPad Pro 5 14IAH10)
  ███               ███               ███      │ ├: Intel(R) Core(TM) Ultra 9 285H
  ███   ███████████████      ██████   ███      │ │   (8+6+2) @ 5.40 GHz
  ███   ███                     ███   ███      │ ├: Arc Pro 130T/140T
  ███   ███                     ███   ███      │ ├󱄄: 2880x1800 @ 1.59x in 14", 120 Hz [Built-in]
  ███   ███                     ███   ███      │ ├󰋊: 951.85 GiB - btrfs
  ███   ███                     ███   ███      └ └: 30.83 GiB
  ███   ███                     ███   ███      └────────────────────────────────────────────────────┘
  █████████                     ███   ███
  ███   ███                     ███   ███      ┌──────────────────────Software──────────────────────┐
  ███   ███                     ███   ███       OS: Omarchy 4.6.0-1
  ███   ███                     ███   ███      │ ├󰔫: stable
  ███   ███                     ███   ███      │ ├: Linux 7.3.6-11-omarchy
  ███   ███                     ███   ███      │ ├: Hyprland 0.57.2 (Wayland)
  ███   ███████████████████████████   ███      │ ├󰏖: 7 (flatpak), 1003 (pacman)
  ███               ███               ███      │ ├󰸌: Glassy Black ●●●●●●●●
  ███               ███               ███      └ └: Adwaita Mono (8pt)
  █████████████████████    ██████████████      └────────────────────────────────────────────────────┘

~ ❯
```

## Directory index

| Folder | Description |
| --- | --- |
| [`desktop-inventory`](desktop-inventory/) | User-installed software, plug-ins, and selected browser preferences. Refresh it with the cross-platform [backup skill](.agents/skills/backup-desktop-inventory/SKILL.md). |
| [`flatpak`](flatpak/) | Automatic Flatpak entries in the Omarchy app menu. |
| [`hyprland`](hyprland/) | Floating window stacking and Fathom Alt+Tab. |
| [`omarchy-shell`](omarchy-shell/) | Top bar height, [scrolling at the screen edge](omarchy-shell/#scroll-at-the-top-edge), dock visibility, Wiggle cursor magnification, and lock screen blanking that leaves playback and audio settings untouched. |
| [`omarchy-spaces`](omarchy-spaces/) | Per-monitor workspaces and app icons in the bar. |
| [`omarchy-theme`](omarchy-theme/) | Glassy Black themes for Omarchy and Chrome, the standard Bibata mouse cursor, tiling settings, and frosted overlays. |
| [`power-settings`](power-settings/) | Power profiles, lid behavior, idle lock, and laptop panel dimming while using an external monitor. |
