"""Main window view: owns the widgets and Tk variables and applies every visual update."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence

from .models import RecordedAction, RecordingMetadata
from .ui_dialogs import show_error
from .ui_layout import (
    LayoutContext,
    UICallbacks,
    UIWidgets,
    build_main_window,
    apply_column_widths,
    configure_widget,
    create_ui_variables,
    fitted_column_widths,
)
from .ui_metadata import format_tags
from .ui_presets_panel import PresetsController
from .ui_selection import build_selection_text
from .ui_state import MODE_READY, MODE_STYLES, human_status_key, status_color, window_title
from .ui_theme import apply_theme, load_logo_images
from .ui_tree import action_index_from_values, build_tree_row

Translate = Callable[..., str]

TEXT_START = "1.0"
TEXT_END = "end-1c"  # Text always ends with a newline it adds itself; leave it out.


class MainWindowView:
    """Widgets of the main window and the updates the app asks for.

    ``translate`` is looked up on every call, so passing the app's bound ``tr``
    keeps the view in step with language changes.
    """

    def __init__(self, root: tk.Tk, translate: Translate, callbacks: UICallbacks) -> None:
        self.root = root
        self.translate = translate
        self.callbacks = callbacks
        self.variables = create_ui_variables(root, translate)
        self.widgets = UIWidgets()
        self.mode = MODE_READY
        self.recording_title: str | None = None
        # Widths last fitted to the rows; reapplied only when the rows need others,
        # so columns the user dragged wider keep their width across refreshes.
        self.column_widths: tuple[int, ...] | None = None
        apply_theme(root)
        self.logo_image, self.header_logo_image = load_logo_images(root)

    def schedule(self, callback: Callable[..., object], *args: object) -> None:
        """Run ``callback`` on the Tk event loop; safe to call from listener threads."""
        self.root.after(0, lambda: callback(*args))

    def build(
        self,
        monitor_text: str,
        *,
        portable: bool = False,
        tray_supported: bool = False,
        drop_available: bool = False,
        presets: PresetsController | None = None,
    ) -> None:
        """(Re)build the main window's widgets, e.g. after a language change.

        Unapplied detail edits survive. Other top-level windows (the quick tour)
        are left open; they refresh their own texts.
        """
        notes = self.read_notes()
        for child in self.root.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        self.column_widths = None
        self.root.title(self.translate("app_title"))
        context = LayoutContext(
            translate=self.translate,
            variables=self.variables,
            callbacks=self.callbacks,
            on_human_toggle=self.show_human_status,
            header_logo=self.header_logo_image,
            monitor_text=monitor_text,
            portable=portable,
            tray_supported=tray_supported,
            drop_available=drop_available,
            presets=presets,
        )
        self.widgets = build_main_window(self.root, context)
        self._set_notes(notes)

    def set_status(self, text: str, error: bool = False) -> None:
        color = status_color(error)

        def updater() -> None:
            self.variables.status.set(text)
            configure_widget(self.widgets.status_label, foreground=color)

        self.schedule(updater)

    def set_mode(self, mode: str) -> None:
        mode_style = MODE_STYLES[mode]

        def updater() -> None:
            self.mode = mode
            self.variables.mode.set(self.translate(mode_style.text_key))
            configure_widget(self.widgets.mode_label, background=mode_style.background)
            self._refresh_window_title()

        self.schedule(updater)

    def set_recording_title(self, title: str | None) -> None:
        """Show the loaded recording's name in the window title; None hides it."""

        def updater() -> None:
            self.recording_title = title
            self._refresh_window_title()

        self.schedule(updater)

    def _refresh_window_title(self) -> None:
        state_text = self.translate(MODE_STYLES[self.mode].window_state_key)
        self.root.title(window_title(self.translate("app_title"), state_text, self.recording_title))

    def disable_tray_option(self) -> None:
        """Grey out "minimize to tray" after the tray icon turned out to be unavailable."""
        configure_widget(self.widgets.tray_checkbox, state="disabled")

    def show_record_status(self, text: str) -> None:
        configure_widget(self.widgets.record_status_value, text=text)

    def show_human_status(self) -> None:
        text = self.translate(human_status_key(self.variables.human.get()))
        configure_widget(self.widgets.human_status_value, text=text)

    def show_input_status(self, text: str) -> None:
        self.variables.last_input.set(text)
        configure_widget(self.widgets.input_status_value, text=text)

    def show_summary(self, monitor_text: str, summary_text: str) -> None:
        configure_widget(self.widgets.monitor_value, text=monitor_text)
        self.variables.summary.set(summary_text)

    def show_actions(self, actions: Sequence[RecordedAction]) -> None:
        tree = self.widgets.tree
        if tree is None:
            return
        for item in tree.get_children():
            tree.delete(item)
        rows = [build_tree_row(action, self.translate) for action in actions]
        for row in rows:
            tree.insert("", "end", values=row)
        widths = fitted_column_widths(tree, self.translate, rows)
        if widths != self.column_widths:
            apply_column_widths(tree, widths)
            self.column_widths = widths

    def selected_index(self) -> int | None:
        """Return the 0-based index of the selected row, or None when nothing is selected."""
        tree = self.widgets.tree
        if tree is None:
            return None
        selected = tree.selection()
        if not selected:
            return None
        return action_index_from_values(tree.item(selected[0], "values"))

    def select_index(self, index: int) -> None:
        """Select, focus and scroll to the row at ``index``."""
        tree = self.widgets.tree
        if tree is None:
            return
        items = tree.get_children()
        if 0 <= index < len(items):
            tree.selection_set(items[index])
            tree.focus(items[index])
            tree.see(items[index])

    def set_editing_enabled(self, enabled: bool) -> None:
        """Enable or disable the controls that must not run during recording or playback."""
        buttons = [*self.widgets.step_buttons, self.widgets.preset_apply_button]
        for button in buttons:
            if button is not None:
                button.state(["!disabled"] if enabled else ["disabled"])

    def show_selection(self, action: RecordedAction) -> None:
        configure_widget(self.widgets.selection_label, text=build_selection_text(action, self.translate))
        self.variables.selected_delay.set(f"{action.delay:.2f}")

    def clear_selection(self) -> None:
        configure_widget(self.widgets.selection_label, text=self.translate("selection_empty"))
        self.variables.selected_delay.set("")

    def show_error_dialog(self, title: str, message: str) -> None:
        self.schedule(show_error, title, message)

    def show_metadata(self, metadata: RecordingMetadata, timestamps_text: str) -> None:
        """Fill the Recording Details form from ``metadata``, replacing any unapplied edits."""
        self.variables.meta_title.set(metadata.title)
        self.variables.meta_tags.set(format_tags(metadata.tags))
        self._set_notes(metadata.notes)
        self.show_timestamps(timestamps_text)

    def show_timestamps(self, text: str) -> None:
        configure_widget(self.widgets.meta_timestamps, text=text)

    def read_metadata_form(self) -> tuple[str, str, str]:
        """Return the form's ``(title, notes, tags)`` text as typed."""
        return self.variables.meta_title.get(), self.read_notes(), self.variables.meta_tags.get()

    def read_notes(self) -> str:
        notes = self.widgets.meta_notes
        if notes is None:
            return ""
        return notes.get(TEXT_START, TEXT_END)

    def _set_notes(self, text: str) -> None:
        notes = self.widgets.meta_notes
        if notes is None:
            return
        notes.delete(TEXT_START, "end")
        notes.insert(TEXT_START, text)
        notes.edit_reset()
