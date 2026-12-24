import ctypes
import sys
import types

import pytest

from clickforme.input_backends import xbuttons


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    recorded: list[float] = []
    monkeypatch.setattr(xbuttons.time, "sleep", recorded.append)
    return recorded


def test_windows_sends_mouse_event_down_up_per_click(monkeypatch, sleeps) -> None:
    calls: list[tuple] = []
    fake_windll = types.SimpleNamespace(user32=types.SimpleNamespace(mouse_event=lambda *args: calls.append(args)))
    monkeypatch.setattr(ctypes, "windll", fake_windll, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")

    xbuttons.send_xbutton_click(2, click_count=2)

    down, up = (xbuttons.MOUSEEVENTF_XDOWN, 0, 0, xbuttons.XBUTTON2, 0), (xbuttons.MOUSEEVENTF_XUP, 0, 0, xbuttons.XBUTTON2, 0)
    assert calls == [down, up, down, up]
    assert sleeps == [xbuttons.CLICK_INTERVAL_SECONDS]


def test_linux_clicks_x11_buttons_8_and_9(monkeypatch, sleeps) -> None:
    clicked: list[str] = []

    class Controller:
        def click(self, button, count=1):
            clicked.append(button)

    fake_mouse = types.ModuleType("pynput.mouse")
    fake_mouse.Button = types.SimpleNamespace(button8="button8", button9="button9")
    fake_mouse.Controller = Controller
    monkeypatch.setitem(sys.modules, "pynput.mouse", fake_mouse)
    monkeypatch.setattr(sys, "platform", "linux")

    xbuttons.send_xbutton_click(1)
    xbuttons.send_xbutton_click(2, click_count=3)

    assert clicked == ["button8", "button9", "button9", "button9"]
    assert sleeps == [xbuttons.CLICK_INTERVAL_SECONDS] * 2


def test_macos_posts_other_mouse_down_and_up_at_cursor(monkeypatch, sleeps) -> None:
    posted: list[tuple] = []
    quartz = types.ModuleType("Quartz")
    quartz.kCGEventOtherMouseDown, quartz.kCGEventOtherMouseUp, quartz.kCGHIDEventTap = "down", "up", "tap"
    quartz.CGEventCreate = lambda source: "current"
    quartz.CGEventGetLocation = lambda event: (100.0, 200.0)
    quartz.CGEventCreateMouseEvent = lambda source, kind, point, button: (kind, point, button)
    quartz.CGEventPost = lambda tap, event: posted.append((tap, event))
    monkeypatch.setitem(sys.modules, "Quartz", quartz)
    monkeypatch.setattr(sys, "platform", "darwin")

    xbuttons.send_xbutton_click(1)

    assert posted == [("tap", ("down", (100.0, 200.0), 3)), ("tap", ("up", (100.0, 200.0), 3))]


@pytest.mark.parametrize("button_number", [0, 3, -1])
def test_rejects_unknown_side_buttons(button_number: int) -> None:
    with pytest.raises(ValueError):
        xbuttons.send_xbutton_click(button_number)
