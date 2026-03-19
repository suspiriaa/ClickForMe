"""Mouse recording service for ClickForMe."""

from __future__ import annotations

import time
from collections.abc import Callable

from pynput import mouse

from .models import MonitorInfo, RecordedAction
from .mouse_buttons import normalize_mouse_button
from .screen_utils import get_monitor_for_point, get_virtual_bounds


class Recorder:
    """Capture click actions and publish them to the UI or controller layer."""

    def __init__(
        self,
        on_action: Callable[[RecordedAction], None],
        *,
        monitor_unknown_label: str = "Unknown",
        primary_suffix: str = "Primary",
    ) -> None:
        self.on_action = on_action
        self.monitor_unknown_label = monitor_unknown_label
        self.primary_suffix = primary_suffix
        self.last_action_time = 0.0
        self.listener: mouse.Listener | None = None
        self.recording = False

    def start(self) -> None:
        """Start listening for mouse button presses."""
        if self.recording:
            return
        self.recording = True
        self.last_action_time = time.perf_counter()
        self.listener = mouse.Listener(on_click=self._on_mouse_click)
        self.listener.start()

    def stop(self) -> None:
        """Stop and dispose recorder resources."""
        self.recording = False
        if self.listener is not None:
            self.listener.stop()
            self.listener = None

    def _on_mouse_click(self, x: int, y: int, button, pressed: bool) -> None:
        if not self.recording or not pressed:
            return

        now = time.perf_counter()
        delay = max(0.05, now - self.last_action_time)
        self.last_action_time = now
        click_button = normalize_mouse_button(button)

        monitor = get_monitor_for_point(x, y, primary_suffix=self.primary_suffix)
        virtual_left, virtual_top, virtual_width, virtual_height = get_virtual_bounds()
        if monitor is None:
            monitor = MonitorInfo(
                device="unknown",
                label=self.monitor_unknown_label,
                left=virtual_left,
                top=virtual_top,
                width=max(virtual_width, 1),
                height=max(virtual_height, 1),
                is_primary=True,
            )

        self.on_action(
            RecordedAction(
                index=0,
                recorded_x=x,
                recorded_y=y,
                click_button=click_button,
                delay=delay,
                monitor_device=monitor.device,
                monitor_label=monitor.label,
                monitor_x_ratio=(x - monitor.left) / max(monitor.width, 1),
                monitor_y_ratio=(y - monitor.top) / max(monitor.height, 1),
                virtual_x_ratio=(x - virtual_left) / max(virtual_width, 1),
                virtual_y_ratio=(y - virtual_top) / max(virtual_height, 1),
            )
        )
