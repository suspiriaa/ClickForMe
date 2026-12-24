from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import pytest

from clickforme import presets as presets_module
from clickforme import serializer as serializer_module
from clickforme.presets import (
    MAX_NAME_LENGTH,
    MAX_PRESETS,
    PRESET_FILE_SUFFIX,
    PlaybackPreset,
    PresetLibrary,
    PresetValidationError,
    export_presets,
    import_presets,
    load_presets,
    make_preset,
    presets_path,
    save_presets,
)


def preset(name: str, *, human: bool = True, offset: float = 2.0, loop: bool = False) -> PlaybackPreset:
    return make_preset(name, human_enabled=human, random_offset=offset, loop_enabled=loop)


def write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def preset_file(entries: list[object], **header: object) -> dict[str, object]:
    return {"app": "Click For Me", "kind": "playback-presets", "version": 1, **header, "presets": entries}


def entry(name: str, **overrides: object) -> dict[str, object]:
    return {"name": name, "human_enabled": True, "random_offset": 3.5, "loop_enabled": False, **overrides}


# --- make_preset / validation ---------------------------------------------------


def test_make_preset_trims_the_name_and_stores_the_offset_as_float() -> None:
    made = make_preset("  Fast farm  ", human_enabled=False, random_offset=5, loop_enabled=True)
    assert made == PlaybackPreset(name="Fast farm", human_enabled=False, random_offset=5.0, loop_enabled=True)
    assert isinstance(made.random_offset, float)


def test_limits_are_inclusive() -> None:
    assert preset("n" * MAX_NAME_LENGTH).name == "n" * MAX_NAME_LENGTH
    assert preset("low", offset=0).random_offset == 0.0
    assert preset("high", offset=50).random_offset == 50.0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"name": ""}, "name must not be empty"),
        ({"name": "   "}, "name must not be empty"),
        ({"name": "n" * (MAX_NAME_LENGTH + 1)}, "at most 40 characters"),
        ({"name": "two\nlines"}, "single line"),
        ({"name": "tab\there"}, "control characters"),
        ({"name": "bad \ud800"}, "invalid Unicode"),
        ({"name": 7}, "name must be a string"),
        ({"human_enabled": 1}, "human_enabled must be true or false"),
        ({"loop_enabled": "yes"}, "loop_enabled must be true or false"),
        ({"random_offset": True}, "random_offset must be a number"),
        ({"random_offset": "2"}, "random_offset must be a number"),
        ({"random_offset": math.nan}, "random_offset must be a number"),
        ({"random_offset": math.inf}, "random_offset must be a number"),
        ({"random_offset": -0.1}, "between 0 and 50"),
        ({"random_offset": 50.5}, "between 0 and 50"),
    ],
)
def test_invalid_values_are_rejected_with_a_clear_message(kwargs: dict[str, object], message: str) -> None:
    values = {"name": "ok", "human_enabled": True, "random_offset": 1.0, "loop_enabled": False, **kwargs}
    with pytest.raises(PresetValidationError, match=message):
        make_preset(
            values["name"],
            human_enabled=values["human_enabled"],
            random_offset=values["random_offset"],
            loop_enabled=values["loop_enabled"],
        )


# --- PresetLibrary --------------------------------------------------------------


def test_library_lists_presets_sorted_by_name_ignoring_case() -> None:
    library = PresetLibrary.from_presets([preset("beta"), preset("Alpha"), preset("gamma")])
    assert library.names() == ["Alpha", "beta", "gamma"]
    assert [item.name for item in library] == ["Alpha", "beta", "gamma"]
    assert len(library) == 3


def test_library_rejects_duplicate_names_ignoring_case() -> None:
    with pytest.raises(PresetValidationError, match="more than once"):
        PresetLibrary.from_presets([preset("Farm"), preset("FARM")])


def test_get_and_contains_ignore_case() -> None:
    library = PresetLibrary.from_presets([preset("Farm", offset=4)])
    assert library.get("fARM").random_offset == 4.0
    assert "farm" in library
    assert library.get("missing") is None


def test_save_adds_a_new_preset_and_leaves_the_original_library_alone() -> None:
    empty = PresetLibrary()
    library = empty.save(preset("Farm"))
    assert library.names() == ["Farm"]
    assert empty.names() == []


