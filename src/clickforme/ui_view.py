"""Main window view: owns the widgets and Tk variables and applies every visual update."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence

from .models import RecordedAction
from .ui_dialogs import show_error
from .ui_layout import (
    LayoutContext,
    UICallbacks,
    UIWidgets,
    build_main_window,
    configure_widget,
    create_ui_variables,
)
from .ui_selection import build_selection_text
from .ui_state import MODE_STYLES, human_status_key, status_color, window_title
from .ui_theme import apply_theme, load_logo_images
from .ui_tree import action_index_from_values, build_tree_row

Translate = Callable[..., str]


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
        apply_theme(root)
        self.logo_image, self.header_logo_image = load_logo_images(root)

    def schedule(self, callback: Callable[..., object], *args: object) -> None:
        """Run ``callback`` on the Tk event loop; safe to call from listener threads."""
        self.root.after(0, lambda: callback(*args))

    def build(self, monitor_text: str) -> None:
        """(Re)build every widget, e.g. after a language change."""
        for child in self.root.winfo_children():
            child.destroy()
        self.root.title(self.translate("app_title"))
        context = LayoutContext(
            translate=self.translate,
            variables=self.variables,
            callbacks=self.callbacks,
            on_human_toggle=self.show_human_status,
            header_logo=self.header_logo_image,
            monitor_text=monitor_text,
        )
        self.widgets = build_main_window(self.root, context)

    def set_status(self, text: str, error: bool = False) -> None:
        color = status_color(error)

        def updater() -> None:
            self.variables.status.set(text)
            configure_widget(self.widgets.status_label, foreground=color)

        self.schedule(updater)

    def set_mode(self, mode: str) -> None:
        mode_style = MODE_STYLES[mode]

        def updater() -> None:
            self.variables.mode.set(self.translate(mode_style.text_key))
            configure_widget(self.widgets.mode_label, background=mode_style.background)
            self.root.title(window_title(self.translate("app_title"), self.translate(mode_style.window_state_key)))

        self.schedule(updater)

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
        for action in actions:
            tree.insert("", "end", values=build_tree_row(action, self.translate))

    def selected_index(self) -> int | None:
        """Return the 0-based index of the selected row, or None when nothing is selected."""
        tree = self.widgets.tree
        if tree is None:
            return None
        selected = tree.selection()
        if not selected:
            return None
        return action_index_from_values(tree.item(selected[0], "values"))

    def show_selection(self, action: RecordedAction) -> None:
        configure_widget(self.widgets.selection_label, text=build_selection_text(action, self.translate))
        self.variables.selected_delay.set(f"{action.delay:.2f}")

    def clear_selection(self) -> None:
        configure_widget(self.widgets.selection_label, text=self.translate("selection_empty"))
        self.variables.selected_delay.set("")

    def show_error_dialog(self, title: str, message: str) -> None:
        self.schedule(show_error, title, message)
