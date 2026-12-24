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
    PresetNotFoundError,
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


def by_name(presets: list[PlaybackPreset]) -> list[PlaybackPreset]:
    return sorted(presets, key=lambda item: item.name.casefold())


# --- PlaybackPreset rules --------------------------------------------------------


def test_make_preset_trims_the_name_and_stores_the_offset_as_float() -> None:
    made = make_preset("  Fast farm  ", human_enabled=False, random_offset=5, loop_enabled=True)
    assert made == PlaybackPreset(name="Fast farm", human_enabled=False, random_offset=5.0, loop_enabled=True)
    assert isinstance(made.random_offset, float)


def test_a_preset_validates_itself_however_it_is_built() -> None:
    with pytest.raises(PresetValidationError, match="from 0 to 50"):
        PlaybackPreset(name="x", human_enabled=True, random_offset=99.0, loop_enabled=False)


def test_names_are_unicode_normalized() -> None:
    composed = preset("Caf\u00e9")
    decomposed = preset("Cafe\u0301")
    assert composed.name == decomposed.name == "Caf\u00e9"


def test_limits_are_inclusive() -> None:
    assert preset("n" * MAX_NAME_LENGTH).name == "n" * MAX_NAME_LENGTH
    assert preset("low", offset=0).random_offset == 0.0
    assert preset("high", offset=50).random_offset == 50.0


def test_joiners_used_by_some_scripts_and_emoji_are_allowed() -> None:
    assert preset("می\u200cخواهم").name == "می\u200cخواهم"
    assert preset("\U0001f468\u200d\U0001f4bb").name == "\U0001f468\u200d\U0001f4bb"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"name": ""}, "name must not be empty"),
        ({"name": "   "}, "name must not be empty"),
        ({"name": "n" * (MAX_NAME_LENGTH + 1)}, "at most 40 characters"),
        ({"name": "two\nlines"}, "single line"),
        ({"name": "tab\there"}, "invisible"),
        ({"name": "\u200bFarm"}, "invisible"),
        ({"name": "\u202eFarm"}, "invisible"),
        ({"name": "bad \ud800"}, "cannot be saved"),
        ({"name": 7}, "name must be text"),
        ({"human_enabled": 1}, "human-like clicks setting must be on or off"),
        ({"loop_enabled": "yes"}, "loop setting must be on or off"),
        ({"random_offset": True}, "random offset must be a number"),
        ({"random_offset": "2"}, "random offset must be a number"),
        ({"random_offset": math.nan}, "random offset must be a number"),
        ({"random_offset": math.inf}, r"from 0 to 50 \(got inf\)"),
        ({"random_offset": 10**400}, r"from 0 to 50 \(got a very large number\)"),
        ({"random_offset": -0.1}, r"from 0 to 50 \(got -0.1\)"),
        ({"random_offset": 50.5}, "from 0 to 50"),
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


def test_library_rejects_duplicate_names_ignoring_case_and_normalization() -> None:
    with pytest.raises(PresetValidationError, match="more than once"):
        PresetLibrary.from_presets([preset("Farm"), preset("FARM")])
    with pytest.raises(PresetValidationError, match="more than once"):
        PresetLibrary.from_presets([preset("Caf\u00e9"), preset("CAFE\u0301")])


def test_library_rejects_things_that_are_not_presets() -> None:
    with pytest.raises(PresetValidationError, match="not a preset"):
        PresetLibrary(("Farm",))  # type: ignore[arg-type]


def test_get_and_contains_ignore_case() -> None:
    library = PresetLibrary.from_presets([preset("Straße", offset=4)])
    assert library.get("STRASSE").random_offset == 4.0
    assert "straße" in library
    assert library.get("missing") is None


def test_add_or_replace_adds_a_new_preset_and_leaves_the_original_library_alone() -> None:
    empty = PresetLibrary()
    library = empty.add_or_replace(preset("Farm"))
    assert library.names() == ["Farm"]
    assert empty.names() == []


def test_add_or_replace_replaces_a_preset_with_the_same_name_ignoring_case() -> None:
    library = PresetLibrary.from_presets([preset("Farm", offset=1)]).add_or_replace(preset("FARM", offset=9))
    assert library.names() == ["FARM"]
    assert library.get("farm").random_offset == 9.0


def test_library_holds_at_most_max_presets_but_can_still_replace() -> None:
    full = PresetLibrary.from_presets([preset(f"p{i:02}") for i in range(MAX_PRESETS)])
    with pytest.raises(PresetValidationError, match="at most 50 presets"):
        full.add_or_replace(preset("one more"))
    assert full.add_or_replace(preset("P00", offset=7)).get("p00").random_offset == 7.0


