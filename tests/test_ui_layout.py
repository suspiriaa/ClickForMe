from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import pytest

from clickforme import ui_layout
from clickforme.i18n import LANGUAGE_OPTIONS
from clickforme.ui_actions import FILE_ACTION_SPECS, PRIMARY_ACTION_SPECS
from clickforme.ui_layout import (
    LayoutContext,
    SupportLink,
    UICallbacks,
    build_main_window,
    configure_widget,
    create_ui_variables,
    support_links,
)
from clickforme.ui_theme import apply_theme
from clickforme.ui_tree import TREE_COLUMNS


def echo_translate(key: str, **kwargs) -> str:
    return f"<{key}>"


def iter_widgets(widget: tk.Misc):
    for child in widget.winfo_children():
        yield child
        yield from iter_widgets(child)


def button_texts(root: tk.Misc) -> dict[str, ttk.Button]:
    return {str(widget.cget("text")): widget for widget in iter_widgets(root) if isinstance(widget, ttk.Button)}


class RecordingCallbacks:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def as_ui_callbacks(self) -> UICallbacks:
        return UICallbacks(
            run_action=lambda name: self.calls.append(("run_action", name)),
            change_language=lambda _event=None: self.calls.append(("change_language", None)),
            select_tree_row=lambda _event=None: self.calls.append(("select_tree_row", None)),
            update_delay=lambda: self.calls.append(("update_delay", None)),
            delete_action=lambda: self.calls.append(("delete_action", None)),
            open_link=lambda url: self.calls.append(("open_link", url)),
        )


@pytest.fixture
def tk_root(capsys):
    # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
    try:
        with capsys.disabled():
            root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    root.withdraw()
    apply_theme(root)
    yield root
    root.destroy()


@pytest.fixture
def built(tk_root):
    recorder = RecordingCallbacks()
    human_toggles: list[bool] = []
    variables = create_ui_variables(tk_root, echo_translate)
    context = LayoutContext(
        translate=echo_translate,
        variables=variables,
        callbacks=recorder.as_ui_callbacks(),
        on_human_toggle=lambda: human_toggles.append(variables.human.get()),
        header_logo=None,
        monitor_text="2 monitors",
    )
    widgets = build_main_window(tk_root, context)
    tk_root.update_idletasks()
    return tk_root, widgets, variables, recorder, human_toggles


def test_create_ui_variables_uses_translated_defaults(tk_root) -> None:
    variables = create_ui_variables(tk_root, echo_translate)

    assert variables.status.get() == "<status_ready>"
    assert variables.summary.get() == "<summary_empty>"
    assert variables.mode.get() == "<mode_ready>"
    assert variables.last_input.get() == "<stat_input_idle>"
    assert variables.language.get() == "TR"
    assert variables.random_offset.get() == 2.0
    assert variables.loop.get() is True
    assert variables.human.get() is True
    assert variables.selected_delay.get() == ""


def test_build_main_window_returns_every_widget(built) -> None:
    _root, widgets, _variables, _recorder, _toggles = built

    for field_name in widgets.__dataclass_fields__:
        assert getattr(widgets, field_name) is not None, field_name


def test_stat_cards_show_initial_values(built) -> None:
    _root, widgets, _variables, _recorder, _toggles = built

    assert widgets.record_status_value.cget("text") == "<stat_record_value>"
    assert widgets.monitor_value.cget("text") == "2 monitors"
    assert widgets.human_status_value.cget("text") == "<stat_human_on>"
    assert widgets.input_status_value.cget("text") == "<stat_input_idle>"


def test_action_buttons_run_their_actions(built) -> None:
    root, _widgets, _variables, recorder, _toggles = built
    buttons = button_texts(root)

    for spec in (*PRIMARY_ACTION_SPECS, *FILE_ACTION_SPECS):
        buttons[f"<{spec.label_key}>"].invoke()

    assert recorder.calls == [("run_action", spec.action_name) for spec in (*PRIMARY_ACTION_SPECS, *FILE_ACTION_SPECS)]


def test_editor_buttons_call_update_and_delete(built) -> None:
    root, _widgets, _variables, recorder, _toggles = built
    buttons = button_texts(root)

    buttons["<btn_update_delay>"].invoke()
    buttons["<btn_delete_action>"].invoke()

    assert recorder.calls == [("update_delay", None), ("delete_action", None)]


def test_support_buttons_open_their_links(built) -> None:
    root, _widgets, _variables, recorder, _toggles = built
    buttons = button_texts(root)

    for link in support_links(echo_translate):
        buttons[link.label].invoke()

    assert recorder.calls == [("open_link", link.url) for link in support_links(echo_translate)]


def test_human_checkbox_triggers_toggle_callback(built) -> None:
    root, _widgets, _variables, _recorder, toggles = built
    checkbox = next(
        widget
        for widget in iter_widgets(root)
        if isinstance(widget, ttk.Checkbutton) and widget.cget("text") == "<human_label>"
    )

    checkbox.invoke()

    assert toggles == [False]


def test_tree_has_translated_headings(built) -> None:
    _root, widgets, _variables, _recorder, _toggles = built
    tree = widgets.tree

    assert tree["columns"] == tuple(column.column_id for column in TREE_COLUMNS)
    for column in TREE_COLUMNS:
        assert tree.heading(column.column_id, "text") == f"<{column.heading_key}>"
        assert tree.column(column.column_id, "width") == column.width


def test_language_combobox_lists_language_options(built) -> None:
    root, _widgets, _variables, _recorder, _toggles = built
    combo = next(widget for widget in iter_widgets(root) if isinstance(widget, ttk.Combobox))

    assert tuple(combo.cget("values")) == tuple(LANGUAGE_OPTIONS.keys())


def test_configure_widget_ignores_missing_widget(tk_root) -> None:
    label = ttk.Label(tk_root, text="before")

    configure_widget(None, text="ignored")
    configure_widget(label, text="after")

    assert label.cget("text") == "after"


def test_support_links_skip_unconfigured_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui_layout, "REPOSITORY_URL", "https://repo")
    monkeypatch.setattr(ui_layout, "PATREON_URL", "")
    monkeypatch.setattr(ui_layout, "BUY_ME_A_COFFEE_URL", "https://coffee")

    assert support_links(echo_translate) == [
        SupportLink("<btn_repo>", "https://repo", (0, 8)),
        SupportLink("<btn_support>", "https://coffee", None),
    ]
