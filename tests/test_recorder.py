from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clickforme.input_backends import MouseClickEvent, MouseScrollEvent
from clickforme import recorder as recorder_module
from clickforme.models import MonitorInfo
from clickforme.recorder import Recorder


def test_recorder_merges_double_clicks() -> None:
    recorded = []
    original_get_monitor_for_point = recorder_module.get_monitor_for_point
    original_get_virtual_bounds = recorder_module.get_virtual_bounds

    try:
        recorder_module.get_monitor_for_point = lambda x, y, primary_suffix="Primary": MonitorInfo(
            "DISPLAY1", "Display 1", 0, 0, 1920, 1080, True
        )
        recorder_module.get_virtual_bounds = lambda: (0, 0, 1920, 1080)

        recorder = Recorder(recorded.append)
        recorder.recording = True
        recorder.last_action_time = time.perf_counter() - 1

        recorder.handle_backend_click(MouseClickEvent(100, 100, "left", "Button.left", True))
        time.sleep(0.05)
        recorder.handle_backend_click(MouseClickEvent(102, 101, "left", "Button.left", True))
        time.sleep(0.05)

        assert len(recorded) == 1
        assert recorded[0].click_button == "left"
        assert recorded[0].click_count == 2
    finally:
        recorder._cancel_pending_timer()
        recorder_module.get_monitor_for_point = original_get_monitor_for_point
        recorder_module.get_virtual_bounds = original_get_virtual_bounds


def run() -> None:
    test_recorder_merges_double_clicks()
    test_recorder_captures_scroll_action()
    test_recorder_captures_keyboard_action()
    test_recorder_normalizes_control_characters()
    test_recorder_ignores_key_repeat_until_release()
    test_recorder_captures_hotkey_action()


if __name__ == "__main__":
    run()


def test_recorder_captures_scroll_action() -> None:
    recorded = []
    original_get_monitor_for_point = recorder_module.get_monitor_for_point
    original_get_virtual_bounds = recorder_module.get_virtual_bounds

    try:
        recorder_module.get_monitor_for_point = lambda x, y, primary_suffix="Primary": MonitorInfo(
            "DISPLAY1", "Display 1", 0, 0, 1920, 1080, True
        )
        recorder_module.get_virtual_bounds = lambda: (0, 0, 1920, 1080)

        recorder = Recorder(recorded.append)
        recorder.recording = True
        recorder.last_action_time = time.perf_counter() - 1
        recorder.handle_backend_scroll(MouseScrollEvent(200, 220, 0, -2, "scroll:down"))

        assert len(recorded) == 1
        assert recorded[0].action_type == "mouse_scroll"
        assert recorded[0].scroll_dy == -2
    finally:
        recorder_module.get_monitor_for_point = original_get_monitor_for_point
        recorder_module.get_virtual_bounds = original_get_virtual_bounds


def test_recorder_captures_keyboard_action() -> None:
    recorded = []
    recorder = Recorder(recorded.append)
    recorder.recording = True
    recorder.last_action_time = time.perf_counter() - 1

    class FakeKey:
        char = "a"

    recorder.handle_keyboard_press(FakeKey())

    assert len(recorded) == 1
    assert recorded[0].action_type == "key_press"
    assert recorded[0].key_name == "a"


def test_recorder_normalizes_control_characters() -> None:
    class FakeKey:
        char = "\x03"

    assert Recorder._normalize_key_name(FakeKey()) == "c"


def test_recorder_ignores_key_repeat_until_release() -> None:
    recorded = []
    recorder = Recorder(recorded.append)
    recorder.recording = True
    recorder.last_action_time = time.perf_counter() - 1

    recorder.record_key_event("a")
    recorder.record_key_event("a")
    recorder.record_key_event("a")
    assert len(recorded) == 1

    recorder.release_key_event("a")
    recorder.record_key_event("a")
    assert len(recorded) == 2


def test_recorder_captures_hotkey_action() -> None:
    recorded = []
    recorder = Recorder(recorded.append)
    recorder.recording = True
    recorder.last_action_time = time.perf_counter() - 1

    recorder.record_key_event("ctrl_l")
    recorder.record_key_event("c")

    assert len(recorded) == 1
    assert recorded[0].action_type == "key_hotkey"
    assert recorded[0].key_name == "ctrl+c"
