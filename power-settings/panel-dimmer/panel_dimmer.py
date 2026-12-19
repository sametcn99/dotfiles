"""Dim only the built-in display during sustained use of an external monitor."""
from dataclasses import dataclass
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
BLACK_DELAY = 600
DIM_PERCENT = 1
DIM_SECONDS = 2.0
RESTORE_SECONDS = 1.2
FRAME = 1 / 30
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


@dataclass
class Fade:
    start: int
    end: int
    began: float
    duration: float

    def value(self, now):
        t = min(1.0, max(0.0, (now - self.began) / self.duration))
        # Ease both ends to avoid a visible jump at the start or finish.
        return round(self.start + (self.end - self.start) * t * t * (3 - 2 * t))


def save_levels(previous, *levels):
    # ExecStopPost can run even if the service stopped inside brightnessctl.
    tmp = SAVED.with_suffix(".tmp")
    tmp.write_text(" ".join(map(str, (previous, *levels))))
    tmp.replace(SAVED)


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


def black_cover():
    return subprocess.Popen(["qs", "-p", Path(__file__).with_name("black.qml")],
                            env=dict(os.environ, DIMMER_PANEL=PANEL))


class Timer:
    def __init__(self):
        self.since = None
        self.previous = None
        self.expected = None
        self.fade = None
        self.black_at = None
        self.cover = None

    def clear_black(self):
        self.black_at = None
        if self.cover is not None:
            self.cover.terminate()
            try:
                self.cover.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self.cover.kill()
                self.cover.wait()
            self.cover = None

    def release(self):
        self.clear_black()
        SAVED.unlink(missing_ok=True)
        self.previous = self.expected = self.fade = None

    def tick(self, now, away, returned=False):
        if returned or not away:
            self.since = None
            self.clear_black()
        if away and self.since is None:
            self.since = now
        dim = away and now - self.since >= DELAY
        if not dim and self.previous is None:
            return

        # Share the lock with Omarchy's brightness keys for just one step.
        with (RUNTIME / "omarchy-brightness-display.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            level = read_level()
            if self.previous is None:
                if level == 0:
                    self.since = now
                    return
                self.previous = self.expected = level
            elif level != self.expected:
                # A manual adjustment takes precedence, even during a fade.
                self.release()
                self.since = now if away else None
                return

            end = self.previous
            if dim:
                end = min(target(), self.previous)
                if self.black_at is not None and now >= self.black_at:
                    end = 0
            if level == end:
                if not dim:
                    self.release()
                elif self.black_at is None:
                    # Already at or below 1% when the first five minutes elapsed.
                    self.black_at = now + BLACK_DELAY
                return
            if self.fade is None or self.fade.end != end:
                self.fade = Fade(level, end, now, DIM_SECONDS if dim else RESTORE_SECONDS)

            value = self.fade.value(now)
            if value == level:
                return
            save_levels(self.previous, level, value)
            change(value)
            self.expected = value
            save_levels(self.previous, value)
            if value == end:
                self.fade = None
                if end == 0:
                    self.cover = black_cover()
                    print(f"Blanked {PANEL}", flush=True)
                elif dim:
                    self.black_at = now + BLACK_DELAY
                    print(f"Dimmed {PANEL} to {DIM_PERCENT}% from {self.previous} raw units", flush=True)
                else:
                    print(f"Restored {PANEL} to {value} raw units", flush=True)
                    self.release()


def restore():
    if not SAVED.exists():
        return
    previous, *levels = map(int, SAVED.read_text().split())
    level = read_level()
    # Older versions stored only the original level after dimming to 1%.
    if level not in (levels or [target()]) or previous <= level:
        SAVED.unlink()
        return
    timer = Timer()
    timer.previous, timer.expected = previous, level
    while timer.previous is not None:
        timer.tick(time.monotonic(), False)
        if timer.fade:
            time.sleep(FRAME)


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
            until = time.monotonic() + 15
            if timer.since is not None and timer.previous is None:
                until = min(until, timer.since + DELAY)
            events = []
            last_step = time.monotonic()
            while not events:
                # Unrelated socket traffic must not postpone the next frame.
                if timer.black_at is not None and timer.expected and not timer.fade:
                    until = min(until, timer.black_at)
                deadline = until
                if timer.previous is not None:
                    deadline = min(until, last_step + (FRAME if timer.fade else 0.35))
                timeout = deadline - time.monotonic()
                if timeout <= 0 or not select.select([stream], [], [], timeout)[0]:
                    if deadline == until:
                        break
                    if away:
                        pos = request("cursorpos")
                        if any(m["name"] == PANEL and contains(m, pos) for m in monitors):
                            break
                    last_step = time.monotonic()
                    if timer.fade or read_level() != timer.expected:
                        timer.tick(last_step, away)
                        if timer.previous is None:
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
    restore()
    if "--restore" not in sys.argv:
        watch()
