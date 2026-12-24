from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import ctypes
import importlib
import types
from dataclasses import dataclass

import pytest

from clickforme import screen_utils
from clickforme.models import MonitorInfo, RecordedAction
from clickforme.screen_utils import resolve_playback_target


@pytest.fixture(autouse=True)
def fresh_warnings(monkeypatch):
    monkeypatch.setattr(screen_utils, "_warned", set())
    monkeypatch.setattr(screen_utils, "_display_cache", None)


def test_resolve_playback_target_prefers_matching_monitor() -> None:
    action = RecordedAction(
        index=1,
        recorded_x=0,
        recorded_y=0,
        click_button="left",
        delay=0.1,
        monitor_device="DISPLAY2",
        monitor_label="Display 2",
        monitor_x_ratio=0.25,
        monitor_y_ratio=0.5,
        virtual_x_ratio=0.8,
        virtual_y_ratio=0.8,
        click_count=1,
    )
    monitors = [
        MonitorInfo("DISPLAY1", "Display 1", 0, 0, 1920, 1080, True),
        MonitorInfo("DISPLAY2", "Display 2", 1920, 0, 2560, 1440, False),
    ]

    target = resolve_playback_target(action, monitors)
    assert target == (1920 + int(0.25 * 2560), int(0.5 * 1440))



# --- import safety -------------------------------------------------------------


class RecordingWindll:
    def __init__(self) -> None:
        self.touched: list[str] = []

    def __getattr__(self, name):
        self.touched.append(name)
        raise AttributeError(name)


def test_import_touches_no_platform_api(monkeypatch) -> None:
    windll = RecordingWindll()
    monkeypatch.setattr(ctypes, "windll", windll, raising=False)

    importlib.reload(screen_utils)

    assert windll.touched == []


def test_dpi_awareness_is_explicit_and_windows_only(monkeypatch) -> None:
    calls = []
    fake_windll = types.SimpleNamespace(user32=types.SimpleNamespace(SetProcessDPIAware=lambda: calls.append(1)))
    monkeypatch.setattr(ctypes, "windll", fake_windll, raising=False)

    monkeypatch.setattr(sys, "platform", "darwin")
    screen_utils.enable_dpi_awareness()
    monkeypatch.setattr(sys, "platform", "win32")
    screen_utils.enable_dpi_awareness()

    assert calls == [1]


# --- fakes for the platform APIs ---------------------------------------------------


@dataclass
class Point:
    x: float
    y: float


@dataclass
class Size:
    width: float
    height: float


@dataclass
class Rect:
    origin: Point
    size: Size


def fake_quartz(displays: dict[int, tuple[int, int, int, int]], main_id: int, error: int = 0) -> types.ModuleType:
    quartz = types.ModuleType("Quartz")
    quartz.CGGetActiveDisplayList = lambda max_count, ids, count: (error, tuple(displays), len(displays))
    quartz.CGMainDisplayID = lambda: main_id
    quartz.CGDisplayBounds = lambda display_id: Rect(Point(*displays[display_id][:2]), Size(*displays[display_id][2:]))
    return quartz


def fake_xlib(monkeypatch, monitors=None, *, randr=True, connect_error=None, screen=(1024, 768)) -> list:
    closed: list[bool] = []

    class Root:
        def xrandr_get_monitors(self, is_active=True):
            return types.SimpleNamespace(monitors=[types.SimpleNamespace(**m) for m in monitors or []])

        def get_geometry(self):
            return types.SimpleNamespace(width=screen[0], height=screen[1])

    class Display:
        def __init__(self, name=None):
            if connect_error:
                raise connect_error

        def screen(self):
            return types.SimpleNamespace(root=Root())

        def has_extension(self, name):
            return randr and name == "RANDR"

        def get_atom_name(self, atom):
            return atom

        def close(self):
            closed.append(True)

    display_module = types.ModuleType("Xlib.display")
    display_module.Display = Display
    xlib = types.ModuleType("Xlib")
    xlib.display = display_module
    monkeypatch.setitem(sys.modules, "Xlib", xlib)
    monkeypatch.setitem(sys.modules, "Xlib.display", display_module)
    return closed


def fake_pyautogui(monkeypatch, size=(1440, 900), error=None) -> None:
    module = types.ModuleType("pyautogui")

    def screen_size():
        if error:
            raise error
        return size

    module.size = screen_size
    monkeypatch.setitem(sys.modules, "pyautogui", module)


# --- macOS ---------------------------------------------------------------------------


