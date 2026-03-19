"""Mouse input backends for platform-specific event capture."""

from .base import MouseClickEvent, MouseInputBackend, MouseScrollEvent
from .factory import create_mouse_input_backend
from .generic_pynput import PynputMouseBackend
from .linux import LinuxMouseBackend
from .macos import MacOSMouseBackend
from .windows import WindowsMouseBackend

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
