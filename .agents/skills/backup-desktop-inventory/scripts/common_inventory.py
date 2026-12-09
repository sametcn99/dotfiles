#!/usr/bin/env python3
"""Record local desktop software and portable browser settings without changing them."""

import configparser
import gzip
import json
import os
import re
import shlex
import shutil
import site
import platform
import tomllib
from datetime import datetime
from importlib import metadata
from pathlib import Path

from inventory_core import strict_glob

from browser_inventory import read_json, read_object, safe_text
from inventory_core import query, json_query, checked_walk


HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config"))
DATA = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share"))
OMARCHY = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"))
SKIP_DIRS = {".cache", ".git", ".svn", ".hg", "node_modules", ".venv",
             "__pycache__", ".Trash", "Trash", ".npm", ".pnpm-store"}


def install_baseline():
    """Keep stock hardware and boot packages from the original installation."""
    stock = set(query("omarchy-pkg-defaults", missing="").split())
    if not stock:
        defaults = OMARCHY / "install/omarchy-base.packages"
        if defaults.is_file():
            stock.update(line.partition("#")[0].strip() for line in defaults.read_text().splitlines())
            stock.discard("")

    timing = read_object(Path("/var/log/omarchy-install-timing.json")) or {}
    finished = timing.get("finished_at")
    initial = set()
    if isinstance(finished, (int, float)):
        for path in sorted(strict_glob(Path("/var/log"), "pacman.log*")):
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


def flatpaks():
    output = query("flatpak", "list", "--app", "--columns=application,origin,branch,installation", missing="")
    rows = []
    for row in sorted(output.splitlines()):
        fields = row.split("\t")
        if len(fields) != 4:
            raise ValueError("Unexpected Flatpak columns")
        rows.append(dict(zip(("id", "origin", "branch", "installation"), fields)))
    return rows


def snaps():
    output = query("snap", "list", missing="")
    rows = []
    for line in output.splitlines()[1:]:
        match = line.split()
        if len(match) < 6:
            raise ValueError("Unexpected Snap columns")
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
    stock = {path.name for path in strict_glob(OMARCHY / "applications", "*.desktop")}
    stock.update(path.name for path in strict_glob(OMARCHY / "default/applications", "omarchy-agent-*.desktop"))
    roots = (DATA / "applications", Path("/usr/local/share/applications"))
    entries, executables = [], set()
    for root in roots:
        for path in sorted(strict_glob(root, "**/" + "*.desktop")):
            if path.name in stock or path.name.startswith(("org.flathub.", "flatpak-")):
                continue
            data = configparser.ConfigParser(interpolation=None, strict=False)
            with path.open(encoding="utf-8") as stream:
                data.read_file(stream)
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
        for directory, subdirs, files in checked_walk(root):
            subdirs[:] = [name for name in subdirs if name not in SKIP_DIRS]
            for name in files:
                if name.lower().endswith(".appimage"):
                    candidates.add(Path(directory) / name)
    images = {}
    for path in sorted(candidates):
        try:
            if not path.is_file() or not is_appimage(path):
                continue
        except FileNotFoundError:
            raise RuntimeError("AppImage disappeared during collection")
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
    for root, subdirs, files in checked_walk(directory):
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
        base = HOME / "Library/Application Support" if platform.system() == "Darwin" else (Path(os.environ.get("APPDATA", HOME / "AppData/Roaming")) if platform.system() == "Windows" else CONFIG)
        user = base / settings / "User"
        extension_dir = HOME / directory / "extensions"
        indices = [("default", extension_dir / "extensions.json")]
        indices += [(f"profile-{i}", path) for i, path in enumerate(sorted(strict_glob(user, "profiles/*/extensions.json")), 1)]
        profiles = {}
        for profile, path in indices:
            installed = read_json(path)
            if installed is not None and not isinstance(installed, list):
                raise ValueError("Editor extension registry must be a JSON array")
            if isinstance(installed, list):
                profiles[profile] = sorted([
                    {"id": item["identifier"]["id"], "version": item.get("version", "")}
                    for item in installed if item.get("identifier", {}).get("id")
                ], key=lambda item: item["id"].lower())
        if "default" not in profiles and extension_dir.is_dir():
            obsolete = read_object(extension_dir / ".obsolete") or {}
            manifests = [read_object(path) or {} for path in strict_glob(extension_dir, "*/package.json")
                         if path.parent.name not in obsolete]
            profiles["default"] = sorted([
                {"id": f"{item['publisher']}.{item['name']}", "version": item.get("version", "")}
                for item in manifests if item.get("publisher") and item.get("name")
            ], key=lambda item: item["id"].lower())
        if profiles:
            result[name] = profiles
    nvim = read_object(CONFIG / "nvim/lazy-lock.json") or {}
    nvim_defaults = read_object(Path("/etc/skel/.config/nvim/lazy-lock.json")) or {}
    if nvim:
        result["Neovim"] = [{"id": name, "commit": nvim[name].get("commit", "")}
                            for name in sorted(nvim.keys() - nvim_defaults.keys())]
    zed = DATA / "zed/extensions/installed"
    if platform.system() == "Darwin":
        zed = HOME / "Library/Application Support/Zed/extensions/installed"
    elif platform.system() == "Windows":
        zed = Path(os.environ.get("LOCALAPPDATA", HOME / "AppData/Local")) / "Zed/extensions/installed"
    if zed.is_dir():
        result["Zed"] = [path.name for path in sorted(zed.iterdir())
                         if (path / "extension.toml").is_file()]
    return result


