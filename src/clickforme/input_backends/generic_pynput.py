from __future__ import annotations

from collections.abc import Callable

from pynput import mouse

from ..mouse_buttons import normalize_mouse_button
from .base import MouseClickEvent


class PynputMouseBackend:
    backend_name = "generic-pynput"

    def __init__(self) -> None:
        self.listener: mouse.Listener | None = None

    def start(self, on_click: Callable[[MouseClickEvent], None]) -> None:
        if self.listener is not None:
            return
        self.listener = mouse.Listener(
            on_click=lambda x, y, button, pressed: on_click(
                MouseClickEvent(
                    x=x,
                    y=y,
                    button_name=normalize_mouse_button(button),
                    raw_button=str(button),
                    pressed=pressed,
                )
            )
        )
        self.listener.start()

    def stop(self) -> None:
        if self.listener is not None:
            self.listener.stop()
            self.listener = None
