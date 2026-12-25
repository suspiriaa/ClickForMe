from __future__ import annotations

from collections.abc import Callable
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from pathlib import Path

import pytest

from clickforme import ui_presets_panel
from clickforme.locales import LOCALE_CATALOGS
from clickforme.presets import (
    MAX_NAME_LENGTH,
    PlaybackPreset,
    PresetLibrary,
    PresetValidationError,
    make_preset,
)
from clickforme.ui_details_panel import build_details_card
from clickforme.ui_editor_panel import WRAP_MARGIN, EditorCommands, build_editor_card
from clickforme.ui_presets_panel import (
    PresetsController,
    PresetsPanel,
    build_presets_panel,
    playback_bridge,
)
from clickforme.ui_theme import apply_theme


@pytest.fixture(autouse=True)
def no_real_settings_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Safety net: anything that still reaches the real settings module writes under tmp_path.
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.delenv("CLICKFORME_PORTABLE", raising=False)


def fake_translate(key: str, **kwargs: object) -> str:
    if not kwargs:
        return key
    return key + "|" + ",".join(f"{name}={value}" for name, value in sorted(kwargs.items()))


def preset(name: str, *, human: bool = True, offset: float = 2.0, loop: bool = False) -> PlaybackPreset:
    return make_preset(name, human_enabled=human, random_offset=offset, loop_enabled=loop)


class Harness:
    """Fakes for everything the controller talks to."""

    def __init__(self, presets: list[PlaybackPreset] | None = None) -> None:
        self.playback: tuple[bool, float, bool] | Exception = (True, 4.0, False)
        self.applied: list[PlaybackPreset] = []
        self.statuses: list[tuple[str, bool]] = []
        self.saved: list[list[PlaybackPreset]] = []
        self.save_error: Exception | None = None
        self.import_path: str = ""
        self.export_path: str = ""
        self.imported: list[PlaybackPreset] | Exception = []
        self.exported: list[tuple[Path, list[PlaybackPreset]]] = []
        self.export_error: Exception | None = None
        self.ask_import = lambda: self.import_path
        self.ask_export = lambda: self.export_path
        self.controller = PresetsController(
            PresetLibrary.from_presets(presets or []),
            read_playback_values=self.read,
            apply_playback_values=self.applied.append,
            set_status=lambda text, error: self.statuses.append((text, error)),
            translate=fake_translate,
            ask_import_path=lambda: self.ask_import(),
            ask_export_path=lambda: self.ask_export(),
            save=self.save,
            import_file=self.import_file,
            export_file=self.export_file,
        )

    def read(self) -> tuple[bool, float, bool]:
        if isinstance(self.playback, Exception):
            raise self.playback
        return self.playback

    def save(self, path: object, presets: object) -> Path:
        assert path is None
        if self.save_error is not None:
            raise self.save_error
        self.saved.append(list(presets))
        return Path("presets.json")

    def import_file(self, path: Path) -> list[PlaybackPreset]:
        if isinstance(self.imported, Exception):
            raise self.imported
        return list(self.imported)

    def export_file(self, path: Path, presets: object) -> Path:
        if self.export_error is not None:
            raise self.export_error
        self.exported.append((path, list(presets)))
        return path

    @property
    def last_status(self) -> tuple[str, bool]:
        return self.statuses[-1]


# --- save ------------------------------------------------------------------------


def test_save_stores_the_current_playback_values_under_the_draft_name() -> None:
    harness = Harness()
    harness.playback = (False, 7.5, True)
    harness.controller.set_draft_name("  Night farm ")

    assert harness.controller.save_current()

    assert harness.controller.library.names() == ["Night farm"]
    assert harness.saved == [[preset("Night farm", human=False, offset=7.5, loop=True)]]
    assert harness.controller.selected_name == "Night farm"
    assert harness.last_status == ("preset_saved|name=Night farm", False)


