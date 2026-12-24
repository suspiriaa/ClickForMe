from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clickforme import serializer as serializer_module
from clickforme.models import RecordedAction, RecordingMetadata
from clickforme.serializer import (
    MAX_NOTES_LENGTH,
    MAX_TAG_COUNT,
    MAX_TAG_LENGTH,
    MAX_TITLE_LENGTH,
    RECORDING_FORMAT_VERSION,
    RecordingValidationError,
    build_payload,
    load_recording_with_metadata,
    metadata_to_dict,
    parse_recording_metadata,
    parse_recording_payload,
    save_recording,
    touch_metadata,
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


V1_RECORDING_FILE = """{
  "app": "Click For Me",
  "version": 1,
  "language": "en",
  "record_screen_size": [1920, 1080],
  "actions": [
    {
      "index": 1,
      "recorded_x": 10,
      "recorded_y": 20,
      "click_button": "left",
      "click_count": 1,
      "delay": 0.25,
      "monitor_device": "DISPLAY1",
      "monitor_label": "Display 1",
      "monitor_x_ratio": 0.1,
      "monitor_y_ratio": 0.2,
      "virtual_x_ratio": 0.1,
      "virtual_y_ratio": 0.2
    }
  ]
}
"""

FIXED_NOW = datetime(2026, 12, 24, 10, 15, 30, tzinfo=timezone.utc)


def _payload_with_metadata(metadata: object) -> dict[str, object]:
    payload = build_payload([sample_action()])
    payload["metadata"] = metadata
    return payload


def _parse_utc(value: str) -> datetime:
    assert value.endswith("Z"), value
    parsed = datetime.fromisoformat(value)
    assert parsed.utcoffset() is not None and parsed.utcoffset().total_seconds() == 0
    return parsed


def test_build_payload_writes_current_version_and_empty_metadata_block() -> None:
    payload = build_payload([sample_action()])
    assert RECORDING_FORMAT_VERSION == 2
    assert payload["version"] == 2
    assert payload["metadata"] == {
        "title": "",
        "notes": "",
        "tags": [],
        "created_at": "",
        "updated_at": "",
    }


def test_version_1_file_still_loads_with_empty_metadata() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "legacy.cfm.json"
        recording_path.write_text(V1_RECORDING_FILE, encoding="utf-8")
        actions, metadata = load_recording_with_metadata(recording_path)

    assert [(a.recorded_x, a.recorded_y, a.delay) for a in actions] == [(10, 20, 0.25)]
    assert metadata["version"] == 1
    assert metadata["language"] == "en"
    assert metadata["record_screen_size"] == [1920, 1080]
    assert metadata["recording_metadata"] == RecordingMetadata()


def test_payload_without_version_loads_with_empty_metadata() -> None:
    payload = build_payload([sample_action()])
    del payload["version"]
    del payload["metadata"]
    _actions, metadata = parse_recording_payload(payload)
    assert metadata["recording_metadata"] == RecordingMetadata()


def test_unsupported_version_is_rejected() -> None:
    payload = build_payload([sample_action()])
    payload["version"] = 3
    with pytest.raises(RecordingValidationError, match="version is not supported"):
        parse_recording_payload(payload)


def test_version_2_round_trip_preserves_metadata() -> None:
    original = RecordingMetadata(
        title="Daily login",
        notes="Opens the portal.\nThen clicks OK.",
        tags=("work", "login"),
        created_at="2026-01-02T03:04:05Z",
    )
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "v2.cfm.json"
        written = save_recording(
            recording_path,
            [sample_action()],
            language="de",
            record_screen_size=(2560, 1440),
            metadata=original,
        )
        raw = json.loads(recording_path.read_text(encoding="utf-8"))
        _actions, metadata = load_recording_with_metadata(recording_path)

    loaded = metadata["recording_metadata"]
    assert raw["version"] == 2
    assert loaded == written
    assert (loaded.title, loaded.notes, loaded.tags) == (original.title, original.notes, original.tags)
    assert loaded.created_at == "2026-01-02T03:04:05Z"
    assert _parse_utc(loaded.updated_at) >= _parse_utc(loaded.created_at)
    assert metadata["language"] == "de"
    assert metadata["record_screen_size"] == [2560, 1440]
    assert metadata["version"] == 2


def test_save_without_metadata_stamps_both_timestamps() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "plain.cfm.json"
        written = save_recording(recording_path, [sample_action()])
        _actions, metadata = load_recording_with_metadata(recording_path)

    loaded = metadata["recording_metadata"]
    assert loaded == written
    assert (loaded.title, loaded.notes, loaded.tags) == ("", "", ())
    assert loaded.created_at == loaded.updated_at
    _parse_utc(loaded.created_at)


def test_save_with_invalid_metadata_raises_and_writes_nothing() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "bad.cfm.json"
        with pytest.raises(RecordingValidationError, match="title"):
            save_recording(
                recording_path,
                [sample_action()],
                metadata=RecordingMetadata(title="x" * (MAX_TITLE_LENGTH + 1)),
            )
        assert not recording_path.exists()


def test_failed_save_leaves_an_existing_file_untouched() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "keep.cfm.json"
        recording_path.write_bytes(b"ORIGINAL")
        with pytest.raises(RecordingValidationError, match="title contains invalid Unicode"):
            save_recording(recording_path, [sample_action()], metadata=RecordingMetadata(title="\ud800"))
        assert recording_path.read_bytes() == b"ORIGINAL"


def test_unencodable_action_text_leaves_an_existing_file_untouched() -> None:
    broken = RecordedAction(**{**sample_action().__dict__, "monitor_label": "Display \udc80"})
    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = Path(temp_dir) / "keep.cfm.json"
        recording_path.write_bytes(b"ORIGINAL")
        with pytest.raises(UnicodeEncodeError):
            save_recording(recording_path, [broken])
        assert recording_path.read_bytes() == b"ORIGINAL"


@pytest.mark.parametrize("failing_call", ["fsync", "replace"])
def test_failure_during_atomic_write_keeps_original_and_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing_call: str
) -> None:
    recording_path = tmp_path / "keep.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")

    def fail(*_args: object, **_kwargs: object) -> None:
        raise OSError(f"simulated {failing_call} failure")

    monkeypatch.setattr(serializer_module.os, failing_call, fail)
    with pytest.raises(OSError, match=f"simulated {failing_call} failure"):
        save_recording(recording_path, [sample_action()])

    assert recording_path.read_bytes() == b"ORIGINAL"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["keep.cfm.json"]


