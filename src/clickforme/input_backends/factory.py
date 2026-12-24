from __future__ import annotations

import platform

from .base import MouseInputBackend
from .generic_pynput import PynputMouseBackend


def create_mouse_input_backend() -> MouseInputBackend:
    # Imported per platform: the Windows backend cannot even be imported elsewhere.
    system_name = platform.system().lower()
    if system_name == "windows":
        from .windows import WindowsMouseBackend

        return WindowsMouseBackend()
    if system_name == "darwin":
        from .macos import MacOSMouseBackend

        return MacOSMouseBackend()
    if system_name == "linux":
        from .linux import LinuxMouseBackend

        return LinuxMouseBackend()
    return PynputMouseBackend()
