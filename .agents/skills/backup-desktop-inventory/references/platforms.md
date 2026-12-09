# Platform discovery and installation evidence

Research reviewed 2026-12-09. These are read-only inventory paths, not installation/restore commands. Check the local command's help when formats differ. Never refresh repositories, install helpers, run arbitrary launchers or elevate merely to complete a backup. A failed query is a coverage gap, not an empty registry.

## Implemented native adapters

| Environment | Source and scope | Evidence and cross-check |
| --- | --- | --- |
| Arch family | `pacman -Qe`; cached sync DB via `pacman -Sl` | Explicit install reason; compare IDs to `pacman -Qeq`. `foreign` is absence from configured sync DB, not proof of AUR. An optional Omarchy adapter subtracts shipped manifests/original installation history, recording the evidence used. |
| Debian/Ubuntu family | `apt-mark showmanual` intersected with `dpkg-query` installed status/version | Config-files-only records are excluded. Manual marks include installer/provisioning choices; a matching baseline is needed to exclude defaults. Retain architecture-qualified IDs. |
| Fedora/RHEL family | DNF5 or DNF `--cacheonly repoquery --installed --userinstalled --qf ...` | DNF5 userinstalled includes groups/module profiles and unknown reasons. Cache failure or a missing repoquery plug-in must be reported. RPM-only systems fall back to installed RPMs with unknown origin. |
| Linux Flatpak | `flatpak list --app --columns=application,origin,branch,installation` | Preserve installation and branch. Check `flatpak --user list --app`, `flatpak --system list --app` and configured additional installations; apps can be preinstalled. Runtime records are not user apps. Remote labels, not remote URLs, are recorded. |
| Linux Snap | `snap list` plus local `meta/snap.yaml` type | Active revisions, not every disabled revision. Distinguish apps from base/kernel/gadget/snapd; unknown type cannot prove default or dependency status. Check user-requested vs image seed packages when a seed baseline exists. |
| Linux AppImage | File magic plus desktop launcher references | AppImage has no universal installed-items registry. Scan conventional and explicitly supplied roots, preserve files separately and mark integration. Downloaded files are candidates; don't run/extract them. Permission errors and excluded roots must be visible. |
| macOS/Linux Homebrew | `brew info --json=v2 --installed` receipts | Use each formula installation's `installed_on_request`, including requested formulae also used as dependencies. `brew leaves` would miss those. Include installed casks; preserve kind and version. Check `brew list --formula --installed-on-request` and `brew list --cask`. |
| macOS application bundles | `/Applications`, `~/Applications`, explicit roots; `Contents/Info.plist` | Bundle ID/version, safe relative location and App Store receipt presence. Do not recurse into app helpers or treat every Apple bundle as stock. `/System/Applications` is out of scope. No receipt means origin unknown, not definitely a DMG installation. |
| Mac App Store | `mas list`, if already installed | Supplement .app observations with store ID/version. Receipt presence alone is not a numeric store ID. Do not install mas or log into an Apple account automatically. |
| Windows installers | Both HKCU/HKLM uninstall registry views | Current-user and machine registrations, including 32/64-bit. Omit flagged components/updates; preserve registry ID/scope/view. This does not prove installation via WinGet or user action. Never query `Win32_Product`: it can initiate MSI consistency checks/repairs. |
| Windows AppX/MSIX/Store | `Get-AppxPackage -PackageTypeFilter Main,Bundle` for current user | Record family ID/version and non-removable flag; filter framework/resource packages. Built-in/OEM apps require baseline evidence. No `-AllUsers` or provisioning changes. |
| Windows WinGet | Optional `winget export --include-versions --disable-interactivity` into a private temporary directory | Export can omit unmatched programs and may contact configured sources. It supplements registry/AppX results. Do not auto-accept agreements. Keep only source label, package ID and version; discard raw export after parsing. |
| Windows Scoop | User/global `apps/*/current/manifest.json` and install metadata | Detect `$SCOOP`, `$SCOOP_GLOBAL` even when Scoop is only a PowerShell function. Read version and bucket label; never run install scripts or copy credential-bearing URLs. Compare against `scoop export` or local installed list when available. |
| Windows Chocolatey | Version-dependent local `choco list --limit-output` | v1 needs `--local-only`; v2 lists locally installed packages by default. Dependencies may appear; do not call them confirmed user selections. |

### Other methods discovered but not automatically collected

The collector marks detected APK, Zypper, XBPS, Gentoo, rpm-ostree, Guix, MacPorts, Conda, Yarn, asdf, FreeBSD pkg and Safari extension tooling as `unsupported`. Detection of some of these via PATH is only a hint: inspect conventional registries even without the CLI. Other operating systems still use applicable portable probes but need a native adapter.