def read_toml(path):
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except FileNotFoundError:
        return {}


def agent_and_shell_plugins():
    shell = json_query("omarchy", "plugin", "list", "--json", missing=[])
    omarchy = [{"id": entry["id"], "enabled": entry["enabled"],
                **({"cloned_from": entry["clonedFrom"]} if entry.get("clonedFrom") else {})}
               for entry in shell if entry.get("firstParty") is False]
    codex_root = Path(os.environ.get("CODEX_HOME", HOME / ".codex"))
    codex = read_toml(codex_root / "config.toml").get("plugins", {})
    claude_root = Path(os.environ.get("CLAUDE_CONFIG_DIR", HOME / ".claude"))
    claude = read_object(claude_root / "plugins/installed_plugins.json") or {}
    claude_settings = read_object(claude_root / "settings.json") or {}
    enabled = claude_settings.get("enabledPlugins") or {}
    opencode = {}
    for filename in ("opencode.json", "opencode.jsonc"):
        path = CONFIG / "opencode" / filename
        if path.is_file():
            # Strip comments without touching quoted strings, then allow trailing commas.
            tokens = re.compile(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*[\s\S]*?\*/|,\s*(?=[}\]])')
            opencode.update(json.loads(tokens.sub(lambda m: m[0] if m[0].startswith('"') else "", path.read_text())))
    local_opencode = [
        path.name for folder in ("plugin", "plugins") for path in strict_glob(CONFIG / "opencode" / folder, "*")
        if path.is_file() and path.suffix in (".js", ".ts", ".mjs")
    ]
    nautilus_defaults = {path.name for path in strict_glob(OMARCHY / "default/nautilus-python/extensions", "*.py")}
    return {
        "Omarchy": sorted(omarchy, key=lambda item: item["id"]),
        "Codex": [{"id": name, **({"enabled": spec["enabled"]} if type(spec.get("enabled")) is bool else {})}
                  for name, spec in sorted(codex.items())],
        "Claude Code": [{"id": name, **({"enabled": enabled[name]} if type(enabled.get(name)) is bool else {})}
                        for name in sorted(set(claude.get("plugins", {})) | enabled.keys())],
        "OpenCode": sorted(set(local_opencode) | {name for name in opencode.get("plugin", [])
                           if isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9@._/+-]+", name)}),
        "Nautilus": sorted(path.name for path in strict_glob(DATA / "nautilus-python/extensions", "*.py")
                           if path.name not in nautilus_defaults),
        "GNOME Shell": sorted(path.parent.name for path in strict_glob(DATA / "gnome-shell/extensions", "*/metadata.json")),
        "KDE Plasma": sorted(path.parent.name for path in strict_glob(DATA / "plasma/plasmoids", "*/metadata.json")),
    }


def npm_globals():
    binaries = {"npm"}
    node = DATA / "mise/installs/node"
    binaries.update(str(path) for path in strict_glob(node, "*/bin/npm") if not path.parents[1].is_symlink())
    packages = set()
    for npm in sorted(binaries):
        report = json_query(npm, "list", "--global", "--depth=0", "--json", missing={})
        for name, spec in report.get("dependencies", {}).items():
            if name not in ("npm", "corepack"):
                packages.add((name, spec.get("version", "")))
    return [{"id": name, "version": version} for name, version in sorted(packages)]


def pnpm_globals():
    if shutil.which("pnpm"):
        # pnpm 11 checks that its configured global bin directory is in PATH,
        # even for listing. Supply conventional bins only to this subprocess;
        # never run pnpm setup or edit the user's shell configuration.
        bin_paths = [str(pnpm_home()), str(pnpm_home() / "bin"), os.environ.get("PATH", "")]
        report = json_query("pnpm", "list", "--global", "--depth=0", "--json",
                            env_overrides={"PATH": os.pathsep.join(bin_paths)})
        if not isinstance(report, list):
            raise ValueError("Unexpected pnpm list schema")
        packages = set()
        for project in report:
            for group in ("dependencies", "optionalDependencies", "devDependencies"):
                for name, spec in project.get(group, {}).items():
                    packages.add((name, spec["version"]))
        return [{"id": name, "version": version} for name, version in sorted(packages)]
    root = pnpm_home() / "global"
    packages = set()
    indices = [*strict_glob(root, "*/package.json"), *strict_glob(root, "*/*/package.json")]
    for index in indices:
        for name in (read_object(index) or {}).get("dependencies", {}):
            installed = read_object(index.parent / "node_modules" / name / "package.json") or {}
            if version := installed.get("version"):
                packages.add((name, version))
    return [{"id": name, "version": version} for name, version in sorted(packages)]


def pnpm_home():
    default = DATA / "pnpm"
    if platform.system() == "Darwin":
        default = HOME / "Library/pnpm"
    elif platform.system() == "Windows":
        default = Path(os.environ.get("LOCALAPPDATA", HOME / "AppData/Local")) / "pnpm"
    return Path(os.environ.get("PNPM_HOME", default))


def nix_profiles():
    state = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state"))
    profile = state / "nix/profiles/profile"
    profiles = (HOME / ".nix-profile", profile)
    packages = set()
    for root in profiles:
        manifest = read_object(root / "manifest.json") or {}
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


def bun_globals():
    root = Path(os.environ.get("BUN_INSTALL", HOME / ".bun")) / "install/global"
    dependencies = (read_object(root / "package.json") or {}).get("dependencies") or {}
    return [{"id": name, "version": (read_object(root / "node_modules" / name / "package.json") or {}).get("version", "unknown")}
            for name in sorted(dependencies)]


def pipx_tools():
    report = json_query("pipx", "list", "--json", missing={})
    return [{"id": name, "version": entry.get("metadata", {}).get("main_package", {}).get("package_version", "unknown")}
            for name, entry in sorted(report.get("venvs", {}).items())]


def uv_tools():
    rows = []
    for line in query("uv", "tool", "list", missing="").splitlines():
        if line.startswith("-") or not line.strip():
            continue
        match = re.fullmatch(r"([\w.-]+) v([\w.+!-]+)", line)
        if not match:
            raise ValueError("Unexpected uv tool output")
        rows.append({"id": match[1], "version": match[2]})
    return rows


def python_user_tools():
    return sorted([{"id": dist.metadata["Name"], "version": dist.version}
                   for dist in metadata.distributions(path=[site.getusersitepackages()])
                   if dist.read_text("REQUESTED") is not None and dist.metadata.get("Name")], key=lambda x: x["id"])


def cargo_tools():
    root = Path(os.environ.get("CARGO_HOME", HOME / ".cargo"))
    cargo = (read_object(root / ".crates2.json") or {}).get("installs") or {}
    if not cargo and (root / ".crates.toml").is_file():
        cargo = read_toml(root / ".crates.toml").get("v1", {})
    return sorted([{"id": spec.split()[0], "version": spec.split()[1]} for spec in cargo], key=lambda x: x["id"])


def mise_tools():
    report = json_query("mise", "ls", "--installed", "--json", missing={})
    return {name: sorted({item["version"] for item in entries if item.get("version")})
            for name, entries in sorted(report.items())}


def go_tools():
    roots = [Path(os.environ["GOBIN"])] if os.environ.get("GOBIN") else [
        Path(p) / "bin" for p in os.environ.get("GOPATH", str(HOME / "go")).split(os.pathsep)]
    rows = []
    for index, root in enumerate(roots):
        if not root.is_dir():
            continue
        for path in sorted(root.iterdir()):
            if path.is_file() and os.access(path, os.X_OK):
                output = query("go", "version", "-m", str(path), missing="", allowed=(0, 1))
                module = re.search(r"^\s*mod\s+(\S+)\s+(\S+)", output, re.M)
                if not module and path.name in ("go", "gofmt", "go.exe", "gofmt.exe"):
                    continue
                rows.append({"id": path.name, "root": f"gobin-{index + 1}",
                             **({"module": module[1], "version": module[2]} if module else {"classification": "candidate"})})
    return rows
