"""Platform-specific adapters; no host commands execute at import time."""

import json
import os
import plistlib
import re
import shutil
import tempfile
from pathlib import Path

from inventory_core import strict_glob

from inventory_core import checked_walk, json_query, query


def tabular(text, fields):
    rows = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != len(fields) or not parts[0]:
            raise ValueError("Unexpected package query columns")
        rows.append(dict(zip(fields, parts)))
    return sorted(rows, key=lambda x: tuple(x.values()))


def apt_packages():
    manual = set(query("apt-mark", "showmanual", missing="").splitlines())
    if not shutil.which("dpkg-query"):
        raise RuntimeError("apt-mark available but dpkg-query missing")
    rows = tabular(query("dpkg-query", "-W", "-f=${binary:Package}\t${Version}\t${db:Status-Status}\n"),
                   ("id", "version", "state"))
    return [{"id": r["id"], "version": r["version"]} for r in rows
            if r["state"] == "installed" and (r["id"] in manual or r["id"].split(":")[0] in manual)]


def dnf_packages(binary):
    # Cache-only: a cold/missing cache is a failure, not permission to refresh.
    return tabular(query(binary, "--cacheonly", "repoquery", "--installed", "--userinstalled",
                         "--qf", "%{name}\t%{evr}\t%{arch}\n"), ("id", "version", "architecture"))


def rpm_packages():
    return tabular(query("rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{ARCH}\n"),
                   ("id", "version", "architecture"))


def homebrew():
    report = json_query("brew", "info", "--json=v2", "--installed")
    if not isinstance(report, dict) or not all(isinstance(report.get(k), list) for k in ("formulae", "casks")):
        raise ValueError("Unexpected Homebrew schema")
    rows = []
    for item in report["formulae"]:
        for installation in item.get("installed", []):
            requested = installation.get("installed_on_request")
            if requested is False:
                continue
            rows.append({"id": item.get("full_name") or item["name"], "kind": "formula",
                         "version": installation["version"],
                         "requested": requested if type(requested) is bool else "unknown"})
    for item in report["casks"]:
        if item.get("installed"):
            rows.append({"id": item.get("full_token") or item["token"], "kind": "cask", "version": item["installed"]})
    return sorted(rows, key=lambda row: (row["id"], row["kind"], row["version"]))


def mac_applications(roots):
    rows, seen = [], set()
    for root_index, root in enumerate(roots, 1):
        if not root.exists():
            continue
        for directory, subdirs, _ in checked_walk(root):
            for name in list(subdirs):
                if not name.endswith(".app"):
                    continue
                subdirs.remove(name)  # Don't count nested helper apps as installations.
                app = Path(directory) / name
                if app.resolve() in seen:
                    continue
                seen.add(app.resolve())
                info = app / "Contents/Info.plist"
                if not info.is_file():
                    raise ValueError("Application bundle has no readable Info.plist")
                with info.open("rb") as stream:
                    data = plistlib.load(stream)
                identity = data.get("CFBundleIdentifier")
                if not identity:
                    raise ValueError("Application bundle has no bundle identifier")
                rows.append({"id": identity, "name": data.get("CFBundleDisplayName") or data.get("CFBundleName") or name,
                             "root": f"applications-{root_index}", "relative_bundle": app.relative_to(root).as_posix(),
                             "version": str(data.get("CFBundleShortVersionString") or data.get("CFBundleVersion") or "unknown"),
                             "scope": "user" if root.is_relative_to(Path.home()) else "system",
                             "app_store_receipt": (app / "Contents/_MASReceipt/receipt").is_file()})
    return sorted(rows, key=lambda x: (x["id"], x["scope"], x["version"]))


def mas_apps():
    rows = []
    for line in query("mas", "list", missing="").splitlines():
        match = re.fullmatch(r"(\d+)\s+(.+?)\s+\(([^)]+)\)", line.strip())
        if not match:
            raise ValueError("Unexpected mas output")
        rows.append({"id": match[1], "name": match[2], "version": match[3]})
    return sorted(rows, key=lambda x: x["id"])


