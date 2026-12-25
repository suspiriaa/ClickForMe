"""Flow tests for ClickForMeApp with fake recorder, player and hotkeys (no real input is sent)."""

from __future__ import annotations

import json
import logging
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import ttk

import pytest

from clickforme import (
    ui,
    ui_file_flow,
    ui_playback_flow,
    ui_preferences,
    ui_presets,
    ui_recording_flow,
    ui_tray,
    ui_view,
)
from clickforme.presets import make_preset
from clickforme.models import MonitorInfo, RecordedAction, RecordingMetadata
from clickforme.mouse_buttons import format_action_label
from clickforme.serializer import save_recording
from clickforme.settings import AppSettings
from clickforme.ui_metadata import format_timestamps
from clickforme.ui_actions import HOTKEY_BINDINGS
from clickforme.ui_text import translate
from clickforme.ui_theme import STATUS_ERROR, STATUS_OK
from clickforme.ui_tree import CELL_PADDING, MAX_COLUMN_WIDTH

REFRESH_WAIT_MS = ui.REFRESH_INTERVAL_MS * 2

# Tk 8.6 on macOS: update() never returns for a withdrawn window that holds the main window's
# scrollable canvas (a canvas with an embedded window) once an earlier Tk interpreter has existed
# in the process, which is the case for every test after the first. Shown windows are fine, so on
# macOS the test windows stay shown. The app itself creates one interpreter, so it is not affected.
WITHDRAW_TEST_WINDOWS = sys.platform != "darwin"
# Hiding to the tray withdraws the window; the tray is Windows-only in the app (see tray.py).
needs_withdrawn_window_updates = pytest.mark.skipif(
    not WITHDRAW_TEST_WINDOWS, reason="Tk on macOS hangs updating a withdrawn main window; no tray there"
)
# A shown window: macOS reports one that fills the (small CI) screen as "zoomed".
SHOWN_STATES = ("normal", "zoomed")

SAVED_PRESETS = (make_preset("Careful", human_enabled=False, random_offset=7.5, loop_enabled=False),)

MONITORS = [
    MonitorInfo("DISPLAY1", "Display 1", 0, 0, 1920, 1080, True),
    MonitorInfo("DISPLAY2", "Display 2", 1920, 0, 1920, 1080, False),
]


class FakeHotKeys:
    instances: list[FakeHotKeys] = []

    def __init__(self, mapping) -> None:
        self.mapping = mapping
        self.started = False
        self.stopped = False
        FakeHotKeys.instances.append(self)

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


class FakePlayer:
    def __init__(self, *, on_status, on_error, on_finished, primary_suffix: str) -> None:
        self.on_status = on_status
        self.on_error = on_error
        self.on_finished = on_finished
        self.primary_suffix = primary_suffix
        self.paused = False
        self.playing = False
        self.play_calls: list[dict[str, object]] = []
        self.stop_count = 0

    def play(self, actions, *, loop: bool, human_like: bool, jitter: float) -> None:
        self.playing = True
        self.play_calls.append({"count": len(actions), "loop": loop, "human_like": human_like, "jitter": jitter})

    def stop(self) -> None:
        self.playing = False
        self.paused = False
        self.stop_count += 1

    def pause(self) -> bool:
        if not self.playing or self.paused:
            return False
        self.paused = True
        return True

    def resume(self) -> bool:
        if not self.playing or not self.paused:
            return False
        self.paused = False
        return True


class FakeRecorder:
    def __init__(self, on_action, *, on_input, monitor_unknown_label: str, primary_suffix: str) -> None:
        self.on_action = on_action
        self.on_input = on_input
        self.monitor_unknown_label = monitor_unknown_label
        self.primary_suffix = primary_suffix
        self.running = False
        self.key_events: list[tuple[str, str]] = []

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    def record_key_event(self, key_name: str) -> None:
        self.key_events.append(("press", key_name))

    def release_key_event(self, key_name: str) -> None:
        self.key_events.append(("release", key_name))


class FakeTrayController:
    """Stands in for tray.TrayController; menu clicks go through ``dispatch`` like the real tray thread."""

    instances: list[FakeTrayController] = []

    def __init__(self, icon_path, labels, on_show, on_toggle_playback, on_quit, *, dispatch=None, title="") -> None:
        self.labels = dict(labels)
        self.actions = {"tray_show": on_show, "tray_play": on_toggle_playback, "tray_quit": on_quit}
        self.dispatch = dispatch
        self.is_available = True
        self.start_result = True
        self.started = 0
        self.stopped = 0
        self.notices: list[str] = []
        FakeTrayController.instances.append(self)

    def start(self) -> bool:
        self.started += 1
        if not self.start_result:
            self.is_available = False  # like the real controller after a failed start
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


class FakeDropHandle:
    def __init__(self, on_files) -> None:
        self.on_files = on_files
        self.uninstalled = False

    def uninstall(self) -> None:
        self.uninstalled = True


class FakeOnboardingDialog:
    instances: list[FakeOnboardingDialog] = []

    def __init__(self, parent, translate, on_finish, *, steps=None) -> None:
        self.translate = translate
        self.on_finish = on_finish
        self.is_open = True
        self.refreshed = 0
        self.lifted = 0
        self.window = self
        FakeOnboardingDialog.instances.append(self)

    def lift(self) -> None:
        self.lifted += 1

    def refresh_texts(self) -> None:
        self.refreshed += 1

    def finish(self, completed: bool) -> None:
        self.is_open = False
        self.on_finish(completed)


class FakeSettingsStore:
    """Stands in for settings.load_settings/save_settings so tests never touch the real settings file."""

    def __init__(self) -> None:
        # The first-run tour is tested on its own; elsewhere it is already done.
        self.initial = AppSettings(onboarding_completed=True)
        self.saved: list[AppSettings] = []
        self.error: OSError | None = None

    def load(self) -> AppSettings:
        return self.initial

    def save(self, settings: AppSettings) -> None:
        if self.error is not None:
            raise self.error
        self.saved.append(settings)


class FakeKeyEvent:
    def __init__(self, keysym: str, char: str = "") -> None:
        self.keysym = keysym
        self.char = char


def make_action(delay: float, monitor_label: str = "Display 1", **overrides) -> RecordedAction:
    fields = {
        "index": 0,
        "recorded_x": 100,
        "recorded_y": 200,
        "click_button": "left",
        "delay": delay,
        "monitor_device": "DISPLAY1",
        "monitor_label": monitor_label,
        "monitor_x_ratio": 0.1,
        "monitor_y_ratio": 0.2,
        "virtual_x_ratio": 0.05,
        "virtual_y_ratio": 0.2,
    }
    fields.update(overrides)
    return RecordedAction(**fields)


