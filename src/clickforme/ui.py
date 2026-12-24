"""ClickForMe app controller: wires the recorder, player and hotkeys to the main window view."""

import logging
import queue
import tkinter as tk
import webbrowser
from pathlib import Path

import pyautogui
from pynput import keyboard

from .app_logging import log_exception
from .dragdrop import DropOutcome, classify_dropped_paths, install_file_drop
from .i18n import LANGUAGE_OPTIONS
from .models import RecordedAction, RecordingMetadata
from .mouse_buttons import format_action_label, format_mouse_button_label
from .player import Player
from .recorder import Recorder
from .screen_utils import (
    get_screen_size as detect_screen_size,
    get_virtual_bounds as detect_virtual_bounds,
    list_monitors as detect_monitors,
)
from .serializer import RecordingValidationError
from .settings import is_portable_mode, load_settings, save_settings
from .ui_actions import HOTKEY_BINDINGS, event_key_name
from .ui_dialogs import ask_load_recording_path, ask_save_recording_path
from .ui_layout import UICallbacks
from .ui_metadata import compose_summary, display_title, format_timestamps, metadata_from_form
from .ui_onboarding import OnboardingDialog
from .ui_preferences import SettingsPersistence
from .ui_selection import delete_action, drain_action_queue, parse_delay_input, reindex_actions, update_action_delay
from .ui_settings import parse_random_offset, restore_geometry
from .ui_state import MODE_READY, TRANSITIONS, playback_jitter, resolve_mode
from .ui_storage import LOAD_EXCEPTIONS, SAVE_EXCEPTIONS, describe_error, load_actions, save_actions
from .ui_text import FALLBACK_LANGUAGE, format_actions_summary, format_monitor_summary, translate
from .ui_tray import TrayManager
from .ui_view import MainWindowView

logger = logging.getLogger(__name__)

WINDOW_GEOMETRY = "1120x760"
WINDOW_MIN_SIZE = (840, 620)
REFRESH_INTERVAL_MS = 120
PYAUTOGUI_PAUSE_SECONDS = 0.02
# Open the first-run tour once the main window has been drawn.
ONBOARDING_DELAY_MS = 500


class ClickForMeApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        settings = load_settings()
        self.language = settings.language
        self.portable = is_portable_mode()
        self.configure_window(settings.window_geometry)
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = PYAUTOGUI_PAUSE_SECONDS

        self.actions: list[RecordedAction] = []
        self.recording = False
        self.playing = False
        self.record_screen_size = self.get_screen_size()
        self.hotkey_listener: keyboard.GlobalHotKeys | None = None
        self.refresh_queue: queue.Queue[object] = queue.Queue()
        self.refresh_job: str | None = None
        self.onboarding_job: str | None = None
        self.onboarding: OnboardingDialog | None = None
        self.closed = False
        self.last_playback_error: str | None = None
        self.recording_metadata = RecordingMetadata()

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
        self.view = MainWindowView(self.root, self.tr, self.ui_callbacks())
        self.ui_vars = self.view.variables
        self.preferences = SettingsPersistence(
            self.root, self.ui_vars, settings, save=save_settings, on_error=self.report_settings_error
        )
        self.preferences.apply_to_ui()
        self.tray = TrayManager(self.root, self.tr, on_toggle_playback=self.toggle_playback, on_quit=self.on_close)
        self.drop_handle = install_file_drop(self.root, self.on_files_dropped)

        self.build_ui()
        self.preferences.watch()
        self.start_hotkeys()
        self.poll_queues()
        self.bind_window_events()
        if not settings.onboarding_completed:
            self.onboarding_job = self.root.after(ONBOARDING_DELAY_MS, self.open_onboarding)

    def tr(self, key: str, **kwargs) -> str:
        return translate(self.language, key, **kwargs)

    def configure_window(self, saved_geometry: str) -> None:
        self.root.title(self.tr("app_title"))
        bounds = detect_virtual_bounds()
        self.root.geometry(restore_geometry(saved_geometry, bounds, min_size=WINDOW_MIN_SIZE, default=WINDOW_GEOMETRY))
        self.root.minsize(*WINDOW_MIN_SIZE)

    def ui_callbacks(self) -> UICallbacks:
        return UICallbacks(
            run_action=self.run_action,
            change_language=self.change_language,
            select_tree_row=self.on_tree_select,
            update_delay=self.update_selected_delay,
            delete_action=self.delete_selected_action,
            open_link=self.open_link,
            apply_metadata=self.apply_metadata,
            open_tour=self.open_onboarding,
        )

    def bind_window_events(self) -> None:
        self.root.bind_all("<KeyPress>", self.on_window_key_press)
        self.root.bind_all("<KeyRelease>", self.on_window_key_release)
        self.root.protocol("WM_DELETE_WINDOW", self.on_window_close)
        self.root.report_callback_exception = self.report_callback_exception

    def report_callback_exception(self, exc_type, exc, tb) -> None:
        """Send errors raised in Tk callbacks to the log instead of only to stderr."""
        log_exception(exc_type, exc, tb, context="Tk callback failed")

    def build_ui(self) -> None:
        self.view.build(
            monitor_text=self.monitor_summary_text(),
            portable=self.portable,
            tray_supported=self.tray.available,
            drop_available=self.drop_handle is not None,
        )
        self.view.show_timestamps(format_timestamps(self.recording_metadata, self.tr))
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
        self.tray.refresh_labels()
        if self.onboarding is not None and self.onboarding.is_open:
            self.onboarding.refresh_texts()
        self.preferences.schedule_save()

    def report_settings_error(self, error: OSError) -> None:
        self.set_status(self.tr("settings_save_failed", error=describe_error(error)), error=True)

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

    def poll_queues(self) -> None:
        """Every REFRESH_INTERVAL_MS: show newly recorded actions and run tray menu clicks."""
        # Schedule the next poll first: if this one fails, a window hidden in the tray must
        # still answer the tray's Show and Quit. Quitting cancels this job.
        self.refresh_job = self.root.after(REFRESH_INTERVAL_MS, self.poll_queues)
        if drain_action_queue(self.refresh_queue, self.actions):
            self.refresh_tree()
        self.tray.run_pending()

    def get_screen_size(self) -> tuple[int, int]:
        return detect_screen_size()

    def monitor_summary_text(self) -> str:
        monitors = detect_monitors(primary_suffix=self.tr("monitor_primary"))
        return format_monitor_summary(len(monitors), self.tr)

    def refresh_summary(self) -> None:
        summary = format_actions_summary(self.actions, self.record_screen_size, self.tr)
        title = display_title(self.recording_metadata, self.tr) if self.actions else None
        self.view.show_summary(self.monitor_summary_text(), compose_summary(title, summary))
        self.view.set_recording_title(title)

    def set_recording_metadata(self, metadata: RecordingMetadata) -> None:
        """Make ``metadata`` the recording's details and show them in the form, title and summary."""
        self.recording_metadata = metadata
        self.view.show_metadata(metadata, format_timestamps(metadata, self.tr))
        self.refresh_summary()

    def read_metadata_form(self) -> RecordingMetadata | None:
        """Return the details form as metadata, or None after reporting why it is invalid."""
        try:
            return metadata_from_form(*self.view.read_metadata_form(), self.recording_metadata)
        except RecordingValidationError as exc:
            self.set_status(self.tr("meta_invalid", error=exc), error=True)
            return None

    def apply_metadata(self) -> None:
        metadata = self.read_metadata_form()
        if metadata is None:
            return
        self.set_recording_metadata(metadata)
        self.set_status(self.tr("meta_applied"))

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
        self.set_recording_metadata(RecordingMetadata())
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
        self.set_recording_metadata(RecordingMetadata())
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
        # What the details form shows is what gets saved, applied or not.
        metadata = self.read_metadata_form()
        if metadata is None:
            return
        # The native dialog keeps Tk events running, so hotkeys (F9 clear, F6 record) can change
        # the state while it is open: save what was on screen when Save was pressed.
        actions, screen_size, metadata_before = list(self.actions), self.record_screen_size, self.recording_metadata
        path = ask_save_recording_path(self.tr)
        if not path:
            return
        try:
            written = save_actions(
                path, actions, language=self.language, record_screen_size=screen_size, metadata=metadata
            )
        except SAVE_EXCEPTIONS as exc:
            message = describe_error(exc)
            self.set_status(message, error=True)
            self.show_error_dialog(self.tr("save_title"), message)
            return
        if self.recording_metadata is metadata_before:  # Not cleared, reloaded or re-recorded meanwhile.
            self.set_recording_metadata(written)
        self.set_status(self.tr("save_success"))

    def load_actions_from_file(self) -> None:
        path = ask_load_recording_path(self.tr)
        if path:
            self.load_recording_path(path)

    def on_files_dropped(self, paths: list[Path]) -> None:
        decision = classify_dropped_paths(paths, busy=self.recording or self.playing)
        if decision.outcome is DropOutcome.LOAD and decision.path is not None:
            self.load_recording_path(str(decision.path))
        elif decision.message_key is not None:
            self.set_status(self.tr(decision.message_key), error=True)

    def load_recording_path(self, path: str) -> None:
        try:
            loaded = load_actions(path)
        except LOAD_EXCEPTIONS as exc:
            self.set_status(self.tr("load_invalid"), error=True)
            self.show_error_dialog(self.tr("load_title"), f"{self.tr('load_invalid')}\n\n{describe_error(exc)}")
            return
        self.apply_loaded_actions(loaded.actions, record_screen_size=loaded.record_screen_size)
        self.set_recording_metadata(loaded.metadata)
        self.set_status(self.tr("load_success", count=len(self.actions)))

    def toggle_playback(self) -> None:
        if self.playing:
            self.stop_playback()
            return
        if not self.actions:
            self.set_status(self.tr("no_recording_error"), error=True)
            self.show_error_dialog(self.tr("no_recording_title"), self.tr("no_recording_error"))
            return
        human_like = self.ui_vars.human.get()
        random_offset = 0.0
        if human_like:  # The offset only matters for human-like playback.
            try:
                random_offset = parse_random_offset(self.ui_vars.random_offset.get())
            except ValueError:
                self.set_status(self.tr("random_offset_invalid"), error=True)
                return
        self.sync_monitor_labels()
        self.last_playback_error = None
        self.playing = True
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
            self.show_error_dialog(self.tr("play_error_title"), error_message)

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

    def open_onboarding(self) -> None:
        """Show the quick tour, or bring it to the front if it is already open."""
        if self.onboarding_job is not None:  # Quick Tour clicked before the first-run timer fired.
            self.root.after_cancel(self.onboarding_job)
            self.onboarding_job = None
        if self.onboarding is not None and self.onboarding.is_open:
            self.onboarding.window.lift()
            return
        self.onboarding = OnboardingDialog(self.root, self.tr, self.on_onboarding_finished)

    def on_onboarding_finished(self, _completed: bool) -> None:
        # Finished or skipped, the tour does not open by itself again.
        self.preferences.update(onboarding_completed=True)

    def on_window_close(self) -> None:
        """Window close button: hide to the tray when the user chose that, otherwise quit."""
        if not (self.ui_vars.minimize_to_tray.get() and self.tray.available):
            self.on_close()
            return
        if self.tray.hide_window():
            return
        self.view.disable_tray_option()
        self.set_status(self.tr("tray_unavailable"), error=True)

    def show_error_dialog(self, title: str, message: str) -> None:
        """Show an error dialog, first bringing back a window hidden in the tray so it is seen."""
        if self.tray.hidden:
            self.tray.show_window()
        self.view.show_error_dialog(title, message)

    def on_close(self) -> None:
        """Quit the app: stop input, tray and timers, save settings, close the window. Safe to call twice.

        Each step runs even if an earlier one fails (failures are logged), and the
        window is always destroyed, so a failing step cannot leave a window that
        no longer closes.
        """
        if self.closed:
            return
        self.closed = True
        self.recording = False
        steps = (
            self.player.stop,
            self.recorder.stop,
            self.stop_hotkeys,
            self.tray.stop,
            self.uninstall_drop_hook,
            self.cancel_timers,
            self.save_settings_on_close,
        )
        try:
            for step in steps:
                try:
                    step()
                except Exception:
                    logger.exception("Shutdown step %s failed", getattr(step, "__name__", step))
        finally:
            self.root.destroy()

    def stop_hotkeys(self) -> None:
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()

    def uninstall_drop_hook(self) -> None:
        if self.drop_handle is not None:
            self.drop_handle.uninstall()

    def cancel_timers(self) -> None:
        for job in (self.refresh_job, self.onboarding_job):
            if job is not None:
                self.root.after_cancel(job)

    def save_settings_on_close(self) -> None:
        # Keep the saved size and position when the window is maximized, minimized or in the tray.
        geometry = self.root.geometry() if self.root.state() == "normal" else None
        self.preferences.save_on_close(geometry)

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    app = ClickForMeApp()
    app.run()


if __name__ == "__main__":
    main()
