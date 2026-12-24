"""Helpers for monitor enumeration and coordinate adaptation.

Windows uses the Win32 API, macOS uses Quartz, and Linux uses X11 RandR via
python-xlib. When those fail, one screen sized by pyautogui is assumed, and as a
last resort ``DEFAULT_SCREEN_SIZE``. Nothing touches a platform API at import
time; call :func:`enable_dpi_awareness` once at startup.

Coordinates are in the units the input libraries use on each platform: physical
pixels on Windows (with DPI awareness on) and X11, points on macOS.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .models import MonitorInfo, RecordedAction

logger = logging.getLogger(__name__)

MONITORINFOF_PRIMARY = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
MAX_QUARTZ_DISPLAYS = 32
DEFAULT_SCREEN_SIZE = (1920, 1080)
DISPLAY_CACHE_SECONDS = 1.0

# Providers that already logged a failure; list_monitors runs on every click.
_warned: set[str] = set()


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", ctypes.c_ulong),
        ("szDevice", ctypes.c_wchar * 32),
    ]


@dataclass(frozen=True)
class _Display:
    device: str
    name: str
    left: int
    top: int
    width: int
    height: int
    is_primary: bool


# Last detection off Windows as (monotonic time, displays). Recording calls
# list_monitors and get_virtual_bounds for every click; on Linux each detection
# opens an X connection, so results are reused for DISPLAY_CACHE_SECONDS.
_display_cache: tuple[float, tuple[_Display, ...]] | None = None


def enable_dpi_awareness() -> None:
    """Make Win32 report physical pixels. Call before any window opens; no-op elsewhere."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception as exc:
        logger.warning("Could not enable DPI awareness (%s)", exc)


def get_screen_size() -> tuple[int, int]:
    """Return the primary screen size."""
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    primary = next(monitor for monitor in list_monitors() if monitor.is_primary)
    return primary.width, primary.height


def get_virtual_bounds() -> tuple[int, int, int, int]:
    """Return the virtual desktop bounds across all monitors: left, top, width, height."""
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        return (
            user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
        )
    monitors = list_monitors()
    left = min(monitor.left for monitor in monitors)
    top = min(monitor.top for monitor in monitors)
    right = max(monitor.left + monitor.width for monitor in monitors)
    bottom = max(monitor.top + monitor.height for monitor in monitors)
    return left, top, right - left, bottom - top


def list_monitors(primary_suffix: str = "Primary") -> list[MonitorInfo]:
    """Return monitor information for the current desktop environment, left to right."""
    if sys.platform == "win32":
        monitors = _windows_monitors(primary_suffix)
    else:
        monitors = _to_monitor_info(list(_cached_displays()), primary_suffix)
    monitors.sort(key=lambda monitor: (monitor.left, monitor.top))
    return monitors


def get_monitor_for_point(
    x: int, y: int, primary_suffix: str = "Primary"
) -> MonitorInfo | None:
    """Find the monitor containing the given point."""
    for monitor in list_monitors(primary_suffix=primary_suffix):
        if monitor.left <= x < monitor.left + monitor.width and monitor.top <= y < monitor.top + monitor.height:
            return monitor
    return None


def resolve_playback_target(
    action: RecordedAction, monitors: Iterable[MonitorInfo]
) -> tuple[int, int]:
    """Resolve a recorded action into concrete screen coordinates."""
    for monitor in monitors:
        if monitor.device == action.monitor_device:
            return (
                monitor.left + int(action.monitor_x_ratio * monitor.width),
                monitor.top + int(action.monitor_y_ratio * monitor.height),
            )

    virtual_left, virtual_top, virtual_width, virtual_height = get_virtual_bounds()
    return (
        virtual_left + int(action.virtual_x_ratio * virtual_width),
        virtual_top + int(action.virtual_y_ratio * virtual_height),
    )


# --- Windows -----------------------------------------------------------------------


def _windows_monitors(primary_suffix: str) -> list[MonitorInfo]:
    monitors: list[MonitorInfo] = []
    user32 = ctypes.windll.user32
    proc_type = ctypes.WINFUNCTYPE(
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.POINTER(RECT),
        ctypes.c_double,
    )

    def callback(handle, _hdc, _rect, _lparam):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        user32.GetMonitorInfoW(handle, ctypes.byref(info))
        width = info.rcMonitor.right - info.rcMonitor.left
        height = info.rcMonitor.bottom - info.rcMonitor.top
        label = info.szDevice
        if info.dwFlags & MONITORINFOF_PRIMARY:
            label = f"{label} / {primary_suffix}"
        monitors.append(
            MonitorInfo(
                device=info.szDevice,
                label=label,
                left=info.rcMonitor.left,
                top=info.rcMonitor.top,
                width=width,
                height=height,
                is_primary=bool(info.dwFlags & MONITORINFOF_PRIMARY),
            )
        )
        return 1

    user32.EnumDisplayMonitors(0, 0, proc_type(callback), 0)
    return monitors


