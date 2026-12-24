"""App-wide constants and resource path helpers.

Resolves bundled files (logos, icons) both from the source tree and from a
frozen PyInstaller build, where data files live under ``sys._MEIPASS``.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPOSITORY_URL = "https://github.com/suspiriaa/ClickForMe"
PATREON_URL = "https://www.patreon.com/cw/Tonuce"
KREOSUS_URL = "https://kreosus.com/tonuce"
BUY_ME_A_COFFEE_URL = ""

HERO_BG = "#242934"
HERO_BADGE_BG = "#313847"

SOURCE_ROOT = Path(__file__).resolve().parents[2]


def is_frozen() -> bool:
    """Return True when running from a bundled executable."""
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Return the directory that holds bundled data files."""
    if is_frozen():
        bundle_dir = getattr(sys, "_MEIPASS", None)
        return Path(bundle_dir) if bundle_dir else Path(sys.executable).resolve().parent
    return SOURCE_ROOT


def app_dir() -> Path:
    """Return the folder the user launched the app from.

    Frozen builds use the executable's folder (not ``_MEIPASS``, which is the
    ``_internal`` or temp extraction folder), or on macOS the folder holding the
    ``.app`` bundle; the source tree uses the repo root.
    """
    if is_frozen():
        exe_dir = Path(sys.executable).resolve().parent
        # macOS: .../ClickForMe.app/Contents/MacOS/ClickForMe -> the folder holding the .app,
        # so portable files never land inside (and break) the signed bundle.
        if sys.platform == "darwin" and exe_dir.name == "MacOS" and exe_dir.parent.parent.suffix == ".app":
            return exe_dir.parent.parent.parent
        return exe_dir
    return SOURCE_ROOT


def resource_path(*parts: str) -> Path:
    """Build an absolute path to a bundled resource."""
    return resource_root().joinpath(*parts)


APP_LOGO_PATH = resource_path("logos", "app-logo.png")
HEADER_LOGO_PATH = resource_path("logos", "app-logo-header.png")