def test_save_replaces_a_preset_with_the_same_name_ignoring_case() -> None:
    library = PresetLibrary.from_presets([preset("Farm", offset=1)]).save(preset("FARM", offset=9))
    assert library.names() == ["FARM"]
    assert library.get("farm").random_offset == 9.0


def test_save_validates_a_hand_built_preset() -> None:
    with pytest.raises(PresetValidationError, match="between 0 and 50"):
        PresetLibrary().save(PlaybackPreset(name="x", human_enabled=True, random_offset=99.0, loop_enabled=False))


def test_library_holds_at_most_max_presets_but_can_still_replace() -> None:
    full = PresetLibrary.from_presets([preset(f"p{i:02}") for i in range(MAX_PRESETS)])
    with pytest.raises(PresetValidationError, match="at most 50 presets"):
        full.save(preset("one more"))
    assert full.save(preset("P00", offset=7)).get("p00").random_offset == 7.0


def test_remove_ignores_case_and_reports_a_missing_name() -> None:
    library = PresetLibrary.from_presets([preset("Farm"), preset("Boss")])
    assert library.remove("farm").names() == ["Boss"]
    with pytest.raises(KeyError):
        library.remove("missing")


def test_rename_keeps_the_values_and_checks_for_collisions() -> None:
    library = PresetLibrary.from_presets([preset("Farm", offset=6), preset("Boss")])
    renamed = library.rename("farm", "  Night farm ")
    assert renamed.names() == ["Boss", "Night farm"]
    assert renamed.get("Night farm").random_offset == 6.0
    assert library.rename("Farm", "FARM").names() == ["Boss", "FARM"]
    with pytest.raises(PresetValidationError, match="already exists"):
        library.rename("Farm", "boss")
    with pytest.raises(KeyError):
        library.rename("missing", "x")
    with pytest.raises(PresetValidationError, match="name must not be empty"):
        library.rename("Farm", " ")


def test_imported_presets_get_a_number_when_their_name_is_taken() -> None:
    library = PresetLibrary.from_presets([preset("Farm"), preset("Farm (2)")])
    merged, added = library.with_imported([preset("farm", offset=1), preset("Boss"), preset("FARM", offset=3)])
    assert [item.name for item in added] == ["farm (3)", "Boss", "FARM (4)"]
    assert merged.names() == ["Boss", "Farm", "Farm (2)", "farm (3)", "FARM (4)"]
    assert merged.get("farm (3)").random_offset == 1.0


def test_numbered_names_are_shortened_to_fit_the_length_limit() -> None:
    long_name = "x" * MAX_NAME_LENGTH
    _merged, added = PresetLibrary.from_presets([preset(long_name)]).with_imported([preset(long_name)])
    assert added[0].name == "x" * (MAX_NAME_LENGTH - 4) + " (2)"
    assert len(added[0].name) == MAX_NAME_LENGTH


def test_import_that_would_overflow_the_library_changes_nothing() -> None:
    library = PresetLibrary.from_presets([preset(f"p{i:02}") for i in range(MAX_PRESETS - 1)])
    with pytest.raises(PresetValidationError, match="at most 50 presets"):
        library.with_imported([preset("a"), preset("b")])
    assert len(library) == MAX_PRESETS - 1


# --- export / import --------------------------------------------------------------


def test_export_then_import_round_trips(tmp_path: Path) -> None:
    original = [preset("Farm", human=False, offset=12.5, loop=True), preset("Boss")]
    target = export_presets(tmp_path / f"mine{PRESET_FILE_SUFFIX}", original)

    raw = json.loads(target.read_text(encoding="utf-8"))
    assert {key: raw[key] for key in ("app", "kind", "version")} == {
        "app": "Click For Me",
        "kind": "playback-presets",
        "version": 1,
    }
    assert import_presets(target) == sorted(original, key=lambda item: item.name.casefold())


def test_import_ignores_unknown_fields_and_accepts_a_bom(tmp_path: Path) -> None:
    path = tmp_path / "shared.cfm-presets.json"
    payload = preset_file([entry("Farm", color="red")], exported_by="someone")
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(payload).encode("utf-8"))
    assert import_presets(path) == [preset("Farm", offset=3.5)]


