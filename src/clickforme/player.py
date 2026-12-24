"""Playback service for ClickForMe recordings."""

from __future__ import annotations

import random
import sys
import threading
import time
from collections.abc import Callable

import pyautogui

from .input_backends.xbuttons import send_xbutton_click
from .models import RecordedAction
from .screen_utils import get_virtual_bounds, list_monitors, resolve_playback_target


class Player:
    """Replay recorded click sequences with optional human-like variation."""

    def __init__(
        self,
        on_status: Callable[[RecordedAction, int, int], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
        on_finished: Callable[[bool], None] | None = None,
        *,
        primary_suffix: str = "Primary",
    ) -> None:
        self.on_status = on_status
        self.on_error = on_error
        self.on_finished = on_finished
        self.primary_suffix = primary_suffix
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.playing = False
        self.paused = False

    def play(
        self,
        actions: list[RecordedAction],
        *,
        loop: bool = False,
        human_like: bool = True,
        jitter: float = 0.0,
    ) -> None:
        """Start playback in a background thread."""
        if self.playing:
            return
        self.playing = True
        self.paused = False
        self.stop_event.clear()
        self.pause_event.clear()
        self.thread = threading.Thread(
            target=self._play_actions,
            args=(list(actions), loop, human_like, jitter),
            daemon=True,
        )
        self.thread.start()

    def pause(self) -> bool:
        if not self.playing or self.paused:
            return False
        self.paused = True
        self.pause_event.set()
        return True

    def resume(self) -> bool:
        if not self.playing or not self.paused:
            return False
        self.paused = False
        self.pause_event.clear()
        return True

    def stop(self) -> None:
        """Stop playback and release resources."""
        self.stop_event.set()
        self.pause_event.clear()
        self.playing = False
        self.paused = False

    def _play_actions(
        self,
        actions: list[RecordedAction],
        loop: bool,
        human_like: bool,
        jitter: float,
    ) -> None:
        completed_normally = False
        try:
            while not self.stop_event.is_set():
                monitors = list_monitors(primary_suffix=self.primary_suffix)
                for action in actions:
                    if self.stop_event.is_set():
                        break
                    self._wait_if_paused()
                    self._sleep_with_cancel(action.delay)
                    if self.stop_event.is_set():
                        break
                    self._wait_if_paused()
                    if action.action_type in {"key_press", "key_hotkey"}:
                        if action.action_type == "key_hotkey":
                            self._perform_hotkey(action.key_name)
                        else:
                            self._perform_key_press(action.key_name)
                        if self.on_status is not None:
                            self.on_status(action, 0, 0)
                        continue
                    target_x, target_y = resolve_playback_target(action, monitors)
                    virtual_left, virtual_top, virtual_width, virtual_height = get_virtual_bounds()
                    click_x = self._apply_jitter(
                        target_x,
                        virtual_left,
                        virtual_left + virtual_width - 1,
                        jitter,
                    )
                    click_y = self._apply_jitter(
                        target_y,
                        virtual_top,
                        virtual_top + virtual_height - 1,
                        jitter,
                    )
                    move_duration = random.uniform(0.08, 0.22) if human_like else 0
                    pyautogui.moveTo(
                        click_x,
                        click_y,
                        duration=move_duration,
                        tween=pyautogui.easeInOutQuad,
                    )
                    if human_like:
                        self._sleep_with_cancel(random.uniform(0.03, 0.08))
                    self._wait_if_paused()
                    if action.action_type == "mouse_scroll":
                        self._perform_scroll(action.scroll_dy)
                    else:
                        self._perform_click(action.click_button, action.click_count)
                    if self.on_status is not None:
                        self.on_status(action, click_x, click_y)
                if not loop:
                    completed_normally = not self.stop_event.is_set()
                    break
        except Exception as exc:
            if self.on_error is not None:
                self.on_error(exc)
        finally:
            self.playing = False
            self.paused = False
            self.stop_event.set()
            self.pause_event.clear()
            if self.on_finished is not None:
                self.on_finished(completed_normally)

    def _sleep_with_cancel(self, seconds: float) -> None:
        end_time = time.perf_counter() + seconds
        while time.perf_counter() < end_time:
            if self.stop_event.is_set():
                return
            if self.pause_event.is_set():
                self._wait_if_paused()
                end_time = time.perf_counter() + max(0.0, end_time - time.perf_counter())
            time.sleep(0.02)

    def _wait_if_paused(self) -> None:
        while self.pause_event.is_set() and not self.stop_event.is_set():
            time.sleep(0.02)

    def _perform_click(self, button_name: str, click_count: int = 1) -> None:
        normalized = button_name.strip().lower()
        if normalized in {"left", "right", "middle"}:
            pyautogui.click(button=normalized, clicks=click_count, interval=0.12 if click_count > 1 else 0.0)
            return
        if normalized == "x1":
            _send_xbutton_click(1, click_count)
            return
        if normalized == "x2":
            _send_xbutton_click(2, click_count)
            return
        raise ValueError(f"Unsupported mouse button for playback: {button_name}")

    @staticmethod
    def _perform_scroll(scroll_dy: int) -> None:
        # One recorded notch: a 120-unit wheel delta on Windows, one line/click elsewhere.
        notch = WINDOWS_WHEEL_DELTA if sys.platform == "win32" else 1
        pyautogui.scroll(int(scroll_dy) * notch)

    @staticmethod
    def _perform_key_press(key_name: str) -> None:
        if not key_name:
            raise ValueError("Keyboard action is missing key_name.")
        pyautogui.press(_map_key_name_to_pyautogui(key_name))

    @staticmethod
    def _perform_hotkey(hotkey: str) -> None:
        keys = [part.strip().lower() for part in hotkey.split("+") if part.strip()]
        if not keys:
            raise ValueError("Keyboard hotkey action is missing key_name.")
        pyautogui.hotkey(*[_map_key_name_to_pyautogui(key_name) for key_name in keys])

    @staticmethod
    def _apply_jitter(value: int, minimum: int, maximum: int, jitter: float) -> int:
        if jitter > 0:
            value += random.uniform(-jitter, jitter)
        return int(min(max(value, minimum), maximum))


WINDOWS_WHEEL_DELTA = 120
MACOS_COMMAND_ALIASES = ("win", "winleft", "winright", "cmd_l", "cmd_r")


def _send_xbutton_click(button_number: int, click_count: int = 1) -> None:
    send_xbutton_click(button_number, click_count)


def _map_key_name_to_pyautogui(key_name: str) -> str:
    command_key = "command" if sys.platform == "darwin" else "win"
    key_map = {
        "cmd": command_key,
        "command": command_key,
        "ctrl_l": "ctrlleft",
        "ctrl_r": "ctrlright",
        "shift_l": "shiftleft",
        "shift_r": "shiftright",
        "alt_l": "altleft",
        "alt_r": "altright",
        "page_up": "pgup",
        "page_down": "pgdn",
        "caps_lock": "capslock",
        "num_lock": "numlock",
        "print_screen": "printscreen",
    }
    if sys.platform == "darwin":
        # The recorder stores Cmd as "win"; pyautogui on macOS only knows "command"
        # and silently skips names it does not know.
        key_map = {**key_map, **dict.fromkeys(MACOS_COMMAND_ALIASES, "command")}
    return key_map.get(key_name.lower(), key_name.lower())
