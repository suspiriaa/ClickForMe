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


class MouseInputBackend(Protocol):
    backend_name: str

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_input: Callable[[str], None] | None = None,
    ) -> None:
        ...

    def stop(self) -> None:
        ...