def test_remove_ignores_case_and_reports_a_missing_name_readably() -> None:
    library = PresetLibrary.from_presets([preset("Farm"), preset("Boss")])
    assert library.remove("farm").names() == ["Boss"]
    with pytest.raises(PresetNotFoundError) as raised:
        library.remove("missing")
    assert isinstance(raised.value, KeyError)
    assert str(raised.value) == 'There is no preset named "missing".'


def test_rename_keeps_the_values_and_checks_for_collisions() -> None:
    library = PresetLibrary.from_presets([preset("Farm", offset=6), preset("Boss")])
    renamed = library.rename("farm", "  Night farm ")
    assert renamed.names() == ["Boss", "Night farm"]
    assert renamed.get("Night farm").random_offset == 6.0
    assert library.rename("Farm", "FARM").names() == ["Boss", "FARM"]
    with pytest.raises(PresetValidationError, match="already exists"):
        library.rename("Farm", "boss")
    with pytest.raises(PresetNotFoundError):
        library.rename("missing", "x")
    with pytest.raises(PresetValidationError, match="name must not be empty"):
        library.rename("Farm", " ")


def test_imported_presets_get_a_number_when_their_name_is_taken() -> None:
    library = PresetLibrary.from_presets([preset("Farm"), preset("Farm (2)")])
    merged, added = library.with_imported([preset("farm", offset=1), preset("Boss"), preset("FARM", offset=3)])
    assert [item.name for item in added] == ["farm (3)", "Boss", "FARM (4)"]
    assert merged.names() == ["Boss", "Farm", "Farm (2)", "farm (3)", "FARM (4)"]
    assert merged.get("farm (3)").random_offset == 1.0


def test_duplicates_inside_one_file_are_numbered_only_once(tmp_path: Path) -> None:
    path = write_json(tmp_path / "dupes.cfm-presets.json", preset_file([entry("Farm"), entry("farm")]))
    imported = import_presets(path)
    assert [item.name for item in imported] == ["Farm", "farm"]
    _merged, added = PresetLibrary.from_presets([preset("Farm")]).with_imported(imported)
    assert [item.name for item in added] == ["Farm (2)", "farm (3)"]


def test_numbered_names_are_shortened_to_fit_the_length_limit() -> None:
    long_name = "x" * MAX_NAME_LENGTH
    library = PresetLibrary.from_presets([preset(long_name)])
    _merged, added = library.with_imported([preset(long_name) for _ in range(10)])
    assert added[0].name == "x" * (MAX_NAME_LENGTH - 4) + " (2)"
    assert added[-1].name == "x" * (MAX_NAME_LENGTH - 5) + " (11)"
    assert all(len(item.name) == MAX_NAME_LENGTH for item in added)
    assert len({item.name.casefold() for item in added}) == len(added)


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
    assert import_presets(target) == by_name(original)


def test_import_ignores_unknown_fields_and_accepts_a_bom(tmp_path: Path) -> None:
    path = tmp_path / "shared.cfm-presets.json"
    payload = preset_file([entry("Farm", color="red")], exported_by="someone")
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(payload).encode("utf-8"))
    assert import_presets(path) == [preset("Farm", offset=3.5)]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("not json at all", r"not valid JSON \(line 1, column 1\)"),
        (b"\xff\xfe\x00broken", "not UTF-8 text"),
        pytest.param("[" * 100_000, "nested too deeply", id="deeply-nested"),
        ([1, 2], "not a ClickForMe preset file"),
        ({"app": "Click For Me", "version": 2, "actions": []}, "not a ClickForMe preset file"),
        (preset_file([], app="Other App"), "not a ClickForMe preset file"),
        (preset_file([], version=2), "newer version"),
        (preset_file([], version=0), "version is not valid"),
        (preset_file([], version="one"), "version is not valid"),
        ({"app": "Click For Me", "kind": "playback-presets", "version": 1}, "has no preset list"),
        (preset_file([entry("ok"), entry("Boss", random_offset=80)]), r'Preset #2 \("Boss"\): The random offset'),
        (preset_file([entry("ok"), entry("Big", random_offset=10**400)]), r"Preset #2 .*very large number"),
        (preset_file([{"name": "Farm"}]), r'Preset #1 \("Farm"\): It is missing the human-like clicks setting'),
        (preset_file(["just a name"]), r"Preset #1: It is not a preset entry"),
        (preset_file([entry(f"p{i}") for i in range(MAX_PRESETS + 1)]), "at most 50 presets"),
    ],
)
def test_import_rejects_bad_files_with_a_clear_message(tmp_path: Path, payload: object, message: str) -> None:
    path = tmp_path / "bad.cfm-presets.json"
    if isinstance(payload, bytes):
        path.write_bytes(payload)
    elif isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        write_json(path, payload)
    with pytest.raises(PresetValidationError, match=message):
        import_presets(path)