def test_save_replaces_a_preset_with_the_same_name() -> None:
    harness = Harness([preset("Farm", offset=1)])
    harness.controller.set_draft_name("farm")
    harness.controller.save_current()
    assert harness.controller.library.names() == ["farm"]
    assert harness.controller.library.get("farm").random_offset == 4.0


def test_save_with_an_invalid_offset_box_reports_it() -> None:
    harness = Harness()
    harness.playback = ValueError("could not convert string to float: 'abc'")
    harness.controller.set_draft_name("Farm")
    assert not harness.controller.save_current()
    assert harness.last_status == ("random_offset_invalid", True)
    assert harness.saved == []


@pytest.mark.parametrize("name", ["", "   ", "two\nlines"])
def test_save_with_an_invalid_name_reports_why(name: str) -> None:
    harness = Harness()
    harness.controller.set_draft_name(name)
    assert not harness.controller.save_current()
    text, error = harness.last_status
    assert error and text.startswith("preset_invalid|error=The name")
    assert harness.controller.library.names() == []


def test_save_beyond_the_limit_reports_it() -> None:
    harness = Harness([preset(f"p{i:02}") for i in range(50)])
    harness.controller.set_draft_name("one more")
    assert not harness.controller.save_current()
    assert harness.last_status == ("preset_invalid|error=You can keep at most 50 presets.", True)


def test_a_failed_write_keeps_the_presets_as_they_were() -> None:
    harness = Harness([preset("Old")])
    harness.controller.select("Old")
    heard: list[str] = []
    harness.controller.set_listener(lambda: heard.append("changed"))
    harness.save_error = PermissionError(13, "Access is denied")
    harness.controller.set_draft_name("New")
    assert not harness.controller.save_current()
    assert harness.controller.library.names() == ["Old"]
    assert (harness.controller.selected_name, harness.controller.draft_name) == ("Old", "New")
    assert heard == []
    text, error = harness.last_status
    assert error and text.startswith("settings_save_failed|error=") and "Access is denied" in text


# --- apply ------------------------------------------------------------------------


def test_apply_hands_the_selected_preset_to_the_window() -> None:
    harness = Harness([preset("Farm", human=False, offset=9, loop=True), preset("Boss")])
    harness.controller.select("farm")
    assert harness.controller.selected_name == "Farm"
    assert harness.controller.draft_name == "Farm"

    assert harness.controller.apply_selected()
    assert harness.applied == [preset("Farm", human=False, offset=9, loop=True)]
    assert harness.last_status == ("preset_applied|name=Farm", False)


@pytest.mark.parametrize("selection", [None, "", "missing"])
def test_apply_without_a_valid_selection_asks_for_one(selection: str | None) -> None:
    harness = Harness([preset("Farm")])
    harness.controller.select(selection)
    assert not harness.controller.apply_selected()
    assert harness.applied == []
    assert harness.last_status == ("preset_select_first", True)


# --- delete ------------------------------------------------------------------------


def test_delete_removes_the_selected_preset_and_clears_the_selection() -> None:
    harness = Harness([preset("Farm"), preset("Boss")])
    harness.controller.select("Farm")
    assert harness.controller.delete_selected()
    assert harness.controller.library.names() == ["Boss"]
    assert harness.saved == [[preset("Boss")]]
    assert harness.controller.selected_name is None
    assert harness.controller.draft_name == ""
    assert harness.last_status == ("preset_deleted|name=Farm", False)


def test_delete_without_a_selection_asks_for_one() -> None:
    harness = Harness([preset("Farm")])
    assert not harness.controller.delete_selected()
    assert harness.last_status == ("preset_select_first", True)
    assert harness.controller.library.names() == ["Farm"]


def test_a_failed_delete_keeps_the_preset() -> None:
    harness = Harness([preset("Farm")])
    harness.controller.select("Farm")
    harness.save_error = OSError("disk full")
    assert not harness.controller.delete_selected()
    assert harness.controller.library.names() == ["Farm"]
    assert harness.controller.selected_name == "Farm"
    assert harness.controller.draft_name == "Farm"


# --- import -----------------------------------------------------------------------


