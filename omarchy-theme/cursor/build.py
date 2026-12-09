"""Build the Glassy Bibata theme for Hyprcursor and XCursor."""

from array import array
from hashlib import file_digest
import os
from pathlib import Path
import re
from shutil import copyfileobj
from struct import unpack_from
import sys
from tarfile import open as open_tar
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile


BASE = "Bibata-Modern-Classic"
THEME = f"{BASE}-Glassy"
XCURSOR_IMAGE = 0xFFFD0002
STOPS = (
    (0.0, (73, 83, 95), 0.86),
    (0.43, (37, 44, 55), 0.80),
    (1.0, (19, 24, 31), 0.85),
)


def unpack_release(url, digest, destination):
    archive_path = destination / url.rsplit("/", 1)[-1]
    with urlopen(url, timeout=30) as response, archive_path.open("wb") as archive:
        copyfileobj(response, archive)
    with archive_path.open("rb") as archive:
        if file_digest(archive, "sha256").hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {archive_path.name}")
    with open_tar(archive_path) as archive:
        archive.extractall(destination, filter="data")


def tint_svg_archives(theme_dir):
    gradient = [
        '<defs><linearGradient id="bibata-glass" gradientUnits="userSpaceOnUse"'
        ' x1="0" x2="0" y1="0" y2="100%">'
    ]
    for offset, (red, green, blue), opacity in STOPS:
        color = f"#{red:02x}{green:02x}{blue:02x}"
        gradient.append(f'<stop offset="{offset}" stop-color="{color}" stop-opacity="{opacity}"/>')
    gradient.append("</linearGradient></defs>")
    gradient = "".join(gradient)

    for path in (theme_dir / "hyprcursors").glob("*.hlc"):
        staged = path.with_suffix(".tmp")
        with ZipFile(path) as original, ZipFile(staged, "w", compression=ZIP_DEFLATED) as output:
            for item in original.infolist():
                data = original.read(item)
                if item.filename.endswith(".svg"):
                    svg, replaced = re.subn(
                        r'\bfill="(?:#000000|black)"', 'fill="url(#bibata-glass)"', data.decode()
                    )
                    if replaced:
                        opening_tag_end = svg.index(">", svg.index("<svg")) + 1
                        svg = svg[:opening_tag_end] + gradient + svg[opening_tag_end:]
                    data = svg.encode()
                output.writestr(item, data, compress_type=ZIP_DEFLATED)
        staged.replace(path)


def tint_at_height(position):
    left, right = STOPS[:2] if position <= STOPS[1][0] else STOPS[1:]
    y0, rgb0, alpha0 = left
    y1, rgb1, alpha1 = right
    progress = (position - y0) / (y1 - y0)
    opacity = alpha0 + (alpha1 - alpha0) * progress
    rgb = tuple((start + (end - start) * progress) * opacity / 255 for start, end in zip(rgb0, rgb1))
    return rgb, opacity


def tint_bitmap(path):
    data = bytearray(path.read_bytes())
    magic, header_size, _, entries = unpack_from("<4sIII", data)
    if magic != b"Xcur":
        raise ValueError(f"Invalid XCursor file: {path}")

    for entry in range(entries):
        kind, _, position = unpack_from("<III", data, header_size + entry * 12)
        if kind != XCURSOR_IMAGE:
            continue

        chunk_header, _, _, _, width, height = unpack_from("<6I", data, position)
        first_pixel = position + chunk_header
        last_pixel = first_pixel + width * height * 4
        pixels = array("I")
        pixels.frombytes(data[first_pixel:last_pixel])
        if sys.byteorder != "little":
            pixels.byteswap()

        for y in range(height):
            (red, green, blue), opacity = tint_at_height((y + 0.5) / height)
            row_start = y * width
            for index in range(row_start, row_start + width):
                pixel = pixels[index]
                alpha, shade = pixel >> 24, pixel & 255
                # Premultiplied ARGB lets us tint the black contribution while
                # preserving white outlines, colored details, and antialiasing.
                if shade == alpha or pixel & 0xFFFFFF != shade * 0x010101:
                    continue
                black = alpha - shade
                pixels[index] = (
                    (shade + round(black * opacity)) << 24
                    | (shade + round(black * red)) << 16
                    | (shade + round(black * green)) << 8
                    | (shade + round(black * blue))
                )

        if sys.byteorder != "little":
            pixels.byteswap()
        data[first_pixel:last_pixel] = pixels.tobytes()

    path.write_bytes(data)


def main():
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    icons_dir = data_home / "icons"
    destination = icons_dir / THEME
    if destination.is_dir():
        print(f"Already installed at {destination}")
        return

    icons_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".bibata-build-", dir=icons_dir) as staging:
        stage = Path(staging)
        unpack_release(
            f"https://github.com/ful1e5/Bibata_Cursor/releases/download/v2.0.7/{BASE}.tar.xz",
            "7d3495864e5bbef02f5e77de760b2905903b63c71495a78ef6306d19a3b556d8",
            stage,
        )
        unpack_release(
            f"https://github.com/LOSEARDES77/Bibata-Cursor-hyprcursor/releases/download/v1.1/hypr_{BASE}.tar.gz",
            "eb64ccdf80ef6b4db5a5a3e904b2eb7c03975c265933477b2052b319eb704f6e",
            stage,
        )
        theme_dir = stage / BASE
        (stage / "hyprcursors").rename(theme_dir / "hyprcursors")
        tint_svg_archives(theme_dir)
        for path in (theme_dir / "cursors").iterdir():
            if not path.is_symlink():
                tint_bitmap(path)

        description = "Bibata Modern Classic with translucent charcoal shading"
        (theme_dir / "manifest.hl").write_text(
            f"name = {THEME}\ndescription = {description}\nversion = 1.0\ncursors_directory = hyprcursors\n"
        )
        (theme_dir / "index.theme").write_text(
            f"[Icon Theme]\nName={THEME}\nComment={description}\nInherits=hicolor\n"
        )
        (theme_dir / "cursor.theme").write_text(f"[Icon Theme]\nName={THEME}\nInherits={THEME}\n")
        theme_dir.rename(destination)
    print(f"Installed at {destination}")


if __name__ == "__main__":
    main()