def powershell(script):
    # Windows PowerShell has the inbox AppX module; pwsh is only a fallback.
    executable = shutil.which("powershell") or shutil.which("pwsh")
    if not executable:
        raise RuntimeError("PowerShell unavailable")
    prefix = "$ErrorActionPreference='Stop'; [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); "
    output = query(executable, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", prefix + script)
    result = json.loads(output.lstrip("\ufeff"))
    if not isinstance(result, list):
        raise ValueError("Expected PowerShell JSON array")
    return result


def windows_registry():
    # Explicit registry views cover 32/64-bit HKLM and HKCU, without MSI repair
    # side effects of Win32_Product, account SIDs, or uninstall command strings.
    import winreg
    rows = []
    root_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for scope, hive in (("user", winreg.HKEY_CURRENT_USER), ("system", winreg.HKEY_LOCAL_MACHINE)):
        for view, flag in (("64", winreg.KEY_WOW64_64KEY), ("32", winreg.KEY_WOW64_32KEY)):
            try:
                root = winreg.OpenKey(hive, root_path, 0, winreg.KEY_READ | flag)
            except FileNotFoundError:
                continue
            with root:
                for index in range(winreg.QueryInfoKey(root)[0]):
                    name = winreg.EnumKey(root, index)
                    with winreg.OpenKey(root, name) as key:
                        def get(field, default=""):
                            try:
                                return winreg.QueryValueEx(key, field)[0]
                            except FileNotFoundError:
                                return default
                        if not get("DisplayName") or get("SystemComponent", 0) == 1:
                            continue
                        if get("ParentKeyName") or get("ReleaseType") in ("Update", "Hotfix", "Security Update"):
                            continue
                        rows.append({"id": name, "name": str(get("DisplayName")),
                                     "version": str(get("DisplayVersion", "unknown")), "scope": scope, "view": view})
    return sorted(rows, key=lambda x: (x["scope"], x["view"], x["id"]))


def windows_appx():
    rows = powershell("ConvertTo-Json -Depth 4 -InputObject @(Get-AppxPackage -PackageTypeFilter Main,Bundle | "
                      "Where-Object { -not $_.IsFramework -and -not $_.IsResourcePackage } | "
                      "Select-Object Name,PackageFamilyName,@{n='Version';e={$_.Version.ToString()}},NonRemovable)")
    return sorted([{"id": x["PackageFamilyName"], "name": x["Name"], "version": x["Version"],
                    "non_removable": bool(x["NonRemovable"])} for x in rows], key=lambda x: (x["id"], x["version"]))


def winget():
    # This optional online enrichment is never the sole installed-app inventory.
    with tempfile.TemporaryDirectory(prefix="desktop-inventory-") as directory:
        target = Path(directory) / "winget.json"
        query("winget", "export", "--output", str(target), "--include-versions", "--disable-interactivity")
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    if not isinstance(data.get("Sources"), list):
        raise ValueError("Unexpected WinGet export schema")
    rows = []
    for source in data["Sources"]:
        name = source.get("SourceDetails", {}).get("Name", "unknown")
        for item in source["Packages"]:
            rows.append({"id": item["PackageIdentifier"], "version": item.get("Version", "unknown"), "source": name})
    return sorted(rows, key=lambda x: (x["source"], x["id"]))


def scoop(roots):
    # Read installed manifests directly; Scoop is commonly a PowerShell function
    # invisible to PATH in Python. Never execute per-package install scripts.
    rows = []
    for scope, root in roots:
        for manifest in sorted(strict_glob(root / "apps", "*/current/manifest.json")):
            data = json.loads(manifest.read_text(encoding="utf-8"))
            install = manifest.with_name("install.json")
            meta = json.loads(install.read_text(encoding="utf-8")) if install.is_file() else {}
            rows.append({"id": manifest.parents[1].name, "version": str(data["version"]),
                         "scope": scope, "bucket": meta.get("bucket") or "unknown"})
    return sorted(rows, key=lambda x: (x["scope"], x["id"]))


def chocolatey():
    version = query("choco", "--version").strip()
    major = int(version.split(".")[0])
    args = ["choco", "list", "--limit-output"]
    if major < 2:
        args.append("--local-only")
    rows = []
    for line in query(*args).splitlines():
        parts = line.split("|")
        if len(parts) != 2:
            raise ValueError("Unexpected Chocolatey output")
        rows.append({"id": parts[0], "version": parts[1]})
    return sorted(rows, key=lambda x: x["id"])


def dotnet_tools():
    if not query("dotnet", "--list-sdks", missing="").strip():
        # The runtime can exist without an SDK. Read the global tool store in
        # that case, instead of treating an unavailable SDK verb as zero tools.
        root = Path(os.environ.get("DOTNET_CLI_HOME", Path.home())) / ".dotnet/tools/.store"
        return [{"id": package.name, "version": version.name}
                for package in sorted(strict_glob(root, "*")) if package.is_dir()
                for version in sorted(strict_glob(package, "*")) if version.is_dir()]
    lines = query("dotnet", "tool", "list", "--global", missing="").splitlines()
    start = next((i for i, line in enumerate(lines) if re.fullmatch(r"-+", line.strip())), None)
    if start is None:
        raise ValueError("Unexpected dotnet tool output")
    rows = []
    for line in lines[start + 1:]:
        fields = line.split()
        if len(fields) < 2:
            raise ValueError("Unexpected dotnet tool row")
        rows.append({"id": fields[0], "version": fields[1]})
    return sorted(rows, key=lambda x: x["id"])


def ruby_gems():
    data = json_query("ruby", "-rjson", "-rrubygems", "-e",
                      "puts JSON.generate(Gem::Specification.reject(&:default_gem?).map { |s| {id: s.name, version: s.version.to_s} })")
    if not isinstance(data, list):
        raise ValueError("Unexpected RubyGems schema")
    return sorted(data, key=lambda x: (x["id"], x["version"]))


def portable_files(roots):
    """Observe launchable files, never run them or assert they are installed apps."""
    rows = []
    for index, root in enumerate(roots, 1):
        if not root.is_dir():
            raise ValueError("Portable root missing")
        for directory, subdirs, files in checked_walk(root):
            subdirs[:] = [x for x in subdirs if x not in (".git", "node_modules", ".venv", "__pycache__")]
            for filename in files:
                path = Path(directory) / filename
                if path.suffix.lower() not in (".exe", ".appimage") and not os.access(path, os.X_OK):
                    continue
                with path.open("rb") as stream:
                    header = stream.read(4)
                if header.startswith((b"MZ", b"\x7fELF", b"#!", b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf")):
                    rows.append({"id": filename, "root": f"portable-{index}",
                                 "relative_file": path.relative_to(root).as_posix(), "classification": "candidate"})
    return sorted(rows, key=lambda x: (x["root"], x["relative_file"]))
