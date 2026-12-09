#!/usr/bin/env python3
"""Record local desktop software and portable browser settings without changing them."""

import argparse
import configparser
import gzip
import json
import os
import re
import shlex
import shutil
import site
import subprocess
import sys
import tempfile
import tomllib
from datetime import date, datetime
from importlib import metadata
from pathlib import Path

from browser_inventory import browser_inventory, read_json, safe_text


HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config"))
DATA = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share"))
OMARCHY = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"))
ROOT = Path(__file__).resolve().parents[4]
SKIP_DIRS = {".cache", ".git", ".svn", ".hg", "node_modules", ".venv",
             "__pycache__", ".Trash", "Trash", ".npm", ".pnpm-store"}
BACKUP_DATE = re.compile(r"^Last backup date — \*\*(\d{4}-\d{2}-\d{2})\*\*$", re.M)


def query(*command, missing=(), allowed=(0,)):
    if not shutil.which(command[0]):
        return missing
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=30, check=False,
        env={**os.environ, "LC_ALL": "C", "NO_COLOR": "1",
             "HOMEBREW_NO_AUTO_UPDATE": "1", "HOMEBREW_NO_ANALYTICS": "1"},
    )
    if result.returncode not in allowed:
        raise RuntimeError(f"{command[0]} inventory query failed (exit {result.returncode})")
    return result.stdout


def json_query(*command, missing=None):
    output = query(*command, missing="")
    return json.loads(output) if output.strip() else missing


def install_baseline():
    """Keep stock hardware and boot packages from the original installation."""
    stock = set(query("omarchy-pkg-defaults", missing="").split())
    if not stock:
        defaults = OMARCHY / "install/omarchy-base.packages"
        if defaults.is_file():
            stock.update(line.partition("#")[0].strip() for line in defaults.read_text().splitlines())
            stock.discard("")

    timing = read_json(Path("/var/log/omarchy-install-timing.json")) or {}
    finished = timing.get("finished_at")
    logs = sorted(Path("/var/log").glob("pacman.log*"))
    initial = set()
    if isinstance(finished, (int, float)):
        for path in logs:
            if not path.is_file():
                continue
            if path.suffix not in ("", ".log", ".gz") and not path.suffix[1:].isdigit():
                continue
            opener = gzip.open if path.suffix == ".gz" else open
            with opener(path, "rt", encoding="utf-8", errors="replace") as log:
                for line in log:
                    install = re.match(r"^\[([^]]+)\] \[ALPM\] installed (\S+) ", line)
                    if install and datetime.fromisoformat(install[1]).timestamp() <= finished:
                        initial.add(install[2])
    return stock | initial, bool(stock), bool(initial)


def arch_packages():
    if not shutil.which("pacman"):
        return [], {"stock_manifest": False, "installer_history": False}
    default, manifest, history = install_baseline()
    explicit = dict(line.split(maxsplit=1) for line in query("pacman", "-Qe", allowed=(0, 1)).splitlines())
    names = explicit.keys() - default
    origins = {}
    for line in query("pacman", "-Sl").splitlines():
        repository, name, version, *_ = line.split()
        if name in names and (name not in origins or explicit[name] == version):
            origins[name] = repository
    return [
        {"id": name, "version": explicit[name], "repository": origins.get(name, "foreign")}
        for name in sorted(names)
    ], {"stock_manifest": manifest, "installer_history": history}


def flatpaks():
    output = query("flatpak", "list", "--app", "--columns=application,origin,branch,installation", missing="")
    return [dict(zip(("id", "origin", "branch", "installation"), row.split("\t")))
            for row in sorted(output.splitlines()) if row.strip()]


def snaps():
    output = query("snap", "list", missing="")
    rows = []
    for line in output.splitlines()[1:]:
        match = line.split()
        if len(match) < 6:
            continue
        name, version, revision, channel, _, notes = match[:6]
        if name == "snapd" or "base" in notes.split(","):
            continue
        roots = (Path("/snap"), Path("/var/lib/snapd/snap"))
        snap_type = None
        for root in roots:
            manifest = root / name / "current/meta/snap.yaml"
            if manifest.is_file():
                value = re.search(r"^type:\s*(\w+)", manifest.read_text(), re.M)
                snap_type = value[1] if value else "app"
                break
        if snap_type not in (None, "app"):
            continue
        rows.append({"id": name, "version": version, "revision": revision, "channel": channel})
    return sorted(rows, key=lambda row: row["id"])


