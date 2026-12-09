"""Read-only probes, validation, and guarded publication (Python 3.11+)."""

import contextvars
import configparser
import hashlib
import fnmatch
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path


ACTIVE = contextvars.ContextVar("inventory_probe", default=None)
EXCLUDED_ROOTS = []
STATES = {"ok", "absent", "not_applicable", "unsupported", "failed"}
CLASSIFICATIONS = {"user", "candidate", "unknown"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def checked_walk(root):
    def fail(error):
        raise error
    resolved = Path(root).resolve()
    if any(resolved == excluded or resolved.is_relative_to(excluded) for excluded in EXCLUDED_ROOTS):
        return
    for directory, subdirs, files in os.walk(root, onerror=fail, followlinks=False):
        current = Path(directory).resolve()
        if any(current == excluded or current.is_relative_to(excluded) for excluded in EXCLUDED_ROOTS):
            subdirs[:] = []
            continue
        subdirs[:] = [name for name in subdirs if not any(
            (current / name).resolve() == excluded or (current / name).resolve().is_relative_to(excluded)
            for excluded in EXCLUDED_ROOTS)]
        yield directory, subdirs, files


def strict_glob(root, pattern):
    """Path.glob may swallow PermissionError; inventory discovery must not."""
    parts = pattern.split("/")
    def visit(directory, remaining):
        try:
            directory.stat()
        except FileNotFoundError:
            return
        if not remaining:
            yield directory
            return
        if not directory.is_dir():
            return
        head, *tail = remaining
        if head == "**":
            yield from visit(directory, tail)
            for child in sorted(directory.iterdir()):
                if child.is_dir() and not child.is_symlink():
                    yield from visit(child, remaining)
        elif any(c in head for c in "*?["):
            for child in sorted(directory.iterdir()):
                if fnmatch.fnmatchcase(child.name, head):
                    yield from visit(child, tail)
        else:
            yield from visit(directory / head, tail)
    return visit(Path(root), parts)


def query(*command, missing=(), allowed=(0,), timeout=45, env_overrides=None):
    executable = shutil.which(command[0])
    trace = ACTIVE.get()
    if trace is not None:
        trace.append({"command": Path(command[0]).name, "available": bool(executable)})
    if not executable:
        return missing
    # No shell, elevation, prompts, downloads, or auto-updates. Never expose stderr:
    # package managers may include credentials and private repository URLs there.
    result = subprocess.run(
        [executable, *command[1:]], stdin=subprocess.DEVNULL,
        capture_output=True, text=True, encoding="utf-8", errors="strict",
        timeout=timeout, check=False,
        env={**os.environ, "LC_ALL": "C", "NO_COLOR": "1",
             "HOMEBREW_NO_AUTO_UPDATE": "1", "HOMEBREW_NO_ANALYTICS": "1",
             "HOMEBREW_NO_INSTALL_FROM_API": "1", "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
             **(env_overrides or {})},
    )
    if result.returncode not in allowed:
        raise RuntimeError(f"Command failed with exit {result.returncode}")
    return result.stdout


def json_query(*command, missing=None, **kwargs):
    output = query(*command, missing="", **kwargs)
    return json.loads(output) if output.strip() else missing


def record_count(data):
    if isinstance(data, list):
        return sum(record_count(x) if isinstance(x, dict) and "id" not in x else 1 for x in data)
    if isinstance(data, dict):
        if "id" in data:
            return 1
        if "extensions" in data and "preferences" in data:
            return len(data["extensions"])
        return sum(record_count(v) for k, v in data.items()
                   if k not in ("preferences", "native_messaging_hosts", "managed_appearance", "excluded_defaults", "baseline_evidence"))
    return 0


def probe(callback, *, applicable=True, available=True, notes=(), unsupported=False):
    trace = []
    result = {"status": "ok", "data": [], "count": 0, "notes": list(notes), "commands": []}
    if not applicable:
        result["status"] = "not_applicable"
    elif not available:
        result["status"] = "absent"
    elif unsupported:
        result["status"] = "unsupported"
    else:
        token = ACTIVE.set(trace)
        try:
            result["data"] = callback()
            result["count"] = record_count(result["data"])
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError, IndexError,
                subprocess.SubprocessError, configparser.Error) as error:
            result["status"] = "failed"
            # Diagnostic class only; messages can contain private source contents.
            result["notes"].append(f"Probe failed: {type(error).__name__}; inspect source locally.")
        finally:
            ACTIVE.reset(token)
        result["commands"] = sorted({canonical(item): item for item in trace}.values(),
                                     key=lambda item: (item["command"], item["available"]))
    return result