def test_import_adds_presets_with_numbered_names_and_selects_the_first() -> None:
    harness = Harness([preset("Farm")])
    harness.import_path = "shared.cfm-presets.json"
    harness.imported = [preset("farm", offset=1), preset("Boss")]
    assert harness.controller.import_from_file()
    assert harness.controller.library.names() == ["Boss", "Farm", "farm (2)"]
    assert harness.controller.selected_name == "farm (2)"
    assert harness.last_status == ("preset_imported|count=2", False)
    assert len(harness.saved) == 1


def test_cancelled_import_does_nothing() -> None:
    harness = Harness([preset("Farm")])
    assert not harness.controller.import_from_file()
    assert harness.statuses == []
    assert harness.saved == []


def test_import_of_a_bad_file_shows_the_reason() -> None:
    harness = Harness()
    harness.import_path = "bad.cfm-presets.json"
    harness.imported = PresetValidationError("This is not a ClickForMe preset file.")
    assert not harness.controller.import_from_file()
    assert harness.last_status == ("preset_invalid|error=This is not a ClickForMe preset file.", True)


def test_import_of_an_unreadable_file_says_so() -> None:
    harness = Harness()
    harness.import_path = "gone.cfm-presets.json"
    harness.imported = FileNotFoundError(2, "No such file or directory")
    assert not harness.controller.import_from_file()
    text, error = harness.last_status
    assert error and text.startswith("load_invalid ") and "No such file" in text


def test_import_that_does_not_fit_changes_nothing() -> None:
    harness = Harness([preset(f"p{i:02}") for i in range(49)])
    harness.import_path = "many.cfm-presets.json"
    harness.imported = [preset("a"), preset("b")]
    assert not harness.controller.import_from_file()
    assert len(harness.controller.library) == 49
    assert harness.last_status == ("preset_invalid|error=You can keep at most 50 presets.", True)


def test_import_whose_write_fails_changes_nothing() -> None:
    harness = Harness()
    harness.import_path = "shared.cfm-presets.json"
    harness.imported = [preset("Farm")]
    harness.save_error = OSError("disk full")
    assert not harness.controller.import_from_file()
    assert harness.controller.library.names() == []
    assert harness.last_status[0].startswith("settings_save_failed|")


# --- export -----------------------------------------------------------------------


def test_export_writes_every_preset() -> None:
    harness = Harness([preset("Farm"), preset("Boss")])
    harness.export_path = "mine.cfm-presets.json"
    assert harness.controller.export_to_file()
    [(path, presets)] = harness.exported
    assert path == Path("mine.cfm-presets.json")
    assert [item.name for item in presets] == ["Boss", "Farm"]
    assert harness.last_status == ("preset_exported|count=2", False)


def test_cancelled_export_does_nothing() -> None:
    harness = Harness([preset("Farm")])
    assert not harness.controller.export_to_file()
    assert harness.exported == [] and harness.statuses == []


def test_failed_export_shows_the_system_message() -> None:
    harness = Harness([preset("Farm")])
    harness.export_path = "locked.cfm-presets.json"
    harness.export_error = PermissionError(13, "Access is denied")
    harness.export_error.add_note("The file may be open in another program.")
    assert not harness.controller.export_to_file()
    text, error = harness.last_status
    assert error and "Access is denied" in text and "open in another program" in text


# --- listener and language -----------------------------------------------------------


def test_listener_hears_every_change_and_can_be_replaced() -> None:
    harness = Harness()
    first: list[str] = []
    second: list[str] = []
    harness.controller.set_listener(lambda: first.append("changed"))
    harness.controller.set_draft_name("Farm")
    harness.controller.save_current()
    harness.controller.set_listener(lambda: second.append("changed"))
    harness.controller.select("Farm")
    harness.controller.delete_selected()
    assert first == ["changed"]
    assert second == ["changed", "changed"]


def test_refresh_texts_switches_the_status_language() -> None:
    harness = Harness([preset("Farm")])
    harness.controller.refresh_texts(lambda key, **kwargs: f"TR:{fake_translate(key, **kwargs)}")
    harness.controller.apply_selected()
    assert harness.last_status == ("TR:preset_select_first", True)


