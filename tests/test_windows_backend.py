from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

if sys.platform != "win32":
    pytest.skip("the Windows backend needs Win32 ctypes", allow_module_level=True)

from clickforme.input_backends.windows import (
    MSLLHOOKSTRUCT,
    POINT,
    WM_XBUTTONDOWN,
    WM_XBUTTONUP,
    XBUTTON1,
    XBUTTON2,
    _event_from_windows_message,
)


def test_windows_backend_maps_xbutton_down() -> None:
    hook_struct = MSLLHOOKSTRUCT(pt=POINT(640, 360), mouseData=(XBUTTON2 << 16), flags=0, time=0, dwExtraInfo=None)
    event = _event_from_windows_message(WM_XBUTTONDOWN, hook_struct)
    assert event is not None
    assert event.button_name == "x2"
    assert event.raw_button == "win32:x2"
    assert event.pressed is True


def test_windows_backend_maps_xbutton_up() -> None:
    hook_struct = MSLLHOOKSTRUCT(pt=POINT(128, 96), mouseData=(XBUTTON1 << 16), flags=0, time=0, dwExtraInfo=None)
    event = _event_from_windows_message(WM_XBUTTONUP, hook_struct)
    assert event is not None
    assert event.button_name == "x1"
    assert event.pressed is False


def run() -> None:
    test_windows_backend_maps_xbutton_down()
    test_windows_backend_maps_xbutton_up()


if __name__ == "__main__":
    run()
