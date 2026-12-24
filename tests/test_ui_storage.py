from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from clickforme.models import RecordedAction, RecordingMetadata
from clickforme.serializer import MAX_TITLE_LENGTH
from clickforme.ui_storage import (
    LOAD_EXCEPTIONS,
    SAVE_EXCEPTIONS,
    describe_error,
    load_actions,
    parse_record_screen_size,
    save_actions,
)

METADATA = RecordingMetadata(
    title="Morning route",
    notes="Opens the mail client.\nThen the calendar.",
    tags=("work", "daily"),
    created_at="2026-12-01T08:00:00Z",
    updated_at="2026-12-02T09:30:00Z",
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

    save_actions(str(path), actions, language="tr", record_screen_size=(2560, 1440), metadata=RecordingMetadata())
    loaded = load_actions(str(path))

    # The serializer resets indexes to 0; the app renumbers actions after loading.
    assert loaded.actions == [replace(action, index=0) for action in actions]
    assert loaded.record_screen_size == (2560, 1440)
    assert json.loads(path.read_text(encoding="utf-8"))["language"] == "tr"


def test_save_then_load_keeps_recording_metadata(tmp_path: Path) -> None:
    path = tmp_path / "route.cfm.json"

    written = save_actions(str(path), [make_action(1)], language="en", record_screen_size=(1920, 1080), metadata=METADATA)
    loaded = load_actions(str(path))

    assert loaded.metadata == written
    assert (written.title, written.notes, written.tags) == (METADATA.title, METADATA.notes, METADATA.tags)
    assert written.created_at == METADATA.created_at
    assert written.updated_at != METADATA.updated_at  # save stamps the current time


def test_save_fills_created_at_for_new_recordings(tmp_path: Path) -> None:
    written = save_actions(
        str(tmp_path / "new.cfm.json"),
        [make_action(1)],
        language="en",
        record_screen_size=(1920, 1080),
        metadata=RecordingMetadata(),
    )

    assert written.created_at
    assert written.created_at == written.updated_at


def test_save_rejects_invalid_metadata_without_writing(tmp_path: Path) -> None:
    path = tmp_path / "bad.cfm.json"
    metadata = RecordingMetadata(title="x" * (MAX_TITLE_LENGTH + 1))

    with pytest.raises(SAVE_EXCEPTIONS):
        save_actions(str(path), [make_action(1)], language="en", record_screen_size=(1, 1), metadata=metadata)
    assert not path.exists()


def test_load_actions_of_version_one_file_gives_empty_metadata(tmp_path: Path) -> None:
    path = tmp_path / "old.cfm.json"
    payload = {
        "app": "Click For Me",
        "version": 1,
        "language": "tr",
        "record_screen_size": [800, 600],
        "actions": [],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")

    assert load_actions(str(path)).metadata == RecordingMetadata()


def test_describe_error_appends_exception_notes() -> None:
    error = PermissionError("Recording file is not writable")
    error.add_note("The file may be open in another program.")

    assert describe_error(error) == "Recording file is not writable\nThe file may be open in another program."
    assert describe_error(OSError("disk full")) == "disk full"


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


def test_ui_storage_call_sites_still_work(tmp_path: Path) -> None:
    recording_path = str(tmp_path / "ui.cfm.json")

    written = save_actions(
        recording_path,
        [make_action(1)],
        language="tr",
        record_screen_size=(1280, 720),
        metadata=RecordingMetadata(title="UI"),
    )
    loaded = load_actions(recording_path)

    assert len(loaded.actions) == 1
    assert loaded.record_screen_size == (1280, 720)
    assert loaded.metadata == written
    assert loaded.metadata.title == "UI"
