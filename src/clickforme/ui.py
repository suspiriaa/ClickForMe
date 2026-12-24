"""ClickForMe app controller: wires the recorder, player and hotkeys to the main window view."""

import queue
import tkinter as tk
import webbrowser

import pyautogui
from pynput import keyboard

from .i18n import LANGUAGE_OPTIONS
from .models import RecordedAction
from .mouse_buttons import format_action_label, format_mouse_button_label
from .player import Player
from .recorder import Recorder
from .screen_utils import get_screen_size as detect_screen_size, list_monitors as detect_monitors
from .ui_actions import HOTKEY_BINDINGS, event_key_name
from .ui_dialogs import ask_load_recording_path, ask_save_recording_path
from .ui_layout import UICallbacks
from .ui_selection import delete_action, drain_action_queue, parse_delay_input, reindex_actions, update_action_delay
from .ui_state import MODE_READY, TRANSITIONS, playback_jitter, resolve_mode
from .ui_storage import LOAD_EXCEPTIONS, load_actions, save_actions
from .ui_text import FALLBACK_LANGUAGE, format_actions_summary, format_monitor_summary, translate
from .ui_view import MainWindowView

DEFAULT_LANGUAGE = "tr"
WINDOW_GEOMETRY = "1120x760"
WINDOW_MIN_SIZE = (840, 620)
REFRESH_INTERVAL_MS = 120
PYAUTOGUI_PAUSE_SECONDS = 0.02


class ClickForMeApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.language = DEFAULT_LANGUAGE
        self.root.title(self.tr("app_title"))
        self.root.geometry(WINDOW_GEOMETRY)
        self.root.minsize(*WINDOW_MIN_SIZE)
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = PYAUTOGUI_PAUSE_SECONDS

        self.actions: list[RecordedAction] = []
        self.recording = False
        self.playing = False
        self.record_screen_size = self.get_screen_size()
        self.hotkey_listener: keyboard.GlobalHotKeys | None = None
        self.refresh_queue: queue.Queue[object] = queue.Queue()
        self.refresh_job: str | None = None
        self.last_playback_error: str | None = None

        self.player = Player(
            on_status=self.handle_player_status,
            on_error=self.handle_player_error,
            on_finished=self.handle_player_finished,
            primary_suffix=self.tr("monitor_primary"),
        )
        self.recorder = Recorder(
            self.handle_recorded_action,
            on_input=self.handle_raw_mouse_input,
            monitor_unknown_label=self.tr("monitor_unknown"),
            primary_suffix=self.tr("monitor_primary"),
        )
        callbacks = UICallbacks(
            run_action=self.run_action,
            change_language=self.change_language,
            select_tree_row=self.on_tree_select,
            update_delay=self.update_selected_delay,
            delete_action=self.delete_selected_action,
            open_link=self.open_link,
        )
        self.view = MainWindowView(self.root, self.tr, callbacks)
        self.ui_vars = self.view.variables

        self.build_ui()
        self.start_hotkeys()
        self.process_refresh_queue()
        self.root.bind_all("<KeyPress>", self.on_window_key_press)
        self.root.bind_all("<KeyRelease>", self.on_window_key_release)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def tr(self, key: str, **kwargs) -> str:
        return translate(self.language, key, **kwargs)

    def build_ui(self) -> None:
        self.view.build(monitor_text=self.monitor_summary_text())
        self.apply_mode_style()
        self.refresh_summary()
        self.refresh_tree()

    def set_status(self, text: str, error: bool = False) -> None:
        self.view.set_status(text, error=error)

    def apply_mode_style(self) -> None:
        self.view.set_mode(resolve_mode(paused=self.player.paused, playing=self.playing, recording=self.recording))

    def apply_transition(self, name: str, **status_kwargs) -> None:
        """Show a state change from ``TRANSITIONS``; ``status_kwargs`` fill the status text."""
        transition = TRANSITIONS[name]
        self.view.set_mode(transition.mode)
        if transition.record_status_key is not None:
            self.view.show_record_status(self.tr(transition.record_status_key))
        self.set_status(self.tr(transition.status_key, **status_kwargs), error=transition.error)

    def handle_raw_mouse_input(self, raw_button: str) -> None:
        button = format_mouse_button_label(raw_button, self.tr)
        self.view.schedule(self.view.show_input_status, self.tr("stat_input_detected", button=button, raw=raw_button))

    def on_window_key_press(self, event) -> None:
        key_name = event_key_name(event)
        if key_name:
            self.recorder.record_key_event(key_name)

    def on_window_key_release(self, event) -> None:
        key_name = event_key_name(event)
        if key_name:
            self.recorder.release_key_event(key_name)

    def open_link(self, url: str) -> None:
        if not url:
            self.set_status(self.tr("link_missing"), error=True)
            return
        webbrowser.open(url)

    def sync_monitor_labels(self) -> None:
        """Push the current language's monitor labels into the player and recorder."""
        self.player.primary_suffix = self.tr("monitor_primary")
        self.recorder.primary_suffix = self.tr("monitor_primary")
        self.recorder.monitor_unknown_label = self.tr("monitor_unknown")

    def change_language(self, _event=None) -> None:
        new_language = LANGUAGE_OPTIONS.get(self.ui_vars.language.get(), FALLBACK_LANGUAGE)
        if new_language == self.language:
            return
        self.language = new_language
        self.sync_monitor_labels()
        self.ui_vars.status.set(self.tr("status_ready"))
        self.ui_vars.last_input.set(self.tr("stat_input_idle"))
        self.build_ui()

    def start_hotkeys(self) -> None:
        self.hotkey_listener = keyboard.GlobalHotKeys(
            {
                hotkey: (lambda action_name=action_name: self.view.schedule(self.run_action, action_name))
                for hotkey, action_name in HOTKEY_BINDINGS.items()
            }
        )
        self.hotkey_listener.start()

    def run_action(self, action_name: str) -> None:
        action = getattr(self, action_name, None)
        if action is None:
            self.set_status(self.tr("status_ready"), error=True)
            return
        action()

    def process_refresh_queue(self) -> None:
        if drain_action_queue(self.refresh_queue, self.actions):
            self.refresh_tree()
        self.refresh_job = self.root.after(REFRESH_INTERVAL_MS, self.process_refresh_queue)

    def get_screen_size(self) -> tuple[int, int]:
        return detect_screen_size()

    def monitor_summary_text(self) -> str:
        monitors = detect_monitors(primary_suffix=self.tr("monitor_primary"))
        return format_monitor_summary(len(monitors), self.tr)

    def refresh_summary(self) -> None:
        summary = format_actions_summary(self.actions, self.record_screen_size, self.tr)
        self.view.show_summary(self.monitor_summary_text(), summary)

    def refresh_tree(self) -> None:
        self.view.show_actions(self.actions)
        self.refresh_summary()

    def apply_loaded_actions(
        self,
        loaded_actions: list[RecordedAction],
        *,
        record_screen_size: tuple[int, int] | None = None,
    ) -> None:
        self.actions = list(loaded_actions)
        reindex_actions(self.actions)
        if record_screen_size is not None:
            self.record_screen_size = record_screen_size
        self.refresh_tree()

    def clear_actions(self) -> None:
        if self.recording:
            self.set_status(self.tr("clear_blocked"), error=True)
            return
        if self.playing:
            self.stop_playback()
        self.actions.clear()
        self.refresh_tree()
        self.view.clear_selection()
        self.apply_transition("cleared")

    def start_recording(self) -> None:
        if self.recording:
            self.set_status(self.tr("recording_already"), error=True)
            return
        if self.playing:
            self.stop_playback()
        self.actions.clear()
        self.refresh_tree()
        self.recording = True
        self.record_screen_size = self.get_screen_size()
        self.view.clear_selection()
        self.sync_monitor_labels()
        self.recorder.start()
        self.apply_transition("recording_started")

    def stop_recording(self) -> None:
        if not self.recording:
            self.set_status(self.tr("record_stop_missing"), error=True)
            return
        self.recording = False
        self.recorder.stop()
        drain_action_queue(self.refresh_queue, self.actions)
        self.refresh_tree()
        if self.actions:
            self.apply_transition("recording_done", count=len(self.actions))
        else:
            self.apply_transition("recording_empty")

    def handle_recorded_action(self, action: RecordedAction) -> None:
        predicted_index = len(self.actions) + self.refresh_queue.qsize() + 1
        self.refresh_queue.put(action)
        button = format_action_label(action, self.tr)
        x, y = action.recorded_x, action.recorded_y
        self.set_status(self.tr("recorded_action", index=predicted_index, button=button, x=x, y=y, delay=action.delay))

    def on_tree_select(self, _event=None) -> None:
        index = self.view.selected_index()
        if index is None:
            self.view.clear_selection()
            return
        self.view.show_selection(self.actions[index])

    def update_selected_delay(self) -> None:
        selected_index = self.view.selected_index()
        if selected_index is None:
            self.set_status(self.tr("select_first_update"), error=True)
            return
        try:
            delay = parse_delay_input(self.ui_vars.selected_delay.get())
        except ValueError:
            self.set_status(self.tr("delay_invalid"), error=True)
            return
        update_action_delay(self.actions, selected_index, delay)
        self.refresh_tree()
        self.set_status(self.tr("delay_updated", index=selected_index + 1))

    def delete_selected_action(self) -> None:
        selected_index = self.view.selected_index()
        if selected_index is None:
            self.set_status(self.tr("select_first_delete"), error=True)
            return
        delete_action(self.actions, selected_index)
        reindex_actions(self.actions)
        self.refresh_tree()
        self.view.clear_selection()
        self.set_status(self.tr("action_deleted"))

    def save_actions_to_file(self) -> None:
        if not self.actions:
            self.set_status(self.tr("no_recording_error"), error=True)
            return
        path = ask_save_recording_path(self.tr)
        if not path:
            return
        try:
            save_actions(path, self.actions, language=self.language, record_screen_size=self.record_screen_size)
        except OSError as exc:
            self.set_status(str(exc), error=True)
            self.view.show_error_dialog(self.tr("save_title"), str(exc))
            return
        self.set_status(self.tr("save_success"))

    def load_actions_from_file(self) -> None:
        path = ask_load_recording_path(self.tr)
        if not path:
            return
        try:
            loaded_actions, parsed_screen_size = load_actions(path)
        except LOAD_EXCEPTIONS as exc:
            self.set_status(self.tr("load_invalid"), error=True)
            self.view.show_error_dialog(self.tr("load_title"), f"{self.tr('load_invalid')}\n\n{exc}")
            return
        self.apply_loaded_actions(loaded_actions, record_screen_size=parsed_screen_size)
        self.set_status(self.tr("load_success", count=len(self.actions)))

    def toggle_playback(self) -> None:
        if self.playing:
            self.stop_playback()
            return
        if not self.actions:
            self.set_status(self.tr("no_recording_error"), error=True)
            self.view.show_error_dialog(self.tr("no_recording_title"), self.tr("no_recording_error"))
            return
        self.sync_monitor_labels()
        self.last_playback_error = None
        self.playing = True
        human_like = self.ui_vars.human.get()
        # Read the offset box only for human-like playback; its text may not be a number.
        random_offset = self.ui_vars.random_offset.get() if human_like else 0.0
        self.player.play(
            self.actions,
            loop=self.ui_vars.loop.get(),
            human_like=human_like,
            jitter=playback_jitter(random_offset, human_like),
        )
        self.apply_transition("playback_started")

    def stop_playback(self) -> None:
        self.player.stop()
        self.playing = False
        self.apply_transition("playback_stopped")

    def toggle_pause_playback(self) -> None:
        if not self.playing:
            self.set_status(self.tr("play_pause_missing"), error=True)
            return
        if self.player.paused:
            changed, transition = self.player.resume(), "playback_resumed"
        else:
            changed, transition = self.player.pause(), "playback_paused"
        if not changed:
            self.set_status(self.tr("play_pause_missing"), error=True)
            return
        self.apply_transition(transition)

    def handle_player_status(self, action: RecordedAction, x: int, y: int) -> None:
        self.set_status(self.tr("play_running", index=action.index, x=x, y=y))

    def handle_player_error(self, exc: Exception) -> None:
        def show_playback_error() -> None:
            self.playing = False
            error_message = f"{type(exc).__name__}: {exc}"
            self.last_playback_error = error_message
            self.apply_transition("playback_failed", error=error_message)
            self.view.show_error_dialog(self.tr("play_error_title"), error_message)

        self.view.schedule(show_playback_error)

    def handle_player_finished(self, completed_normally: bool) -> None:
        def finish() -> None:
            self.playing = False
            if self.last_playback_error is not None:
                return
            self.view.set_mode(MODE_READY)
            if completed_normally and self.actions:
                self.apply_transition("playback_done")

        self.view.schedule(finish)

    def on_close(self) -> None:
        self.recording = False
        self.player.stop()
        self.recorder.stop()
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
        if self.refresh_job is not None:
            self.root.after_cancel(self.refresh_job)
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    app = ClickForMeApp()
    app.run()


if __name__ == "__main__":
    main()
