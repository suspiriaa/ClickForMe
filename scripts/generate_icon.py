"""Regenerate the app icons from logos/app-logo.png.

Writes logos/app-logo.ico (Windows) and logos/app-logo.icns (macOS). Both are
committed, so builds do not need this script or Pillow. Run it only after the
PNG logo changes:

    python -m pip install pillow
    python scripts/generate_icon.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PNG = ROOT / "logos" / "app-logo.png"
TARGET_ICO = ROOT / "logos" / "app-logo.ico"
TARGET_ICNS = ROOT / "logos" / "app-logo.icns"
# Sizes Windows picks from for taskbar, title bar, Explorer and Alt+Tab at 100-200% scaling.
ICON_SIZES = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)]


def main() -> int:
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is required: python -m pip install pillow", file=sys.stderr)
        return 1
    if not SOURCE_PNG.is_file():
        print(f"Missing source image: {SOURCE_PNG}", file=sys.stderr)
        return 1

    with Image.open(SOURCE_PNG) as image:
        rgba = image.convert("RGBA")
        rgba.save(TARGET_ICO, format="ICO", sizes=ICON_SIZES)
        # Pillow fills the ICNS sizes macOS expects (16 to 1024 px) from this image;
        # sizes above the source's 256 px are upscaled.
        rgba.save(TARGET_ICNS, format="ICNS")
    for target in (TARGET_ICO, TARGET_ICNS):
        print(f"Wrote {target.relative_to(ROOT)} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
