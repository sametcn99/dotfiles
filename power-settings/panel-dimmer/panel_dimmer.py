"""Dim only the built-in display during sustained use of an external monitor."""
import fcntl
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import time

PANEL = "eDP-1"
DEVICE = Path("/sys/class/backlight/intel_backlight")
DELAY = 300
DIM_PERCENT = 1
RUNTIME = Path(os.environ["XDG_RUNTIME_DIR"])
SAVED = RUNTIME / "panel-dimmer.previous"
EVENTS = {b"focusedmon", b"activewindowv2", b"workspacev2", b"movewindowv2",
          b"monitoradded", b"monitorremoved", b"moveworkspacev2", b"configreloaded"}


def read_level():
    return int((DEVICE / "brightness").read_text())


def target():
    return max(1, (int((DEVICE / "max_brightness").read_text()) * DIM_PERCENT + 50) // 100)


def change(value):
    subprocess.run(["brightnessctl", "-q", "-d", DEVICE.name, "set", str(value)],
                   timeout=3, check=True)


def update(dim):
    # Serialize with Omarchy's brightness keys. Never brighten a low setting,
    # and relinquish ownership if a manual change replaced our dim level.
    with (RUNTIME / "omarchy-brightness-display.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        level, limit = read_level(), target()
        if SAVED.exists():
            if level != limit:
                SAVED.unlink()
                return False
            if not dim:
                previous = int(SAVED.read_text())
                if previous > limit:
                    change(previous)
                    print(f"Restored {PANEL} to {previous} raw units", flush=True)
                SAVED.unlink()
            return dim
        if dim and level > limit:
            SAVED.write_text(str(level))
            change(limit)
            print(f"Dimmed {PANEL} to {DIM_PERCENT}% from {level} raw units", flush=True)
            return True
        return False


def request(command):
    folder = RUNTIME / "hypr" / os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(2)
        client.connect(str(folder / ".socket.sock"))
        client.sendall(b"j/" + command.encode())
        with client.makefile("rb") as reply:
            return json.load(reply)


def contains(m, pos):
    w, h = m["width"], m["height"]
    if m["transform"] % 2:
        w, h = h, w
    return (0 <= pos["x"] - m["x"] < w / m["scale"]
            and 0 <= pos["y"] - m["y"] < h / m["scale"])


def external_use(monitors, pos, window):
    on = [m for m in monitors if m["dpmsStatus"] and not m["disabled"]
          and m.get("mirrorOf", "none") in ("none", "")]
    panel = next((m for m in on if m["name"] == PANEL), None)
    if not panel or contains(panel, pos) or window.get("monitor") == panel["id"]:
        return False
    return any(m["focused"] and m["name"].startswith(("HDMI-", "DP-", "DVI-", "VGA-"))
               and contains(m, pos) for m in on)


def entered_panel(events):
    # A keyboard move can send a window to the panel without moving focus.
    for name, data in events:
        if name == b"focusedmon" and data.split(b",", 1)[0] == PANEL.encode():
            return True
        if name == b"movewindowv2":
            parts = data.split(b",", 2)
            if len(parts) == 3 and any(str(w["id"]).encode() == parts[1]
                                      and w["monitor"] == PANEL for w in request("workspaces")):
                return True
    return False


class Timer:
    def __init__(self):
        self.since = None
        self.dimmed = False

    def tick(self, now, away, returned=False):
        if returned or not away:
            if self.dimmed:
                update(False)
            self.dimmed = False
            self.since = None
        if not away:
            return
        if self.since is None:
            self.since = now
        if self.dimmed and read_level() != target():
            update(False)
            self.dimmed = False
            self.since = now
        if not self.dimmed and now - self.since >= DELAY:
            self.dimmed = update(True)
            if not self.dimmed:
                self.since = now


def watch():
    folder = RUNTIME / "hypr" / os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
    timer = Timer()
    with socket.socket(socket.AF_UNIX) as stream:
        stream.connect(str(folder / ".socket2.sock"))
        last_active = None
        pending = b""
        events = []
        while True:
            monitors = request("monitors")
            away = external_use(monitors, request("cursorpos"), request("activewindow"))
            timer.tick(time.monotonic(), away, entered_panel(events))
            # Focus events normally wake us immediately. During a drag, cursor
            # movement can precede the monitor focus change.
            wait = 15
            if timer.since is not None and not timer.dimmed:
                wait = min(wait, max(0, timer.since + DELAY - time.monotonic()))
            until = time.monotonic() + wait
            events = []
            while not events:
                remaining = until - time.monotonic()
                if remaining <= 0:
                    break
                timeout = min(0.35, remaining) if timer.dimmed else remaining
                if not select.select([stream], [], [], timeout)[0]:
                    if not timer.dimmed or read_level() != target():
                        break
                    pos = request("cursorpos")
                    if any(m["name"] == PANEL and contains(m, pos) for m in monitors):
                        break
                    continue
                chunk = stream.recv(65536)
                if not chunk:
                    raise ConnectionError("Hyprland disconnected")
                *lines, pending = (pending + chunk).split(b"\n")
                for line in lines:
                    name, _, data = line.partition(b">>")
                    # Title updates can repeat activewindowv2 for the same window.
                    if name == b"activewindowv2":
                        if data == last_active:
                            continue
                        last_active = data
                    if name in EVENTS:
                        events.append((name, data))


if __name__ == "__main__":
    if SAVED.exists():
        update(False)
    if "--restore" not in sys.argv:
        watch()
