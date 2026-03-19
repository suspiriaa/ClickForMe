from __future__ import annotations

from collections.abc import Callable

from .base import MouseClickEvent
from .generic_pynput import PynputMouseBackend


class WindowsMouseBackend:
    backend_name = "windows-generic"

    def __init__(self) -> None:
        self.fallback_backend = PynputMouseBackend()

    def start(self, on_click: Callable[[MouseClickEvent], None]) -> None:
        self.fallback_backend.start(on_click)

    def stop(self) -> None:
        self.fallback_backend.stop()
