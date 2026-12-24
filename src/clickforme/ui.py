"""ClickForMe app: builds the window and its flows, and owns the window's lifecycle.

The work itself lives in the flows: recording (ui_recording_flow), playback
(ui_playback_flow), files and details (ui_file_flow) and step editing
(ui_edit_flow). They share a RecordingSession and a FlowContext (ui_session).
"""

import logging
import tkinter as tk
import webbrowser

import pyautogui
from pynput import keyboard

from .app_logging import log_exception
from .dragdrop import install_file_drop
from .i18n import LANGUAGE_OPTIONS
from .mouse_buttons import format_mouse_button_label
from .screen_utils import (
    get_screen_size as detect_screen_size,
    get_virtual_bounds as detect_virtual_bounds,
    list_monitors as detect_monitors,
)
from .settings import is_portable_mode, load_settings, save_settings
from .ui_actions import HOTKEY_BINDINGS, event_key_name
from .ui_edit_flow import ActionEditor
from .ui_file_flow import RecordingFiles
from .ui_layout import UICallbacks
from .ui_metadata import format_timestamps
from .ui_onboarding import OnboardingDialog
from .ui_playback_flow import PlaybackFlow
from .ui_preferences import SettingsPersistence
from .ui_recording_flow import RecordingFlow
from .ui_session import FlowContext, RecordingSession
from .ui_settings import restore_geometry
from .ui_state import resolve_mode
from .ui_storage import describe_error
from .ui_text import FALLBACK_LANGUAGE, format_monitor_summary, translate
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

        self.session = RecordingSession(record_screen_size=self.get_screen_size())
        self.hotkey_listener: keyboard.GlobalHotKeys | None = None
        self.refresh_job: str | None = None
        self.onboarding_job: str | None = None
        self.onboarding: OnboardingDialog | None = None
        self.closed = False

        self.view = MainWindowView(self.root, self.tr, self.ui_callbacks())
        self.ui_vars = self.view.variables
        self.create_flows()
        self.preferences = SettingsPersistence(
            self.root, self.ui_vars, settings, save=save_settings, on_error=self.report_settings_error
        )
        self.preferences.apply_to_ui()
        self.tray = TrayManager(self.root, self.tr, on_toggle_playback=self.toggle_playback, on_quit=self.on_close)
        self.drop_handle = install_file_drop(self.root, self.files.on_files_dropped)

        self.build_ui()
        self.preferences.watch()
        self.start_hotkeys()
        self.poll_queues()
        self.bind_window_events()
        if not settings.onboarding_completed:
            self.onboarding_job = self.root.after(ONBOARDING_DELAY_MS, self.open_onboarding)

    def create_flows(self) -> None:
        self.ctx = FlowContext(
            session=self.session,
            view=self.view,
            translate=self.tr,
            show_error_dialog=self.show_error_dialog,
            monitor_summary=self.monitor_summary_text,
        )
        primary_suffix = self.tr("monitor_primary")
        self.files = RecordingFiles(self.ctx, language=lambda: self.language)
        self.playback = PlaybackFlow(
            self.ctx, self.ui_vars, primary_suffix=primary_suffix, sync_labels=self.sync_monitor_labels
        )
        self.capture = RecordingFlow(
            self.ctx,
            playback=self.playback,
            reset_details=self.files.reset_details,
            sync_labels=self.sync_monitor_labels,
            screen_size=self.get_screen_size,
            on_input=self.handle_raw_mouse_input,
            primary_suffix=primary_suffix,
            unknown_monitor_label=self.tr("monitor_unknown"),
        )
        self.editor = ActionEditor(self.ctx, self.ui_vars)

    def tr(self, key: str, **kwargs) -> str:
        return translate(self.language, key, **kwargs)

    def configure_window(self, saved_geometry: str) -> None:
        self.root.title(self.tr("app_title"))
        bounds = detect_virtual_bounds()
        self.root.geometry(restore_geometry(saved_geometry, bounds, min_size=WINDOW_MIN_SIZE, default=WINDOW_GEOMETRY))
        self.root.minsize(*WINDOW_MIN_SIZE)

    def ui_callbacks(self) -> UICallbacks:
        # The flows are created after the view, so these look them up when called.
        return UICallbacks(
            run_action=self.run_action,
            change_language=self.change_language,
            select_tree_row=lambda event=None: self.editor.on_select(event),
            update_delay=lambda: self.editor.update_delay(),
            delete_action=lambda: self.editor.delete(),
            open_link=self.open_link,
            apply_metadata=lambda: self.files.apply_details(),
            open_tour=self.open_onboarding,
            move_up=lambda: self.editor.move_up(),
            move_down=lambda: self.editor.move_down(),
            duplicate_action=lambda: self.editor.duplicate(),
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
        self.view.show_timestamps(format_timestamps(self.session.metadata, self.tr))
        self.apply_mode_style()
        self.ctx.update_editing_state()
        self.ctx.refresh_actions()

    # --- commands behind the buttons and F6-F10 (see ui_actions) ----------------------------

    def start_recording(self) -> None:
        self.capture.start()

    def stop_recording(self) -> None:
        self.capture.stop()

    def clear_actions(self) -> None:
        self.capture.clear()

    def toggle_playback(self) -> None:
        self.playback.toggle()

    def toggle_pause_playback(self) -> None:
        self.playback.toggle_pause()

    def save_actions_to_file(self) -> None:
        self.files.save()

    def load_actions_from_file(self) -> None:
        self.files.load_from_dialog()

    def run_action(self, action_name: str) -> None:
        action = getattr(self, action_name, None)
        if action is None:
            self.view.set_status(self.tr("status_ready"), error=True)
            return
        action()

    # --- window -------------------------------------------------------------------------------

    def apply_mode_style(self) -> None:
        session = self.session
        mode = resolve_mode(paused=self.playback.player.paused, playing=session.playing, recording=session.recording)
        self.view.set_mode(mode)

    def handle_raw_mouse_input(self, raw_button: str) -> None:
        button = format_mouse_button_label(raw_button, self.tr)
        self.view.schedule(self.view.show_input_status, self.tr("stat_input_detected", button=button, raw=raw_button))

    def on_window_key_press(self, event) -> None:
        key_name = event_key_name(event)
        if key_name:
            self.capture.recorder.record_key_event(key_name)

    def on_window_key_release(self, event) -> None:
        key_name = event_key_name(event)
        if key_name:
            self.capture.recorder.release_key_event(key_name)

    def open_link(self, url: str) -> None:
        if not url:
            self.view.set_status(self.tr("link_missing"), error=True)
            return
        webbrowser.open(url)

    def sync_monitor_labels(self) -> None:
        """Push the current language's monitor labels into the player and recorder."""
        self.playback.player.primary_suffix = self.tr("monitor_primary")
        self.capture.recorder.primary_suffix = self.tr("monitor_primary")
        self.capture.recorder.monitor_unknown_label = self.tr("monitor_unknown")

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
        self.view.set_status(self.tr("settings_save_failed", error=describe_error(error)), error=True)

    def start_hotkeys(self) -> None:
        self.hotkey_listener = keyboard.GlobalHotKeys(
            {
                hotkey: (lambda action_name=action_name: self.view.schedule(self.run_action, action_name))
                for hotkey, action_name in HOTKEY_BINDINGS.items()
            }
        )
        self.hotkey_listener.start()

    def poll_queues(self) -> None:
        """Every REFRESH_INTERVAL_MS: show newly recorded steps and run tray menu clicks."""
        # Schedule the next poll first: if this one fails, a window hidden in the tray must
        # still answer the tray's Show and Quit. Quitting cancels this job.
        self.refresh_job = self.root.after(REFRESH_INTERVAL_MS, self.poll_queues)
        try:
            if self.capture.drain():
                self.ctx.refresh_actions()
        finally:
            self.tray.run_pending()

    def get_screen_size(self) -> tuple[int, int]:
        return detect_screen_size()

    def monitor_summary_text(self) -> str:
        monitors = detect_monitors(primary_suffix=self.tr("monitor_primary"))
        return format_monitor_summary(len(monitors), self.tr)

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
        self.view.set_status(self.tr("tray_unavailable"), error=True)

    def show_error_dialog(self, title: str, message: str) -> None:
        """Show an error dialog, first bringing back a window hidden in the tray so it is seen."""
        if self.tray.hidden:
            self.tray.show_window()
        self.view.show_error_dialog(title, message)

    # --- shutdown -----------------------------------------------------------------------------

    def on_close(self) -> None:
        """Quit the app: stop input, tray and timers, save settings, close the window. Safe to call twice.

        Each step runs even if an earlier one fails (failures are logged), and the
        window is always destroyed, so a failing step cannot leave a window that
        no longer closes.
        """
        if self.closed:
            return
        self.closed = True
        self.session.recording = False
        steps = (
            self.playback.player.stop,
            self.capture.recorder.stop,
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
