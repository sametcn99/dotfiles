#!/usr/bin/env python3
"""Inventory installed software across Linux, macOS and Windows; Python 3.11+."""

import argparse
import json
import os
import platform
import shutil
import sys
from pathlib import Path

import common_inventory as common
import native_inventory as native
from browser_inventory import browser_inventory, read_json
from inventory_core import (EXCLUDED_ROOTS, canonical, classify, digest, load_baseline, probe, publish,
                            query, validate, verify_readme)


LIMITATIONS = [
    "Scope is the current user plus readable machine-wide registrations; other users, containers, VMs and remote hosts require separate runs.",
    "Manual or explicit package flags do not prove who installed a package or whether it shipped with the OS. Unknown origins are retained.",
    "An absent source means its documented executable or paths were not found, not that no installation can exist elsewhere.",
    "Browser settings are allowlisted; secrets, history, sessions, bookmarks, extension storage and complete browser profiles are excluded.",
    "Browser registration formats are internal APIs; review failures after browser upgrades. Managed policy coverage is limited to supported Linux appearance fields.",
    "Editor extensions cover local default and named profiles in conventional paths. Remote/container editors and portable editor data need separate discovery.",
    "Plug-in registries cover selected editors, agents and desktop shells. App-specific plug-ins, Safari extensions, audio plug-ins and custom runtime roots require discovery and reviewed supplements.",
    "Portable files and local commands are observations, not proof of an installed application. Custom roots and mounted disks are opt-in.",
    "Sources overlap; preserve source-specific IDs rather than deduplicating by display name. This inventory does not back up binaries or guarantee restoration.",
]


def present(command):
    return shutil.which(command) is not None


def paths_exist(*paths):
    return any(Path(path).exists() for path in paths)


