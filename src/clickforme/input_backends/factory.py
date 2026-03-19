from __future__ import annotations

import platform

from .base import MouseInputBackend
from .generic_pynput import PynputMouseBackend


def create_mouse_input_backend() -> MouseInputBackend:
    system_name = platform.system().lower()
    if system_name in {"windows", "darwin", "linux"}:
        return PynputMouseBackend()
    return PynputMouseBackend()
