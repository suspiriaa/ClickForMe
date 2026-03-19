from __future__ import annotations

from collections.abc import Callable

from .base import MouseClickEvent
from .generic_pynput import PynputMouseBackend


class MacOSMouseBackend:
    backend_name = "macos-generic"

    def __init__(self) -> None:
        self.fallback_backend = PynputMouseBackend()

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_input: Callable[[str], None] | None = None,
    ) -> None:
        self.fallback_backend.start(on_click, on_input=on_input)

    def stop(self) -> None:
        self.fallback_backend.stop()
