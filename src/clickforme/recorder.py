"""Mouse recording service for ClickForMe."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from pynput import mouse

from .models import MonitorInfo, RecordedAction
from .mouse_buttons import normalize_mouse_button
from .screen_utils import get_monitor_for_point, get_virtual_bounds


class Recorder:
    """Capture click actions and publish them to the UI or controller layer."""

    DOUBLE_CLICK_INTERVAL = 0.35
    DOUBLE_CLICK_DISTANCE = 6

    def __init__(
        self,
        on_action: Callable[[RecordedAction], None],
        *,
        on_input: Callable[[str], None] | None = None,
        monitor_unknown_label: str = "Unknown",
        primary_suffix: str = "Primary",
    ) -> None:
        self.on_action = on_action
        self.on_input = on_input
        self.monitor_unknown_label = monitor_unknown_label
        self.primary_suffix = primary_suffix
        self.last_action_time = 0.0
        self.listener: mouse.Listener | None = None
        self.recording = False
        self.pending_action: RecordedAction | None = None
        self.pending_action_end_time = 0.0
        self.pending_timer: threading.Timer | None = None
        self.lock = threading.Lock()

    def start(self) -> None:
        """Start listening for mouse button presses."""
        if self.recording:
            return
        self.recording = True
        self.last_action_time = time.perf_counter()
        self.pending_action = None
        self.pending_action_end_time = 0.0
        self.listener = mouse.Listener(on_click=self._on_mouse_click)
        self.listener.start()

    def stop(self) -> None:
        """Stop and dispose recorder resources."""
        self.recording = False
        self._flush_pending_action()
        if self.listener is not None:
            self.listener.stop()
            self.listener = None

    def _on_mouse_click(self, x: int, y: int, button, pressed: bool) -> None:
        if not self.recording or not pressed:
            return

        now = time.perf_counter()
        click_button = normalize_mouse_button(button)
        if self.on_input is not None:
            self.on_input(click_button)
        with self.lock:
            if self.pending_action is not None:
                if self._can_merge_click(self.pending_action, x, y, click_button, now):
                    self.pending_action.click_count += 1
                    self.pending_action_end_time = now
                    self._cancel_pending_timer()
                    self._publish_pending_action_locked()
                    return
                self._publish_pending_action_locked()

            delay = max(0.05, now - self.last_action_time)
            self.pending_action = self._build_action(x, y, click_button, delay)
            self.pending_action_end_time = now
            self.pending_timer = threading.Timer(self.DOUBLE_CLICK_INTERVAL, self._flush_pending_action)
            self.pending_timer.daemon = True
            self.pending_timer.start()

    def _build_action(self, x: int, y: int, click_button: str, delay: float) -> RecordedAction:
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
        return RecordedAction(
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

    def _can_merge_click(
        self,
        action: RecordedAction,
        x: int,
        y: int,
        click_button: str,
        now: float,
    ) -> bool:
        return (
            action.click_button == click_button
            and action.click_count == 1
            and now - self.pending_action_end_time <= self.DOUBLE_CLICK_INTERVAL
            and abs(action.recorded_x - x) <= self.DOUBLE_CLICK_DISTANCE
            and abs(action.recorded_y - y) <= self.DOUBLE_CLICK_DISTANCE
        )

    def _flush_pending_action(self) -> None:
        with self.lock:
            self._publish_pending_action_locked()

    def _publish_pending_action_locked(self) -> None:
        if self.pending_action is None:
            return
        action = self.pending_action
        self.pending_action = None
        self._cancel_pending_timer()
        self.last_action_time = self.pending_action_end_time
        self.pending_action_end_time = 0.0
        self.on_action(action)

    def _cancel_pending_timer(self) -> None:
        if self.pending_timer is not None:
            self.pending_timer.cancel()
            self.pending_timer = None