def test_atomic_write_replaces_content_and_leaves_no_temp_files(tmp_path: Path) -> None:
    recording_path = tmp_path / "rewrite.cfm.json"
    recording_path.write_bytes(b"OLD CONTENT")
    save_recording(recording_path, [sample_action()], language="it")

    actions, metadata = load_recording_with_metadata(recording_path)
    assert len(actions) == 1
    assert metadata["language"] == "it"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["rewrite.cfm.json"]


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root can write read-only files")
def test_read_only_file_is_refused_and_left_untouched(tmp_path: Path) -> None:
    recording_path = tmp_path / "locked.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")
    recording_path.chmod(stat.S_IREAD)
    try:
        with pytest.raises(PermissionError, match="not writable"):
            save_recording(recording_path, [sample_action()])
        assert recording_path.read_bytes() == b"ORIGINAL"
        assert sorted(path.name for path in tmp_path.iterdir()) == ["locked.cfm.json"]
    finally:
        recording_path.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_cleanup_failure_is_reported_without_hiding_the_original_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recording_path = tmp_path / "keep.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")

    def fail_replace(*_args: object) -> None:
        raise OSError("simulated replace failure")

    def fail_unlink(self: Path, missing_ok: bool = False) -> None:
        raise OSError("simulated unlink failure")

    monkeypatch.setattr(serializer_module.os, "replace", fail_replace)
    monkeypatch.setattr(Path, "unlink", fail_unlink)
    with pytest.raises(OSError, match="simulated replace failure") as raised:
        save_recording(recording_path, [sample_action()])
    monkeypatch.undo()

    assert any("Could not remove temporary file" in note for note in raised.value.__notes__)
    assert recording_path.read_bytes() == b"ORIGINAL"
    leftovers = [path.name for path in tmp_path.iterdir() if path.name != "keep.cfm.json"]
    assert len(leftovers) == 1 and leftovers[0] in raised.value.__notes__[0]


