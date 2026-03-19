"""Mouse recording service for ClickForMe."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from pynput import keyboard

from .input_backends import MouseClickEvent, MouseInputBackend, MouseScrollEvent, create_mouse_input_backend
from .models import MonitorInfo, RecordedAction
from .screen_utils import get_monitor_for_point, get_virtual_bounds


class Recorder:
    """Capture click actions and publish them to the UI or controller layer."""

    DOUBLE_CLICK_INTERVAL = 0.35
    DOUBLE_CLICK_DISTANCE = 6
    IGNORED_KEYS = {"f6", "f7", "f8", "f9", "f10"}
    MODIFIER_KEYS = {
        "ctrl",
        "ctrl_l",
        "ctrl_r",
        "alt",
        "alt_l",
        "alt_r",
        "shift",
        "shift_l",
        "shift_r",
        "cmd",
        "command",
        "win",
    }

    def __init__(
        self,
        on_action: Callable[[RecordedAction], None],
        *,
        on_input: Callable[[str], None] | None = None,
        input_backend: MouseInputBackend | None = None,
        monitor_unknown_label: str = "Unknown",
        primary_suffix: str = "Primary",
    ) -> None:
        self.on_action = on_action
        self.on_input = on_input
        self.input_backend = input_backend or create_mouse_input_backend()
        self.monitor_unknown_label = monitor_unknown_label
        self.primary_suffix = primary_suffix
        self.last_action_time = 0.0
        self.recording = False
        self.pending_action: RecordedAction | None = None
        self.pending_action_end_time = 0.0
        self.pending_timer: threading.Timer | None = None
        self.lock = threading.Lock()
        self.keyboard_listener: keyboard.Listener | None = None
        self.pressed_keys: set[str] = set()
        self.active_modifiers: set[str] = set()

    def start(self) -> None:
        """Start listening for mouse button presses."""
        if self.recording:
            return
        self.recording = True
        self.last_action_time = time.perf_counter()
        self.pending_action = None
        self.pending_action_end_time = 0.0
        self.pressed_keys.clear()
        self.active_modifiers.clear()
        self.input_backend.start(self.handle_backend_click, self.handle_backend_scroll, on_input=self.on_input)
        self.keyboard_listener = keyboard.Listener(on_press=self.handle_keyboard_press, on_release=self.handle_keyboard_release)
        self.keyboard_listener.start()

    def stop(self) -> None:
        """Stop and dispose recorder resources."""
        self.recording = False
        self._flush_pending_action()
        self.input_backend.stop()
        if self.keyboard_listener is not None:
            self.keyboard_listener.stop()
            self.keyboard_listener = None
        self.pressed_keys.clear()
        self.active_modifiers.clear()

    def handle_backend_click(self, event: MouseClickEvent) -> None:
        if not self.recording or not event.pressed:
            return

        now = time.perf_counter()
        with self.lock:
            if self.pending_action is not None:
                if self._can_merge_click(self.pending_action, event.x, event.y, event.button_name, now):
                    self.pending_action.click_count += 1
                    self.pending_action_end_time = now
                    self._cancel_pending_timer()
                    self._publish_pending_action_locked()
                    return
                self._publish_pending_action_locked()

            delay = max(0.05, now - self.last_action_time)
            self.pending_action = self._build_action(event.x, event.y, event.button_name, delay)
            self.pending_action_end_time = now
            self.pending_timer = threading.Timer(self.DOUBLE_CLICK_INTERVAL, self._flush_pending_action)
            self.pending_timer.daemon = True
            self.pending_timer.start()

    def handle_backend_scroll(self, event: MouseScrollEvent) -> None:
        if not self.recording or event.dy == 0:
            return
        with self.lock:
            self._publish_pending_action_locked()
            now = time.perf_counter()
            delay = max(0.05, now - self.last_action_time)
            self.last_action_time = now
            direction = "scroll_up" if event.dy > 0 else "scroll_down"
            action = self._build_action(event.x, event.y, direction, delay)
            action.action_type = "mouse_scroll"
            action.scroll_dx = int(event.dx)
            action.scroll_dy = int(event.dy)
            self.on_action(action)

    def handle_keyboard_press(self, key: object) -> None:
        self.record_key_event(self._normalize_key_name(key))

    def handle_keyboard_release(self, key: object) -> None:
        self.release_key_event(self._normalize_key_name(key))

    def record_key_event(self, key_name: str | None) -> None:
        if not self.recording:
            return
        normalized_key_name = (key_name or "").strip().lower()
        if not normalized_key_name or normalized_key_name in self.IGNORED_KEYS:
            return
        canonical_key_name = self._canonical_modifier_name(normalized_key_name)
        if canonical_key_name in self.MODIFIER_KEYS:
            with self.lock:
                self.active_modifiers.add(canonical_key_name)
            return
        with self.lock:
            if normalized_key_name in self.pressed_keys:
                return
            self.pressed_keys.add(normalized_key_name)
        if self.on_input is not None:
            self.on_input(f"key:{normalized_key_name}")
        with self.lock:
            self._publish_pending_action_locked()
            now = time.perf_counter()
            delay = max(0.05, now - self.last_action_time)
            self.last_action_time = now
            action = self._build_action(0, 0, "keyboard", delay)
            if self.active_modifiers:
                action.action_type = "key_hotkey"
                modifier_keys = sorted(self.active_modifiers, key=self._modifier_sort_key)
                action.key_name = "+".join([*modifier_keys, normalized_key_name])
            else:
                action.action_type = "key_press"
                action.key_name = normalized_key_name
            action.monitor_device = "keyboard"
            action.monitor_label = "Keyboard"
            action.monitor_x_ratio = 0.0
            action.monitor_y_ratio = 0.0
            action.virtual_x_ratio = 0.0
            action.virtual_y_ratio = 0.0
            self.on_action(action)

    def release_key_event(self, key_name: str | None) -> None:
        normalized_key_name = (key_name or "").strip().lower()
        if not normalized_key_name:
            return
        with self.lock:
            self.pressed_keys.discard(normalized_key_name)
            self.active_modifiers.discard(self._canonical_modifier_name(normalized_key_name))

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

    @staticmethod
    def _normalize_key_name(key: object) -> str | None:
        key_name = getattr(key, "name", None)
        if isinstance(key_name, str) and key_name:
            return key_name.lower()
        key_char = getattr(key, "char", None)
        if isinstance(key_char, str) and key_char:
            if len(key_char) == 1 and 0 < ord(key_char) < 27:
                return chr(ord("a") + ord(key_char) - 1)
            return key_char.lower()
        key_text = str(key).replace("'", "").strip()
        return key_text.lower() if key_text else None

    @staticmethod
    def _canonical_modifier_name(key_name: str) -> str:
        modifier_map = {
            "ctrl_l": "ctrl",
            "ctrl_r": "ctrl",
            "alt_l": "alt",
            "alt_r": "alt",
            "shift_l": "shift",
            "shift_r": "shift",
            "command": "win",
            "cmd": "win",
        }
        return modifier_map.get(key_name, key_name)

    @staticmethod
    def _modifier_sort_key(key_name: str) -> int:
        order = {"ctrl": 0, "shift": 1, "alt": 2, "win": 3}
        return order.get(key_name, 99)
