"""Send mouse side-button clicks (X1/X2, often "back" and "forward").

pyautogui only knows left, middle and right, so each platform gets its own way:
Win32 ``mouse_event`` on Windows, X11 buttons 8 and 9 through pynput on Linux,
and Quartz "other" mouse buttons 3 and 4 on macOS. Platform modules are imported
on first use only.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable

MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002
CLICK_INTERVAL_SECONDS = 0.12
QUARTZ_SIDE_BUTTONS = {1: 3, 2: 4}


def send_xbutton_click(button_number: int, click_count: int = 1) -> None:
    """Click side button 1 (X1) or 2 (X2) ``click_count`` times at the cursor."""
    if button_number not in (1, 2):
        raise ValueError(f"Unknown side button: {button_number}")
    press = _sender_for_platform()
    for click_index in range(max(1, click_count)):
        press(button_number)
        if click_index + 1 < click_count:
            time.sleep(CLICK_INTERVAL_SECONDS)


def _sender_for_platform() -> Callable[[int], None]:
    if sys.platform == "win32":
        return _press_windows
    if sys.platform == "darwin":
        return _press_quartz
    return _press_x11


def _press_windows(button_number: int) -> None:
    import ctypes

    x_button = XBUTTON1 if button_number == 1 else XBUTTON2
    ctypes.windll.user32.mouse_event(MOUSEEVENTF_XDOWN, 0, 0, x_button, 0)
    ctypes.windll.user32.mouse_event(MOUSEEVENTF_XUP, 0, 0, x_button, 0)


def _press_x11(button_number: int) -> None:
    from pynput.mouse import Button, Controller

    Controller().click(Button.button8 if button_number == 1 else Button.button9)


def _press_quartz(button_number: int) -> None:
    import Quartz

    position = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    button = QUARTZ_SIDE_BUTTONS[button_number]
    for event_type in (Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp):
        event = Quartz.CGEventCreateMouseEvent(None, event_type, position, button)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