def desktop_entries():
    stock = {path.name for path in (OMARCHY / "applications").glob("*.desktop")}
    stock.update(path.name for path in (OMARCHY / "default/applications").glob("omarchy-agent-*.desktop"))
    roots = (DATA / "applications", Path("/usr/local/share/applications"))
    entries, executables = [], set()
    for root in roots:
        for path in sorted(root.rglob("*.desktop")):
            if path.name in stock or path.name.startswith(("org.flathub.", "flatpak-")):
                continue
            data = configparser.ConfigParser(interpolation=None, strict=False)
            data.read(path, encoding="utf-8")
            if "Desktop Entry" not in data:
                continue
            entry = data["Desktop Entry"]
            if entry.get("type", "Application") != "Application" or entry.getboolean("hidden", fallback=False):
                continue
            command = entry.get("exec", "")
            if not command:
                continue
            try:
                parts = shlex.split(command)
            except ValueError:
                parts = []
            if not parts or (parts[0] in ("flatpak", "snap") and "run" in parts):
                continue
            for token in parts:
                path_token = Path(token).expanduser()
                if path_token.is_absolute() and path_token.is_file():
                    executables.add(path_token)
            kind = "desktop-entry"
            if "omarchy-launch-webapp" in parts[0] or any(p.startswith("--app") for p in parts[1:]):
                kind = "web-app"
            elif "omarchy-launch-tui" in parts[0]:
                kind = "tui"
            elif any(p.lower().endswith(".appimage") for p in parts):
                kind = "appimage"
            entries.append({"id": path.name, "name": safe_text(entry.get("name", path.stem)), "type": kind})
    return entries, executables


def is_appimage(path):
    with path.open("rb") as file:
        header = file.read(11)
    return header.startswith(b"\x7fELF") and header[8:11] in (b"AI\x01", b"AI\x02")


def data_path(path):
    return f"~/{path.relative_to(HOME)}" if path.is_relative_to(HOME) else str(path)


def appimages(roots, launched):
    candidates = set(launched)
    for root in roots:
        for directory, subdirs, files in os.walk(root):
            subdirs[:] = [name for name in subdirs if name not in SKIP_DIRS]
            for name in files:
                if name.lower().endswith(".appimage"):
                    candidates.add(Path(directory) / name)
    images = {}
    for path in sorted(candidates):
        try:
            if not path.is_file() or not is_appimage(path):
                continue
        except OSError:
            continue
        target = path.resolve()
        images[target] = {
            "id": target.name,
            "file": data_path(target) if target.is_relative_to(HOME) else target.name,
            "integrated": images.get(target, {}).get("integrated", False) or path in launched,
            "executable": os.access(target, os.X_OK),
        }
    return sorted(images.values(), key=lambda item: (item["id"], item["file"]))


def local_commands():
    paths = (HOME / "bin", HOME / ".local/bin", Path("/usr/local/bin"))
    commands = set()
    for directory in paths:
        if directory.is_dir():
            commands.update(path.name for path in directory.iterdir()
                            if path.is_file() and os.access(path, os.X_OK))
    return sorted(commands)


def has_launchable_files(directory):
    for root, subdirs, files in os.walk(directory):
        depth = len(Path(root).relative_to(directory).parts)
        subdirs[:] = [name for name in subdirs if depth < 2 and name not in SKIP_DIRS and not name.startswith(".")]
        for name in files:
            path = Path(root) / name
            if name.endswith(".desktop"):
                return True
            if re.search(r"\.(?:so(?:\..*)?|appimage)$", name, re.I):
                continue
            if path.is_file() and os.access(path, os.X_OK):
                with path.open("rb") as executable:
                    if executable.read(4).startswith((b"\x7fELF", b"#!")):
                        return True
    return False