@pytest.fixture
def dialogs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(ui_view, "show_error", lambda title, message: shown.append((title, message)))
    return shown


@pytest.fixture
def settings_store() -> FakeSettingsStore:
    return FakeSettingsStore()


@pytest.fixture
def make_app(monkeypatch: pytest.MonkeyPatch, capsys, dialogs, settings_store: FakeSettingsStore, tmp_path: Path):
    FakeHotKeys.instances.clear()
    FakeTrayController.instances.clear()
    FakeOnboardingDialog.instances.clear()
    drop_handles: list[FakeDropHandle] = []

    def fake_install_file_drop(_root, on_files):
        drop_handles.append(FakeDropHandle(on_files))
        return drop_handles[-1]

    monkeypatch.setattr(ui_tray, "TrayController", FakeTrayController)
    monkeypatch.setattr(ui, "install_file_drop", fake_install_file_drop)
    monkeypatch.setattr(ui, "OnboardingDialog", FakeOnboardingDialog)
    monkeypatch.setattr(ui, "ONBOARDING_DELAY_MS", 0)
    monkeypatch.setattr(ui_presets, "load_presets", lambda: list(SAVED_PRESETS))
    monkeypatch.setattr(ui_playback_flow, "Player", FakePlayer)
    monkeypatch.setattr(ui_recording_flow, "Recorder", FakeRecorder)
    monkeypatch.setattr(ui.keyboard, "GlobalHotKeys", FakeHotKeys)
    monkeypatch.setattr(ui, "detect_screen_size", lambda: (1920, 1080))
    monkeypatch.setattr(ui, "detect_virtual_bounds", lambda: (0, 0, 3840, 1080))
    monkeypatch.setattr(ui, "detect_monitors", lambda primary_suffix: list(MONITORS))
    monkeypatch.setattr(ui, "load_settings", settings_store.load)
    monkeypatch.setattr(ui, "save_settings", settings_store.save)
    monkeypatch.setattr(ui_preferences, "SETTINGS_SAVE_DELAY_MS", 0)
    # Safety net: anything that still reaches the real settings module writes under tmp_path.
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.delenv("CLICKFORME_PORTABLE", raising=False)
    monkeypatch.setattr(ui.pyautogui, "FAILSAFE", ui.pyautogui.FAILSAFE)
    monkeypatch.setattr(ui.pyautogui, "PAUSE", ui.pyautogui.PAUSE)
    created: list[ui.ClickForMeApp] = []

    def factory(*, portable: bool = False) -> ui.ClickForMeApp:
        monkeypatch.setattr(ui, "is_portable_mode", lambda: portable)
        # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
        try:
            with capsys.disabled():
                application = ui.ClickForMeApp()
        except tk.TclError as exc:
            pytest.skip(f"Tk display unavailable: {exc}")
        if WITHDRAW_TEST_WINDOWS:
            application.root.withdraw()
        application.root.update()
        created.append(application)
        return application

    yield factory
    for application in created:
        try:
            application.on_close()
        except tk.TclError:
            pass  # The test already closed the window.


@pytest.fixture
def app(make_app):
    return make_app()


def iter_widgets(widget: tk.Misc):
    for child in widget.winfo_children():
        yield child
        yield from iter_widgets(child)


def pump(app: ui.ClickForMeApp) -> None:
    app.root.update()


def tr(key: str, language: str = "tr", **kwargs) -> str:
    return translate(language, key, **kwargs)


def tree_rows(app: ui.ClickForMeApp) -> list[tuple]:
    tree = app.view.widgets.tree
    return [tuple(tree.item(item, "values")) for item in tree.get_children()]


def select_row(app: ui.ClickForMeApp, row: int) -> None:
    tree = app.view.widgets.tree
    tree.selection_set(tree.get_children()[row])
    pump(app)


def test_long_labels_in_the_rows_widen_their_column(app) -> None:
    long_hotkey = make_action(0.5, action_type="key_hotkey", key_name="ctrl+alt+shift+f12")
    label = format_action_label(long_hotkey, app.tr)
    cell_font = tkfont.Font(root=app.root, font=ttk.Style(app.root).lookup("Treeview", "font"))
    tree = app.view.widgets.tree
    before = int(tree.column("button", "width"))

    app.view.show_actions([long_hotkey])

    width = int(tree.column("button", "width"))
    assert width > before
    assert width >= min(cell_font.measure(label) + CELL_PADDING, MAX_COLUMN_WIDTH)


def test_refreshing_the_rows_keeps_a_column_the_user_resized(app) -> None:
    tree = app.view.widgets.tree
    app.view.show_actions([make_action(0.5)])
    tree.column("monitor", width=260)  # As if dragged wider by the user.

    app.view.show_actions([make_action(0.5), make_action(1.0, index=1)])

    assert int(tree.column("monitor", "width")) == 260


def test_app_starts_ready_with_global_hotkeys(app) -> None:
    assert app.root.title() == f"{tr('app_title')} - {tr('window_state_ready')}"
    assert app.ui_vars.mode.get() == tr("mode_ready")
    assert app.ui_vars.status.get() == tr("status_ready")
    assert app.view.widgets.monitor_value.cget("text") == tr("monitor_all", count=2)
    hotkeys = FakeHotKeys.instances[-1]
    assert hotkeys.started is True
    assert set(hotkeys.mapping) == set(HOTKEY_BINDINGS)


def test_hotkey_runs_action_on_tk_thread(app) -> None:
    FakeHotKeys.instances[-1].mapping["<f6>"]()
    assert app.session.recording is False

    pump(app)

    assert app.session.recording is True
    assert app.capture.recorder.running is True


def test_unknown_action_name_reports_error(app) -> None:
    app.run_action("does_not_exist")
    pump(app)

    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_ERROR


def test_recording_flow_collects_queued_actions(app) -> None:
    app.start_recording()
    pump(app)
    assert app.ui_vars.mode.get() == tr("mode_recording")
    assert app.view.widgets.record_status_value.cget("text") == tr("stat_record_recording")

    app.capture.handle_recorded_action(make_action(0.5))
    app.capture.handle_recorded_action(make_action(0.25, monitor_label="Display 2"))
    app.stop_recording()
    pump(app)

    assert [action.index for action in app.session.actions] == [1, 2]
    assert [row[0] for row in tree_rows(app)] == ["1", "2"]
    assert app.capture.recorder.running is False
    assert app.ui_vars.mode.get() == tr("mode_ready")
    assert app.ui_vars.status.get() == tr("record_done", count=2)
    assert app.view.widgets.record_status_value.cget("text") == tr("stat_record_recorded")


