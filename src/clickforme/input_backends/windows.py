"""Windows mouse input: pynput for every button, plus key presses for the input inspector.

pynput's Windows listener already reports the side buttons (WM_XBUTTONDOWN/UP)
as Button.x1/x2. An earlier extra WH_MOUSE_LL hook for them never installed on
64-bit Python (its untyped ctypes call truncated the module handle) and, if it
had, would have reported every side-button click twice; it is gone.
"""

from __future__ import annotations

from collections.abc import Callable

from pynput import keyboard

from .base import MouseClickEvent, MouseScrollEvent
from .generic_pynput import PynputMouseBackend


class WindowsMouseBackend:
    backend_name = "windows-pynput"

    def __init__(self) -> None:
        self.fallback_backend = PynputMouseBackend()
        self.keyboard_listener: keyboard.Listener | None = None

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_scroll: Callable[[MouseScrollEvent], None] | None = None,
        on_input: Callable[[str], None] | None = None,
    ) -> None:
        self.fallback_backend.start(on_click, on_scroll=on_scroll, on_input=on_input)
        if on_input is not None and self.keyboard_listener is None:
            self.keyboard_listener = keyboard.Listener(on_press=lambda key: on_input(_format_key_name(key)))
            self.keyboard_listener.start()

    def stop(self) -> None:
        self.fallback_backend.stop()
        if self.keyboard_listener is not None:
            self.keyboard_listener.stop()
            self.keyboard_listener = None


def _format_key_name(key: object) -> str:
    key_name = getattr(key, "name", None)
    if isinstance(key_name, str) and key_name:
        return f"key:{key_name}"
    key_char = getattr(key, "char", None)
    if isinstance(key_char, str) and key_char:
        return f"key:{key_char}"
    return f"key:{key}"