def standalone_installs():
    installs = []
    for root in (HOME / ".local/opt", Path("/usr/local/opt"), Path("/opt")):
        if not root.is_dir():
            continue
        for directory in sorted(root.iterdir()):
            if not directory.is_dir() or directory.is_symlink():
                continue
            if root == Path("/opt") and query("pacman", "-Qoq", str(directory), missing="", allowed=(0, 1)):
                continue
            if has_launchable_files(directory):
                installs.append({"id": directory.name, "location": data_path(directory), "method": "standalone"})
    bun = Path(os.environ.get("BUN_INSTALL", HOME / ".bun")) / "bin/bun"
    if bun.is_file() and os.access(bun, os.X_OK):
        version = query(str(bun), "--version").strip()
        installs.append({"id": "bun", "version": version, "location": data_path(bun), "method": "user-runtime"})
    return sorted(installs, key=lambda item: (item["id"], item["location"]))


def editor_extensions():
    editions = (
        ("VS Code", ".vscode", "Code"), ("VS Code Insiders", ".vscode-insiders", "Code - Insiders"),
        ("VSCodium", ".vscode-oss", "VSCodium"), ("Cursor", ".cursor", "Cursor"),
        ("Windsurf", ".windsurf", "Windsurf"), ("Antigravity", ".antigravity", "Antigravity"),
    )
    result = {}
    for name, directory, settings in editions:
        user = CONFIG / settings / "User"
        extension_dir = HOME / directory / "extensions"
        indices = [("default", extension_dir / "extensions.json")]
        indices += [(f"profile-{i}", path) for i, path in enumerate(sorted(user.glob("profiles/*/extensions.json")), 1)]
        profiles = {}
        for profile, path in indices:
            installed = read_json(path)
            if isinstance(installed, list):
                profiles[profile] = sorted([
                    {"id": item["identifier"]["id"], "version": item.get("version", "")}
                    for item in installed if item.get("identifier", {}).get("id")
                ], key=lambda item: item["id"].lower())
        if "default" not in profiles and extension_dir.is_dir():
            obsolete = read_json(extension_dir / ".obsolete") or {}
            manifests = [read_json(path) or {} for path in extension_dir.glob("*/package.json")
                         if path.parent.name not in obsolete]
            profiles["default"] = sorted([
                {"id": f"{item['publisher']}.{item['name']}", "version": item.get("version", "")}
                for item in manifests if item.get("publisher") and item.get("name")
            ], key=lambda item: item["id"].lower())
        if profiles:
            result[name] = profiles
    nvim = read_json(CONFIG / "nvim/lazy-lock.json") or {}
    nvim_defaults = read_json(Path("/etc/skel/.config/nvim/lazy-lock.json")) or {}
    if nvim:
        result["Neovim"] = [{"id": name, "commit": nvim[name].get("commit", "")}
                            for name in sorted(nvim.keys() - nvim_defaults.keys())]
    zed = DATA / "zed/extensions/installed"
    if zed.is_dir():
        result["Zed"] = [path.name for path in sorted(zed.iterdir())
                         if (path / "extension.toml").is_file()]
    return result


def read_toml(path):
    if not path.is_file():
        return {}
    with path.open("rb") as file:
        return tomllib.load(file)