# --- playback bridge ----------------------------------------------------------------


@pytest.fixture
def tk_root(capsys):
    # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
    try:
        with capsys.disabled():
            root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    scaling = root.tk.call("tk", "scaling")
    apply_theme(root)
    try:
        yield root
    finally:
        # `tk scaling` belongs to the display, which every later Tk() in this process shares.
        try:
            root.tk.call("tk", "scaling", scaling)
        finally:
            root.destroy()


def test_playback_bridge_reads_and_writes_the_window_variables(tk_root: tk.Tk) -> None:
    human = tk.BooleanVar(master=tk_root, value=True)
    offset = tk.StringVar(master=tk_root, value="3,5")
    loop = tk.BooleanVar(master=tk_root, value=False)
    read, apply = playback_bridge(human=human, random_offset=offset, loop=loop)

    assert read() == (True, 3.5, False)
    apply(preset("Farm", human=False, offset=12, loop=True))
    assert (human.get(), offset.get(), loop.get()) == (False, "12.0", True)

    offset.set("abc")
    with pytest.raises(ValueError):
        read()


# --- Tk panel -------------------------------------------------------------------------


def build_panel(root: tk.Tk, harness: Harness) -> PresetsPanel:
    panel = build_presets_panel(root, translate=fake_translate, controller=harness.controller)
    panel.card.pack(fill="both", expand=True)
    root.update()
    return panel


