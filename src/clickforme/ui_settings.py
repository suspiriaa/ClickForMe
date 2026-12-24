"""Pure helpers that move user settings between ``AppSettings`` and the window."""

from __future__ import annotations

import math
import re
from dataclasses import replace

from .i18n import LANGUAGE_OPTIONS
from .settings import RANDOM_OFFSET_MAX, RANDOM_OFFSET_MIN, AppSettings

DEFAULT_LANGUAGE_OPTION = "TR"
# A restored window must keep at least this much of itself on a monitor, or its position is dropped.
VISIBLE_MARGIN = 100
# Windows reports a few negative pixels for windows snapped to the screen edge.
EDGE_SLACK = 50

_GEOMETRY_RE = re.compile(r"^(\d+)x(\d+)(?:([+-])(-?\d+)([+-])(-?\d+))?$")


def language_option_for(language: str) -> str:
    """Return the combobox label (``"EN"``) for a language code (``"en"``)."""
    for label, code in LANGUAGE_OPTIONS.items():
        if code == language:
            return label
    return DEFAULT_LANGUAGE_OPTION


def parse_random_offset(text: str) -> float:
    """Parse the random offset box; accepts a decimal comma. Raises ``ValueError`` if invalid."""
    value = float(text.strip().replace(",", "."))
    if not math.isfinite(value) or not RANDOM_OFFSET_MIN <= value <= RANDOM_OFFSET_MAX:
        raise ValueError(f"Random offset must be between {RANDOM_OFFSET_MIN} and {RANDOM_OFFSET_MAX}.")
    return value


def format_random_offset(value: float) -> str:
    return str(float(value))


def restore_geometry(
    saved: str,
    virtual_bounds: tuple[int, int, int, int],
    *,
    min_size: tuple[int, int],
    default: str,
) -> str:
    """Return a Tk geometry for the saved window size and position.

    The size is kept between ``min_size`` and the desktop size. The position is dropped (letting the OS
    place the window) when it would leave the window off every monitor, for
    example after a monitor was unplugged. ``virtual_bounds`` is
    ``(left, top, width, height)`` of the whole desktop.
    """
    match = _GEOMETRY_RE.fullmatch(saved)
    if match is None:
        return default
    left, top, desktop_width, desktop_height = virtual_bounds
    # No larger than the desktop (a window saved on a bigger monitor), no smaller than the minimum.
    width = max(min(int(match[1]), desktop_width), min_size[0])
    height = max(min(int(match[2]), desktop_height), min_size[1])
    size = f"{width}x{height}"
    if match[3] is None or match[3] == "-" or match[5] == "-":
        return size
    x, y = int(match[4]), int(match[6])
    on_screen = (
        left - width + VISIBLE_MARGIN <= x <= left + desktop_width - VISIBLE_MARGIN
        and top - EDGE_SLACK <= y <= top + desktop_height - VISIBLE_MARGIN
    )
    return f"{size}+{x}+{y}" if on_screen else size


def settings_from_ui(
    current: AppSettings,
    *,
    language: str,
    human_enabled: bool,
    loop_enabled: bool,
    random_offset_text: str,
    minimize_to_tray: bool,
    window_geometry: str | None,
) -> AppSettings:
    """Return ``current`` updated from the window.

    Fields the window does not edit (onboarding) are kept. An invalid
    offset keeps the last saved one; ``window_geometry=None`` keeps the saved geometry.
    """
    try:
        random_offset = parse_random_offset(random_offset_text)
    except ValueError:
        random_offset = current.random_offset
    return replace(
        current,
        language=language,
        human_enabled=human_enabled,
        loop_enabled=loop_enabled,
        random_offset=random_offset,
        minimize_to_tray=minimize_to_tray,
        window_geometry=current.window_geometry if window_geometry is None else window_geometry,
    )