def huge_number_file(path: Path) -> Path:
    # json.loads raises a plain ValueError (not JSONDecodeError) for integers past Python's digit limit.
    entry_text = '{"name": "x", "human_enabled": true, "random_offset": 1' + "0" * 5000 + ', "loop_enabled": false}'
    path.write_text(
        '{"app": "Click For Me", "kind": "playback-presets", "version": 1, "presets": [' + entry_text + "]}",
        encoding="utf-8",
    )
    return path


def test_import_of_a_number_too_long_to_read_is_a_validation_error(tmp_path: Path) -> None:
    path = huge_number_file(tmp_path / "huge.cfm-presets.json")
    with pytest.raises(PresetValidationError, match="cannot read"):
        import_presets(path)


def test_load_of_a_number_too_long_to_read_returns_an_empty_list(tmp_path: Path) -> None:
    path = huge_number_file(tmp_path / "presets.json")
    assert load_presets(path) == []
    assert len(backups(tmp_path)) == 1


def test_import_refuses_oversized_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(presets_module, "MAX_PRESET_FILE_BYTES", 100)
    path = write_json(tmp_path / "big.cfm-presets.json", preset_file([entry("x" * 30) for _ in range(3)]))
    with pytest.raises(PresetValidationError, match="too large"):
        import_presets(path)


def test_import_of_a_missing_file_raises_os_error(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        import_presets(tmp_path / "nope.cfm-presets.json")


def test_export_validates_before_writing_and_keeps_the_old_file(tmp_path: Path) -> None:
    target = tmp_path / "out.cfm-presets.json"
    export_presets(target, [preset("Old")])
    before = target.read_bytes()
    with pytest.raises(PresetValidationError, match="more than once"):
        export_presets(target, [preset("Farm"), preset("farm")])
    assert target.read_bytes() == before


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
    assert load_presets() == by_name(saved)


def test_save_validates_before_creating_the_folder(settings_folder: Path) -> None:
    with pytest.raises(PresetValidationError):
        save_presets(None, [preset("Farm"), preset("farm")])
    assert not settings_folder.exists()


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
    assert not settings_folder.exists()


def backups(folder: Path) -> list[Path]:
    return sorted(folder.glob("presets.json.*.bad"))


@pytest.mark.parametrize(
    "content",
    [
        b"{ broken json",
        b"\xff\xfe not utf-8",
        b"[1, 2, 3]",
        pytest.param(b"[" * 100_000, id="deeply-nested"),
        json.dumps({"app": "Other"}).encode(),
        json.dumps(preset_file([entry("Future")], version=2)).encode(),
    ],
)
def test_load_of_an_unusable_file_logs_keeps_a_copy_and_returns_an_empty_list(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, content: bytes
) -> None:
    path = tmp_path / "presets.json"
    path.write_bytes(content)
    caplog.set_level(logging.WARNING, logger="clickforme.presets")

    assert load_presets(path) == []

    assert "Could not load presets from" in caplog.text
    [backup] = backups(tmp_path)
    assert backup.read_bytes() == content
    assert path.read_bytes() == content


def test_load_keeps_the_valid_presets_of_a_partly_broken_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    entries = [
        entry("Good"),
        entry("Bad", random_offset=500),
        entry("good"),
        "junk",
        entry("Huge", random_offset=10**400),
        entry("Other"),
    ]
    path = write_json(tmp_path / "presets.json", preset_file(entries))
    caplog.set_level(logging.WARNING, logger="clickforme.presets")

    assert [item.name for item in load_presets(path)] == ["Good", "Other"]
    assert caplog.text.count("Skipping preset") == 4
    assert len(backups(tmp_path)) == 1


def test_load_keeps_only_the_first_max_presets_and_a_copy_of_the_rest(tmp_path: Path) -> None:
    path = write_json(tmp_path / "presets.json", preset_file([entry(f"p{i:03}") for i in range(MAX_PRESETS + 5)]))
    assert len(load_presets(path)) == MAX_PRESETS
    assert len(backups(tmp_path)) == 1


def test_a_clean_load_makes_no_copy(tmp_path: Path) -> None:
    path = write_json(tmp_path / "presets.json", preset_file([entry("Farm")]))
    assert [item.name for item in load_presets(path)] == ["Farm"]
    assert backups(tmp_path) == []


def test_load_never_raises_even_for_a_directory(tmp_path: Path) -> None:
    assert load_presets(tmp_path) == []