def test_temp_file_is_short_and_next_to_the_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recording_path = tmp_path / ("long-name-" * 6 + ".cfm.json")
    real_replace = os.replace
    calls: list[tuple[Path, Path]] = []

    def recording_replace(source: object, destination: object) -> None:
        calls.append((Path(source), Path(destination)))
        real_replace(source, destination)

    monkeypatch.setattr(serializer_module.os, "replace", recording_replace)
    save_recording(recording_path, [sample_action()])

    [(source, destination)] = calls
    assert destination == recording_path
    assert source.parent == recording_path.parent
    assert source.name.startswith(".cfm-") and source.name.endswith(".tmp")
    assert len(source.name) <= 20


def test_replace_is_retried_while_the_target_is_locked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recording_path = tmp_path / "busy.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")
    real_replace = os.replace
    failures_left = [2]
    sleeps: list[float] = []

    def flaky_replace(source: object, destination: object) -> None:
        if failures_left[0]:
            failures_left[0] -= 1
            raise PermissionError(13, "The process cannot access the file")
        real_replace(source, destination)

    monkeypatch.setattr(serializer_module.os, "replace", flaky_replace)
    monkeypatch.setattr(serializer_module.time, "sleep", sleeps.append)
    save_recording(recording_path, [sample_action()], language="ko")

    assert len(sleeps) == 2
    _actions, metadata = load_recording_with_metadata(recording_path)
    assert metadata["language"] == "ko"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["busy.cfm.json"]


def test_replace_gives_up_with_a_hint_when_the_target_stays_locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recording_path = tmp_path / "busy.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")
    attempts: list[object] = []

    def locked_replace(source: object, _destination: object) -> None:
        attempts.append(source)
        raise PermissionError(13, "The process cannot access the file")

    monkeypatch.setattr(serializer_module.os, "replace", locked_replace)
    monkeypatch.setattr(serializer_module.time, "sleep", lambda _seconds: None)
    with pytest.raises(PermissionError) as raised:
        save_recording(recording_path, [sample_action()])

    assert len(attempts) == serializer_module.REPLACE_ATTEMPTS
    assert any("open in another program" in note for note in raised.value.__notes__)
    assert recording_path.read_bytes() == b"ORIGINAL"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["busy.cfm.json"]


@pytest.mark.skipif(sys.platform != "win32", reason="open handles only block replacing files on Windows")
def test_save_succeeds_once_another_reader_releases_the_file(tmp_path: Path) -> None:
    recording_path = tmp_path / "shared.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")
    reader = open(recording_path, "rb")
    releaser = threading.Timer(0.1, reader.close)
    releaser.start()
    try:
        save_recording(recording_path, [sample_action()], language="zh")
    finally:
        releaser.join()
        reader.close()

    _actions, metadata = load_recording_with_metadata(recording_path)
    assert metadata["language"] == "zh"


def test_permission_copy_failure_does_not_abort_the_save(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recording_path = tmp_path / "share.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")

    def fail_copymode(*_args: object, **_kwargs: object) -> None:
        raise OSError("filesystem does not support chmod")

    monkeypatch.setattr(serializer_module.shutil, "copymode", fail_copymode)
    save_recording(recording_path, [sample_action()], language="pl")

    _actions, metadata = load_recording_with_metadata(recording_path)
    assert metadata["language"] == "pl"


