from __future__ import annotations

import platform

from .base import MouseInputBackend
from .generic_pynput import PynputMouseBackend
from .linux import LinuxMouseBackend
from .macos import MacOSMouseBackend
from .windows import WindowsMouseBackend


def create_mouse_input_backend() -> MouseInputBackend:
    system_name = platform.system().lower()
    if system_name == "windows":
        return WindowsMouseBackend()
    if system_name == "darwin":
        return MacOSMouseBackend()
    if system_name == "linux":
        return LinuxMouseBackend()
    return PynputMouseBackend()
