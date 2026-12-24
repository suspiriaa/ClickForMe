"""Pure per-platform UI choices: mouse wheel scrolling and font families.

Windows behaviour is the reference and stays exactly as it was: wheel deltas
come in steps of 120 and the UI uses Segoe UI with its Semibold face.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

WINDOWS_WHEEL_STEP = 120
LINUX_SCROLL_UP_BUTTON = 4
LINUX_SCROLL_DOWN_BUTTON = 5
DEFAULT_FONT_FAMILY = "TkDefaultFont"

# (regular family, semibold family or None to use the bold weight), in order of preference.
_FONT_CANDIDATES: dict[str, tuple[tuple[str, str | None], ...]] = {
    "win32": (("Segoe UI", "Segoe UI Semibold"),),
    "darwin": (("SF Pro Text", None), ("Helvetica Neue", None), ("Helvetica", None)),
    "linux": (("Noto Sans", None), ("DejaVu Sans", None), ("Liberation Sans", None)),
}


def _platform_family(platform: str) -> str:
    return "linux" if platform.startswith("linux") else platform


def wheel_scroll_units(platform: str, *, delta: int, button: int | None) -> int:
    """Return how many units to scroll for one wheel event (negative scrolls up)."""
    if button == LINUX_SCROLL_UP_BUTTON:
        return -1
    if button == LINUX_SCROLL_DOWN_BUTTON:
        return 1
    if platform == "darwin":
        return -delta
    return int(-1 * (delta / WINDOWS_WHEEL_STEP))


def extra_wheel_events(platform: str) -> tuple[str, ...]:
    """Events besides ``<MouseWheel>`` that mean "wheel turned" on ``platform``.

    X11 reports the wheel as buttons 4 and 5. On Windows those are the side
    mouse buttons, so they are never bound there.
    """
    if _platform_family(platform) == "linux":
        return ("<Button-4>", "<Button-5>")
    return ()


@dataclass(frozen=True)
class FontChoice:
    regular: str
    semibold: str | None = None

    def regular_font(self, size: int) -> tuple[str, int]:
        return (self.regular, size)

    def bold_font(self, size: int) -> tuple[str, int] | tuple[str, int, str]:
        if self.semibold is not None:
            return (self.semibold, size)
        return (self.regular, size, "bold")


WINDOWS_FONTS = FontChoice("Segoe UI", "Segoe UI Semibold")


def choose_fonts(available: Collection[str], platform: str) -> FontChoice:
    """Pick the first installed family for ``platform``; fall back to Tk's default font."""
    for regular, semibold in _FONT_CANDIDATES.get(_platform_family(platform), ()):
        if regular in available:
            return FontChoice(regular, semibold if semibold in available else None)
    return FontChoice(DEFAULT_FONT_FAMILY)
