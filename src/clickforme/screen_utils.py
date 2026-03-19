"""Helpers for monitor enumeration and coordinate adaptation."""

from __future__ import annotations

import ctypes
from collections.abc import Iterable

from .models import MonitorInfo, RecordedAction


try:
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass


MONITORINFOF_PRIMARY = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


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


def get_screen_size() -> tuple[int, int]:
    """Return the primary screen size."""
    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def get_virtual_bounds() -> tuple[int, int, int, int]:
    """Return the virtual desktop bounds across all monitors."""
    user32 = ctypes.windll.user32
    return (
        user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
    )


def list_monitors(primary_suffix: str = "Primary") -> list[MonitorInfo]:
    """Return monitor information for the current desktop environment."""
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
