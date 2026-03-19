from __future__ import annotations

from collections.abc import Callable

from pynput import keyboard

from .base import MouseClickEvent
from .generic_pynput import PynputMouseBackend


class WindowsMouseBackend:
    backend_name = "windows-generic"

    def __init__(self) -> None:
        self.fallback_backend = PynputMouseBackend()
        self.keyboard_listener: keyboard.Listener | None = None

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_input: Callable[[str], None] | None = None,
    ) -> None:
        self.fallback_backend.start(on_click, on_input=on_input)
        if on_input is None or self.keyboard_listener is not None:
            return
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
