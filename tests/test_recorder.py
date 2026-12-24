from __future__ import annotations

import sys
import time
import types
from pathlib import Path

import pytest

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


# --- lifecycle and event handling with fake listeners ---------------------------------

PRIMARY = MonitorInfo("DISPLAY1", "DISPLAY1 / Primary", 0, 0, 1920, 1080, True)


class FakeBackend:
    backend_name = "fake"

    def __init__(self) -> None:
        self.started: list[tuple] = []
        self.stopped = 0

    def start(self, on_click, on_scroll=None, on_input=None) -> None:
        self.started.append((on_click, on_scroll, on_input))

    def stop(self) -> None:
        self.stopped += 1


class FakeKeyboardListener:
    instances: list["FakeKeyboardListener"] = []

    def __init__(self, on_press, on_release) -> None:
        self.on_press, self.on_release, self.running = on_press, on_release, False
        FakeKeyboardListener.instances.append(self)

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False


@pytest.fixture
def setup(monkeypatch):
    FakeKeyboardListener.instances = []
    monkeypatch.setattr(recorder_module, "keyboard", types.SimpleNamespace(Listener=FakeKeyboardListener))
    monkeypatch.setattr(recorder_module, "get_monitor_for_point", lambda x, y, primary_suffix="Primary": PRIMARY)
    monkeypatch.setattr(recorder_module, "get_virtual_bounds", lambda: (0, 0, 1920, 1080))
    actions: list = []
    backend = FakeBackend()
    recorder = Recorder(actions.append, input_backend=backend, monitor_unknown_label="Bilinmiyor")
    recorder.DOUBLE_CLICK_INTERVAL = 0.05  # keep timer-based tests fast
    yield recorder, backend, actions
    recorder.stop()


def press(recorder: Recorder, x: int, y: int, button: str = "left") -> None:
    recorder.handle_backend_click(MouseClickEvent(x=x, y=y, button_name=button, raw_button=button, pressed=True))


def test_start_and_stop_manage_listeners(setup) -> None:
    recorder, backend, _actions = setup
    inputs: list[str] = []
    recorder.on_input = inputs.append

    recorder.start()
    recorder.start()  # already recording: no second set of listeners

    assert len(backend.started) == 1
    on_click, on_scroll, on_input = backend.started[0]
    assert (on_click, on_scroll, on_input) == (recorder.handle_backend_click, recorder.handle_backend_scroll, inputs.append)
    assert [listener.running for listener in FakeKeyboardListener.instances] == [True]

    recorder.stop()

    assert recorder.recording is False
    assert backend.stopped == 1
    assert FakeKeyboardListener.instances[0].running is False


def test_single_click_is_published_once_the_double_click_window_passes(setup) -> None:
    recorder, _backend, actions = setup
    recorder.DOUBLE_CLICK_INTERVAL = 0.5  # wide enough that a slow runner cannot pass it before the check
    recorder.start()

    press(recorder, 100, 200)
    assert actions == []  # still waiting for a possible second click
    deadline = time.monotonic() + 3
    while not actions and time.monotonic() < deadline:
        time.sleep(0.02)

    assert [(a.click_button, a.click_count, a.recorded_x, a.recorded_y) for a in actions] == [("left", 1, 100, 200)]


def test_stop_publishes_a_pending_click(setup) -> None:
    recorder, _backend, actions = setup
    recorder.DOUBLE_CLICK_INTERVAL = 30
    recorder.start()

    press(recorder, 5, 5)
    recorder.stop()

    assert len(actions) == 1


@pytest.mark.parametrize(("second", "position"), [("right", (100, 100)), ("left", (300, 100))])
def test_other_button_or_far_click_starts_a_new_action(setup, second: str, position: tuple[int, int]) -> None:
    recorder, _backend, actions = setup
    recorder.DOUBLE_CLICK_INTERVAL = 30
    recorder.start()

    press(recorder, 100, 100, "left")
    press(recorder, *position, second)
    assert [(a.click_button, a.click_count) for a in actions] == [("left", 1)]

    recorder.stop()
    assert [(a.click_button, a.click_count) for a in actions] == [("left", 1), (second, 1)]


def test_events_are_ignored_unless_recording_and_pressed(setup) -> None:
    recorder, _backend, actions = setup

    press(recorder, 1, 1)
    recorder.handle_backend_scroll(MouseScrollEvent(x=1, y=1, dx=0, dy=1, raw_direction="scroll:up"))
    recorder.record_key_event("a")
    recorder.start()
    recorder.handle_backend_click(MouseClickEvent(x=1, y=1, button_name="left", raw_button="left", pressed=False))
    recorder.handle_backend_scroll(MouseScrollEvent(x=1, y=1, dx=3, dy=0, raw_direction="scroll:none"))
    recorder.stop()

    assert actions == []


@pytest.mark.parametrize("key", ["f6", "F10", "", None])
def test_app_hotkeys_and_empty_keys_are_not_recorded(setup, key) -> None:
    recorder, _backend, actions = setup
    recorder.start()

    recorder.record_key_event(key)

    assert actions == []


def test_click_outside_every_monitor_uses_the_virtual_desktop(setup, monkeypatch) -> None:
    recorder, _backend, actions = setup
    monkeypatch.setattr(recorder_module, "get_monitor_for_point", lambda x, y, primary_suffix="Primary": None)
    monkeypatch.setattr(recorder_module, "get_virtual_bounds", lambda: (-1920, 0, 3840, 1080))
    recorder.start()

    press(recorder, 0, 540)
    recorder.stop()

    action = actions[0]
    assert (action.monitor_device, action.monitor_label) == ("unknown", "Bilinmiyor")
    assert (action.monitor_x_ratio, action.virtual_x_ratio, action.virtual_y_ratio) == (0.5, 0.5, 0.5)


def test_keyboard_listener_events_build_hotkeys_with_sorted_modifiers(setup) -> None:
    recorder, _backend, actions = setup
    recorder.start()
    listener = FakeKeyboardListener.instances[0]
    key = types.SimpleNamespace

    for name in ("cmd", "shift_r"):
        listener.on_press(key(name=name))
    listener.on_press(key(name=None, char="C"))
    for name in ("cmd", "shift_r"):
        listener.on_release(key(name=name))
    listener.on_release(key(name=None, char="C"))
    listener.on_press(key(name=None, char="C"))

    assert [(a.action_type, a.key_name) for a in actions] == [("key_hotkey", "shift+win+c"), ("key_press", "c")]


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (types.SimpleNamespace(name="Enter"), "enter"),
        (types.SimpleNamespace(name=None, char="\x01"), "a"),  # Ctrl+A arrives as a control character
        ("'x'", "x"),
        ("", None),
    ],
)
def test_key_names_are_normalized(key, expected) -> None:
    assert Recorder._normalize_key_name(key) == expected
