from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import pytest

from clickforme import ui_layout
from clickforme.i18n import LANGUAGE_OPTIONS, TRANSLATIONS
from clickforme.ui_actions import FILE_ACTION_SPECS, PRIMARY_ACTION_SPECS
from clickforme.presets import PresetLibrary
from clickforme.settings import RANDOM_OFFSET_MAX, RANDOM_OFFSET_MIN
from clickforme.ui_presets_panel import PresetsController
from clickforme.ui_metadata import TITLE_INPUT_LIMIT
from clickforme.ui_layout import (
    LayoutContext,
    SupportLink,
    UICallbacks,
    UIWidgets,
    build_main_window,
    configure_widget,
    create_ui_variables,
    support_links,
)
from clickforme.ui_editor_panel import WRAP_MARGIN
from clickforme.ui_text import translate
from clickforme.ui_theme import apply_theme
from clickforme.ui_tree import TREE_COLUMNS, sample_rows

# ttk draws a few pixels of padding inside every cell; text narrower than the column minus this is never cut.
TTK_CELL_PADDING = 8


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
            apply_metadata=lambda: self.calls.append(("apply_metadata", None)),
            open_tour=lambda: self.calls.append(("open_tour", None)),
            move_up=lambda: self.calls.append(("move_up", None)),
            move_down=lambda: self.calls.append(("move_down", None)),
            duplicate_action=lambda: self.calls.append(("duplicate_action", None)),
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
    assert variables.random_offset.get() == "2.0"
    assert variables.meta_title.get() == ""
    assert variables.meta_tags.get() == ""
    assert variables.loop.get() is True
    assert variables.human.get() is True
    assert variables.selected_delay.get() == ""


def test_build_main_window_returns_every_widget(built) -> None:
    _root, widgets, _variables, _recorder, _toggles = built

    optional = {"preset_apply_button"}  # only when a presets controller is given
    for field_name in widgets.__dataclass_fields__:
        if field_name not in optional:
            assert getattr(widgets, field_name) is not None, field_name
    assert widgets.preset_apply_button is None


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


@pytest.mark.parametrize("language", sorted(TRANSLATIONS))
def test_tree_columns_fit_their_longest_labels_without_widening_the_table(tk_root, language: str) -> None:
    def tr(key: str, **kwargs) -> str:
        return translate(language, key, **kwargs)

    # A tree that is never laid out keeps the widths exactly as fitted (ttk stretches them once shown).
    tree = ttk.Treeview(tk_root, columns=[column.column_id for column in TREE_COLUMNS], show="headings")
    ui_layout.apply_column_widths(tree, ui_layout.fitted_column_widths(tree, tr))
    style = ttk.Style(tk_root)
    heading_font = tkfont.Font(root=tk_root, font=style.lookup("Treeview.Heading", "font"))
    cell_font = tkfont.Font(root=tk_root, font=style.lookup("Treeview", "font"))
    rows = sample_rows(tr)
    widths = [int(tree.column(column.column_id, "width")) for column in TREE_COLUMNS]

    if sys.platform == "win32":
        # Measured with the Windows UI fonts: the table asks for no more room than before, so at the
        # default 1120 px window (where it gets about 690 px) ttk only ever stretches these widths.
        assert sum(widths) <= sum(column.width for column in TREE_COLUMNS)
    for position, (column, width) in enumerate(zip(TREE_COLUMNS, widths)):
        texts = [str(row[position]) for row in rows]
        widest = max([heading_font.measure(tr(column.heading_key)), *map(cell_font.measure, texts)])
        assert width >= widest + TTK_CELL_PADDING, (column.column_id, width, widest)


def test_selection_label_wraps_inside_the_card_instead_of_widening_it(built) -> None:
    root, widgets, _variables, _recorder, _toggles = built
    label = widgets.selection_label
    label.configure(text="Selected action: #12 | Hotkey: Ctrl+Shift+E | 1920, 1080 | \\\\.\\DISPLAY1 / Primary")
    root.update_idletasks()

    assert label.winfo_reqwidth() < 60  # The text does not set the card's width.

    label.event_generate("<Configure>", width=300, height=40)

    assert int(label.cget("wraplength")) == 300 - WRAP_MARGIN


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
    monkeypatch.setattr(ui_layout, "KREOSUS_URL", "")
    monkeypatch.setattr(ui_layout, "BUY_ME_A_COFFEE_URL", "https://coffee")

    assert support_links(echo_translate) == [
        SupportLink("<btn_repo>", "https://repo", (0, 8)),
        SupportLink("<btn_support>", "https://coffee", None),
    ]


def test_support_links_show_every_configured_link_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui_layout, "REPOSITORY_URL", "https://repo")
    monkeypatch.setattr(ui_layout, "PATREON_URL", "https://patreon")
    monkeypatch.setattr(ui_layout, "KREOSUS_URL", "https://kreosus")
    monkeypatch.setattr(ui_layout, "BUY_ME_A_COFFEE_URL", "")

    assert support_links(echo_translate) == [
        SupportLink("<btn_repo>", "https://repo", (0, 8)),
        SupportLink("<btn_patreon>", "https://patreon", (0, 8)),
        SupportLink("<btn_kreosus>", "https://kreosus", None),
    ]


