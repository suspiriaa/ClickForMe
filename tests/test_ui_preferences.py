from __future__ import annotations

import logging
import tkinter as tk

import pytest

from clickforme.settings import AppSettings
from clickforme.ui_layout import create_ui_variables
from clickforme.ui_preferences import SettingsPersistence

SAVED_SETTINGS = AppSettings(
    language="en",
    human_enabled=False,
    random_offset=7.5,
    loop_enabled=False,
    window_geometry="1000x700+10+20",
    minimize_to_tray=True,
    onboarding_completed=True,
)


def echo_translate(key: str, **_kwargs) -> str:
    return f"<{key}>"


class FakeStore:
    def __init__(self, error: OSError | None = None) -> None:
        self.saved: list[AppSettings] = []
        self.error = error

    def save(self, settings: AppSettings) -> None:
        if self.error is not None:
            raise self.error
        self.saved.append(settings)


@pytest.fixture
def tk_root(capsys):
    # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
    try:
        with capsys.disabled():
            root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def make_persistence(root, store: FakeStore, errors: list[OSError] | None = None, settings=SAVED_SETTINGS):
    variables = create_ui_variables(root, echo_translate)
    persistence = SettingsPersistence(
        root,
        variables,
        settings,
        save=store.save,
        on_error=(errors.append if errors is not None else lambda _error: None),
        delay_ms=0,
    )
    return persistence, variables


def pump(root: tk.Misc) -> None:
    root.update()


def test_apply_to_ui_copies_saved_settings_into_the_window(tk_root) -> None:
    persistence, variables = make_persistence(tk_root, FakeStore())

    persistence.apply_to_ui()

    assert variables.language.get() == "EN"
    assert variables.human.get() is False
    assert variables.loop.get() is False
    assert variables.random_offset.get() == "7.5"
    assert variables.minimize_to_tray.get() is True


def test_applying_settings_does_not_trigger_a_save(tk_root) -> None:
    store = FakeStore()
    persistence, _variables = make_persistence(tk_root, store)

    persistence.apply_to_ui()
    persistence.watch()
    pump(tk_root)

    assert store.saved == []


@pytest.mark.parametrize(
    ("variable_name", "value", "field_name", "expected"),
    [
        ("human", True, "human_enabled", True),
        ("loop", True, "loop_enabled", True),
        ("random_offset", "4,5", "random_offset", 4.5),
        ("minimize_to_tray", False, "minimize_to_tray", False),
    ],
)
def test_window_changes_are_saved_and_keep_other_fields(tk_root, variable_name, value, field_name, expected) -> None:
    store = FakeStore()
    persistence, variables = make_persistence(tk_root, store)
    persistence.apply_to_ui()
    persistence.watch()

    getattr(variables, variable_name).set(value)
    pump(tk_root)

    assert len(store.saved) == 1
    saved = store.saved[0]
    assert getattr(saved, field_name) == expected
    assert saved.onboarding_completed is True
    assert saved.window_geometry == SAVED_SETTINGS.window_geometry
    assert persistence.settings == saved


def test_rapid_changes_are_saved_once(tk_root) -> None:
    store = FakeStore()
    persistence, variables = make_persistence(tk_root, store)
    persistence.apply_to_ui()
    persistence.watch()

    for text in ("1", "1.", "1.5"):
        variables.random_offset.set(text)
    pump(tk_root)

    assert [settings.random_offset for settings in store.saved] == [1.5]


def test_language_is_read_from_the_combobox(tk_root) -> None:
    store = FakeStore()
    persistence, variables = make_persistence(tk_root, store)
    persistence.apply_to_ui()

    variables.language.set("DE")
    persistence.schedule_save()
    pump(tk_root)

    assert store.saved[-1].language == "de"


def test_invalid_offset_keeps_last_saved_value(tk_root) -> None:
    store = FakeStore()
    persistence, variables = make_persistence(tk_root, store)
    persistence.apply_to_ui()
    persistence.watch()

    variables.random_offset.set("abc")
    pump(tk_root)

    assert store.saved[-1].random_offset == SAVED_SETTINGS.random_offset


