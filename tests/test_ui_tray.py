from __future__ import annotations

import tkinter as tk
from pathlib import Path

import pytest

from clickforme.tray import MENU_PLAY, MENU_QUIT, MENU_SHOW
from clickforme.ui_tray import TrayManager


def echo_translate(key: str, **_kwargs) -> str:
    return f"<{key}>"


class FakeController:
    """Records calls like tray.TrayController; menu clicks go through ``dispatch`` like the real tray thread."""

    instances: list[FakeController] = []

    def __init__(self, icon_path, labels, on_show, on_toggle_playback, on_quit, *, dispatch=None, title=""):
        self.icon_path = Path(icon_path)
        self.labels = dict(labels)
        self.actions = {MENU_SHOW: on_show, MENU_PLAY: on_toggle_playback, MENU_QUIT: on_quit}
        self.dispatch = dispatch
        self.title = title
        self.is_available = True
        self.start_result = True
        self.started = 0
        self.stopped = 0
        self.notices: list[str] = []
        FakeController.instances.append(self)

    def start(self) -> bool:
        self.started += 1
        return self.start_result

    def stop(self) -> bool:
        self.stopped += 1
        return True

    def update_labels(self, labels) -> None:
        self.labels.update(labels)

    def notify(self, message: str, title: str | None = None) -> None:
        self.notices.append(message)

    def click(self, key: str) -> None:
        self.dispatch(self.actions[key])


@pytest.fixture
def tk_root(capsys):
    # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
    try:
        with capsys.disabled():
            root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    yield root
    root.destroy()


@pytest.fixture
def manager(tk_root):
    calls: list[str] = []
    tray = TrayManager(
        tk_root,
        echo_translate,
        on_toggle_playback=lambda: calls.append("toggle"),
        on_quit=lambda: calls.append("quit"),
        controller_factory=FakeController,
    )
    return tray, FakeController.instances[-1], calls


def test_controller_gets_translated_labels_and_title(manager) -> None:
    _tray, controller, _calls = manager

    assert controller.labels == {MENU_SHOW: "<tray_show>", MENU_PLAY: "<tray_play>", MENU_QUIT: "<tray_quit>"}
    assert controller.title == "<app_title>"
    assert controller.icon_path.name == "app-logo.png"


def test_hide_window_shows_icon_then_hides_and_notifies_once(manager, tk_root) -> None:
    tray, controller, _calls = manager

    assert tray.hide_window() is True
    tk_root.update()
    assert tk_root.state() == "withdrawn"
    tray.show_window()
    tray.hide_window()

    assert controller.started == 2
    assert controller.notices == ["<tray_running_notice>"]


def test_hide_window_keeps_window_when_icon_cannot_be_shown(manager, tk_root) -> None:
    tray, controller, _calls = manager
    controller.start_result = False

    assert tray.hide_window() is False
    assert tk_root.state() == "normal"
    assert controller.notices == []


def test_menu_clicks_run_on_the_tk_thread_when_polled(manager, tk_root) -> None:
    tray, controller, calls = manager
    tray.hide_window()

    controller.click(MENU_PLAY)
    controller.click(MENU_SHOW)
    controller.click(MENU_QUIT)
    assert calls == []  # nothing runs on the tray thread itself

    assert tray.run_pending() == 3
    tk_root.update()
    assert calls == ["toggle", "quit"]
    assert tk_root.state() == "normal"


def test_refresh_labels_follows_the_current_language(manager) -> None:
    tray, controller, _calls = manager
    tray.translate = lambda key, **_kwargs: f"[{key}]"

    tray.refresh_labels()

    assert controller.labels[MENU_QUIT] == "[tray_quit]"


def test_available_and_stop_delegate_to_controller(manager) -> None:
    tray, controller, _calls = manager
    controller.is_available = False

    assert tray.available is False
    tray.stop()
    assert controller.stopped == 1