def agent_and_shell_plugins():
    shell = json_query("omarchy", "plugin", "list", "--json", missing=[])
    omarchy = [{"id": entry["id"], "enabled": entry["enabled"],
                **({"cloned_from": entry["clonedFrom"]} if entry.get("clonedFrom") else {})}
               for entry in shell if entry.get("firstParty") is False]
    codex_root = Path(os.environ.get("CODEX_HOME", HOME / ".codex"))
    codex = read_toml(codex_root / "config.toml").get("plugins", {})
    claude_root = Path(os.environ.get("CLAUDE_CONFIG_DIR", HOME / ".claude"))
    claude = read_json(claude_root / "plugins/installed_plugins.json") or {}
    claude_settings = read_json(claude_root / "settings.json") or {}
    enabled = claude_settings.get("enabledPlugins") or {}
    opencode = {}
    for filename in ("opencode.json", "opencode.jsonc"):
        path = CONFIG / "opencode" / filename
        if path.is_file():
            # Strip comments without touching quoted strings, then allow trailing commas.
            tokens = re.compile(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*[\s\S]*?\*/|,\s*(?=[}\]])')
            opencode.update(json.loads(tokens.sub(lambda m: m[0] if m[0].startswith('"') else "", path.read_text())))
    local_opencode = [
        path.name for folder in ("plugin", "plugins") for path in (CONFIG / "opencode" / folder).glob("*")
        if path.is_file() and path.suffix in (".js", ".ts", ".mjs")
    ]
    nautilus_defaults = {path.name for path in (OMARCHY / "default/nautilus-python/extensions").glob("*.py")}
    return {
        "Omarchy": sorted(omarchy, key=lambda item: item["id"]),
        "Codex": [{"id": name, **({"enabled": spec["enabled"]} if type(spec.get("enabled")) is bool else {})}
                  for name, spec in sorted(codex.items())],
        "Claude Code": [{"id": name, **({"enabled": enabled[name]} if type(enabled.get(name)) is bool else {})}
                        for name in sorted(set(claude.get("plugins", {})) | enabled.keys())],
        "OpenCode": sorted(set(local_opencode) | {name for name in opencode.get("plugin", [])
                           if isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9@._/+-]+", name)}),
        "Nautilus": sorted(path.name for path in (DATA / "nautilus-python/extensions").glob("*.py")
                           if path.name not in nautilus_defaults),
        "GNOME Shell": sorted(path.parent.name for path in (DATA / "gnome-shell/extensions").glob("*/metadata.json")),
        "KDE Plasma": sorted(path.parent.name for path in (DATA / "plasma/plasmoids").glob("*/metadata.json")),
    }


def npm_globals():
    binaries = {"npm"}
    node = DATA / "mise/installs/node"
    binaries.update(str(path) for path in node.glob("*/bin/npm") if not path.parents[1].is_symlink())
    packages = set()
    for npm in sorted(binaries):
        report = json_query(npm, "list", "--global", "--depth=0", "--json", missing={})
        for name, spec in report.get("dependencies", {}).items():
            if name not in ("npm", "corepack"):
                packages.add((name, spec.get("version", "")))
    return [{"id": name, "version": version} for name, version in sorted(packages)]


def pnpm_globals():
    root = Path(os.environ.get("PNPM_HOME", DATA / "pnpm")) / "global"
    packages = set()
    indices = [*root.glob("*/package.json"), *root.glob("*/*/package.json")]
    for index in indices:
        for name in (read_json(index) or {}).get("dependencies", {}):
            installed = read_json(index.parent / "node_modules" / name / "package.json") or {}
            if version := installed.get("version"):
                packages.add((name, version))
    return [{"id": name, "version": version} for name, version in sorted(packages)]


def nix_profiles():
    state = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state"))
    profile = state / "nix/profiles/profile"
    profiles = (HOME / ".nix-profile", profile)
    packages = set()
    for root in profiles:
        manifest = read_json(root / "manifest.json") or {}
        elements = manifest.get("elements", {})
        if isinstance(elements, list):
            elements = {str(index): entry for index, entry in enumerate(elements)}
        for name, entry in elements.items():
            paths = entry.get("storePaths", [])
            attribute = entry.get("attrPath")
            if attribute or not name.isdigit():
                packages.add(attribute or name)
            else:
                packages.update(Path(path).name.partition("-")[2] for path in paths)
    if any((root / "manifest.nix").is_file() for root in profiles):
        legacy = json_query("nix-env", "--query", "--installed", "--json", missing={})
        packages.update(entry.get("name") or name for name, entry in legacy.items())
    return sorted(packages - {""})


def installed_tools():
    bun = Path(os.environ.get("BUN_INSTALL", HOME / ".bun")) / "install/global"
    bun_deps = (read_json(bun / "package.json") or {}).get("dependencies") or {}
    pipx = json_query("pipx", "list", "--json", missing={})
    cargo_root = Path(os.environ.get("CARGO_HOME", HOME / ".cargo"))
    cargo = (read_json(cargo_root / ".crates2.json") or {}).get("installs") or {}
    mise = json_query("mise", "ls", "--installed", "--json", missing={})
    go_root = Path(os.environ.get("GOBIN") or (Path(os.environ.get("GOPATH", HOME / "go")) / "bin"))
    go_tools = []
    if go_root.is_dir():
        for path in sorted(go_root.iterdir()):
            if path.is_file() and os.access(path, os.X_OK):
                output = query("go", "version", "-m", str(path), missing="", allowed=(0, 1))
                module = re.search(r"^\s*mod\s+(\S+)\s+(\S+)", output, re.M)
                if not module and path.name in ("go", "gofmt"):
                    continue
                go_tools.append({"id": path.name, **({"module": module[1], "version": module[2]} if module else {})})
    return {
        "npm": npm_globals(),
        "bun": [{"id": name, "version": (read_json(bun / "node_modules" / name / "package.json") or {}).get("version", "")}
                for name in sorted(bun_deps)],
        "pnpm": pnpm_globals(),
        "pipx": [{"id": name, "version": entry.get("metadata", {}).get("main_package", {}).get("package_version", "")}
                 for name, entry in sorted(pipx.get("venvs", {}).items())],
        "uv": sorted(line for line in query("uv", "tool", "list", missing="").splitlines()
                     if line and not line[0].isspace() and re.fullmatch(r"[\w.-]+ v[\w.+!-]+", line)),
        "python-user": sorted({dist.metadata["Name"] for dist in metadata.distributions(path=[site.getusersitepackages()])
                               if dist.read_text("REQUESTED") is not None and dist.metadata.get("Name")}),
        "cargo": sorted({" ".join(spec.split()[:2]) for spec in cargo}),
        "go": go_tools,
        "mise": {name: sorted({item["version"] for item in entries if item.get("version")})
                 for name, entries in sorted(mise.items())},
        "homebrew": {"formulae": sorted(query("brew", "leaves", missing="").splitlines()),
                     "casks": sorted(query("brew", "list", "--cask", "--versions", missing="").splitlines())},
        "nix": nix_profiles(),
    }


def write_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(content)
            output.close()
            temporary.chmod(0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def inventory_readme(path, snapshot_name, backup_date):
    date_line = f"Last backup date — **{backup_date.isoformat()}**"
    if path.is_file():
        current = path.read_text(encoding="utf-8")
        if BACKUP_DATE.search(current):
            return BACKUP_DATE.sub(date_line, current, count=1)
        return current.rstrip() + f"\n\n{date_line}\n"
    return (
        "# Desktop inventory\n\n"
        f"{date_line}\n\n"
        f"[Inventory](<{snapshot_name}>) records user-installed applications, plug-ins, "
        "and portable browser preferences. Use the "
        "[backup skill](../.agents/skills/backup-desktop-inventory/SKILL.md) to refresh it.\n"
    )


def read_backup_date(path):
    if path.is_file():
        match = BACKUP_DATE.search(path.read_text(encoding="utf-8"))
        if match:
            return date.fromisoformat(match[1])
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "desktop-inventory/inventory.json")
    parser.add_argument("--appimage-root", type=Path, action="append", default=[])
    parser.add_argument("--browser-root", type=Path, action="append", default=[])
    parser.add_argument("--check", action="store_true", help="Exit nonzero when the saved snapshot differs.")
    args = parser.parse_args()
    try:
        readme = args.output.with_name("README.md")
        if args.output == readme:
            parser.error("--output must be an inventory file, not README.md")
        packages, baseline = arch_packages()
        launchers, commands = desktop_entries()
        snapshot = {
            "format": 1,
            "pacman_baseline": baseline,
            "pacman": packages,
            "flatpak": flatpaks(),
            "snap": snaps(),
            "appimage": appimages([HOME, Path("/opt"), Path("/usr/local"),
                                   *(path.expanduser() for path in args.appimage_root)], commands),
            "desktop_launchers": launchers,
            "local_commands": local_commands(),
            "standalone": standalone_installs(),
            "global_tools": installed_tools(),
            "editor_extensions": editor_extensions(),
            "plugins": agent_and_shell_plugins(),
            "browsers": browser_inventory(HOME, CONFIG, [path.expanduser() for path in args.browser_root], OMARCHY),
        }
        encoded = json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.check:
            if not args.output.is_file() or args.output.read_text(encoding="utf-8") != encoded:
                print(f"Inventory differs from {args.output}", file=sys.stderr)
                return 1
            if read_backup_date(readme) is None:
                print(f"Backup date is missing from {readme}", file=sys.stderr)
                return 1
        else:
            updated_readme = inventory_readme(readme, args.output.name, date.today())
            write_file(args.output, encoded)
            write_file(readme, updated_readme)
        print(f"{len(packages)} pacman packages, {len(snapshot['appimage'])} AppImages, "
              f"{sum(len(p['extensions']) for p in snapshot['browsers'])} browser add-ons")
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, configparser.Error) as error:
        print(f"Desktop inventory could not be completed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
