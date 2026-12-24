from __future__ import annotations

import tkinter as tk

import pytest

from clickforme import ui_presets
from clickforme.presets import PresetLibrary, make_preset
from clickforme.ui_layout import create_ui_variables
from clickforme.ui_presets import SessionAwarePresets, create_presets_controller


def echo_translate(key: str, **kwargs) -> str:
    return f"<{key}>"


class FakeView:
    def __init__(self) -> None:
        self.statuses: list[tuple[str, bool]] = []
        self.human_refreshes = 0

    def set_status(self, text: str, *, error: bool = False) -> None:
        self.statuses.append((text, error))

    def show_human_status(self) -> None:
        self.human_refreshes += 1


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


@pytest.fixture
def setup(tk_root, monkeypatch: pytest.MonkeyPatch):
    preset = make_preset("Slow", human_enabled=False, random_offset=7.5, loop_enabled=False)
    monkeypatch.setattr(ui_presets, "load_presets", lambda: [preset])
    variables = create_ui_variables(tk_root, echo_translate)
    view = FakeView()
    busy = {"value": False}
    controller = create_presets_controller(variables, view, echo_translate, is_busy=lambda: busy["value"])
    return controller, variables, view, busy


def test_factory_loads_the_saved_presets(setup) -> None:
    controller, _variables, _view, _busy = setup

    assert isinstance(controller, SessionAwarePresets)
    assert controller.names() == ["Slow"]


def test_applying_writes_the_window_options_and_refreshes_the_human_card(setup) -> None:
    controller, variables, view, _busy = setup
    controller.select("Slow")

    assert controller.apply_selected() is True

    assert (variables.human.get(), variables.random_offset.get(), variables.loop.get()) == (False, "7.5", False)
    assert view.human_refreshes == 1
    assert view.statuses[-1] == ('<preset_applied>', False)


def test_applying_is_refused_while_recording_or_playing(setup) -> None:
    controller, variables, view, busy = setup
    controller.select("Slow")
    busy["value"] = True

    assert controller.apply_selected() is False

    assert (variables.human.get(), variables.random_offset.get(), variables.loop.get()) == (True, "2.0", True)
    assert view.statuses == []  # no misleading "applied" message


def test_saving_reads_the_window_options(tk_root, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui_presets, "load_presets", lambda: [])
    stored: list[PresetLibrary] = []
    variables = create_ui_variables(tk_root, echo_translate)
    controller = create_presets_controller(
        variables, FakeView(), echo_translate, is_busy=lambda: False, save=lambda _path, library: stored.append(library)
    )
    variables.random_offset.set("3,5")
    controller.set_draft_name("Fast")

    assert controller.save_current() is True

    assert stored[-1].get("Fast").random_offset == 3.5
