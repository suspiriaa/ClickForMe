import dataclasses
import json
import logging
import sys
from pathlib import Path

import pytest

from clickforme import settings
from clickforme.i18n import LANGUAGE_OPTIONS
from clickforme.settings import AppSettings, load_settings, save_settings


def write_raw(path: Path, payload) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


# --- AppSettings -----------------------------------------------------------


def test_defaults_match_ui_defaults() -> None:
    assert AppSettings() == AppSettings(
        language="tr",
        human_enabled=True,
        random_offset=2.0,
        loop_enabled=True,
        window_geometry="",
        minimize_to_tray=False,
        onboarding_completed=False,
    )


def test_app_settings_is_immutable() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        AppSettings().language = "en"  # type: ignore[misc]


# --- load_settings: missing / broken input ---------------------------------


def test_load_missing_file_returns_defaults(tmp_path: Path) -> None:
    assert load_settings(tmp_path / "nope.json") == AppSettings()


def test_load_corrupt_json_returns_defaults_and_warns(tmp_path: Path, caplog) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="clickforme.settings"):
        assert load_settings(path) == AppSettings()

    assert any("settings" in record.getMessage().lower() for record in caplog.records)


def test_load_non_utf8_bytes_returns_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(b"\xff\xfe\x00garbage")

    assert load_settings(path) == AppSettings()


def test_load_non_object_json_returns_defaults(tmp_path: Path) -> None:
    path = write_raw(tmp_path / "settings.json", ["tr", True])

    assert load_settings(path) == AppSettings()


def test_load_directory_path_returns_defaults(tmp_path: Path) -> None:
    assert load_settings(tmp_path) == AppSettings()


def test_load_oversized_file_returns_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"language": "en", "pad": "x" * (settings.MAX_SETTINGS_BYTES + 1)}), encoding="utf-8")

    assert load_settings(path) == AppSettings()


# --- load_settings: field handling -----------------------------------------


def test_load_partial_file_keeps_known_values_and_defaults_the_rest(tmp_path: Path) -> None:
    path = write_raw(tmp_path / "settings.json", {"language": "de", "loop_enabled": False})

    assert load_settings(path) == AppSettings(language="de", loop_enabled=False)


def test_load_ignores_unknown_keys(tmp_path: Path) -> None:
    path = write_raw(tmp_path / "settings.json", {"language": "en", "future_flag": 1})

    assert load_settings(path) == AppSettings(language="en")


@pytest.mark.parametrize("code", sorted(set(LANGUAGE_OPTIONS.values())))
def test_load_accepts_every_supported_language(tmp_path: Path, code: str) -> None:
    path = write_raw(tmp_path / "settings.json", {"language": code})

    assert load_settings(path).language == code


def test_load_normalizes_language_case(tmp_path: Path) -> None:
    path = write_raw(tmp_path / "settings.json", {"language": " EN "})

    assert load_settings(path).language == "en"


@pytest.mark.parametrize("value", ["xx", "", 42, None])
def test_load_unknown_language_falls_back_to_default(tmp_path: Path, value, caplog) -> None:
    path = write_raw(tmp_path / "settings.json", {"language": value})

    with caplog.at_level(logging.WARNING, logger="clickforme.settings"):
        assert load_settings(path).language == "tr"

    assert caplog.records


@pytest.mark.parametrize(
    ("value", "expected"),
    [(5, 5.0), (7.5, 7.5), (0, 0.0), (50, 50.0), (120, 50.0), (-3, 0.0)],
)
def test_load_clamps_random_offset(tmp_path: Path, value, expected: float) -> None:
    path = write_raw(tmp_path / "settings.json", {"random_offset": value})

    assert load_settings(path).random_offset == expected


@pytest.mark.parametrize("value", ["abc", "5", True, None, [1]])
def test_load_non_numeric_random_offset_falls_back(tmp_path: Path, value) -> None:
    path = write_raw(tmp_path / "settings.json", {"random_offset": value})

    assert load_settings(path).random_offset == 2.0


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_load_non_finite_random_offset_falls_back(tmp_path: Path, literal: str) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"random_offset": %s}' % literal, encoding="utf-8")

    assert load_settings(path).random_offset == 2.0


@pytest.mark.parametrize("field", ["human_enabled", "loop_enabled"])
@pytest.mark.parametrize("value", ["yes", 1, 0, None])
def test_load_non_bool_flags_fall_back(tmp_path: Path, field: str, value) -> None:
    path = write_raw(tmp_path / "settings.json", {field: value})

    assert getattr(load_settings(path), field) is True


@pytest.mark.parametrize("field", ["minimize_to_tray", "onboarding_completed"])
@pytest.mark.parametrize("value", ["true", 1, None])
def test_load_non_bool_off_by_default_flags_fall_back(tmp_path: Path, field: str, value) -> None:
    path = write_raw(tmp_path / "settings.json", {field: value})

    assert getattr(load_settings(path), field) is False


@pytest.mark.parametrize("field", ["minimize_to_tray", "onboarding_completed"])
def test_load_keeps_off_by_default_flags_when_set(tmp_path: Path, field: str) -> None:
    path = write_raw(tmp_path / "settings.json", {field: True})

    assert getattr(load_settings(path), field) is True