def test_macos_lists_displays_with_primary_and_virtual_bounds(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    quartz = fake_quartz({7: (0, 0, 1512, 982), 9: (-1920, -98, 1920, 1080)}, main_id=7)
    monkeypatch.setitem(sys.modules, "Quartz", quartz)

    monitors = screen_utils.list_monitors(primary_suffix="Birincil")

    assert monitors == [
        MonitorInfo("display-9", "Display 2", -1920, -98, 1920, 1080, False),
        MonitorInfo("display-7", "Display 1 / Birincil", 0, 0, 1512, 982, True),
    ]
    assert screen_utils.get_virtual_bounds() == (-1920, -98, 3432, 1080)
    assert screen_utils.get_screen_size() == (1512, 982)
    assert screen_utils.get_monitor_for_point(-5, 10).device == "display-9"


def test_macos_quartz_error_falls_back_to_one_screen(monkeypatch, caplog) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "Quartz", fake_quartz({}, main_id=0, error=1001))
    fake_pyautogui(monkeypatch, size=(1440, 900))

    monitors = screen_utils.list_monitors()

    assert monitors == [MonitorInfo("screen-0", "Screen / Primary", 0, 0, 1440, 900, True)]
    assert "Quartz" in caplog.text or "monitor" in caplog.text.lower()


# --- Linux / X11 ---------------------------------------------------------------------


def test_linux_lists_randr_monitors_and_closes_connection(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    closed = fake_xlib(
        monkeypatch,
        [
            dict(name="HDMI-1", primary=0, x=1920, y=0, width_in_pixels=2560, height_in_pixels=1440),
            dict(name="eDP-1", primary=1, x=0, y=360, width_in_pixels=1920, height_in_pixels=1080),
        ],
    )

    monitors = screen_utils.list_monitors()

    assert monitors == [
        MonitorInfo("eDP-1", "eDP-1 / Primary", 0, 360, 1920, 1080, True),
        MonitorInfo("HDMI-1", "HDMI-1", 1920, 0, 2560, 1440, False),
    ]
    assert screen_utils.get_virtual_bounds() == (0, 0, 4480, 1440)
    assert closed and all(closed)


def test_linux_without_a_primary_marks_the_leftmost(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    fake_xlib(
        monkeypatch,
        [
            dict(name="B", primary=0, x=800, y=0, width_in_pixels=800, height_in_pixels=600),
            dict(name="A", primary=0, x=0, y=0, width_in_pixels=800, height_in_pixels=600),
        ],
    )

    assert [m.is_primary for m in screen_utils.list_monitors()] == [True, False]
    assert screen_utils.get_screen_size() == (800, 600)


def test_linux_without_randr_uses_root_window(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    fake_xlib(monkeypatch, randr=False, screen=(1280, 1024))

    assert screen_utils.list_monitors() == [MonitorInfo("screen-0", "Screen / Primary", 0, 0, 1280, 1024, True)]


def test_linux_without_x_server_falls_back_to_pyautogui(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    fake_xlib(monkeypatch, connect_error=OSError("Can't connect to display"))
    fake_pyautogui(monkeypatch, size=(800, 600))

    assert screen_utils.get_screen_size() == (800, 600)


def test_last_resort_is_a_default_screen(monkeypatch, caplog) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    fake_xlib(monkeypatch, connect_error=OSError("no display"))
    fake_pyautogui(monkeypatch, error=RuntimeError("no display either"))

    assert screen_utils.get_screen_size() == screen_utils.DEFAULT_SCREEN_SIZE
    assert "no display either" in caplog.text


def test_repeated_failures_warn_once(monkeypatch, caplog) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    fake_xlib(monkeypatch, connect_error=OSError("no display"))
    fake_pyautogui(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(screen_utils.time, "monotonic", lambda: now[0])
    attempts = []
    original = screen_utils._x11_displays
    monkeypatch.setattr(screen_utils, "_x11_displays", lambda: attempts.append(1) or original())

    for _ in range(3):
        now[0] += screen_utils.DISPLAY_CACHE_SECONDS + 1  # past the cache every time
        screen_utils.list_monitors()

    assert len(attempts) == 3
    assert caplog.text.count("no display") == 1


# --- Windows (real API) --------------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="needs the Win32 API")
def test_windows_reports_real_monitors() -> None:
    monitors = screen_utils.list_monitors()
    left, top, width, height = screen_utils.get_virtual_bounds()

    assert monitors and sum(m.is_primary for m in monitors) == 1
    for monitor in monitors:
        assert left <= monitor.left and monitor.left + monitor.width <= left + width
        assert top <= monitor.top and monitor.top + monitor.height <= top + height


# --- display cache (macOS and Linux) -------------------------------------------------


def test_displays_are_cached_briefly_off_windows(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    calls = []
    monkeypatch.setattr(
        screen_utils,
        "_x11_displays",
        lambda: calls.append(1) or [screen_utils._Display("A", "A", 0, 0, 800, 600, True)],
    )
    now = [100.0]
    monkeypatch.setattr(screen_utils.time, "monotonic", lambda: now[0])

    screen_utils.list_monitors()
    screen_utils.get_virtual_bounds()
    screen_utils.get_monitor_for_point(5, 5)
    assert len(calls) == 1

    now[0] += screen_utils.DISPLAY_CACHE_SECONDS + 0.01
    screen_utils.list_monitors()
    assert len(calls) == 2


def test_cached_monitors_still_use_the_requested_suffix(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(screen_utils, "_x11_displays", lambda: [screen_utils._Display("A", "A", 0, 0, 800, 600, True)])

    assert screen_utils.list_monitors("Primary")[0].label == "A / Primary"
    assert screen_utils.list_monitors("Birincil")[0].label == "A / Birincil"
