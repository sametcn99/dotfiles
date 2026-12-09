"""Install the original Bibata Modern Classic theme for Hyprcursor and XCursor."""

from hashlib import file_digest
import os
from pathlib import Path
from shutil import copyfileobj
from tarfile import open as open_tar
from tempfile import TemporaryDirectory
from urllib.request import urlopen


THEME = "Bibata-Modern-Classic"
THEME_FILES = ("cursors", "cursor.theme", "index.theme", "hyprcursors", "manifest.hl")


def unpack_release(url, digest, destination):
    archive_path = destination / url.rsplit("/", 1)[-1]
    with urlopen(url, timeout=30) as response, archive_path.open("wb") as archive:
        copyfileobj(response, archive)
    with archive_path.open("rb") as archive:
        if file_digest(archive, "sha256").hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {archive_path.name}")
    with open_tar(archive_path) as archive:
        archive.extractall(destination, filter="data")


def main():
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    icons_dir = data_home / "icons"
    destination = icons_dir / THEME
    if all((destination / name).exists() for name in THEME_FILES):
        print(f"Already installed at {destination}")
        return

    icons_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".bibata-install-", dir=icons_dir) as staging:
        stage = Path(staging)
        unpack_release(
            f"https://github.com/ful1e5/Bibata_Cursor/releases/download/v2.0.7/{THEME}.tar.xz",
            "7d3495864e5bbef02f5e77de760b2905903b63c71495a78ef6306d19a3b556d8",
            stage,
        )
        unpack_release(
            f"https://github.com/LOSEARDES77/Bibata-Cursor-hyprcursor/releases/download/v1.1/hypr_{THEME}.tar.gz",
            "eb64ccdf80ef6b4db5a5a3e904b2eb7c03975c265933477b2052b319eb704f6e",
            stage,
        )

        theme_dir = stage / THEME
        for name in ("hyprcursors", "manifest.hl"):
            (stage / name).rename(theme_dir / name)

        if destination.exists():
            for name in THEME_FILES:
                if not (destination / name).exists():
                    (theme_dir / name).rename(destination / name)
        else:
            theme_dir.rename(destination)

    print(f"Installed at {destination}")


if __name__ == "__main__":
    main()
