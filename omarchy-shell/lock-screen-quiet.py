#!/usr/bin/env python3
"""Serialize display blanking and wake without touching media or audio."""

import fcntl
import os
from pathlib import Path
import subprocess
import sys


def run(*args):
    try:
        result = subprocess.run(args, text=True, capture_output=True, timeout=2)
        if result.returncode:
            print(f"lock-screen-quiet: {args[0]} failed: {result.stderr.strip()}", file=sys.stderr)
        return result.stdout if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"lock-screen-quiet: {args[0]}: {error}", file=sys.stderr)
        return None


def main(mode="blank"):
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    with (runtime / "omarchy-lock-display.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if mode == "wake":
            run("omarchy-system-wake")
        elif mode == "blank":
            run("omarchy-brightness-keyboard", "off")
            run("omarchy-brightness-display", "off")
        else:
            raise ValueError("Expected blank or wake")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "blank")