def collect(args):
    system = platform.system()
    baseline = load_baseline(args.baseline, system)
    sources = {}
    classified_sources = {"pacman"}
    home = Path.home()
    linux, mac, windows = system == "Linux", system == "Darwin", system == "Windows"

    def add(name, callback, *, applicable=True, available=True, notes=(), unsupported=False):
        sources[name] = probe(callback, applicable=applicable, available=available,
                              notes=notes, unsupported=unsupported)

    def packages(name, callback, *, applicable=True, available=True, notes=(), classification="unknown"):
        classified_sources.add(name)
        add(name, lambda: classify(name, callback(), baseline, classification),
            applicable=applicable, available=available, notes=notes)

    def arch():
        explicit = dict(line.split(maxsplit=1) for line in query("pacman", "-Qe").splitlines())
        stock, manifest, history = common.install_baseline()
        origins = {}
        for line in query("pacman", "-Sl").splitlines():
            repo, name, version, *_ = line.split()
            if name in explicit and (name not in origins or version == explicit[name]):
                origins[name] = repo
        merged = {**baseline, "defaults": {**baseline.get("defaults", {}),
                    "pacman": sorted(stock | set(baseline.get("defaults", {}).get("pacman", [])))}}
        data = classify("pacman", [{"id": name, "version": explicit[name], "repository": origins.get(name, "foreign")}
                                  for name in sorted(explicit)], merged, "candidate")
        data["baseline_evidence"] = {"distribution_manifest": manifest, "installer_history": history}
        return data

    add("pacman", arch, applicable=linux, available=present("pacman"),
        notes=["Explicit packages minus verified baseline IDs; optional Omarchy manifest and installer history adapter. Foreign does not mean proven AUR."])
    packages("apt", native.apt_packages, applicable=linux, available=present("apt-mark"), classification="candidate",
             notes=["Only installed dpkg records intersecting apt-mark showmanual; original installer packages can also be manual."])
    dnf = "dnf5" if present("dnf5") else "dnf"
    packages("dnf", lambda: native.dnf_packages(dnf), applicable=linux,
             available=present(dnf), classification="candidate", notes=["Cache-only. userinstalled can include group and unknown reasons."])
    packages("rpm", native.rpm_packages, applicable=linux, available=present("rpm") and not present(dnf),
             notes=["Fallback installed RPM database; install reason unavailable. Apply a reviewed baseline."])
    packages("flatpak", common.flatpaks, applicable=linux, available=present("flatpak"), classification="candidate",
             notes=["Applications across user and system installations; runtimes omitted. Preinstalled apps need a baseline."])
    packages("snap", common.snaps, applicable=linux, available=present("snap"), classification="candidate",
             notes=["Current installed revisions; base, kernel, gadget and snapd records omitted when metadata identifies them."])
    packages("homebrew", native.homebrew, applicable=linux or mac, available=present("brew"), classification="candidate",
             notes=["Receipt install-on-request flags, not brew leaves; includes explicitly requested dependencies and installed casks."])
    packages("mac-applications", lambda: native.mac_applications([Path("/Applications"), home / "Applications", *args.application_root]),
             applicable=mac, notes=["Reads .app Info.plist; omits /System/Applications. Apple publisher alone does not imply a stock app."])
    packages("mas", native.mas_apps, applicable=mac, available=present("mas"), classification="candidate")
    packages("windows-registry", native.windows_registry, applicable=windows,
             notes=["HKCU and HKLM uninstall registrations, both registry views; excludes flagged system components and updates. No Win32_Product."])
    packages("windows-appx", native.windows_appx, applicable=windows,
             notes=["Current-user AppX/MSIX main and bundle packages; non-removable does not prove OS default. Other users are not read."])
    packages("winget", native.winget, applicable=windows and args.online_metadata, available=present("winget"),
             notes=["Opt-in catalog matching; may access configured sources. Unmatched apps remain in registry/AppX observations. No agreement auto-acceptance."])
    scoop_roots = [("user", Path(os.environ.get("SCOOP", home / "scoop"))),
                   ("system", Path(os.environ.get("SCOOP_GLOBAL", Path(os.environ.get("ProgramData", "C:/ProgramData")) / "scoop")))]
    packages("scoop", lambda: native.scoop(scoop_roots), applicable=windows,
             available=any((root / "apps").exists() for _, root in scoop_roots), classification="candidate")
    packages("ruby-gems", native.ruby_gems, available=present("ruby"), classification="candidate",
             notes=["Non-default gems in the active Ruby environment; dependencies and distro-bundled gems may remain candidates."])
    packages("chocolatey", native.chocolatey, applicable=windows, available=present("choco"), classification="candidate")

    launcher_cache = None
    def launchers():
        nonlocal launcher_cache
        launcher_cache = common.desktop_entries()
        return launcher_cache[0]
    add("desktop-launchers", launchers, applicable=linux,
        notes=["User and /usr/local launchers; duplicates and orphan launchers are possible."])
    add("appimage", lambda: common.appimages(
        [home, Path("/opt"), Path("/usr/local"), *args.appimage_root],
        launcher_cache[1] if launcher_cache is not None else common.desktop_entries()[1]), applicable=linux,
        notes=["Validates AppImage magic without execution. Home scan prunes caches, VCS and dependency directories; other mounts require explicit roots."])
    add("standalone", common.standalone_installs, applicable=linux,
        notes=["Launchable files in opt roots and user Bun runtime; candidates may overlap non-pacman package managers."])
    add("local-commands", common.local_commands, applicable=linux or mac,
        notes=["Executable filenames in user bin and /usr/local/bin, not application identities."])
    add("portable-files", lambda: native.portable_files(args.portable_root), available=bool(args.portable_root),
        notes=["Only explicitly selected roots; no file is executed."])
    add("browsers", lambda: browser_inventory(home, common.CONFIG, args.browser_root, common.OMARCHY),
        notes=["Conventional native, Flatpak and Snap roots plus explicit roots; extension enablement stays unknown when registration is missing."])
    add("editor-extensions", common.editor_extensions,
        notes=["VS Code family, Neovim lazy-lock and Zed; installed folders without profile registration are candidates."])
    add("agent-shell-plugins", common.agent_and_shell_plugins,
        notes=["Codex, Claude Code, OpenCode, Omarchy, GNOME, KDE and Nautilus registries where present; no raw configuration exported."])
    tool_probes = {
        "npm": (common.npm_globals, present("npm") or (common.DATA / "mise/installs/node").exists()),
        "pnpm": (common.pnpm_globals, present("pnpm") or common.pnpm_home().exists()),
        "bun": (common.bun_globals, paths_exist(os.environ.get("BUN_INSTALL", home / ".bun"))),
        "pipx": (common.pipx_tools, present("pipx")),
        "uv": (common.uv_tools, present("uv")),
        "python-user": (common.python_user_tools, True),
        "cargo": (common.cargo_tools, paths_exist(os.environ.get("CARGO_HOME", home / ".cargo"))),
        "go": (common.go_tools, present("go") or paths_exist(os.environ.get("GOPATH", home / "go"), os.environ.get("GOBIN", home / "go/bin"))),
        "mise": (common.mise_tools, present("mise")),
        "nix": (common.nix_profiles, present("nix") or (home / ".nix-profile").exists()),
        "dotnet": (native.dotnet_tools, present("dotnet")),
    }
    for name, (callback, available) in tool_probes.items():
        add(name, callback, available=available, notes=["Current-user tool installations; custom interpreter/runtime roots require discovery."])

    # Known unsupported managers must be visible; do not call them 'empty'.
    for name, command in {"apk": "apk", "zypper": "zypper", "xbps": "xbps-query", "gentoo": "emerge",
                          "rpm-ostree": "rpm-ostree", "guix": "guix", "macports": "port",
                          "conda": "conda", "yarn": "yarn", "asdf": "asdf",
                          "freebsd-pkg": "pkg", "safari-extensions": "safaridriver"}.items():
        add(name, lambda: [], available=present(command), unsupported=True,
            notes=["Detected methods need the read-only workflow in references/platforms.md and a reviewed supplemental inventory."])
    if system not in ("Linux", "Darwin", "Windows"):
        add("native-os", lambda: [], unsupported=True, notes=["No native adapter for this OS; portable sources still run."])

    # Installed data outlives command shims. Do not report absent when a known
    # registry exists but its required query executable is missing from PATH.
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
    markers = {
        "pacman": ("pacman", [Path("/var/lib/pacman/local")]),
        "apt": ("apt-mark", [Path("/var/lib/dpkg/status")]),
        "flatpak": ("flatpak", [common.DATA / "flatpak/app", Path("/var/lib/flatpak/app")]),
        "snap": ("snap", [Path("/var/lib/snapd/snaps")]),
        "homebrew": ("brew", [Path("/opt/homebrew/Cellar"), Path("/usr/local/Cellar"), Path("/home/linuxbrew/.linuxbrew/Cellar")]),
        "pipx": ("pipx", [home / ".local/share/pipx/venvs", home / ".local/pipx/venvs", Path(os.environ.get("PIPX_HOME", home / ".local/share/pipx")) / "venvs"]),
        "uv": ("uv", [common.DATA / "uv/tools", local / "uv/tools"]),
        "mise": ("mise", [common.DATA / "mise/installs"]),
        "chocolatey": ("choco", [Path(os.environ.get("ChocolateyInstall", "C:/ProgramData/chocolatey")) / "lib"]),
        "npm": ("npm", [Path("/usr/local/lib/node_modules"), home / ".npm-global/lib/node_modules"]),
    }
    for name, (command, roots) in markers.items():
        if sources[name]["status"] == "absent" and not present(command) and paths_exist(*roots):
            sources[name]["status"] = "unsupported"
            sources[name]["notes"].append("Installation data exists but the query executable is unavailable; locate the manager or add a registry parser.")
    unused = (set(baseline.get("defaults", {})) | set(baseline.get("user", {}))) - classified_sources
    if unused:
        raise ValueError("Baseline refers to sources without package classification: " + ", ".join(sorted(unused)))

    def portable_path(path):
        return "~/" + path.relative_to(home).as_posix() if path.is_relative_to(home) else path.as_posix()
    scope = {"account": "current-user-and-readable-machine-registrations",
             "filesystem_exclusions": [portable_path(p) for p in args.exclude_root],
             "extra_roots": {name: [portable_path(p) for p in getattr(args, name)]
                             for name in ("appimage_root", "browser_root", "portable_root", "application_root")},
             "online_metadata": args.online_metadata}
    if baseline:
        scope["baseline_sha256"] = digest(canonical(baseline))
        scope["baseline_evidence"] = baseline["evidence"]
    return {"format": 2, "platform": {"system": system, "architecture": platform.machine()},
            "scope": scope, "sources": sources,
            "limitations": LIMITATIONS}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path.cwd() / "desktop-inventory/inventory.json")
    parser.add_argument("--baseline", type=Path)
    for name in ("appimage-root", "browser-root", "portable-root", "application-root", "exclude-root"):
        parser.add_argument("--" + name, type=Path, action="append", default=[])
    parser.add_argument("--online-metadata", action="store_true", help="Allow optional WinGet source matching.")
    parser.add_argument("--check", action="store_true", help="Recollect and compare data plus README checksum; no writes.")
    parser.add_argument("--strict", action="store_true", help="Fail for failed or detected unsupported sources.")
    parser.add_argument("--allow-partial", action="store_true", help="Write failed-probe diagnostics ONLY to a new output directory.")
    parser.add_argument("--accept-removals", action="store_true", help="Accept reviewed source loss, large count drops or format migration.")
    args = parser.parse_args(argv)
    args.output = args.output.expanduser().absolute()
    for name in ("appimage_root", "browser_root", "portable_root", "application_root", "exclude_root"):
        roots = [p.expanduser().absolute() for p in getattr(args, name)]
        if any(not p.is_dir() for p in roots):
            parser.error(f"--{name.replace('_', '-')} must name existing readable directories")
        setattr(args, name, list(dict.fromkeys(roots)))
    EXCLUDED_ROOTS[:] = [p.resolve() for p in args.exclude_root]
    if args.output.name == "README.md" or args.output.suffix.lower() != ".json":
        parser.error("--output must name a JSON inventory file")
    try:
        snapshot = collect(args)
        validate(snapshot)
        encoded = canonical(snapshot)
        bad = [name for name, source in snapshot["sources"].items() if source["status"] in ("failed", "unsupported")]
        for name, source in snapshot["sources"].items():
            if source["status"] not in ("absent", "not_applicable"):
                print(f"{name}: {source['status']} ({source['count']} records)")
        if args.strict and bad:
            raise ValueError("Strict coverage check failed: " + ", ".join(bad))
        if args.check:
            if any(source["status"] == "failed" for source in snapshot["sources"].values()):
                raise ValueError("Source failures prevent a successful check")
            if args.output.read_text(encoding="utf-8") != encoded:
                raise ValueError("Inventory differs from current machine; inspect a candidate snapshot")
            verify_readme(args.output.with_name("README.md").read_text(encoding="utf-8"), encoded)
        else:
            publish(args.output, snapshot, accept_removals=args.accept_removals, allow_partial=args.allow_partial)
        print("Coverage gaps: " + (", ".join(bad) if bad else "see declared scope and limitations"))
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        # Our own validation messages are safe; OS exceptions can contain local paths.
        message = str(error) if type(error) in (ValueError, RuntimeError) else type(error).__name__
        print(f"Inventory not accepted: {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
