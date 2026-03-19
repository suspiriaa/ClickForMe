from __future__ import annotations

from collections.abc import Callable

from pynput import mouse

from ..mouse_buttons import normalize_mouse_button
from .base import MouseClickEvent, MouseScrollEvent


class PynputMouseBackend:
    backend_name = "generic-pynput"

    def __init__(self) -> None:
        self.listener: mouse.Listener | None = None

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_scroll: Callable[[MouseScrollEvent], None] | None = None,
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
            ),
            on_scroll=lambda x, y, dx, dy: _handle_mouse_scroll(on_scroll, on_input, x, y, dx, dy),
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


def _handle_mouse_scroll(
    on_scroll: Callable[[MouseScrollEvent], None] | None,
    on_input: Callable[[str], None] | None,
    x: int,
    y: int,
    dx: int,
    dy: int,
) -> None:
    if on_scroll is None:
        return
    raw_direction = f"scroll:{'up' if dy > 0 else 'down' if dy < 0 else 'none'}"
    if on_input is not None:
        on_input(raw_direction)
    on_scroll(
        MouseScrollEvent(
            x=x,
            y=y,
            dx=int(dx),
            dy=int(dy),
            raw_direction=raw_direction,
        )
    )
