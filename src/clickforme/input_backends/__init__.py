"""Mouse input backends for platform-specific event capture.

Platform backends load lazily, so only the current platform's backend (and
the pynput backend it loads) is imported.
"""

from __future__ import annotations

import importlib
from typing import Any

from .base import MouseClickEvent, MouseInputBackend, MouseScrollEvent
from .factory import create_mouse_input_backend
from .generic_pynput import PynputMouseBackend

_LAZY_BACKENDS = {
    "WindowsMouseBackend": ".windows",
    "MacOSMouseBackend": ".macos",
    "LinuxMouseBackend": ".linux",
}

__all__ = [
    "MouseClickEvent",
    "MouseScrollEvent",
    "MouseInputBackend",
    "create_mouse_input_backend",
    "PynputMouseBackend",
    "WindowsMouseBackend",
    "MacOSMouseBackend",
    "LinuxMouseBackend",
]


def __getattr__(name: str) -> Any:
    module_name = _LAZY_BACKENDS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(module_name, __name__), name)
