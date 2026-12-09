# Browser and plug-in boundaries

The backup records extension identities and selected portable settings, not a restorable copy of every browser/app preference. Keep credentials and personal browsing data out of a Git repository, including a private repository. Versioned install IDs and policy states may themselves be sensitive in corporate environments; review them before publishing.

## Discover all relevant profiles

Chromium-family profile roots vary by OS, channel, brand, environment and command-line overrides. Conventional Linux XDG, macOS Application Support and Windows LocalAppData locations are implemented for common brands; Linux Flatpak and Snap roots are also inspected. Firefox-family roots use `profiles.ini`; custom direct profiles and browser roots can be supplied with `--browser-root`. Profiles are labeled with stable conventional/generic labels rather than account names.

Check `chrome://version`'s profile path or Firefox's `about:support`/`about:profiles` when installed-browser evidence suggests a missing profile. Do not read full process command lines into the output: they may contain URLs/tokens. The collector's configured-name list is not proof that every browser brand is covered. Profile registration mismatches, sandbox redirects, portable editions and nonstandard mounts require explicit roots or an adapter.

The Chrome profile registry and disk extension folders are complementary. Preferences and Secure Preferences are merged; a secure-only profile is discovered too. Built-in/component/default/OEM extensions are excluded only when metadata identifies them. Omarchy's shipped policy IDs are an optional distribution baseline, not a general policy blacklist; custom policy extensions remain. Unregistered extension directories get `source: unregistered-files`; their enabled state is not inferred. Directory versions are ordered numerically and registered manifest versions are preferred. Unpacked extensions use their local manifest without copying their source.

Firefox `extensions.json` distinguishes system/builtin add-ons and user add-ons; private browsing permission is selected from the permission registry. `prefs.js` and `user.js` are parsed as a restricted assignment format, never evaluated as JavaScript. Missing registered profile directories and unreadable/invalid metadata are failures, not empty profiles.

These browser databases are internal formats. Tests must cover changed shapes and malformed files; use the browser UI to resolve disagreements. A second collection detects common concurrent changes but is not an atomic snapshot across all live profile files.

## Saved and omitted settings

The implemented preference lists live in `browser_inventory.py` (`CHROMIUM_PREFS`, `GECKO_PREFS`). They allow specific booleans, integers and locale lists: autofill toggles, password-manager enablement, startup mode, translation/spelling, content defaults and selected privacy/UI choices. Password-manager enablement is a boolean; stored passwords are never read.

Saved extension fields include ID/version/name, installation source and enabled state **when established**, selected pin/incognito/file-access/site-withholding flags. Native messaging host names and a few Linux managed appearance preferences are observations, not exported executables/policy backups. macOS/Windows policy stores and native messaging registries are not completely captured; report that gap when relevant.

Do not export raw Preferences, Secure Preferences, Local State, `prefs.js`, `user.js`, extension storage databases or profile archives. Exclude cookies, logins, account metadata, history, sessions, bookmark contents, download paths, custom URL rules and per-site grants. Safari/iCloud extension settings require a separately reviewed workflow; do not bypass Keychain or TCC permissions. A generic Safari tooling probe is only a discovery hint, not a full extension inventory.

For requested app/extension settings outside the allowlist:

1. Identify the exact setting and its supported export/schema.
2. Extract only reviewed non-secret fields into a separate documented file; preserve extension/app ID and version.
3. Add a fixture containing representative sensitive neighbors and verify they cannot appear in output.
4. Record any unsupported setting explicitly. An extension ID alone does not back up that extension's internal preferences.

## Editor, agent and shell plug-ins

The collector reads VS Code-family default and named-profile extension registries, with filesystem fallback; Neovim lazy-lock and Zed installed-extension metadata; Codex, Claude Code and OpenCode plug-in IDs; optional Omarchy, GNOME, KDE and Nautilus registries. It avoids full configuration files in the output. Installed-extension inventory does not back up every editor setting/keybinding or prove an extension is enabled in every workspace.

Cross-check VS Code with `--list-extensions --show-versions`, selecting named profiles as documented. Portable `--user-data-dir`/`--extensions-dir`, remote SSH/WSL/container installations and nonstandard forks require separate discovery. Inspect the installed app's own registry for JetBrains, Obsidian, Blender, audio/VST/AU, IDE themes and other plug-ins when those apps exist. Do not claim they are covered by the generic editor probe. Preserve source/scope/version in a tested adapter or a reviewed supplement; do not copy arbitrary scripts or private settings just because they reside in a plug-ins folder.

## Primary sources

- [Chromium user data directory, platform/channel paths and overrides](https://chromium.googlesource.com/chromium/src/+/HEAD/docs/user_data_dir.md)
- [Mozilla profile contents and locations](https://support.mozilla.org/en-US/kb/profiles-where-firefox-stores-user-data)
- [VS Code CLI, profiles and extension listing](https://code.visualstudio.com/docs/configure/command-line)

- [Zed extension locations on Linux, macOS and Windows](https://zed.dev/docs/extensions/installing-extensions)
