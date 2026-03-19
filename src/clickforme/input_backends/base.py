from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class MouseClickEvent:
    x: int
    y: int
    button_name: str
    raw_button: str
    pressed: bool


@dataclass(frozen=True)
class MouseScrollEvent:
    x: int
    y: int
    dx: int
    dy: int
    raw_direction: str


class MouseInputBackend(Protocol):
    backend_name: str

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_scroll: Callable[[MouseScrollEvent], None] | None = None,
        on_input: Callable[[str], None] | None = None,
    ) -> None:
        ...

    def stop(self) -> None:
        ...
