"""Copy the Glassy Black window opacity into Omarchy's numeric shell settings."""
from pathlib import Path
import re
import tomllib

theme = Path(__file__).resolve().parent / "glassy-black"
lua = (theme / "hyprland.lua").read_text()
match = re.search(r"^local glass_opacity = (\d\.\d{2})$", lua, re.M)
if not match or not 0 < float(match[1]) <= 1:
    raise SystemExit("Set glass_opacity to a value from 0.01 to 1.00 in hyprland.lua")

for surface in ("menu", "notifications", "osd", "popups", "tooltip"):
    path = theme / f"shell.{surface}.toml"
    original = path.read_text()
    updated = re.sub(r"^background-alpha = [\d.]+$", f"background-alpha = {match[1]}",
                     original, flags=re.M)
    if tomllib.loads(updated)[surface]["background-alpha"] != float(match[1]):
        raise SystemExit(f"Could not set background-alpha in {path}")
    if updated != original:
        path.write_text(updated)