def load_baseline(path, system):
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"format", "system", "evidence", "defaults", "user"}:
        raise ValueError("Invalid baseline shape")
    if data["format"] != 1 or data["system"] != system or not isinstance(data["evidence"], str) or not data["evidence"].strip():
        raise ValueError("Baseline must have matching system and evidence")
    for category in ("defaults", "user"):
        if not isinstance(data[category], dict):
            raise ValueError("Invalid baseline mapping")
        for source, entries in data[category].items():
            if not isinstance(entries, list) or any(not isinstance(x, str) or not x for x in entries):
                raise ValueError("Invalid baseline IDs")
            if len(set(entries)) != len(entries):
                raise ValueError("Duplicate baseline IDs")
    return data


def classify(source, records, baseline, default="unknown"):
    """Only verified defaults are removed. Explicit user evidence overrides them."""
    stock = set(baseline.get("defaults", {}).get(source, []))
    user = set(baseline.get("user", {}).get(source, []))
    included, excluded = [], []
    for entry in records:
        if entry["id"] in stock and entry["id"] not in user:
            excluded.append(entry["id"])
        else:
            included.append({**entry, "classification": "user" if entry["id"] in user else default,
                             "evidence": "reviewed-baseline" if entry["id"] in user else "installed-source"})
    return {"items": included, "excluded_defaults": sorted(set(excluded))}


def validate(snapshot):
    if set(snapshot) != {"format", "platform", "scope", "sources", "limitations"} or snapshot["format"] != 2:
        raise ValueError("Invalid snapshot envelope")
    if (not isinstance(snapshot["platform"], dict) or set(snapshot["platform"]) != {"system", "architecture"}
            or any(not isinstance(value, str) or not value for value in snapshot["platform"].values())):
        raise ValueError("Invalid platform")
    if not snapshot["sources"] or not isinstance(snapshot["sources"], dict):
        raise ValueError("Missing source report")
    for name, source in snapshot["sources"].items():
        if not re.fullmatch(r"[a-z0-9-]+", name) or set(source) != {"status", "data", "count", "notes", "commands"}:
            raise ValueError("Invalid source report")
        if source["status"] not in STATES or type(source["count"]) is not int or source["count"] != record_count(source["data"]):
            raise ValueError("Invalid source state or count")
        if source["status"] != "ok" and source["data"] != []:
            raise ValueError("Unsuccessful source contains data")
        if not isinstance(source["data"], (dict, list)):
            raise ValueError("Source data must be an array or object")
        if not isinstance(source["notes"], list) or any(not isinstance(x, str) for x in source["notes"]):
            raise ValueError("Invalid source notes")
        if not isinstance(source["commands"], list) or any(
                not isinstance(x, dict) or set(x) != {"command", "available"}
                or not isinstance(x["command"], str) or type(x["available"]) is not bool for x in source["commands"]):
            raise ValueError("Invalid command provenance")

    def walk(value):
        if isinstance(value, dict):
            if "id" in value and (not isinstance(value["id"], str) or not value["id"].strip()):
                raise ValueError("Empty record identity")
            if "classification" in value and value["classification"] not in CLASSIFICATIONS:
                raise ValueError("Invalid classification")
            for key, item in value.items():
                if key.lower() in {"password", "token", "cookie", "cookies", "access_token", "refresh_token", "secret", "authorization"}:
                    raise ValueError("Disallowed secret field")
                walk(item)
        elif isinstance(value, list):
            encoded = [canonical(x) for x in value]
            if len(set(encoded)) != len(encoded):
                raise ValueError("Duplicate records")
            for item in value:
                walk(item)
        elif isinstance(value, str):
            if re.search(r"https?://|-----BEGIN .*PRIVATE KEY|(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{24,}", value):
                raise ValueError("Potential private URL or credential in output")
            if any(ord(c) < 32 for c in value):
                raise ValueError("Control character in output")
        elif value is not None and type(value) not in (bool, int):
            raise ValueError("Unexpected output type")
    walk(snapshot)
    serialized = canonical(snapshot)
    home = str(Path.home())
    if home != "/" and (home in serialized or home.replace("\\", "\\\\") in serialized):
        raise ValueError("Absolute home directory in output")


