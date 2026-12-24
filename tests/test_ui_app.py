"""Flow tests for ClickForMeApp with fake recorder, player and hotkeys (no real input is sent)."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

import pytest

from clickforme import ui, ui_view
from clickforme.models import MonitorInfo, RecordedAction
from clickforme.ui_actions import HOTKEY_BINDINGS
from clickforme.ui_text import translate
from clickforme.ui_theme import STATUS_ERROR, STATUS_OK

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
def app(monkeypatch: pytest.MonkeyPatch, capsys, dialogs):
    FakeHotKeys.instances.clear()
    monkeypatch.setattr(ui, "Player", FakePlayer)
    monkeypatch.setattr(ui, "Recorder", FakeRecorder)
    monkeypatch.setattr(ui.keyboard, "GlobalHotKeys", FakeHotKeys)
    monkeypatch.setattr(ui, "detect_screen_size", lambda: (1920, 1080))
    monkeypatch.setattr(ui, "detect_monitors", lambda primary_suffix: list(MONITORS))
    monkeypatch.setattr(ui.pyautogui, "FAILSAFE", ui.pyautogui.FAILSAFE)
    monkeypatch.setattr(ui.pyautogui, "PAUSE", ui.pyautogui.PAUSE)
    # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
    try:
        with capsys.disabled():
            application = ui.ClickForMeApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    application.root.withdraw()
    application.root.update()
    yield application
    try:
        application.on_close()
    except tk.TclError:
        pass  # The test already closed the window.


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
    assert app.recording is False

    pump(app)

    assert app.recording is True
    assert app.recorder.running is True


def test_unknown_action_name_reports_error(app) -> None:
    app.run_action("does_not_exist")
    pump(app)

    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_ERROR


def test_recording_flow_collects_queued_actions(app) -> None:
    app.start_recording()
    pump(app)
    assert app.ui_vars.mode.get() == tr("mode_recording")
    assert app.view.widgets.record_status_value.cget("text") == tr("stat_record_recording")

    app.handle_recorded_action(make_action(0.5))
    app.handle_recorded_action(make_action(0.25, monitor_label="Display 2"))
    app.stop_recording()
    pump(app)

    assert [action.index for action in app.actions] == [1, 2]
    assert [row[0] for row in tree_rows(app)] == ["1", "2"]
    assert app.recorder.running is False
    assert app.ui_vars.mode.get() == tr("mode_ready")
    assert app.ui_vars.status.get() == tr("record_done", count=2)
    assert app.view.widgets.record_status_value.cget("text") == tr("stat_record_recorded")


def test_recorded_actions_reach_the_table_through_the_refresh_queue(app) -> None:
    app.start_recording()
    app.handle_recorded_action(make_action(0.5))

    app.process_refresh_queue()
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
    assert app.recording is True


def test_clear_actions_empties_table(app) -> None:
    app.apply_loaded_actions([make_action(0.5)])

    app.clear_actions()
    pump(app)

    assert app.actions == []
    assert tree_rows(app) == []
    assert app.ui_vars.status.get() == tr("cleared")
    assert app.ui_vars.summary.get() == tr("summary_empty")


def test_loaded_actions_fill_table_and_summary(app) -> None:
    app.apply_loaded_actions(
        [make_action(0.5), make_action(0.25, monitor_label="Display 2")],
        record_screen_size=(2560, 1440),
    )
    pump(app)

    assert tree_rows(app) == [
        ("1", tr("mouse_button_left"), "Display 1", "100, 200", "0.50"),
        ("2", tr("mouse_button_left"), "Display 2", "100, 200", "0.25"),
    ]
    assert app.ui_vars.summary.get() == tr(
        "summary_with_actions", count=2, width=2560, height=1440, delay=0.75, monitors="Display 1, Display 2"
    )


def test_selecting_editing_and_deleting_an_action(app) -> None:
    app.apply_loaded_actions([make_action(0.5), make_action(0.75)])

    select_row(app, 1)
    assert app.ui_vars.selected_delay.get() == "0.75"

    app.ui_vars.selected_delay.set("1,5")
    app.update_selected_delay()
    pump(app)
    assert app.actions[1].delay == 1.5
    assert tree_rows(app)[1][4] == "1.50"
    assert app.ui_vars.status.get() == tr("delay_updated", index=2)

    select_row(app, 0)
    app.delete_selected_action()
    pump(app)
    assert [(action.index, action.delay) for action in app.actions] == [(1, 1.5)]
    assert app.ui_vars.selected_delay.get() == ""
    assert app.view.widgets.selection_label.cget("text") == tr("selection_empty")


def test_invalid_delay_is_rejected(app) -> None:
    app.apply_loaded_actions([make_action(0.5)])
    select_row(app, 0)

    app.ui_vars.selected_delay.set("-2")
    app.update_selected_delay()
    pump(app)

    assert app.actions[0].delay == 0.5
    assert app.ui_vars.status.get() == tr("delay_invalid")


def test_edit_without_selection_reports_error(app) -> None:
    app.apply_loaded_actions([make_action(0.5)])

    app.update_selected_delay()
    pump(app)
    assert app.ui_vars.status.get() == tr("select_first_update")

    app.delete_selected_action()
    pump(app)
    assert app.ui_vars.status.get() == tr("select_first_delete")


def test_playback_pause_resume_and_stop(app) -> None:
    app.apply_loaded_actions([make_action(0.5)])
    app.ui_vars.random_offset.set(3.5)

    app.toggle_playback()
    pump(app)
    assert app.player.play_calls == [{"count": 1, "loop": True, "human_like": True, "jitter": 3.5}]
    assert app.ui_vars.mode.get() == tr("mode_playing")

    app.toggle_pause_playback()
    pump(app)
    assert app.ui_vars.mode.get() == tr("mode_paused")
    assert app.root.title() == f"{tr('app_title')} - {tr('window_state_paused')}"

    app.toggle_pause_playback()
    pump(app)
    assert app.ui_vars.mode.get() == tr("mode_playing")
    assert app.ui_vars.status.get() == tr("play_resumed")

    app.toggle_playback()
    pump(app)
    assert app.playing is False
    assert app.ui_vars.mode.get() == tr("mode_ready")
    assert app.ui_vars.status.get() == tr("play_stopped")


def test_playback_without_human_like_sends_zero_jitter(app) -> None:
    app.apply_loaded_actions([make_action(0.5)])
    app.ui_vars.human.set(False)
    app.ui_vars.loop.set(False)

    app.toggle_playback()

    assert app.player.play_calls == [{"count": 1, "loop": False, "human_like": False, "jitter": 0.0}]


def test_playback_ignores_invalid_random_offset_when_human_like_is_off(app) -> None:
    # The offset box is only read for human-like playback, so junk in it must not block plain playback.
    app.apply_loaded_actions([make_action(0.5)])
    app.ui_vars.human.set(False)
    app.ui_vars.random_offset.set("abc")

    app.toggle_playback()
    pump(app)

    assert app.player.play_calls == [{"count": 1, "loop": True, "human_like": False, "jitter": 0.0}]
    assert app.ui_vars.mode.get() == tr("mode_playing")


def test_playback_without_actions_shows_error_dialog(app, dialogs) -> None:
    app.toggle_playback()
    pump(app)

    assert app.playing is False
    assert dialogs == [(tr("no_recording_title"), tr("no_recording_error"))]


def test_pause_when_not_playing_reports_error(app) -> None:
    app.toggle_pause_playback()
    pump(app)

    assert app.ui_vars.status.get() == tr("play_pause_missing")


def test_player_error_keeps_error_mode_after_finish(app, dialogs) -> None:
    app.apply_loaded_actions([make_action(0.5)])
    app.toggle_playback()

    app.handle_player_error(RuntimeError("boom"))
    pump(app)
    app.handle_player_finished(False)
    pump(app)

    assert app.playing is False
    assert app.ui_vars.mode.get() == tr("mode_error")
    assert app.ui_vars.status.get() == tr("play_error", error="RuntimeError: boom")
    assert dialogs == [(tr("play_error_title"), "RuntimeError: boom")]


def test_player_finished_normally_returns_to_ready(app) -> None:
    app.apply_loaded_actions([make_action(0.5)])
    app.toggle_playback()

    app.handle_player_finished(True)
    pump(app)

    assert app.playing is False
    assert app.ui_vars.status.get() == tr("play_done")
    assert str(app.view.widgets.status_label.cget("foreground")) == STATUS_OK


def test_player_status_is_shown(app) -> None:
    action = make_action(0.5, index=3)

    app.handle_player_status(action, 10, 20)
    pump(app)

    assert app.ui_vars.status.get() == tr("play_running", index=3, x=10, y=20)


def test_change_language_rebuilds_window_in_new_language(app) -> None:
    app.apply_loaded_actions([make_action(0.5)])

    app.ui_vars.language.set("EN")
    app.change_language()
    pump(app)

    assert app.language == "en"
    assert app.ui_vars.status.get() == tr("status_ready", "en")
    assert app.root.title() == f"{tr('app_title', 'en')} - {tr('window_state_ready', 'en')}"
    assert app.recorder.primary_suffix == tr("monitor_primary", "en")
    assert app.player.primary_suffix == tr("monitor_primary", "en")
    assert len(tree_rows(app)) == 1
    assert app.view.widgets.tree.heading("step", "text") == tr("col_step", "en")


def test_human_toggle_updates_stat_card(app) -> None:
    app.ui_vars.human.set(False)

    app.view.show_human_status()

    assert app.view.widgets.human_status_value.cget("text") == tr("stat_human_off")


def test_raw_mouse_input_updates_input_card(app) -> None:
    app.handle_raw_mouse_input("x1")
    pump(app)

    text = app.view.widgets.input_status_value.cget("text")
    assert text == app.ui_vars.last_input.get()
    assert "x1" in text


def test_window_key_events_are_forwarded_to_recorder(app) -> None:
    app.on_window_key_press(FakeKeyEvent("Return"))
    app.on_window_key_release(FakeKeyEvent("", "a"))
    app.on_window_key_press(FakeKeyEvent("", ""))

    assert app.recorder.key_events == [("press", "Return"), ("release", "a")]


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
    monkeypatch.setattr(ui, "ask_save_recording_path", lambda _translate: str(path))
    monkeypatch.setattr(ui, "ask_load_recording_path", lambda _translate: str(path))
    app.apply_loaded_actions([make_action(0.5), make_action(1.25)], record_screen_size=(2560, 1440))

    app.save_actions_to_file()
    pump(app)
    assert app.ui_vars.status.get() == tr("save_success")

    app.apply_loaded_actions([], record_screen_size=(800, 600))
    app.load_actions_from_file()
    pump(app)

    assert [(action.index, action.delay) for action in app.actions] == [(1, 0.5), (2, 1.25)]
    assert app.record_screen_size == (2560, 1440)
    assert app.ui_vars.status.get() == tr("load_success", count=2)


def test_cancelled_dialogs_change_nothing(app, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui, "ask_save_recording_path", lambda _translate: "")
    monkeypatch.setattr(ui, "ask_load_recording_path", lambda _translate: "")
    app.apply_loaded_actions([make_action(0.5)])
    status_before = app.ui_vars.status.get()

    app.save_actions_to_file()
    app.load_actions_from_file()
    pump(app)

    assert len(app.actions) == 1
    assert app.ui_vars.status.get() == status_before


def test_save_without_actions_reports_error(app) -> None:
    app.save_actions_to_file()
    pump(app)

    assert app.ui_vars.status.get() == tr("no_recording_error")


def test_load_invalid_file_shows_error_dialog(app, dialogs, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "broken.cfm.json"
    path.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(ui, "ask_load_recording_path", lambda _translate: str(path))

    app.load_actions_from_file()
    pump(app)

    assert app.ui_vars.status.get() == tr("load_invalid")
    assert len(dialogs) == 1
    assert dialogs[0][0] == tr("load_title")


def test_on_close_stops_listeners_and_destroys_window(app) -> None:
    app.start_recording()
    hotkeys = FakeHotKeys.instances[-1]

    app.on_close()

    assert app.recording is False
    assert app.recorder.running is False
    assert app.player.stop_count >= 1
    assert hotkeys.stopped is True
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()
