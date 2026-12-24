"""Regenerate logos/app-logo.ico from logos/app-logo.png.

The .ico is committed, so builds do not need this script or Pillow. Run it
only after the PNG logo changes:

    python -m pip install pillow
    python scripts/generate_icon.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PNG = ROOT / "logos" / "app-logo.png"
TARGET_ICO = ROOT / "logos" / "app-logo.ico"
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
        image.convert("RGBA").save(TARGET_ICO, format="ICO", sizes=ICON_SIZES)
    print(f"Wrote {TARGET_ICO.relative_to(ROOT)} ({TARGET_ICO.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