def test_save_error_is_reported_and_settings_stay_unchanged(tk_root) -> None:
    errors: list[OSError] = []
    persistence, variables = make_persistence(tk_root, FakeStore(PermissionError("read-only")), errors)
    persistence.apply_to_ui()
    persistence.watch()

    variables.loop.set(True)
    pump(tk_root)

    assert [str(error) for error in errors] == ["read-only"]
    assert persistence.settings == SAVED_SETTINGS


def test_save_on_close_writes_geometry_and_cancels_pending_save(tk_root) -> None:
    store = FakeStore()
    persistence, variables = make_persistence(tk_root, store)
    persistence.apply_to_ui()
    persistence.watch()
    variables.loop.set(True)  # schedules a save that must not run after closing

    persistence.save_on_close("1300x900+5+6")
    pump(tk_root)

    assert len(store.saved) == 1
    assert store.saved[0].window_geometry == "1300x900+5+6"
    assert store.saved[0].loop_enabled is True


def test_save_on_close_without_geometry_keeps_saved_geometry(tk_root) -> None:
    store = FakeStore()
    persistence, _variables = make_persistence(tk_root, store)
    persistence.apply_to_ui()

    persistence.save_on_close(None)

    assert store.saved[0].window_geometry == SAVED_SETTINGS.window_geometry


def test_save_on_close_logs_errors_instead_of_raising(tk_root, caplog) -> None:
    errors: list[OSError] = []
    persistence, _variables = make_persistence(tk_root, FakeStore(OSError("disk full")), errors)
    persistence.apply_to_ui()

    with caplog.at_level(logging.WARNING, logger="clickforme.ui_preferences"):
        persistence.save_on_close("1300x900")

    assert errors == []
    assert "disk full" in caplog.text


def test_repeated_save_errors_are_reported_once_until_a_save_succeeds(tk_root) -> None:
    errors: list[OSError] = []
    store = FakeStore(PermissionError("read-only"))
    persistence, variables = make_persistence(tk_root, store, errors)
    persistence.apply_to_ui()
    persistence.watch()

    variables.loop.set(True)
    pump(tk_root)
    variables.loop.set(False)
    pump(tk_root)
    assert len(errors) == 1

    store.error = None
    variables.loop.set(True)
    pump(tk_root)
    store.error = PermissionError("read-only again")
    variables.loop.set(False)
    pump(tk_root)

    assert [str(error) for error in errors] == ["read-only", "read-only again"]


def test_update_saves_fields_the_window_does_not_edit(tk_root) -> None:
    store = FakeStore()
    persistence, _variables = make_persistence(tk_root, store, settings=AppSettings())
    persistence.apply_to_ui()

    persistence.update(onboarding_completed=True)

    assert store.saved[-1].onboarding_completed is True
    assert persistence.settings.onboarding_completed is True


def test_update_survives_later_window_saves_and_close(tk_root) -> None:
    """Regression: a runtime write (onboarding, tray) must not be undone by the start-up snapshot."""
    store = FakeStore()
    persistence, variables = make_persistence(tk_root, store, settings=AppSettings())
    persistence.apply_to_ui()
    persistence.watch()

    persistence.update(onboarding_completed=True)
    variables.loop.set(False)
    pump(tk_root)
    persistence.save_on_close("1200x800+1+1")

    assert [settings.onboarding_completed for settings in store.saved] == [True, True, True]


def test_update_keeps_the_change_for_later_saves_when_writing_fails(tk_root) -> None:
    errors: list[OSError] = []
    store = FakeStore(PermissionError("read-only"))
    persistence, _variables = make_persistence(tk_root, store, errors, settings=AppSettings())
    persistence.apply_to_ui()

    persistence.update(onboarding_completed=True)
    store.error = None
    persistence.save_on_close(None)

    assert len(errors) == 1
    assert store.saved[-1].onboarding_completed is True


def test_update_rejects_unknown_fields(tk_root) -> None:
    persistence, _variables = make_persistence(tk_root, FakeStore())

    with pytest.raises(TypeError):
        persistence.update(not_a_setting=True)