# --- macOS and Linux ---------------------------------------------------------------


def _cached_displays() -> tuple[_Display, ...]:
    global _display_cache
    now = time.monotonic()
    cached = _display_cache
    if cached is not None and now - cached[0] < DISPLAY_CACHE_SECONDS:
        return cached[1]
    displays = tuple(_detect_displays())
    _display_cache = (now, displays)
    return displays


def _detect_displays() -> list[_Display]:
    providers: list[Callable[[], list[_Display]]] = (
        [_quartz_displays] if sys.platform == "darwin" else [_x11_displays]
    )
    for provider in providers + [_pyautogui_display]:
        try:
            displays = provider()
        except Exception as exc:  # missing library, no display server, API error
            _warn_once(provider.__name__, f"Could not list monitors with {provider.__name__} ({exc})")
            continue
        if displays:
            return displays
    width, height = DEFAULT_SCREEN_SIZE
    return [_Display("screen-0", "Screen", 0, 0, width, height, True)]


def _to_monitor_info(displays: list[_Display], primary_suffix: str) -> list[MonitorInfo]:
    if not any(display.is_primary for display in displays):
        leftmost = min(displays, key=lambda display: (display.left, display.top))
        displays = [
            _Display(d.device, d.name, d.left, d.top, d.width, d.height, d is leftmost) for d in displays
        ]
    return [
        MonitorInfo(
            device=display.device,
            label=f"{display.name} / {primary_suffix}" if display.is_primary else display.name,
            left=display.left,
            top=display.top,
            width=display.width,
            height=display.height,
            is_primary=display.is_primary,
        )
        for display in displays
    ]


def _quartz_displays() -> list[_Display]:
    # CGDirectDisplayIDs are usually stable per physical display but can change
    # after a reconnect; playback then falls back to virtual-desktop ratios.
    import Quartz

    error, display_ids, count = Quartz.CGGetActiveDisplayList(MAX_QUARTZ_DISPLAYS, None, None)
    if error:
        raise OSError(f"CGGetActiveDisplayList returned {error}")
    main_id = Quartz.CGMainDisplayID()
    displays = []
    for number, display_id in enumerate(display_ids[:count], start=1):
        bounds = Quartz.CGDisplayBounds(display_id)
        displays.append(
            _Display(
                device=f"display-{display_id}",
                name=f"Display {number}",
                left=int(bounds.origin.x),
                top=int(bounds.origin.y),
                width=int(bounds.size.width),
                height=int(bounds.size.height),
                is_primary=display_id == main_id,
            )
        )
    return displays


def _x11_displays() -> list[_Display]:
    from Xlib import display as xdisplay

    connection = xdisplay.Display()
    try:
        root = connection.screen().root
        if connection.has_extension("RANDR"):
            try:
                reply = root.xrandr_get_monitors(is_active=True)  # RandR 1.5
            except Exception as exc:
                _warn_once("xrandr_get_monitors", f"RandR monitor query failed ({exc}); using one screen")
            else:
                displays = [
                    _Display(
                        device=connection.get_atom_name(monitor.name),
                        name=connection.get_atom_name(monitor.name),
                        left=int(monitor.x),
                        top=int(monitor.y),
                        width=int(monitor.width_in_pixels),
                        height=int(monitor.height_in_pixels),
                        is_primary=bool(monitor.primary),
                    )
                    for monitor in reply.monitors
                ]
                if displays:
                    return displays
        geometry = root.get_geometry()
        return [_Display("screen-0", "Screen", 0, 0, int(geometry.width), int(geometry.height), True)]
    finally:
        connection.close()


def _pyautogui_display() -> list[_Display]:
    import pyautogui

    width, height = pyautogui.size()
    return [_Display("screen-0", "Screen", 0, 0, int(width), int(height), True)]


def _warn_once(key: str, message: str) -> None:
    if key not in _warned:
        _warned.add(key)
        logger.warning(message)