def test_duplicate_names_inside_one_file_are_numbered(tmp_path: Path) -> None:
    path = write_json(tmp_path / "dupes.cfm-presets.json", preset_file([entry("Farm"), entry("farm")]))
    assert [item.name for item in import_presets(path)] == ["Farm", "farm (2)"]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("not json at all", "not a valid preset file"),
        ([1, 2], "not a valid preset file"),
        ({"app": "Click For Me", "version": 2, "actions": []}, "not a ClickForMe preset file"),
        (preset_file([], app="Other App"), "not a ClickForMe preset file"),
        (preset_file([], version=2), "newer version"),
        (preset_file([], version="one"), "version must be a whole number"),
        ({"app": "Click For Me", "kind": "playback-presets", "version": 1}, "presets must be a list"),
        (preset_file([entry("ok"), entry("bad", random_offset=80)]), r"Preset #2: random_offset must be between 0 and 50"),
        (preset_file(["just a name"]), r"Preset #1: must be an object"),
        (preset_file([entry(f"p{i}") for i in range(MAX_PRESETS + 1)]), "at most 50 presets"),
    ],
)
def test_import_rejects_bad_files_with_a_clear_message(tmp_path: Path, payload: object, message: str) -> None:
    path = tmp_path / "bad.cfm-presets.json"
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        write_json(path, payload)
    with pytest.raises(PresetValidationError, match=message):
        import_presets(path)


def test_import_refuses_oversized_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(presets_module, "MAX_PRESET_FILE_BYTES", 100)
    path = write_json(tmp_path / "big.cfm-presets.json", preset_file([entry("x" * 30) for _ in range(3)]))
    with pytest.raises(PresetValidationError, match="too large"):
        import_presets(path)


def test_import_of_a_missing_file_raises_os_error(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        import_presets(tmp_path / "nope.cfm-presets.json")


def test_export_validates_before_writing(tmp_path: Path) -> None:
    target = tmp_path / "out.cfm-presets.json"
    with pytest.raises(PresetValidationError, match="more than once"):
        export_presets(target, [preset("Farm"), preset("farm")])
    assert not target.exists()


# --- presets.json in the settings folder -----------------------------------------


@pytest.fixture
def settings_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "settings"
    monkeypatch.setattr(presets_module, "settings_dir", lambda: folder)
    return folder


def test_presets_live_next_to_the_settings(settings_folder: Path) -> None:
    assert presets_path() == settings_folder / "presets.json"


def test_save_then_load_round_trips_and_creates_the_folder(settings_folder: Path) -> None:
    saved = [preset("Farm", offset=4), preset("Boss", loop=True)]
    target = save_presets(None, saved)
    assert target == settings_folder / "presets.json"
    assert load_presets() == sorted(saved, key=lambda item: item.name.casefold())


def test_save_writes_atomically(settings_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = save_presets(None, [preset("Old")])
    before = target.read_bytes()

    def fail_replace(*_args: object) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr(serializer_module.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        save_presets(None, [preset("New")])
    assert target.read_bytes() == before
    assert sorted(path.name for path in settings_folder.iterdir()) == ["presets.json"]


def test_load_without_a_file_returns_an_empty_list(settings_folder: Path) -> None:
    assert load_presets() == []


@pytest.mark.parametrize(
    "content",
    [b"{ broken json", b"\xff\xfe not utf-8", b"[1, 2, 3]", json.dumps({"app": "Other"}).encode()],
)
def test_load_of_a_broken_file_logs_and_returns_an_empty_list(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, content: bytes
) -> None:
    path = tmp_path / "presets.json"
    path.write_bytes(content)
    caplog.set_level(logging.WARNING, logger="clickforme.presets")
    assert load_presets(path) == []
    assert "presets" in caplog.text.lower()


def test_load_keeps_the_valid_presets_of_a_partly_broken_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    entries = [entry("Good"), entry("Bad", random_offset=500), entry("good"), "junk", entry("Other")]
    path = write_json(tmp_path / "presets.json", preset_file(entries))
    caplog.set_level(logging.WARNING, logger="clickforme.presets")
    assert [item.name for item in load_presets(path)] == ["Good", "Other"]
    assert caplog.text.count("Skipping") == 3


def test_load_keeps_only_the_first_max_presets(tmp_path: Path) -> None:
    path = write_json(tmp_path / "presets.json", preset_file([entry(f"p{i:03}") for i in range(MAX_PRESETS + 5)]))
    assert len(load_presets(path)) == MAX_PRESETS


def test_load_never_raises_even_for_a_directory(tmp_path: Path) -> None:
    assert load_presets(tmp_path) == []