def regressions(old, new):
    if old.get("format") != 2:
        return ["format migration requires review"]
    if old["platform"] != new["platform"]:
        return ["platform changed; use a separate output directory"]
    if old["scope"] != new["scope"]:
        return ["collection scope changed; inspect roots and exclusions"]
    issues = []
    for name, previous in old["sources"].items():
        current = new["sources"].get(name)
        if previous["status"] == "ok" and (not current or current["status"] != "ok"):
            issues.append(f"{name}: previously readable source disappeared")
        elif current and previous["count"] and current["count"] < previous["count"] * 0.8:
            issues.append(f"{name}: record count decreased by more than 20 percent")
    return issues


MARKER = re.compile(r"<!-- inventory-report:start -->.*?<!-- inventory-report:end -->", re.S)
DATE = re.compile(r"^Last backup date — \*\*(\d{4}-\d{2}-\d{2})\*\*$", re.M)


def render_readme(current, snapshot, encoded, filename, now=None):
    now = now or datetime.now().astimezone()
    failed = [k for k, v in snapshot["sources"].items() if v["status"] in ("failed", "unsupported")]
    block = ["<!-- inventory-report:start -->", f"Last backup date — **{now.date().isoformat()}**", "",
             f"Backup completed at: `{now.isoformat(timespec='seconds')}`", "",
             f"Snapshot: [{filename}](<{filename}>)", f"SHA-256: `{digest(encoded)}`", "",
             "Coverage: **incomplete**" if failed else "Coverage: **configured probes completed** (see scope and limitations).",
             "", "| Source | Status | Records |", "| --- | --- | ---: |"]
    block += [f"| {name} | {value['status']} | {value['count']} |" for name, value in sorted(snapshot["sources"].items())]
    block += ["", "Counts describe source records; overlapping sources are not unique application totals.",
              "Unknown installation origin is retained; this is an inventory, not a full data restore.",
              "<!-- inventory-report:end -->"]
    block = "\n".join(block)
    if MARKER.search(current):
        return MARKER.sub(lambda _: block, current, count=1)
    current = DATE.sub("", current).strip()
    return (current or "# Desktop inventory") + "\n\n" + block + "\n"


def verify_readme(text, encoded):
    match = DATE.search(text)
    if not match:
        raise ValueError("Backup date missing")
    datetime.strptime(match[1], "%Y-%m-%d")
    if f"SHA-256: `{digest(encoded)}`" not in text:
        raise ValueError("README checksum does not match snapshot")


def write_atomic(path, content):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def publish(output, snapshot, *, accept_removals=False, allow_partial=False):
    validate(snapshot)
    output.parent.mkdir(parents=True, exist_ok=True)
    readme = output.with_name("README.md")
    lock = output.parent / ".inventory.lock"
    # Exclusive creation works on Linux, macOS, and Windows. Never steal a lock.
    lock.touch(exist_ok=False)
    try:
        encoded = canonical(snapshot)
        previous = output.read_text(encoding="utf-8") if output.exists() else None
        current = readme.read_text(encoding="utf-8") if readme.exists() else None
        bad = [s for s in snapshot["sources"].values() if s["status"] == "failed"]
        occupied = any(path != lock for path in output.parent.iterdir())
        if bad and (not allow_partial or occupied):
            raise ValueError("Failed probes: preserve existing backup; diagnose or use --allow-partial with a new output directory")
        if current and MARKER.search(current) and f"Snapshot: [{output.name}](<{output.name}>)" not in current:
            raise ValueError("Directory already belongs to another snapshot; use a separate output directory")
        if previous:
            old = json.loads(previous)
            if not isinstance(old, dict):
                raise ValueError("Existing snapshot is invalid")
            if old.get("format") == 2:
                validate(old)
            issues = regressions(old, snapshot)
            if issues and not accept_removals:
                raise ValueError("; ".join(issues) + "; inspect a candidate then use --accept-removals")
        updated = render_readme(current or "", snapshot, encoded, output.name)
        try:
            write_atomic(output, encoded)
            write_atomic(readme, updated)
        except OSError:
            # Two files cannot be replaced transactionally. Roll back ordinary
            # failures; an interrupted process is detected by the digest check.
            if previous is None:
                output.unlink(missing_ok=True)
            else:
                write_atomic(output, previous)
            if current is None:
                readme.unlink(missing_ok=True)
            else:
                write_atomic(readme, current)
            raise
    finally:
        lock.unlink(missing_ok=True)
