from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clickforme.models import RecordedAction
from clickforme.serializer import (
    RecordingValidationError,
    build_payload,
    load_recording_with_metadata,
    parse_recording_payload,
    save_recording,
)


def sample_action() -> RecordedAction:
    return RecordedAction(
        index=1,
        recorded_x=320,
        recorded_y=240,
        click_button="right",
        delay=0.5,
        monitor_device="DISPLAY1",
        monitor_label="Display 1",
        monitor_x_ratio=0.5,
        monitor_y_ratio=0.25,
        virtual_x_ratio=0.4,
        virtual_y_ratio=0.2,
        click_count=2,
    )


def _assert_raises(exception_type: type[BaseException], callback) -> None:
    try:
        callback()
    except exception_type:
        return
    raise AssertionError(f"Expected {exception_type.__name__} to be raised.")


def test_round_trip_save_and_load_preserves_payload() -> None:
    action = sample_action()
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "sample.cfm.json"
        save_recording(
            recording_path,
            [action],
            language="tr",
            record_screen_size=(1920, 1080),
        )

        loaded_actions, metadata = load_recording_with_metadata(recording_path)

    assert len(loaded_actions) == 1
    loaded = loaded_actions[0]
    assert (loaded.recorded_x, loaded.recorded_y) == (320, 240)
    assert loaded.click_button == "right"
    assert loaded.click_count == 2
    assert loaded.delay == 0.5
    assert loaded.monitor_device == "DISPLAY1"
    assert metadata["language"] == "tr"
    assert metadata["record_screen_size"] == [1920, 1080]


def test_parse_rejects_missing_action_fields() -> None:
    payload = build_payload([sample_action()])
    del payload["actions"][0]["monitor_x_ratio"]
    _assert_raises(RecordingValidationError, lambda: parse_recording_payload(payload))


def test_parse_defaults_legacy_recordings_to_left_button() -> None:
    payload = build_payload([sample_action()])
    del payload["actions"][0]["click_button"]
    del payload["actions"][0]["click_count"]
    actions, _metadata = parse_recording_payload(payload)
    assert actions[0].click_button == "left"
    assert actions[0].click_count == 1


def test_parse_rejects_out_of_range_ratio() -> None:
    payload = build_payload([sample_action()])
    payload["actions"][0]["virtual_y_ratio"] = 1.5
    _assert_raises(RecordingValidationError, lambda: parse_recording_payload(payload))


def test_parse_rejects_negative_delay() -> None:
    payload = build_payload([sample_action()])
    payload["actions"][0]["delay"] = -1
    _assert_raises(RecordingValidationError, lambda: parse_recording_payload(payload))


def test_parse_rejects_invalid_json_shape() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "broken.cfm.json"
        recording_path.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
        _assert_raises(RecordingValidationError, lambda: load_recording_with_metadata(recording_path))


def test_round_trip_scroll_and_keyboard_actions() -> None:
    scroll_action = RecordedAction(
        index=1,
        recorded_x=320,
        recorded_y=240,
        click_button="scroll_down",
        delay=0.5,
        monitor_device="DISPLAY1",
        monitor_label="Display 1",
        monitor_x_ratio=0.5,
        monitor_y_ratio=0.25,
        virtual_x_ratio=0.4,
        virtual_y_ratio=0.2,
        action_type="mouse_scroll",
        scroll_dy=-2,
    )
    key_action = RecordedAction(
        index=2,
        recorded_x=0,
        recorded_y=0,
        click_button="keyboard",
        delay=0.2,
        monitor_device="keyboard",
        monitor_label="Keyboard",
        monitor_x_ratio=0.0,
        monitor_y_ratio=0.0,
        virtual_x_ratio=0.0,
        virtual_y_ratio=0.0,
        action_type="key_press",
        key_name="a",
    )
    hotkey_action = RecordedAction(
        index=3,
        recorded_x=0,
        recorded_y=0,
        click_button="keyboard",
        delay=0.1,
        monitor_device="keyboard",
        monitor_label="Keyboard",
        monitor_x_ratio=0.0,
        monitor_y_ratio=0.0,
        virtual_x_ratio=0.0,
        virtual_y_ratio=0.0,
        action_type="key_hotkey",
        key_name="ctrl+c",
    )
    payload = build_payload([scroll_action, key_action, hotkey_action])
    actions, _metadata = parse_recording_payload(payload)
    assert actions[0].action_type == "mouse_scroll"
    assert actions[0].scroll_dy == -2
    assert actions[1].action_type == "key_press"
    assert actions[1].key_name == "a"
    assert actions[2].action_type == "key_hotkey"
    assert actions[2].key_name == "ctrl+c"


def run() -> None:
    test_round_trip_save_and_load_preserves_payload()
    test_round_trip_scroll_and_keyboard_actions()
    test_parse_rejects_missing_action_fields()
    test_parse_defaults_legacy_recordings_to_left_button()
    test_parse_rejects_out_of_range_ratio()
    test_parse_rejects_negative_delay()
    test_parse_rejects_invalid_json_shape()


if __name__ == "__main__":
    run()
