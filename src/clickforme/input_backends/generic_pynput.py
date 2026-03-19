from __future__ import annotations

from collections.abc import Callable

from pynput import mouse

from ..mouse_buttons import normalize_mouse_button
from .base import MouseClickEvent


class PynputMouseBackend:
    backend_name = "generic-pynput"

    def __init__(self) -> None:
        self.listener: mouse.Listener | None = None

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_input: Callable[[str], None] | None = None,
    ) -> None:
        if self.listener is not None:
            return
        self.listener = mouse.Listener(
            on_click=lambda x, y, button, pressed: _handle_mouse_click(
                on_click,
                on_input,
                x,
                y,
                button,
                pressed,
            )
        )
        self.listener.start()

    def stop(self) -> None:
        if self.listener is not None:
            self.listener.stop()
            self.listener = None


def _handle_mouse_click(
    on_click: Callable[[MouseClickEvent], None],
    on_input: Callable[[str], None] | None,
    x: int,
    y: int,
    button: object,
    pressed: bool,
) -> None:
    raw_button = str(button)
    if on_input is not None and pressed:
        on_input(raw_button)
    on_click(
        MouseClickEvent(
            x=x,
            y=y,
            button_name=normalize_mouse_button(button),
            raw_button=raw_button,
            pressed=pressed,
        )
    )