def test_panel_shows_presets_and_all_labels(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Farm"), preset("Boss")])
    panel = build_panel(tk_root, harness)
    assert list(panel.preset_choice.cget("values")) == ["Boss", "Farm"]
    assert panel.title_label.cget("text") == "preset_section_title"
    assert panel.name_label.cget("text") == "preset_name_label"
    buttons = {name: str(widget.cget("text")) for name, widget in panel.buttons.items()}
    assert buttons == {
        "save": "btn_preset_save",
        "apply": "btn_preset_apply",
        "delete": "btn_preset_delete",
        "import": "btn_preset_import",
        "export": "btn_preset_export",
    }


def test_choosing_a_preset_selects_it_and_fills_the_name(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Farm"), preset("Boss")])
    panel = build_panel(tk_root, harness)
    panel.preset_choice.set("Farm")
    panel.preset_choice.event_generate("<<ComboboxSelected>>")
    tk_root.update()
    assert harness.controller.selected_name == "Farm"
    assert panel.name_var.get() == "Farm"

    panel.buttons["apply"].invoke()
    assert harness.applied == [preset("Farm")]


def test_typing_a_name_and_saving_updates_the_list(tk_root: tk.Tk) -> None:
    harness = Harness()
    panel = build_panel(tk_root, harness)
    panel.name_entry.insert(0, "Night farm")
    panel.buttons["save"].invoke()
    tk_root.update()
    assert list(panel.preset_choice.cget("values")) == ["Night farm"]
    assert panel.preset_choice.get() == "Night farm"


def test_name_entry_refuses_text_past_the_limit(tk_root: tk.Tk) -> None:
    panel = build_panel(tk_root, Harness())
    panel.name_entry.insert(0, "x" * (MAX_NAME_LENGTH + 1))
    assert panel.name_var.get() == ""
    panel.name_entry.insert(0, "x" * MAX_NAME_LENGTH)
    assert panel.name_var.get() == "x" * MAX_NAME_LENGTH


def test_delete_button_clears_the_choice(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Farm"), preset("Boss")])
    panel = build_panel(tk_root, harness)
    harness.controller.select("Farm")
    tk_root.update()
    panel.buttons["delete"].invoke()
    tk_root.update()
    assert list(panel.preset_choice.cget("values")) == ["Boss"]
    assert panel.preset_choice.get() == ""
    assert panel.name_var.get() == ""


def test_import_and_export_buttons_reach_the_controller(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Farm")])
    panel = build_panel(tk_root, harness)
    harness.import_path = "in.cfm-presets.json"
    harness.imported = [preset("Boss")]
    panel.buttons["import"].invoke()
    tk_root.update()
    assert list(panel.preset_choice.cget("values")) == ["Boss", "Farm"]
    assert panel.preset_choice.get() == "Boss"
    assert harness.last_status == ("preset_imported|count=1", False)

    harness.export_path = "out.cfm-presets.json"
    panel.buttons["export"].invoke()
    assert [item.name for item in harness.exported[0][1]] == ["Boss", "Farm"]
    assert harness.last_status == ("preset_exported|count=2", False)


def test_a_rebuilt_panel_keeps_the_selection_and_the_typed_name(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Farm")])
    first = build_panel(tk_root, harness)
    harness.controller.select("Farm")
    first.name_var.set("Farm copy")
    first.card.destroy()

    second = build_panel(tk_root, harness)
    assert second.preset_choice.get() == "Farm"
    assert second.name_var.get() == "Farm copy"
    harness.controller.set_draft_name("Other")  # must not touch the destroyed first panel
    harness.controller.save_current()
    tk_root.update()
    assert list(second.preset_choice.cget("values")) == ["Farm", "Other"]


def test_refresh_texts_relabels_the_panel(tk_root: tk.Tk) -> None:
    panel = build_panel(tk_root, Harness())
    panel.refresh_texts(lambda key, **_kwargs: f"de:{key}")
    assert panel.title_label.cget("text") == "de:preset_section_title"
    assert panel.buttons["export"].cget("text") == "de:btn_preset_export"


@pytest.mark.parametrize("language", sorted(LOCALE_CATALOGS))
def test_panel_builds_with_every_real_language(tk_root: tk.Tk, language: str) -> None:
    catalog = LOCALE_CATALOGS[language]
    harness = Harness([preset("Farm")])
    panel = build_presets_panel(
        tk_root, translate=lambda key, **kwargs: catalog[key].format(**kwargs), controller=harness.controller
    )
    panel.card.pack()
    tk_root.update()
    assert panel.buttons["save"].cget("text") == catalog["btn_preset_save"]
    panel.card.destroy()


def _noop() -> None:
    return None


def _build_right_column(root: tk.Tk, translate: Callable[..., str]) -> tuple[ttk.Frame, PresetsPanel]:
    """The real right column of the main window: action editor, Recording Details, then the presets card."""
    column = ttk.Frame(root)
    column.pack()
    commands = EditorCommands(update_delay=_noop, delete=_noop, move_up=_noop, move_down=_noop, duplicate=_noop)
    build_editor_card(column, translate, tk.StringVar(master=column), commands)
    build_details_card(
        column,
        translate,
        title_var=tk.StringVar(master=column),
        tags_var=tk.StringVar(master=column),
        on_apply=_noop,
    )
    panel = build_presets_panel(column, translate=translate, controller=Harness([preset("Farm")]).controller)
    panel.card.grid(row=2, column=1, sticky="nsew")
    return column, panel


def _catalog_translate(language: str, **overrides: str) -> Callable[..., str]:
    texts = {**LOCALE_CATALOGS[language], **overrides}
    return lambda key, **kwargs: texts[key].format(**kwargs)


# Text sizes differ per platform while the theme's paddings are fixed pixels. 1.0 is 72 dpi, how
# Tk on macOS sizes fonts. macOS also gives entries and comboboxes a larger system text font: at
# 16 pt, Segoe UI has the 9 px digit that made 28-character fields 301 px wide on the macOS runner.
TK_ENVIRONMENTS = [
    pytest.param(None, None, id="native"),
    pytest.param(1.0, None, id="72dpi"),
    pytest.param(1.0, 16, id="72dpi-16pt-text"),
]


def _use_environment(root: tk.Tk, scaling: float | None, text_size: int | None) -> None:
    if scaling is not None:
        root.tk.call("tk", "scaling", scaling)
    if text_size is not None:
        tkfont.nametofont("TkTextFont", root=root).configure(size=text_size)
    apply_theme(root)


@pytest.mark.parametrize(("scaling", "text_size"), TK_ENVIRONMENTS)
@pytest.mark.parametrize("language", sorted(LOCALE_CATALOGS))
def test_card_stays_narrower_than_the_action_editor(
    tk_root: tk.Tk, language: str, scaling: float | None, text_size: int | None
) -> None:
    """The card shares the right column with the editor and Recording Details and must never be its widest card.

    A wider card widens that column, so the recorded-actions table loses its Delay column at
    the default 1120 px window.
    """
    _use_environment(tk_root, scaling, text_size)
    column, panel = _build_right_column(tk_root, _catalog_translate(language))
    tk_root.update()
    editor, details = (column.grid_slaves(row=row, column=1)[0] for row in (0, 1))
    widest_other_card = max(editor.winfo_reqwidth(), details.winfo_reqwidth())
    assert panel.card.winfo_reqwidth() <= widest_other_card, (panel.card.winfo_reqwidth(), widest_other_card)
    for name, button in panel.buttons.items():
        label_width = tkfont.Font(font=ttk.Style(tk_root).lookup(str(button.cget("style")), "font")).measure(
            str(button.cget("text"))
        )
        assert button.winfo_width() >= label_width, (name, button.winfo_width(), label_width)
    column.destroy()


def test_a_long_title_word_does_not_widen_the_card(tk_root: tk.Tk) -> None:
    """Tk wraps only at spaces: "Wiedergabe-Voreinstellungen" in Linux's DejaVu Sans made the card 361 px."""
    widths = []
    for title in ("Playback Presets", "W" * 80):
        column, panel = _build_right_column(tk_root, _catalog_translate("en", preset_section_title=title))
        tk_root.update()
        widths.append(panel.card.winfo_reqwidth())
        column.destroy()
    assert widths[1] == widths[0]


def test_title_wraps_at_the_card_width(tk_root: tk.Tk) -> None:
    column, panel = _build_right_column(tk_root, _catalog_translate("en", preset_section_title="Playback " * 12))
    tk_root.update()
    title = panel.title_label
    line_height = tkfont.Font(root=tk_root, font=ttk.Style(tk_root).lookup("Section.TLabel", "font")).metrics(
        "linespace"
    )
    assert int(title.cget("wraplength")) == title.winfo_width() - WRAP_MARGIN
    assert title.winfo_height() >= 2 * line_height
    column.destroy()


@pytest.mark.parametrize(
    ("padding", "expected"),
    [((14, 10), (6, 10, 6, 10)), ((5,), (6, 5, 6, 5)), ((1, 2, 3), (6, 2, 6, 2)), ((1, 2, 3, 4), (6, 2, 6, 4))],
)
def test_side_padding_keeps_the_theme_top_and_bottom(
    tk_root: tk.Tk, padding: tuple[int, ...], expected: tuple[int, int, int, int]
) -> None:
    ttk.Style(tk_root).configure("Probe.TButton", padding=padding)
    assert ui_presets_panel._side_padding(tk_root, "Probe.TButton", 6) == expected


def test_buttons_keep_the_theme_height(tk_root: tk.Tk) -> None:
    panel = build_presets_panel(tk_root, translate=fake_translate, controller=Harness([preset("Farm")]).controller)
    panel.card.pack()
    for name, button in panel.buttons.items():
        themed = ttk.Button(tk_root, text=str(button.cget("text")), style=str(button.cget("style")))
        assert button.winfo_reqheight() == themed.winfo_reqheight(), name
        themed.destroy()
    panel.card.destroy()


@pytest.mark.parametrize("language", sorted(LOCALE_CATALOGS))
def test_every_title_word_fits_on_a_line(tk_root: tk.Tk, language: str) -> None:
    """A word wider than the card would be cut off, because the title cannot break it."""
    column, panel = _build_right_column(tk_root, _catalog_translate(language))
    tk_root.update()
    title = panel.title_label
    assert int(title.cget("wraplength")) == title.winfo_width() - WRAP_MARGIN  # The card's width, not the first guess.
    title_font = tkfont.Font(root=tk_root, font=ttk.Style(tk_root).lookup("Section.TLabel", "font"))
    for word in str(title.cget("text")).split():
        assert title_font.measure(word) <= int(title.cget("wraplength")), (word, title.cget("wraplength"))
    column.destroy()


def test_file_dialog_helpers_use_the_preset_extension(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(ui_presets_panel.filedialog, "askopenfilename", lambda **kwargs: calls.append(kwargs) or "a")
    monkeypatch.setattr(ui_presets_panel.filedialog, "asksaveasfilename", lambda **kwargs: calls.append(kwargs) or "b")
    assert ui_presets_panel.ask_import_preset_path(fake_translate) == "a"
    assert ui_presets_panel.ask_export_preset_path(fake_translate) == "b"
    opened, saved = calls
    assert opened["filetypes"][0] == ("preset_file_type", "*.cfm-presets.json")
    assert saved["defaultextension"] == ".cfm-presets.json"
    assert opened["title"] == "btn_preset_import" and saved["title"] == "btn_preset_export"


# --- robustness -------------------------------------------------------------------


def test_an_unexpected_import_error_is_reported_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    harness = Harness([preset("Farm")])
    harness.import_path = "odd.cfm-presets.json"
    harness.imported = RuntimeError("something unexpected")
    caplog.set_level("ERROR", logger="clickforme.ui_presets_panel")
    assert not harness.controller.import_from_file()
    text, error = harness.last_status
    assert error and text.startswith("load_invalid ") and "something unexpected" in text
    assert "Unexpected error while importing presets" in caplog.text
    assert harness.controller.library.names() == ["Farm"]


def test_an_unexpected_export_error_is_reported_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    harness = Harness([preset("Farm")])
    harness.export_path = "odd.cfm-presets.json"
    harness.export_error = RuntimeError("something unexpected")
    caplog.set_level("ERROR", logger="clickforme.ui_presets_panel")
    assert not harness.controller.export_to_file()
    assert harness.last_status == ("something unexpected", True)
    assert "Unexpected error while exporting presets" in caplog.text


def test_an_empty_import_does_not_rewrite_the_presets() -> None:
    harness = Harness([preset("Farm")])
    harness.import_path = "empty.cfm-presets.json"
    harness.imported = []
    assert harness.controller.import_from_file()
    assert harness.saved == []
    assert harness.last_status == ("preset_imported|count=0", False)


def test_file_dialogs_cannot_open_twice_at_once() -> None:
    harness = Harness([preset("Farm")])
    opened: list[str] = []

    def ask_import() -> str:
        opened.append("import")
        # The native dialog pumps Tk events; a second request arrives meanwhile.
        assert not harness.controller.import_from_file()
        assert not harness.controller.export_to_file()
        return ""

    harness.ask_import = ask_import
    harness.controller.import_from_file()
    assert opened == ["import"]
    harness.export_path = "out.cfm-presets.json"
    assert harness.controller.export_to_file()  # usable again afterwards


def test_export_writes_the_presets_shown_when_export_was_pressed() -> None:
    harness = Harness([preset("Farm")])

    def ask_export() -> str:
        harness.controller.set_draft_name("Added meanwhile")
        harness.controller.save_current()
        return "out.cfm-presets.json"

    harness.ask_export = ask_export
    assert harness.controller.export_to_file()
    assert [item.name for item in harness.exported[0][1]] == ["Farm"]
    assert harness.last_status == ("preset_exported|count=1", False)


def test_playback_bridge_runs_on_applied_after_the_variables_change(tk_root: tk.Tk) -> None:
    human = tk.BooleanVar(master=tk_root, value=True)
    offset = tk.StringVar(master=tk_root, value="1.0")
    loop = tk.BooleanVar(master=tk_root, value=False)
    seen: list[bool] = []
    _read, apply = playback_bridge(
        human=human, random_offset=offset, loop=loop, on_applied=lambda: seen.append(human.get())
    )
    apply(preset("Farm", human=False))
    assert seen == [False]  # e.g. the human-like clicks stat card refreshes from the new value


@pytest.mark.parametrize("text", ["nan", "inf", "51", "-1", "", "abc"])
def test_playback_bridge_rejects_offsets_the_window_would_reject(tk_root: tk.Tk, text: str) -> None:
    variables = (tk.BooleanVar(master=tk_root), tk.StringVar(master=tk_root, value=text), tk.BooleanVar(master=tk_root))
    read, _apply = playback_bridge(human=variables[0], random_offset=variables[1], loop=variables[2])
    with pytest.raises(ValueError):
        read()


def test_enter_in_the_name_box_saves(tk_root: tk.Tk) -> None:
    harness = Harness()
    panel = build_panel(tk_root, harness)
    panel.name_var.set("Quick")
    panel.name_entry.focus_force()
    tk_root.update()
    panel.name_entry.event_generate("<Return>")
    tk_root.update()
    assert harness.controller.library.names() == ["Quick"]


def test_mouse_wheel_over_the_choice_scrolls_the_page_not_the_selection(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Alpha"), preset("Boss"), preset("Farm")])
    harness.controller.select("Boss")
    panel = build_panel(tk_root, harness)
    page_scrolls: list[int] = []
    tk_root.bind_all("<MouseWheel>", lambda event: page_scrolls.append(event.delta))
    try:
        for delta in (-120, 120, -120):
            panel.preset_choice.event_generate("<MouseWheel>", delta=delta)
        tk_root.update()
    finally:
        tk_root.unbind_all("<MouseWheel>")
    assert panel.preset_choice.get() == "Boss"
    assert harness.controller.selected_name == "Boss"
    assert page_scrolls == [-120, 120, -120]


def test_a_destroyed_card_stops_listening(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Farm")])
    panel = build_panel(tk_root, harness)
    panel.card.destroy()
    assert harness.controller.listener is None
    harness.controller.set_draft_name("After")
    assert harness.controller.save_current()  # no TclError from the destroyed widgets


def test_destroying_an_old_card_after_building_the_new_one_keeps_the_new_listener(tk_root: tk.Tk) -> None:
    harness = Harness([preset("Farm")])
    old = build_panel(tk_root, harness)
    new = build_panel(tk_root, harness)
    old.card.destroy()
    assert harness.controller.listener == new.refresh
    harness.controller.select("Farm")
    assert new.preset_choice.get() == "Farm"


def test_real_files_round_trip_through_the_default_functions(tmp_path: Path) -> None:
    from clickforme.presets import presets_path

    assert tmp_path in presets_path().parents  # APPDATA points into tmp_path
    statuses: list[tuple[str, bool]] = []
    export_target = tmp_path / "shared.cfm-presets.json"
    controller = PresetsController(
        PresetLibrary(),
        read_playback_values=lambda: (False, 6.5, True),
        apply_playback_values=lambda _preset: None,
        set_status=lambda text, error: statuses.append((text, error)),
        translate=fake_translate,
        ask_import_path=lambda: str(export_target),
        ask_export_path=lambda: str(export_target),
    )
    controller.set_draft_name("Farm")
    assert controller.save_current()
    assert presets_path().is_file()
    assert controller.export_to_file()

    fresh = PresetsController(
        PresetLibrary.from_presets([preset("Farm")]),
        read_playback_values=lambda: (True, 0.0, False),
        apply_playback_values=lambda _preset: None,
        set_status=lambda text, error: statuses.append((text, error)),
        translate=fake_translate,
        ask_import_path=lambda: str(export_target),
        ask_export_path=lambda: "",
    )
    assert fresh.import_from_file()
    assert fresh.library.names() == ["Farm", "Farm (2)"]
    assert fresh.library.get("Farm (2)") == preset("Farm (2)", human=False, offset=6.5, loop=True)
    assert all(not error for _text, error in statuses)