@pytest.mark.parametrize("geometry", ["1120x760", "1120x760+10+20", "800x600+-1920+0", "800x600-5-5"])
def test_load_keeps_valid_window_geometry(tmp_path: Path, geometry: str) -> None:
    path = write_raw(tmp_path / "settings.json", {"window_geometry": geometry})

    assert load_settings(path).window_geometry == geometry


@pytest.mark.parametrize("geometry", ["garbage", "1120x", "0x0", "x760+1+1", 1120, "1120x760+1"])
def test_load_rejects_invalid_window_geometry(tmp_path: Path, geometry) -> None:
    path = write_raw(tmp_path / "settings.json", {"window_geometry": geometry})

    assert load_settings(path).window_geometry == ""


# --- save_settings -----------------------------------------------------------


def test_save_then_load_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    original = AppSettings(
        language="fr",
        human_enabled=False,
        random_offset=4.5,
        loop_enabled=False,
        window_geometry="1000x700+5+5",
        minimize_to_tray=True,
        onboarding_completed=True,
    )

    save_settings(original, path)

    assert load_settings(path) == original


def test_save_creates_missing_parent_directories(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "settings.json"

    save_settings(AppSettings(language="en"), path)

    assert load_settings(path).language == "en"


def test_save_writes_versioned_json_without_temp_leftovers(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"

    save_settings(AppSettings(), path)
    save_settings(AppSettings(language="es"), path)

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["version"] == settings.SETTINGS_VERSION
    assert payload["language"] == "es"
    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"]


def test_save_sanitizes_invalid_values(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"

    save_settings(AppSettings(language="zz", random_offset=999.0, window_geometry="bad"), path)

    assert load_settings(path) == AppSettings(random_offset=50.0)


def test_save_failure_keeps_previous_file_and_cleans_temp(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "settings.json"
    save_settings(AppSettings(language="en"), path)

    def broken_replace(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(settings.os, "replace", broken_replace)

    with pytest.raises(OSError):
        save_settings(AppSettings(language="de"), path)

    assert load_settings(path).language == "en"
    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"]


# --- settings location / portable mode ---------------------------------------


@pytest.fixture
def frozen_exe(tmp_path: Path, monkeypatch) -> Path:
    exe_dir = tmp_path / "ClickForMe"
    exe_dir.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "ClickForMe.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(exe_dir / "_internal"), raising=False)
    monkeypatch.delenv(settings.PORTABLE_ENV, raising=False)
    return exe_dir


def test_settings_dir_uses_appdata_when_not_portable(frozen_exe: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))

    assert settings.is_portable_mode() is False
    assert settings.settings_dir() == tmp_path / "Roaming" / "ClickForMe"


def test_settings_dir_uses_exe_dir_with_marker_file(frozen_exe: Path) -> None:
    (frozen_exe / settings.PORTABLE_MARKER).write_text("", encoding="utf-8")

    assert settings.is_portable_mode() is True
    assert settings.settings_dir() == frozen_exe


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_settings_dir_uses_exe_dir_with_env_flag(frozen_exe: Path, monkeypatch, value: str) -> None:
    monkeypatch.setenv(settings.PORTABLE_ENV, value)

    assert settings.is_portable_mode() is True
    assert settings.settings_dir() == frozen_exe


@pytest.mark.parametrize("value", ["0", "", "no"])
def test_falsy_env_flag_does_not_enable_portable_mode(frozen_exe: Path, monkeypatch, value: str) -> None:
    monkeypatch.setenv(settings.PORTABLE_ENV, value)

    assert settings.is_portable_mode() is False


def test_settings_dir_falls_back_without_appdata(frozen_exe: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setattr(settings.Path, "home", classmethod(lambda cls: tmp_path))

    assert settings.settings_dir() == tmp_path / "AppData" / "Roaming" / "ClickForMe"


def test_settings_path_and_default_load_save(frozen_exe: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))

    assert settings.settings_path() == tmp_path / "Roaming" / "ClickForMe" / "settings.json"

    save_settings(AppSettings(language="it"))

    assert load_settings() == AppSettings(language="it")


# --- review follow-ups ---------------------------------------------------------


def test_load_huge_integer_offset_clamps_and_keeps_other_fields(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"language": "en", "random_offset": 1%s}' % ("0" * 400), encoding="utf-8")

    assert load_settings(path) == AppSettings(language="en", random_offset=50.0)


def test_save_huge_integer_offset_does_not_raise(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"

    save_settings(AppSettings(random_offset=-(10**400)), path)  # type: ignore[arg-type]

    assert load_settings(path).random_offset == 0.0


def test_load_accepts_utf8_bom(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"language": "ru"}).encode("utf-8"))

    assert load_settings(path).language == "ru"


def test_load_rejects_non_ascii_digits_in_geometry(tmp_path: Path) -> None:
    path = write_raw(tmp_path / "settings.json", {"window_geometry": "1\u0662\u0663x600"})

    assert load_settings(path).window_geometry == ""
