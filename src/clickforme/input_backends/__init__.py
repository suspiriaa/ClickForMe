"""Mouse input backends for platform-specific event capture."""

from .base import MouseClickEvent, MouseInputBackend
from .factory import create_mouse_input_backend

__all__ = [
    "MouseClickEvent",
    "MouseInputBackend",
    "create_mouse_input_backend",
]
