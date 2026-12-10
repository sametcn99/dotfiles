#!/usr/bin/env python3
"""Mute every output, turn displays off normally, and pause MPRIS players."""

import fcntl
import json
import os
from pathlib import Path
import time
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


def mute_outputs():
    # Mute the default even if enumeration fails. Mute the laptop and other
    # outputs BEFORE HDMI disappears, so fallback routing is already silent.
    run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "1")
    for line in (run("pactl", "list", "short", "sinks") or "").splitlines():
        fields = line.split()
        if fields and fields[0].isdigit():
            run("pactl", "set-sink-mute", fields[0], "1")


def pause_players():
    names = run("busctl", "--user", "--acquired", "--full", "--no-pager", "--no-legend", "list")
    for line in (names or "").splitlines():
        fields = line.split()
        if fields and fields[0].startswith("org.mpris.MediaPlayer2."):
            # Pause is idempotent; PlayPause would restart already paused media.
            run("busctl", "--user", "--timeout=1s", "call", fields[0],
                "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", "Pause")


def sinks():
    try:
        return json.loads(run("pactl", "--format=json", "list", "sinks") or "[]")
    except (ValueError, TypeError):
        return []


def read_state(path):
    if not path.exists():
        return {}
    value = json.loads(path.read_text())
    if not isinstance(value, dict) or not all(isinstance(k, str) and type(v) is bool for k, v in value.items()):
        raise ValueError("Invalid saved audio state")
    return value


def write_state(path, state):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state))
    temporary.chmod(0o600)
    temporary.replace(path)


def save_outputs(path):
    state = read_state(path)
    for sink in sinks():
        # Repeated blank requests must not replace the pre-blank mute state.
        state.setdefault(sink["name"], sink["mute"])
    write_state(path, state)


def restore_outputs(path):
    state = read_state(path)
    if not state:
        return
    # HDMI can reappear after DPMS wake with a different numeric sink ID.
    # Match stable names, retry briefly, retain absent outputs for a later wake.
    for attempt in range(21):
        for sink in sinks():
            name = sink["name"]
            if name in state and run("pactl", "set-sink-mute", name, str(int(state[name]))) is not None:
                del state[name]
        write_state(path, state)
        if not state:
            path.unlink(missing_ok=True)
            return
        if attempt < 20:
            time.sleep(0.1)


def main(mode="blank"):
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    state = runtime / "omarchy-lock-audio.json"
    # Serialize wake against an in-flight blank, including its final mute pass.
    with (runtime / "omarchy-lock-audio.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if mode == "wake":
            run("omarchy-system-wake")
            restore_outputs(state)
            return
        if mode != "blank":
            raise ValueError("Expected blank or wake")
        save_outputs(state)
        mute_outputs()
        run("omarchy-brightness-keyboard", "off")
        run("omarchy-brightness-display", "off")
        pause_players()
        mute_outputs()
        # Wake only restores mute flags; no Play or PlayPause is ever sent.


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "blank")