def test_recorded_actions_reach_the_table_through_the_refresh_queue(app) -> None:
    app.start_recording()
    app.capture.handle_recorded_action(make_action(0.5))

    app.poll_queues()
    pump(app)

    assert len(tree_rows(app)) == 1
    assert app.ui_vars.status.get().startswith(tr("recorded_action", index=1, button="", x=100, y=200, delay=0.5)[:5])


def test_stop_recording_without_actions_is_an_error(app) -> None:
    app.start_recording()
    app.stop_recording()
    pump(app)

    assert app.ui_vars.status.get() == tr("record_none")
    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_ERROR
    assert app.view.widgets.record_status_value.cget("text") == tr("stat_record_value")


def test_stop_recording_when_idle_reports_error(app) -> None:
    app.stop_recording()
    pump(app)

    assert app.ui_vars.status.get() == tr("record_stop_missing")


def test_clear_is_blocked_while_recording(app) -> None:
    app.start_recording()
    app.clear_actions()
    pump(app)

    assert app.ui_vars.status.get() == tr("clear_blocked")
    assert app.session.recording is True


def test_clear_actions_empties_table(app) -> None:
    app.files.replace_actions([make_action(0.5)])

    app.clear_actions()
    pump(app)

    assert app.session.actions == []
    assert tree_rows(app) == []
    assert app.ui_vars.status.get() == tr("cleared")
    assert app.ui_vars.summary.get() == tr("summary_empty")


def test_loaded_actions_fill_table_and_summary(app) -> None:
    app.files.replace_actions(
        [make_action(0.5), make_action(0.25, monitor_label="Display 2")],
        record_screen_size=(2560, 1440),
    )
    pump(app)

    assert tree_rows(app) == [
        ("1", tr("mouse_button_left"), "Display 1", "100, 200", "0.50"),
        ("2", tr("mouse_button_left"), "Display 2", "100, 200", "0.25"),
    ]
    summary = tr("summary_with_actions", count=2, width=2560, height=1440, delay=0.75, monitors="Display 1, Display 2")
    assert app.ui_vars.summary.get() == f"{tr('meta_untitled')} — {summary}"


def test_selecting_editing_and_deleting_an_action(app) -> None:
    app.files.replace_actions([make_action(0.5), make_action(0.75)])

    select_row(app, 1)
    assert app.ui_vars.selected_delay.get() == "0.75"

    app.ui_vars.selected_delay.set("1,5")
    app.editor.update_delay()
    pump(app)
    assert app.session.actions[1].delay == 1.5
    assert tree_rows(app)[1][4] == "1.50"
    assert app.ui_vars.status.get() == tr("delay_updated", index=2)

    select_row(app, 0)
    app.editor.delete()
    pump(app)
    assert [(action.index, action.delay) for action in app.session.actions] == [(1, 1.5)]
    assert app.ui_vars.selected_delay.get() == ""
    assert app.view.widgets.selection_label.cget("text") == tr("selection_empty")


