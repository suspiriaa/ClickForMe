from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from clickforme.models import RecordedAction
from clickforme.ui_storage import (
    LOAD_EXCEPTIONS,
    load_actions,
    parse_record_screen_size,
    save_actions,
)


def make_action(index: int, **overrides) -> RecordedAction:
    fields = {
        "index": index,
        "recorded_x": 10 * index,
        "recorded_y": 20 * index,
        "click_button": "left",
        "delay": 0.25 * index,
        "monitor_device": "DISPLAY1",
        "monitor_label": "Display 1",
        "monitor_x_ratio": 0.5,
        "monitor_y_ratio": 0.5,
        "virtual_x_ratio": 0.25,
        "virtual_y_ratio": 0.75,
    }
    fields.update(overrides)
    return RecordedAction(**fields)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ([1920, 1080], (1920, 1080)),
        (["2560", "1440"], (2560, 1440)),
        ([0, 0], (0, 0)),
    ],
)
def test_parse_record_screen_size_reads_two_item_lists(raw: object, expected: tuple[int, int]) -> None:
    assert parse_record_screen_size(raw) == expected


@pytest.mark.parametrize("raw", [None, [], [1920], [1, 2, 3], (1920, 1080), "1920x1080", {"w": 1}])
def test_parse_record_screen_size_returns_none_for_other_shapes(raw: object) -> None:
    assert parse_record_screen_size(raw) is None


def test_save_then_load_round_trips_actions_and_screen_size(tmp_path: Path) -> None:
    path = tmp_path / "route.cfm.json"
    actions = [
        make_action(1),
        make_action(2, action_type="mouse_scroll", scroll_dy=3),
        make_action(3, action_type="key_press", key_name="enter"),
    ]

    save_actions(str(path), actions, language="tr", record_screen_size=(2560, 1440))
    loaded_actions, screen_size = load_actions(str(path))

    # The serializer resets indexes to 0; the app renumbers actions after loading.
    assert loaded_actions == [replace(action, index=0) for action in actions]
    assert screen_size == (2560, 1440)
    assert json.loads(path.read_text(encoding="utf-8"))["language"] == "tr"


def test_load_actions_raises_load_exception_for_missing_file(tmp_path: Path) -> None:
    with pytest.raises(LOAD_EXCEPTIONS):
        load_actions(str(tmp_path / "missing.cfm.json"))


def test_load_actions_raises_load_exception_for_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "broken.cfm.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(LOAD_EXCEPTIONS):
        load_actions(str(path))


def test_load_actions_raises_load_exception_for_invalid_payload(tmp_path: Path) -> None:
    path = tmp_path / "wrong.cfm.json"
    path.write_text(json.dumps({"app": "Something Else", "actions": []}), encoding="utf-8")

    with pytest.raises(LOAD_EXCEPTIONS):
        load_actions(str(path))