def test_interrupt_during_write_cleans_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recording_path = tmp_path / "keep.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")

    def interrupt(*_args: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(serializer_module.os, "fsync", interrupt)
    with pytest.raises(KeyboardInterrupt):
        save_recording(recording_path, [sample_action()])

    assert recording_path.read_bytes() == b"ORIGINAL"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["keep.cfm.json"]


def test_temp_name_collision_never_deletes_the_other_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recording_path = tmp_path / "keep.cfm.json"
    recording_path.write_bytes(b"ORIGINAL")
    other = tmp_path / ".cfm-deadbeef.tmp"
    other.write_bytes(b"OTHER")
    monkeypatch.setattr(serializer_module.secrets, "token_hex", lambda _nbytes: "deadbeef")

    with pytest.raises(FileExistsError):
        save_recording(recording_path, [sample_action()])

    assert other.read_bytes() == b"OTHER"
    assert recording_path.read_bytes() == b"ORIGINAL"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_atomic_write_keeps_existing_file_permissions(tmp_path: Path) -> None:
    recording_path = tmp_path / "private.cfm.json"
    recording_path.write_bytes(b"{}")
    recording_path.chmod(0o600)
    save_recording(recording_path, [sample_action()])
    assert recording_path.stat().st_mode & 0o777 == 0o600


def test_atomic_write_through_a_symlink_updates_the_target(tmp_path: Path) -> None:
    target = tmp_path / "real.cfm.json"
    target.write_bytes(b"ORIGINAL")
    link = tmp_path / "link.cfm.json"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("creating symlinks is not permitted here")

    save_recording(link, [sample_action()], language="ja")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["link.cfm.json", "real.cfm.json"]

    assert link.is_symlink()
    _actions, metadata = load_recording_with_metadata(target)
    assert metadata["language"] == "ja"


@pytest.mark.parametrize("version", [1, None])
def test_metadata_block_is_ignored_before_version_2(version: int | None) -> None:
    payload = build_payload([sample_action()])
    payload["metadata"] = "not an object"
    if version is None:
        del payload["version"]
    else:
        payload["version"] = version
    _actions, metadata = parse_recording_payload(payload)
    assert metadata["recording_metadata"] == RecordingMetadata()


def test_ui_storage_call_sites_still_work() -> None:
    from clickforme import ui_storage

    with tempfile.TemporaryDirectory() as temp_dir:
        recording_path = str(Path(temp_dir) / "ui.cfm.json")
        ui_storage.save_actions(recording_path, [sample_action()], language="tr", record_screen_size=(1280, 720))
        actions, screen_size = ui_storage.load_actions(recording_path)

    assert len(actions) == 1
    assert screen_size == (1280, 720)


def test_touch_metadata_rejects_naive_now() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        touch_metadata(RecordingMetadata(), now=datetime(2026, 12, 24, 10, 0, 0))


def test_touch_metadata_sets_created_once_and_always_updates() -> None:
    fresh = touch_metadata(RecordingMetadata(title="a"), now=FIXED_NOW)
    assert fresh.created_at == "2026-12-24T10:15:30Z"
    assert fresh.updated_at == "2026-12-24T10:15:30Z"
    assert fresh.title == "a"

    later = datetime(2026, 12, 25, 8, 0, 0, tzinfo=timezone.utc)
    touched = touch_metadata(fresh, now=later)
    assert touched.created_at == "2026-12-24T10:15:30Z"
    assert touched.updated_at == "2026-12-25T08:00:00Z"
    assert fresh.updated_at == "2026-12-24T10:15:30Z"


def test_metadata_to_dict_round_trips_through_parser() -> None:
    metadata = RecordingMetadata(
        title="T",
        notes="N",
        tags=("a", "b"),
        created_at="2026-01-02T03:04:05Z",
        updated_at="2026-01-03T03:04:05Z",
    )
    as_dict = metadata_to_dict(metadata)
    assert as_dict["tags"] == ["a", "b"]
    assert parse_recording_metadata(as_dict) == metadata


def test_missing_or_null_metadata_parses_as_empty() -> None:
    assert parse_recording_metadata(None) == RecordingMetadata()
    assert parse_recording_metadata({}) == RecordingMetadata()


def test_unknown_metadata_fields_are_ignored() -> None:
    parsed = parse_recording_metadata({"title": "x", "color": "red"})
    assert parsed == RecordingMetadata(title="x")


def test_title_is_trimmed_and_notes_keep_leading_indentation() -> None:
    parsed = parse_recording_metadata({"title": "  Morning run  ", "notes": "  - step one\n  - step two  \n\n"})
    assert parsed.title == "Morning run"
    assert parsed.notes == "  - step one\n  - step two"
    assert parse_recording_metadata({"notes": " \n\t "}).notes == ""


def test_tags_are_stripped_lowercased_and_deduplicated_in_order() -> None:
    parsed = parse_recording_metadata({"tags": [" Work ", "work", "GAME", "", "   ", "game", "Daily"]})
    assert parsed.tags == ("work", "game", "daily")


def test_timestamps_are_normalized_to_utc() -> None:
    parsed = parse_recording_metadata(
        {"created_at": "2026-01-02T06:04:05+03:00", "updated_at": "2026-01-02T03:04:05.250000+00:00"}
    )
    assert parsed.created_at == "2026-01-02T03:04:05Z"
    assert parsed.updated_at == "2026-01-02T03:04:05Z"


def test_limits_are_inclusive() -> None:
    parsed = parse_recording_metadata(
        {
            "title": "t" * MAX_TITLE_LENGTH,
            "notes": "n" * MAX_NOTES_LENGTH,
            "tags": [f"tag{i}" for i in range(MAX_TAG_COUNT)] + ["TAG0"],
        }
    )
    assert len(parsed.title) == MAX_TITLE_LENGTH
    assert len(parsed.notes) == MAX_NOTES_LENGTH
    assert len(parsed.tags) == MAX_TAG_COUNT
    assert parse_recording_metadata({"tags": ["x" * MAX_TAG_LENGTH]}).tags == ("x" * MAX_TAG_LENGTH,)


def test_limits_apply_after_normalization() -> None:
    padded_tag = "  " + "x" * MAX_TAG_LENGTH + "  "
    assert parse_recording_metadata({"tags": [padded_tag]}).tags == ("x" * MAX_TAG_LENGTH,)
    padded_title = " " + "t" * MAX_TITLE_LENGTH + " "
    assert parse_recording_metadata({"title": padded_title}).title == "t" * MAX_TITLE_LENGTH
    blank_tags = [f"t{i}" for i in range(MAX_TAG_COUNT)] + ["", "   "]
    assert len(parse_recording_metadata({"tags": blank_tags}).tags) == MAX_TAG_COUNT


@pytest.mark.parametrize(
    ("metadata", "message"),
    [
        ("not an object", "metadata must be an object"),
        (["title"], "metadata must be an object"),
        ({"title": 5}, "title must be a string"),
        ({"title": "t" * (MAX_TITLE_LENGTH + 1)}, "title must be at most 120 characters"),
        ({"title": "two\nlines"}, "title must be a single line"),
        ({"title": "tab\there"}, "title must not contain control characters"),
        ({"title": "bad \ud800"}, "title contains invalid Unicode"),
        ({"notes": "bad \udc80"}, "notes contains invalid Unicode"),
        ({"tags": ["ok", "be\x07ll"]}, r"tag #2 must not contain control characters"),
        ({"tags": ["\ud800"]}, r"tag #1 contains invalid Unicode"),
        ({"notes": ["n"]}, "notes must be a string"),
        ({"notes": "n" * (MAX_NOTES_LENGTH + 1)}, "notes must be at most 2000 characters"),
        ({"tags": "work, game"}, "tags must be a list"),
        ({"tags": ["ok", 7]}, r"tag #2 must be a string"),
        ({"tags": ["x" * (MAX_TAG_LENGTH + 1)]}, "must be at most 32 characters"),
        ({"tags": [f"t{i}" for i in range(MAX_TAG_COUNT + 1)]}, "at most 20 tags"),
        ({"created_at": 1735000000}, "created_at must be a string"),
        ({"created_at": "yesterday"}, "created_at must be an ISO-8601"),
        ({"created_at": "2026-01-02T03:04:05"}, "created_at must include a UTC offset"),
        ({"updated_at": "2026-13-40T00:00:00Z"}, "updated_at must be an ISO-8601"),
    ],
)
def test_invalid_metadata_is_rejected_with_a_clear_message(metadata: object, message: str) -> None:
    with pytest.raises(RecordingValidationError, match=message):
        parse_recording_payload(_payload_with_metadata(metadata))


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