Use the applicable manager's official installed-items documentation before extending:

- Alpine: `/etc/apk/world` expresses desired constraints, including virtual packages; intersect with installed APK DB and retain version/architecture. Never interpret it as an exact original-OS baseline.
- rpm-ostree: inspect `rpm-ostree status --json`, choose the **booted** deployment and distinguish requested packages, active layers, inactive requests and overrides. Do not inventory the entire immutable base as user apps.
- Zypper/RPM: use installed packages and user-install reason metadata if available; refresh-disabled XML output is preferable to parsing display tables. RPM alone has no universal user/default distinction.
- XBPS: query installed/manual properties; Gentoo: combine world sets with installed package DB; FreeBSD pkg: inspect automatic-install flags. Preserve ambiguous origin and do not mutate reason flags.
- MacPorts: distinguish `requested` ports from active/dependency-only ports. Do not activate/deactivate ports to collect them.
- Nix: bundled adapter reads modern profile manifest and legacy `nix-env --query --installed --json`. Declarative NixOS/Home Manager configuration, other profiles and generations require explicit review; do not copy flakes containing private URLs/secrets.
- Guix, Conda, asdf and other version managers: enumerate current-user profiles/environments/install roots. Project dependency environments are not desktop applications; report the boundary instead of dumping every project lockfile.
- Portable Windows/macOS binaries, mounted disks and custom install prefixes: use `--portable-root`/`--application-root`, corroborate with shortcuts or bundle metadata, retain candidate status. An `.exe` suffix alone does not prove a usable installation.

## Cross-platform tools and plug-ins

Implemented probes include npm, pnpm, Bun globals, pipx, uv tools, the current interpreter's requested Python user packages, Cargo registries, Go module metadata, mise, Nix profiles, .NET global tools and non-default Ruby gems. Registry discovery outside the active runtime is limited: inspect nvm/fnm/pyenv/rbenv/custom prefixes and portable managers when present. A single active `npm`, Python or Ruby cannot prove all other versions empty. Do not export project dependencies as globally installed apps. A .NET runtime may exist without an SDK; the collector falls back to the global tool store then.

For each significant source, compare independent evidence: GUI installed-app list vs native registry; editor CLI IDs vs profile registry; browser Extensions UI vs registered add-on IDs. Explain overlap instead of inventing one cross-source application total. Before saving a new native adapter, add fixtures for multiple scopes, malformed output and an unavailable source.

## Primary sources

- [Pacman query and explicit/foreign flags](https://man.archlinux.org/man/pacman.8)
- [APT manual and automatic marks](https://manpages.debian.org/bookworm/apt/apt-mark.8.en.html)
- [DNF5 userinstalled semantics](https://dnf5.readthedocs.io/en/latest/commands/repoquery.8.html) and [DNF command reference](https://dnf.readthedocs.io/en/latest/command_ref.html)
- [Flatpak command reference, installations and preinstalled apps](https://docs.flatpak.org/en/latest/flatpak-command-reference.html)
- [AppImage desktop integration](https://docs.appimage.org/reference/desktop-integration.html)
- [Homebrew receipts and list options](https://docs.brew.sh/Manpage)
- [Apple application bundle structure](https://developer.apple.com/library/archive/documentation/CoreFoundation/Conceptual/CFBundles/BundleTypes/BundleTypes.html), [mas installed apps](https://github.com/mas-cli/mas)
- [Microsoft installation inventory and Win32_Product side effects](https://learn.microsoft.com/en-us/powershell/scripting/samples/working-with-software-installations)
- [Get-AppxPackage scope](https://learn.microsoft.com/en-us/powershell/module/appx/get-appxpackage), [WinGet export limitations](https://learn.microsoft.com/en-us/windows/package-manager/winget/export)
- [Scoop export implementation](https://github.com/ScoopInstaller/Scoop/blob/master/libexec/scoop-export.ps1), [Chocolatey list/version behavior](https://docs.chocolatey.org/en-us/choco/commands/list/)
- [Alpine world constraints](https://docs.alpinelinux.org/user-handbook/0.1a/Working/apk.html), [rpm-ostree deployment semantics](https://coreos.github.io/rpm-ostree/administrator-handbook/), [XBPS handbook](https://docs.voidlinux.org/xbps/index.html)
- [Nix profile listing](https://nix.dev/manual/nix/2.28/command-ref/new-cli/nix3-profile-list), [RubyGems command reference](https://guides.rubygems.org/command-reference/)

- [pnpm global JSON listing](https://pnpm.io/cli/list)