def test_invalid_delay_is_rejected(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    select_row(app, 0)

    app.ui_vars.selected_delay.set("-2")
    app.editor.update_delay()
    pump(app)

    assert app.session.actions[0].delay == 0.5
    assert app.ui_vars.status.get() == tr("delay_invalid")


def test_edit_without_selection_reports_error(app) -> None:
    app.files.replace_actions([make_action(0.5)])

    app.editor.update_delay()
    pump(app)
    assert app.ui_vars.status.get() == tr("select_first_update")

    app.editor.delete()
    pump(app)
    assert app.ui_vars.status.get() == tr("select_first_delete")


def test_playback_pause_resume_and_stop(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.ui_vars.random_offset.set(3.5)

    app.toggle_playback()
    pump(app)
    assert app.playback.player.play_calls == [{"count": 1, "loop": True, "human_like": True, "jitter": 3.5}]
    assert app.ui_vars.mode.get() == tr("mode_playing")

    app.toggle_pause_playback()
    pump(app)
    assert app.ui_vars.mode.get() == tr("mode_paused")
    assert app.root.title() == f"{tr('app_title')} - {tr('meta_untitled')} - {tr('window_state_paused')}"

    app.toggle_pause_playback()
    pump(app)
    assert app.ui_vars.mode.get() == tr("mode_playing")
    assert app.ui_vars.status.get() == tr("play_resumed")

    app.toggle_playback()
    pump(app)
    assert app.session.playing is False
    assert app.ui_vars.mode.get() == tr("mode_ready")
    assert app.ui_vars.status.get() == tr("play_stopped")


def test_playback_without_human_like_sends_zero_jitter(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.ui_vars.human.set(False)
    app.ui_vars.loop.set(False)

    app.toggle_playback()

    assert app.playback.player.play_calls == [{"count": 1, "loop": False, "human_like": False, "jitter": 0.0}]


def test_playback_ignores_invalid_random_offset_when_human_like_is_off(app) -> None:
    # The offset box is only read for human-like playback, so junk in it must not block plain playback.
    app.files.replace_actions([make_action(0.5)])
    app.ui_vars.human.set(False)
    app.ui_vars.random_offset.set("abc")

    app.toggle_playback()
    pump(app)

    assert app.playback.player.play_calls == [{"count": 1, "loop": True, "human_like": False, "jitter": 0.0}]
    assert app.ui_vars.mode.get() == tr("mode_playing")


def test_playback_without_actions_shows_error_dialog(app, dialogs) -> None:
    app.toggle_playback()
    pump(app)

    assert app.session.playing is False
    assert dialogs == [(tr("no_recording_title"), tr("no_recording_error"))]


def test_pause_when_not_playing_reports_error(app) -> None:
    app.toggle_pause_playback()
    pump(app)

    assert app.ui_vars.status.get() == tr("play_pause_missing")


def test_player_error_keeps_error_mode_after_finish(app, dialogs) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.toggle_playback()

    app.playback.handle_error(RuntimeError("boom"))
    pump(app)
    app.playback.handle_finished(False)
    pump(app)

    assert app.session.playing is False
    assert app.ui_vars.mode.get() == tr("mode_error")
    assert app.ui_vars.status.get() == tr("play_error", error="RuntimeError: boom")
    assert dialogs == [(tr("play_error_title"), "RuntimeError: boom")]


def test_player_finished_normally_returns_to_ready(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.toggle_playback()

    app.playback.handle_finished(True)
    pump(app)

    assert app.session.playing is False
    assert app.ui_vars.status.get() == tr("play_done")
    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_OK


def test_player_status_is_shown(app) -> None:
    action = make_action(0.5, index=3)

    app.playback.handle_status(action, 10, 20)
    pump(app)

    assert app.ui_vars.status.get() == tr("play_running", index=3, x=10, y=20)


def test_change_language_rebuilds_window_in_new_language(app) -> None:
    app.files.replace_actions([make_action(0.5)])

    app.ui_vars.language.set("EN")
    app.change_language()
    pump(app)

    assert app.language == "en"
    assert app.ui_vars.status.get() == tr("status_ready", "en")
    assert app.root.title() == f"{tr('app_title', 'en')} - {tr('meta_untitled', 'en')} - {tr('window_state_ready', 'en')}"
    assert app.capture.recorder.primary_suffix == tr("monitor_primary", "en")
    assert app.playback.player.primary_suffix == tr("monitor_primary", "en")
    assert len(tree_rows(app)) == 1
    assert app.view.widgets.tree.heading("step", "text") == tr("col_step", "en")


def test_human_toggle_updates_stat_card(app) -> None:
    app.ui_vars.human.set(False)

    app.view.show_human_status()

    assert app.view.widgets.human_status_value.cget("text") == tr("stat_human_off")


def test_raw_mouse_input_updates_input_card(app) -> None:
    app.capture.handle_raw_input("x1")
    pump(app)

    text = app.view.widgets.input_status_value.cget("text")
    assert text == app.ui_vars.last_input.get()
    assert "x1" in text


def test_window_key_events_are_forwarded_to_recorder(app) -> None:
    app.capture.on_key_press(FakeKeyEvent("Return"))
    app.capture.on_key_release(FakeKeyEvent("", "a"))
    app.capture.on_key_press(FakeKeyEvent("", ""))

    assert app.capture.recorder.key_events == [("press", "Return"), ("release", "a")]


def test_open_link_uses_browser_or_reports_missing_link(app, monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(ui.webbrowser, "open", opened.append)

    app.open_link("https://example.com")
    app.open_link("")
    pump(app)

    assert opened == ["https://example.com"]
    assert app.ui_vars.status.get() == tr("link_missing")


def test_save_and_load_round_trip_through_dialogs(app, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "route.cfm.json"
    monkeypatch.setattr(ui_file_flow, "ask_save_recording_path", lambda _translate: str(path))
    monkeypatch.setattr(ui_file_flow, "ask_load_recording_path", lambda _translate: str(path))
    app.files.replace_actions([make_action(0.5), make_action(1.25)], record_screen_size=(2560, 1440))

    app.save_actions_to_file()
    pump(app)
    assert app.ui_vars.status.get() == tr("save_success")

    app.files.replace_actions([], record_screen_size=(800, 600))
    app.load_actions_from_file()
    pump(app)

    assert [(action.index, action.delay) for action in app.session.actions] == [(1, 0.5), (2, 1.25)]
    assert app.session.record_screen_size == (2560, 1440)
    assert app.ui_vars.status.get() == tr("load_success", count=2)


def test_cancelled_dialogs_change_nothing(app, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui_file_flow, "ask_save_recording_path", lambda _translate: "")
    monkeypatch.setattr(ui_file_flow, "ask_load_recording_path", lambda _translate: "")
    app.files.replace_actions([make_action(0.5)])
    status_before = app.ui_vars.status.get()

    app.save_actions_to_file()
    app.load_actions_from_file()
    pump(app)

    assert len(app.session.actions) == 1
    assert app.ui_vars.status.get() == status_before


def test_save_without_actions_reports_error(app) -> None:
    app.save_actions_to_file()
    pump(app)

    assert app.ui_vars.status.get() == tr("no_recording_error")


def test_load_invalid_file_shows_error_dialog(app, dialogs, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "broken.cfm.json"
    path.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(ui_file_flow, "ask_load_recording_path", lambda _translate: str(path))

    app.load_actions_from_file()
    pump(app)

    assert app.ui_vars.status.get() == tr("load_invalid")
    assert len(dialogs) == 1
    assert dialogs[0][0] == tr("load_title")


def test_on_close_stops_listeners_and_destroys_window(app) -> None:
    app.start_recording()
    hotkeys = FakeHotKeys.instances[-1]

    app.on_close()

    assert app.session.recording is False
    assert app.capture.recorder.running is False
    assert app.playback.player.stop_count >= 1
    assert hotkeys.stopped is True
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()


# --- Recording details (metadata) ---------------------------------------------------------

DETAILS = RecordingMetadata(
    title="Morning route",
    notes="Opens mail.\nThen the calendar.",
    tags=("work", "daily"),
    created_at="2026-12-01T08:00:00Z",
    updated_at="2026-12-02T09:30:00Z",
)


def write_recording(path: Path, metadata: RecordingMetadata) -> None:
    save_recording(path, [make_action(0.5), make_action(1.0)], language="en", record_screen_size=(1920, 1080), metadata=metadata)
    # save_recording stamps the current time; put the original timestamps back to tell old from new.
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["metadata"]["created_at"] = metadata.created_at
    payload["metadata"]["updated_at"] = metadata.updated_at
    path.write_text(json.dumps(payload), encoding="utf-8")


def stored_metadata(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["metadata"]


def load_via_dialog(app, monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    monkeypatch.setattr(ui_file_flow, "ask_load_recording_path", lambda _translate: str(path))
    app.load_actions_from_file()
    pump(app)


def save_via_dialog(app, monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    monkeypatch.setattr(ui_file_flow, "ask_save_recording_path", lambda _translate: str(path))
    app.save_actions_to_file()
    pump(app)


def fill_details_form(app, *, title: str, notes: str, tags: str) -> None:
    app.ui_vars.meta_title.set(title)
    app.view._set_notes(notes)
    app.ui_vars.meta_tags.set(tags)


def test_saving_a_loaded_recording_keeps_its_details(app, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Regression: opening a recording and saving it again used to drop title, notes and tags."""
    original = tmp_path / "route.cfm.json"
    copy = tmp_path / "route-copy.cfm.json"
    write_recording(original, DETAILS)

    load_via_dialog(app, monkeypatch, original)
    save_via_dialog(app, monkeypatch, original)  # Save
    save_via_dialog(app, monkeypatch, copy)  # Save As keeps the same details

    for path in (original, copy):
        saved = stored_metadata(path)
        assert (saved["title"], saved["notes"], saved["tags"]) == (DETAILS.title, DETAILS.notes, list(DETAILS.tags))
        assert saved["created_at"] == DETAILS.created_at
        assert saved["updated_at"] != DETAILS.updated_at
    assert app.session.metadata.updated_at == stored_metadata(copy)["updated_at"]
    assert app.ui_vars.status.get() == tr("save_success")


def test_loading_fills_the_details_form(app, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "route.cfm.json"
    write_recording(path, DETAILS)

    load_via_dialog(app, monkeypatch, path)

    assert app.ui_vars.meta_title.get() == DETAILS.title
    assert app.ui_vars.meta_tags.get() == "work, daily"
    assert app.view.read_notes() == DETAILS.notes
    assert app.view.widgets.meta_timestamps.cget("text") == format_timestamps(DETAILS, app.tr)
    assert app.root.title() == f"{tr('app_title')} - {DETAILS.title} - {tr('window_state_ready')}"
    assert app.ui_vars.summary.get().startswith(f"{DETAILS.title} — ")


def test_apply_details_updates_state_title_and_summary(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    fill_details_form(app, title="  Evening run ", notes="note", tags="Game, game, farm")

    app.files.apply_details()
    pump(app)

    assert app.session.metadata == RecordingMetadata(title="Evening run", notes="note", tags=("game", "farm"))
    assert app.ui_vars.meta_tags.get() == "game, farm"
    assert app.ui_vars.status.get() == tr("meta_applied")
    assert app.root.title() == f"{tr('app_title')} - Evening run - {tr('window_state_ready')}"
    assert app.ui_vars.summary.get().startswith("Evening run — ")


def test_apply_details_rejects_invalid_values(app) -> None:
    fill_details_form(app, title="bad\ttitle", notes="", tags="")

    app.files.apply_details()
    pump(app)

    assert app.session.metadata == RecordingMetadata()
    assert app.ui_vars.status.get().startswith(tr("meta_invalid", error="").rstrip())
    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_ERROR


def test_save_uses_unapplied_details(app, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "new.cfm.json"
    app.files.replace_actions([make_action(0.5)])
    fill_details_form(app, title="Typed only", notes="not applied", tags="x")

    save_via_dialog(app, monkeypatch, path)

    saved = stored_metadata(path)
    assert (saved["title"], saved["notes"], saved["tags"]) == ("Typed only", "not applied", ["x"])
    assert saved["created_at"] and saved["created_at"] == saved["updated_at"]
    assert app.session.metadata.title == "Typed only"


def test_clearing_while_the_save_dialog_is_open_saves_the_snapshot_and_keeps_the_clear(
    app, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The native dialog keeps Tk events running, so F9 can clear the list before the dialog returns.
    path = tmp_path / "snapshot.cfm.json"

    def dialog_during_which_f9_is_pressed(_translate) -> str:
        app.clear_actions()
        return str(path)

    monkeypatch.setattr(ui_file_flow, "ask_save_recording_path", dialog_during_which_f9_is_pressed)
    app.files.replace_actions([make_action(0.5), make_action(1.0)])
    fill_details_form(app, title="Before clear", notes="", tags="")

    app.save_actions_to_file()
    pump(app)

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved["actions"]) == 2
    assert saved["metadata"]["title"] == "Before clear"
    assert app.session.actions == []
    assert app.session.metadata == RecordingMetadata()
    assert app.view.read_metadata_form() == ("", "", "")


def test_save_with_invalid_details_does_not_ask_for_a_path(app, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[bool] = []
    monkeypatch.setattr(ui_file_flow, "ask_save_recording_path", lambda _translate: asked.append(True) or "")
    app.files.replace_actions([make_action(0.5)])
    fill_details_form(app, title="x" * 121, notes="", tags="")

    app.save_actions_to_file()
    pump(app)

    assert asked == []
    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_ERROR


def test_save_error_shows_the_hint_from_the_serializer(app, dialogs, monkeypatch: pytest.MonkeyPatch) -> None:
    error = PermissionError("Recording file is not writable")
    error.add_note("The file may be open in another program.")

    def failing_save(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(ui_file_flow, "save_actions", failing_save)
    monkeypatch.setattr(ui_file_flow, "ask_save_recording_path", lambda _translate: "C:/locked.cfm.json")
    app.files.replace_actions([make_action(0.5)])

    app.save_actions_to_file()
    pump(app)

    expected = "Recording file is not writable\nThe file may be open in another program."
    assert app.ui_vars.status.get() == expected
    assert dialogs == [(tr("save_title"), expected)]


@pytest.mark.parametrize("reset", ["clear_actions", "start_recording"])
def test_clearing_or_recording_again_resets_details(app, reset: str) -> None:
    app.files.replace_actions([make_action(0.5)])
    fill_details_form(app, title="Old", notes="old", tags="old")
    app.files.apply_details()

    getattr(app, reset)()
    pump(app)

    assert app.session.metadata == RecordingMetadata()
    assert app.view.read_metadata_form() == ("", "", "")


def test_language_change_keeps_unapplied_details(app) -> None:
    fill_details_form(app, title="Draft", notes="draft notes", tags="draft")

    app.ui_vars.language.set("EN")
    app.change_language()
    pump(app)

    assert app.view.read_metadata_form() == ("Draft", "draft notes", "draft")


# --- Settings ------------------------------------------------------------------------------


def test_saved_settings_are_applied_at_startup(make_app, settings_store: FakeSettingsStore) -> None:
    settings_store.initial = AppSettings(
        language="en", human_enabled=False, random_offset=7.5, loop_enabled=False, window_geometry="900x630+10+20"
    )

    app = make_app()

    assert app.language == "en"
    assert app.ui_vars.language.get() == "EN"
    assert app.ui_vars.human.get() is False
    assert app.ui_vars.loop.get() is False
    assert app.ui_vars.random_offset.get() == "7.5"
    assert app.ui_vars.status.get() == tr("status_ready", "en")
    # make_app withdraws the window. Windows still reports a withdrawn window's size, but
    # X11 without a window manager (Xvfb in CI) reports 1x1 until the window is mapped.
    app.root.deiconify()
    pump(app)
    # Small enough for a 1024x768 CI screen even after macOS's menu bar and Dock.
    assert app.root.geometry().startswith("900x630")
    assert settings_store.saved == []


def test_option_changes_are_saved_and_keep_tray_and_onboarding(make_app, settings_store: FakeSettingsStore) -> None:
    settings_store.initial = AppSettings(minimize_to_tray=True, onboarding_completed=True)
    app = make_app()

    app.ui_vars.loop.set(False)
    app.ui_vars.random_offset.set("4,5")
    pump(app)

    saved = settings_store.saved[-1]
    assert (saved.loop_enabled, saved.random_offset) == (False, 4.5)
    assert (saved.minimize_to_tray, saved.onboarding_completed) == (True, True)


def test_language_change_is_saved(app, settings_store: FakeSettingsStore) -> None:
    app.ui_vars.language.set("DE")
    app.change_language()
    pump(app)

    assert settings_store.saved[-1].language == "de"


def test_settings_save_error_is_shown_in_status(app, settings_store: FakeSettingsStore) -> None:
    settings_store.error = PermissionError("access denied")

    app.ui_vars.human.set(False)
    pump(app)

    assert app.ui_vars.status.get() == tr("settings_save_failed", error="access denied")
    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_ERROR


def test_close_saves_window_geometry(app, settings_store: FakeSettingsStore) -> None:
    app.root.deiconify()
    # Small enough for a 1024x768 CI screen, where Windows shrinks larger windows to fit.
    app.root.geometry("900x640+30+40")
    pump(app)

    app.on_close()

    assert settings_store.saved[-1].window_geometry.startswith("900x640")


def test_close_still_closes_when_settings_cannot_be_saved(app, settings_store: FakeSettingsStore, caplog) -> None:
    settings_store.error = OSError("disk full")

    with caplog.at_level(logging.WARNING):
        app.on_close()

    assert "disk full" in caplog.text
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()


def test_portable_mode_shows_a_badge(make_app) -> None:
    def label_texts(application) -> list[str]:
        return [str(widget.cget("text")) for widget in iter_widgets(application.root) if isinstance(widget, ttk.Label)]

    assert tr("portable_mode_badge") not in label_texts(make_app())
    assert tr("portable_mode_badge") in label_texts(make_app(portable=True))


# --- Random offset validation ----------------------------------------------------------------


@pytest.mark.parametrize("offset", ["abc", "", "60", "-1"])
def test_invalid_random_offset_blocks_human_like_playback(app, offset: str) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.ui_vars.human.set(True)
    app.ui_vars.random_offset.set(offset)

    app.toggle_playback()
    pump(app)

    assert app.playback.player.play_calls == []
    assert app.session.playing is False
    assert app.ui_vars.status.get() == tr("random_offset_invalid")
    assert app.ui_vars.mode.get() == tr("mode_ready")


def test_random_offset_accepts_decimal_comma(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.ui_vars.random_offset.set("2,5")

    app.toggle_playback()

    assert app.playback.player.play_calls[-1]["jitter"] == 2.5


# --- Tray -----------------------------------------------------------------------------------


def tray_of(app) -> FakeTrayController:
    return app.tray.controller


def test_close_quits_when_minimize_to_tray_is_off(app, settings_store: FakeSettingsStore) -> None:
    app.on_window_close()

    assert app.closed is True
    assert tray_of(app).started == 0
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()


@needs_withdrawn_window_updates
def test_close_hides_to_tray_when_minimize_to_tray_is_on(app) -> None:
    app.root.deiconify()
    app.ui_vars.minimize_to_tray.set(True)

    app.on_window_close()
    pump(app)
    app.on_window_close()  # a second hide does not repeat the notice

    assert app.closed is False
    assert app.root.state() == "withdrawn"
    assert tray_of(app).notices == [tr("tray_running_notice")]


def test_failed_tray_keeps_window_open_and_disables_the_option(app) -> None:
    app.root.deiconify()
    app.ui_vars.minimize_to_tray.set(True)
    tray_of(app).start_result = False

    app.on_window_close()
    pump(app)

    assert app.closed is False
    assert app.root.state() in SHOWN_STATES
    assert app.ui_vars.status.get() == tr("tray_unavailable")
    assert app.view.widgets.tray_checkbox.instate(["disabled"])

    app.on_window_close()  # the tray is now known to be unavailable: closing quits
    assert app.closed is True


def test_tray_menu_items_run_on_the_tk_thread(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.ui_vars.minimize_to_tray.set(True)
    app.on_window_close()
    tray = tray_of(app)

    tray.click("tray_play")
    assert app.playback.player.play_calls == []  # queued, not run on the tray thread
    app.poll_queues()
    assert len(app.playback.player.play_calls) == 1

    tray.click("tray_show")
    app.poll_queues()
    pump(app)
    assert app.root.state() in SHOWN_STATES

    tray.click("tray_quit")
    app.poll_queues()
    assert app.closed is True
    assert tray.stopped == 1


def test_quit_stops_tray_and_drop_hook(app) -> None:
    handle = app.drop_handle

    app.on_close()
    app.on_close()  # safe to call twice

    assert tray_of(app).stopped == 1
    assert handle.uninstalled is True


def test_language_change_updates_tray_labels(app) -> None:
    app.ui_vars.language.set("EN")
    app.change_language()

    assert tray_of(app).labels["tray_quit"] == tr("tray_quit", "en")


def test_minimize_to_tray_choice_is_saved(app, settings_store: FakeSettingsStore) -> None:
    app.ui_vars.minimize_to_tray.set(True)
    pump(app)

    assert settings_store.saved[-1].minimize_to_tray is True


def test_tray_checkbox_reflects_tray_support(make_app, monkeypatch: pytest.MonkeyPatch) -> None:
    class UnavailableTray(FakeTrayController):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            self.is_available = False

    monkeypatch.setattr(ui_tray, "TrayController", UnavailableTray)

    app = make_app()

    assert app.view.widgets.tray_checkbox.instate(["disabled"])


# --- Drag and drop ----------------------------------------------------------------------------


def test_dropping_a_recording_loads_it_with_its_details(app, tmp_path: Path) -> None:
    path = tmp_path / "dropped.cfm.json"
    write_recording(path, DETAILS)

    app.drop_handle.on_files([path])
    pump(app)

    assert len(app.session.actions) == 2
    assert app.session.metadata.title == DETAILS.title
    assert app.ui_vars.status.get() == tr("load_success", count=2)


@pytest.mark.parametrize(
    ("names", "key"),
    [(["a.cfm.json", "b.cfm.json"], "drop_multiple"), (["notes.txt"], "drop_unsupported")],
)
def test_dropping_other_files_explains_why(app, tmp_path: Path, names: list[str], key: str) -> None:
    app.drop_handle.on_files([tmp_path / name for name in names])
    pump(app)

    assert app.session.actions == []
    assert app.ui_vars.status.get() == tr(key)


def test_dropping_while_recording_is_blocked(app, tmp_path: Path) -> None:
    path = tmp_path / "dropped.cfm.json"
    write_recording(path, DETAILS)
    app.start_recording()

    app.drop_handle.on_files([path])
    pump(app)

    assert app.session.actions == []
    assert app.ui_vars.status.get() == tr("drop_blocked")


def test_drop_hint_is_shown_when_drops_work(app) -> None:
    labels = [str(widget.cget("text")) for widget in iter_widgets(app.root) if isinstance(widget, ttk.Label)]

    assert tr("drop_hint") in labels


# --- Onboarding --------------------------------------------------------------------------------


def test_first_start_opens_the_tour_and_finishing_saves_it(make_app, settings_store: FakeSettingsStore) -> None:
    settings_store.initial = AppSettings(onboarding_completed=False, minimize_to_tray=True)
    app = make_app()
    pump(app)

    assert len(FakeOnboardingDialog.instances) == 1
    FakeOnboardingDialog.instances[0].finish(False)  # skipping counts as seen
    app.on_close()

    assert [settings.onboarding_completed for settings in settings_store.saved] == [True, True]
    assert settings_store.saved[-1].minimize_to_tray is True


def test_later_starts_do_not_open_the_tour(app) -> None:
    pump(app)

    assert FakeOnboardingDialog.instances == []


def test_quick_tour_opens_once_and_raises_an_open_tour(app) -> None:
    app.open_onboarding()
    app.open_onboarding()

    assert len(FakeOnboardingDialog.instances) == 1
    assert FakeOnboardingDialog.instances[0].lifted == 1

    FakeOnboardingDialog.instances[0].finish(True)
    app.open_onboarding()
    assert len(FakeOnboardingDialog.instances) == 2


def test_language_change_refreshes_an_open_tour(app) -> None:
    app.open_onboarding()

    app.ui_vars.language.set("EN")
    app.change_language()

    assert FakeOnboardingDialog.instances[0].refreshed == 1


def test_closing_before_the_tour_opens_cancels_it(make_app, settings_store: FakeSettingsStore, monkeypatch) -> None:
    monkeypatch.setattr(ui, "ONBOARDING_DELAY_MS", 60_000)
    settings_store.initial = AppSettings(onboarding_completed=False)
    app = make_app()

    app.on_close()

    assert FakeOnboardingDialog.instances == []


# --- Logging -----------------------------------------------------------------------------------


def test_tk_callback_errors_go_to_the_log(app, monkeypatch: pytest.MonkeyPatch) -> None:
    logged: list[tuple[type, str]] = []
    monkeypatch.setattr(ui, "log_exception", lambda exc_type, exc, tb, *, context: logged.append((exc_type, context)))

    def broken() -> None:
        raise RuntimeError("boom")

    app.root.after(0, broken)
    pump(app)

    assert logged == [(RuntimeError, "Tk callback failed")]


def test_real_tour_survives_a_language_change(app, monkeypatch: pytest.MonkeyPatch) -> None:
    """The window rebuild after a language change must not destroy the open tour."""
    from clickforme.ui_onboarding import OnboardingDialog

    monkeypatch.setattr(ui, "OnboardingDialog", OnboardingDialog)
    app.open_onboarding()
    pump(app)
    tour = app.onboarding

    app.ui_vars.language.set("EN")
    app.change_language()
    pump(app)

    assert tour.is_open
    assert tour.window.winfo_exists()
    titles = [str(widget.cget("text")) for widget in iter_widgets(tour.window) if isinstance(widget, ttk.Label)]
    assert tr("onboarding_title", "en") in titles
    tour.skip()


# --- Robustness (review follow-ups) --------------------------------------------------------------


@needs_withdrawn_window_updates
def test_poll_loop_survives_a_failing_refresh(app, monkeypatch: pytest.MonkeyPatch) -> None:
    """A hidden window must stay reachable from the tray even after one poll fails."""
    calls = {"count": 0}

    def failing_drain() -> bool:
        calls["count"] += 1
        raise RuntimeError("refresh failed")

    monkeypatch.setattr(app.capture, "drain", failing_drain)
    monkeypatch.setattr(ui, "log_exception", lambda *args, **kwargs: None)
    app.root.after_cancel(app.refresh_job)  # the failing poll below is now the only poll loop
    with pytest.raises(RuntimeError):
        app.poll_queues()

    app.ui_vars.minimize_to_tray.set(True)
    app.on_window_close()
    tray_of(app).click("tray_show")
    app.root.after(REFRESH_WAIT_MS, lambda: None)
    deadline = time.monotonic() + 2
    while app.root.state() != "normal" and time.monotonic() < deadline:
        pump(app)

    assert app.root.state() in SHOWN_STATES


def test_close_still_destroys_the_window_when_a_teardown_step_fails(app, caplog) -> None:
    def broken_stop() -> None:
        raise RuntimeError("player stuck")

    app.playback.player.stop = broken_stop
    hotkeys = FakeHotKeys.instances[-1]

    with caplog.at_level(logging.ERROR):
        app.on_close()

    assert hotkeys.stopped is True  # later steps still ran
    assert tray_of(app).stopped == 1
    assert "player stuck" in caplog.text
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()


@needs_withdrawn_window_updates
def test_error_dialog_brings_back_a_window_hidden_in_the_tray(app, dialogs) -> None:
    app.ui_vars.minimize_to_tray.set(True)
    app.on_window_close()
    pump(app)

    app.toggle_playback()  # tray "Play" with nothing recorded
    pump(app)

    assert app.root.state() in SHOWN_STATES
    assert dialogs == [(tr("no_recording_title"), tr("no_recording_error"))]


def test_quick_tour_cancels_the_pending_first_run_timer(make_app, settings_store, monkeypatch) -> None:
    monkeypatch.setattr(ui, "ONBOARDING_DELAY_MS", 60_000)  # never fires on its own during the test
    settings_store.initial = AppSettings(onboarding_completed=False)
    app = make_app()
    job = app.onboarding_job

    def pending_jobs() -> tuple[str, ...]:
        return app.root.tk.splitlist(app.root.tk.call("after", "info"))

    assert job in pending_jobs()
    app.open_onboarding()

    assert job not in pending_jobs()
    assert app.onboarding_job is None
    assert len(FakeOnboardingDialog.instances) == 1


# --- Step editing: move up / move down / duplicate -------------------------------------------------


def load_three_steps(app) -> None:
    app.files.replace_actions([make_action(0.1), make_action(0.2), make_action(0.3)])
    pump(app)


def selected_row(app) -> int | None:
    return app.view.selected_index()


def delays(app) -> list[float]:
    return [action.delay for action in app.session.actions]


def test_move_up_keeps_the_moved_step_selected(app) -> None:
    load_three_steps(app)
    select_row(app, 2)

    app.editor.move_up()
    pump(app)

    assert delays(app) == [0.1, 0.3, 0.2]
    assert [action.index for action in app.session.actions] == [1, 2, 3]
    assert selected_row(app) == 1
    assert app.ui_vars.selected_delay.get() == "0.30"
    assert app.ui_vars.status.get() == tr("action_moved", index=2)
    assert [row[4] for row in tree_rows(app)] == ["0.10", "0.30", "0.20"]


def test_move_down_keeps_the_moved_step_selected(app) -> None:
    load_three_steps(app)
    select_row(app, 0)

    app.editor.move_down()
    pump(app)

    assert delays(app) == [0.2, 0.1, 0.3]
    assert selected_row(app) == 1


@pytest.mark.parametrize(("row", "command"), [(0, "move_up"), (2, "move_down")])
def test_moving_past_either_end_changes_nothing(app, row: int, command: str) -> None:
    load_three_steps(app)
    select_row(app, row)
    status_before = app.ui_vars.status.get()

    getattr(app.editor, command)()
    pump(app)

    assert delays(app) == [0.1, 0.2, 0.3]
    assert selected_row(app) == row
    assert app.ui_vars.status.get() == status_before


def test_duplicate_selects_the_copy(app) -> None:
    load_three_steps(app)
    select_row(app, 1)

    app.editor.duplicate()
    pump(app)

    assert delays(app) == [0.1, 0.2, 0.2, 0.3]
    assert [action.index for action in app.session.actions] == [1, 2, 3, 4]
    assert app.session.actions[1] is not app.session.actions[2]
    assert selected_row(app) == 2
    assert app.ui_vars.status.get() == tr("action_duplicated", index=2)


def test_step_commands_need_a_selection(app) -> None:
    load_three_steps(app)

    app.editor.duplicate()
    pump(app)

    assert delays(app) == [0.1, 0.2, 0.3]
    assert app.ui_vars.status.get() == tr("select_first_update")


@pytest.mark.parametrize("start", ["start_recording", "toggle_playback"])
def test_step_editing_is_disabled_while_recording_or_playing(app, start: str) -> None:
    load_three_steps(app)
    select_row(app, 1)

    getattr(app, start)()
    pump(app)
    buttons = app.view.widgets.step_buttons

    assert all(button.instate(["disabled"]) for button in buttons)
    if start == "toggle_playback":  # recording empties the list, so only playback can be checked here
        app.editor.duplicate()
        assert delays(app) == [0.1, 0.2, 0.3]
        app.toggle_playback()  # stop
    else:
        app.stop_recording()
    pump(app)
    assert all(not button.instate(["disabled"]) for button in buttons)


def test_step_editing_comes_back_after_playback_finishes(app) -> None:
    load_three_steps(app)
    app.toggle_playback()
    pump(app)

    app.playback.handle_finished(True)
    pump(app)

    assert all(not button.instate(["disabled"]) for button in app.view.widgets.step_buttons)


def test_table_shortcuts_move_and_duplicate(app) -> None:
    load_three_steps(app)
    select_row(app, 1)
    tree = app.view.widgets.tree
    app.root.deiconify()
    tree.focus_force()
    pump(app)

    tree.event_generate("<Alt-Up>")
    pump(app)
    assert delays(app) == [0.2, 0.1, 0.3]
    assert selected_row(app) == 0  # moved once, not also by the Treeview's own Up binding

    tree.event_generate("<Control-d>")
    pump(app)
    assert delays(app) == [0.2, 0.2, 0.1, 0.3]

    tree.event_generate("<Alt-Down>")
    pump(app)
    assert delays(app) == [0.2, 0.1, 0.2, 0.3]


# --- Playback presets ----------------------------------------------------------------------------


def test_presets_card_sits_under_the_details_card(app) -> None:
    labels = [widget for widget in iter_widgets(app.root) if isinstance(widget, ttk.Label)]
    title = next(label for label in labels if str(label.cget("text")) == tr("preset_section_title"))
    card = title.master

    assert card.grid_info()["row"] == 2
    assert card.grid_info()["column"] == 1
    assert app.presets.names() == ["Careful"]


def test_applying_a_preset_updates_the_window_and_settings(app, settings_store: FakeSettingsStore) -> None:
    app.presets.select("Careful")

    app.presets.apply_selected()
    pump(app)

    assert (app.ui_vars.human.get(), app.ui_vars.random_offset.get(), app.ui_vars.loop.get()) == (False, "7.5", False)
    assert app.view.widgets.human_status_value.cget("text") == tr("stat_human_off")
    assert app.ui_vars.status.get() == tr("preset_applied", name="Careful")
    saved = settings_store.saved[-1]
    assert (saved.human_enabled, saved.random_offset, saved.loop_enabled) == (False, 7.5, False)


def test_presets_cannot_be_applied_during_playback(app) -> None:
    app.files.replace_actions([make_action(0.5)])
    app.presets.select("Careful")
    app.toggle_playback()
    pump(app)

    assert app.view.widgets.preset_apply_button.instate(["disabled"])
    assert app.presets.apply_selected() is False
    assert app.ui_vars.human.get() is True

    app.toggle_playback()
    pump(app)
    assert not app.view.widgets.preset_apply_button.instate(["disabled"])


def test_language_change_keeps_the_preset_selection(app) -> None:
    app.presets.select("Careful")

    app.ui_vars.language.set("EN")
    app.change_language()
    pump(app)

    labels = [str(widget.cget("text")) for widget in iter_widgets(app.root) if isinstance(widget, ttk.Label)]
    assert tr("preset_section_title", "en") in labels
    assert app.presets.selected_name == "Careful"


def test_table_shortcuts_do_not_swallow_keys_while_recording(app) -> None:
    """While recording, Ctrl+D on the table must reach the recorder like any other key."""
    app.start_recording()
    tree = app.view.widgets.tree
    app.root.deiconify()
    tree.focus_force()
    pump(app)

    tree.event_generate("<Control-d>")
    pump(app)

    assert ("press", "d") in app.capture.recorder.key_events


def editor_button(app, key: str) -> ttk.Button:
    return next(
        widget
        for widget in iter_widgets(app.root)
        if isinstance(widget, ttk.Button) and str(widget.cget("text")) == tr(key)
    )


def test_delay_update_and_delete_are_also_disabled_during_playback(app) -> None:
    load_three_steps(app)
    select_row(app, 1)
    app.ui_vars.selected_delay.set("9")
    app.toggle_playback()
    pump(app)

    assert editor_button(app, "btn_update_delay").instate(["disabled"])
    assert editor_button(app, "btn_delete_action").instate(["disabled"])
    app.editor.update_delay()
    app.editor.delete()
    assert delays(app) == [0.1, 0.2, 0.3]

    app.toggle_playback()
    pump(app)
    assert not editor_button(app, "btn_update_delay").instate(["disabled"])
    assert not editor_button(app, "btn_delete_action").instate(["disabled"])


def test_delete_is_refused_while_recording(app) -> None:
    load_three_steps(app)
    select_row(app, 1)
    app.start_recording()  # empties the list; a recorded step arrives next
    app.capture.handle_recorded_action(make_action(0.4))
    app.poll_queues()
    select_row(app, 0)

    app.editor.delete()

    assert len(app.session.actions) == 1
