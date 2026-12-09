---
name: backup-desktop-inventory
description: Back up the current Omarchy desktop's user-installed applications, packages, plug-ins, browser add-ons, and portable browser preferences to the dotfiles repository. Use when asked to capture or refresh the desktop software inventory.
---

# Back up the desktop inventory

From the root of the dotfiles repository, run:

```sh
python3 -B .agents/skills/backup-desktop-inventory/scripts/collect.py
```

Review the changes in `desktop-inventory/inventory.json`. The snapshot contains package IDs, installation sources, application entry points, plug-ins, and per-profile browser settings. It is sorted and has no collection timestamp so unchanged installations produce no diff. Each successful backup records its local calendar date in `desktop-inventory/README.md`.

The collector subtracts Omarchy's platform defaults and packages installed before the original installer finished from pacman's explicit packages. Check `pacman_baseline` in the result. If either evidence source is missing, report the limitation and use any trustworthy baseline preserved for this installation to resolve ambiguous entries. A package labeled `foreign` may be from the AUR or another local source.

The browser probe also filters policy-installed add-ons and native messaging hosts bundled by Omarchy. Under `standalone`, the collector looks for extracted programs in `~/.local/opt`, `/opt`, and `/usr/local/opt` and records the independently installed Bun runtime. AppImage records show whether a portable file is referenced by a desktop entry.

Inspect the machine for custom browser profiles, portable application folders, and other installation methods the collector may miss. Pass additional roots with repeatable `--browser-root PATH` and `--appimage-root PATH` arguments. For an installation method with a separate registry, use its read-only installed-items query and record the extra inventory alongside the generated snapshot. Preserve the source and distinguish observed installations from unverified files.

For browser or add-on preferences outside the collector's allowlist, use a documented export or extract the specific non-secret settings. Save the reviewed settings alongside the snapshot. Keep credentials, cookies, browsing history, session data, account details, URLs tied to private sites, and raw browser or extension profiles out of the repository.

Run the collector again with `--check` and the same roots to verify the generated snapshot. Report missing sources or ambiguous entries. Commit or push only when requested.