def test_support_links_hide_even_the_repository_without_url(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("REPOSITORY_URL", "PATREON_URL", "KREOSUS_URL", "BUY_ME_A_COFFEE_URL"):
        monkeypatch.setattr(ui_layout, name, "")

    assert support_links(echo_translate) == []


def build_with(
    root: tk.Tk,
    *,
    portable: bool = False,
    tray_supported: bool = False,
    drop_available: bool = False,
    presets: PresetsController | None = None,
) -> tuple[UIWidgets, RecordingCallbacks]:
    recorder = RecordingCallbacks()
    context = LayoutContext(
        translate=echo_translate,
        variables=create_ui_variables(root, echo_translate),
        callbacks=recorder.as_ui_callbacks(),
        on_human_toggle=lambda: None,
        header_logo=None,
        monitor_text="",
        portable=portable,
        tray_supported=tray_supported,
        drop_available=drop_available,
        presets=presets,
    )
    return build_main_window(root, context), recorder


def label_texts(root: tk.Misc) -> list[str]:
    return [str(widget.cget("text")) for widget in iter_widgets(root) if isinstance(widget, ttk.Label)]


def test_details_card_has_translated_labels(built) -> None:
    root, _widgets, _variables, _recorder, _toggles = built
    texts = label_texts(root)

    for key in ("meta_section_title", "meta_title_label", "meta_notes_label", "meta_tags_label"):
        assert f"<{key}>" in texts


def test_apply_details_button_calls_callback(built) -> None:
    root, _widgets, _variables, recorder, _toggles = built

    button_texts(root)["<btn_apply_meta>"].invoke()

    assert recorder.calls == [("apply_metadata", None)]


def test_title_entry_refuses_text_past_the_file_format_limit(built) -> None:
    root, _widgets, variables, _recorder, _toggles = built
    title_entry = next(
        widget
        for widget in iter_widgets(root)
        if isinstance(widget, ttk.Entry) and str(widget.cget("textvariable")) == str(variables.meta_title)
    )

    title_entry.insert(0, "x" * (TITLE_INPUT_LIMIT + 1))
    assert variables.meta_title.get() == ""

    title_entry.insert(0, "x" * TITLE_INPUT_LIMIT)
    assert variables.meta_title.get() == "x" * TITLE_INPUT_LIMIT


def test_notes_box_is_editable_text(built) -> None:
    _root, widgets, _variables, _recorder, _toggles = built

    widgets.meta_notes.insert("1.0", "line 1\nline 2")

    assert widgets.meta_notes.get("1.0", "end-1c") == "line 1\nline 2"


@pytest.mark.parametrize("portable", [False, True])
def test_portable_badge_only_in_portable_mode(tk_root, portable: bool) -> None:
    build_with(tk_root, portable=portable)

    assert ("<portable_mode_badge>" in label_texts(tk_root)) is portable


def test_language_list_shows_every_language_without_scrolling(built) -> None:
    root, _widgets, _variables, _recorder, _toggles = built
    combo = next(widget for widget in iter_widgets(root) if isinstance(widget, ttk.Combobox))

    assert int(combo.cget("height")) == len(LANGUAGE_OPTIONS)


def test_random_offset_spinbox_covers_the_valid_range(built) -> None:
    root, _widgets, _variables, _recorder, _toggles = built
    spinbox = next(widget for widget in iter_widgets(root) if isinstance(widget, ttk.Spinbox))

    assert (float(spinbox.cget("from")), float(spinbox.cget("to"))) == (RANDOM_OFFSET_MIN, RANDOM_OFFSET_MAX)


def test_quick_tour_button_calls_open_tour(built) -> None:
    root, _widgets, _variables, recorder, _toggles = built

    button_texts(root)["<btn_tour>"].invoke()

    assert recorder.calls == [("open_tour", None)]


@pytest.mark.parametrize("supported", [False, True])
def test_tray_checkbox_is_disabled_without_tray_support(tk_root, supported: bool) -> None:
    widgets, _recorder = build_with(tk_root, tray_supported=supported)

    assert widgets.tray_checkbox.cget("text") == "<tray_minimize_label>"
    assert widgets.tray_checkbox.instate(["disabled"]) is not supported


@pytest.mark.parametrize("available", [False, True])
def test_drop_hint_only_when_drops_work(tk_root, available: bool) -> None:
    build_with(tk_root, drop_available=available)

    assert ("<drop_hint>" in label_texts(tk_root)) is available


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only binding check")
def test_side_mouse_buttons_are_not_bound_to_scrolling_on_windows(built) -> None:
    root, _widgets, _variables, _recorder, _toggles = built

    assert root.bind_all("<MouseWheel>")
    assert not root.bind_all("<Button-4>")
    assert not root.bind_all("<Button-5>")


def test_step_buttons_call_their_commands(built) -> None:
    root, widgets, _variables, recorder, _toggles = built
    buttons = button_texts(root)

    for key in ("btn_move_up", "btn_move_down", "btn_duplicate_action"):
        buttons[f"<{key}>"].invoke()

    assert recorder.calls == [("move_up", None), ("move_down", None), ("duplicate_action", None)]
    # Every editor button that changes steps is disabled while recording or playback runs.
    assert [str(button.cget("text")) for button in widgets.step_buttons] == [
        "<btn_update_delay>",
        "<btn_move_up>",
        "<btn_move_down>",
        "<btn_duplicate_action>",
        "<btn_delete_action>",
    ]


def test_presets_card_goes_under_the_details_card_and_info_moves_down(tk_root) -> None:
    controller = PresetsController(
        PresetLibrary.from_presets([]),
        read_playback_values=lambda: (True, 2.0, True),
        apply_playback_values=lambda _preset: None,
        set_status=lambda _text, _error: None,
        translate=echo_translate,
        ask_import_path=lambda: "",
        ask_export_path=lambda: "",
    )

    widgets, _recorder = build_with(tk_root, presets=controller)

    card = widgets.preset_apply_button.master.master
    assert (card.grid_info()["row"], card.grid_info()["column"]) == (2, 1)
    tips = next(widget for widget in iter_widgets(tk_root) if isinstance(widget, ttk.LabelFrame))
    assert tips.master.grid_info()["row"] == 3
    assert widgets.tree.master.master.grid_info()["rowspan"] == 3
