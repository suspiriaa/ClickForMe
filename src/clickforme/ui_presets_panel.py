"""Playback Presets card: a Tk-free controller and the Tk builder for the main window.

:class:`PresetsController` holds the state (library, selected preset, name
being typed) and runs the Save / Apply / Delete / Import / Export flows. It
talks to the window only through the callables it is given, so it is tested
without Tk and survives the window rebuilding itself on a language change.

:func:`build_presets_panel` builds the card's widgets from the controller's
state. It does not place the card: the caller grids ``panel.card`` where it
belongs.
"""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable, Iterable
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter import font as tkfont

from .presets import (
    MAX_NAME_LENGTH,
    PRESET_FILE_SUFFIX,
    PlaybackPreset,
    PresetLibrary,
    PresetValidationError,
    export_presets,
    import_presets,
    make_preset,
    save_presets,
)
from .ui_editor_panel import WRAP_MARGIN
from .ui_metadata import fits_limit
from .ui_settings import format_random_offset, parse_random_offset
from .ui_storage import describe_error
from .ui_theme import CARD_BG, TEXT, font

logger = logging.getLogger(__name__)

Translate = Callable[..., str]
ReadPlayback = Callable[[], tuple[bool, float, bool]]
ApplyPlayback = Callable[[PlaybackPreset], None]
SetStatus = Callable[[str, bool], None]
AskPath = Callable[[], str]
SavePresets = Callable[[Path | None, Iterable[PlaybackPreset]], object]
ImportFile = Callable[[Path], list[PlaybackPreset]]
ExportFile = Callable[[Path, Iterable[PlaybackPreset]], object]

# Only the button labels set the card's width, so the card never widens the column it shares
# with the action editor; everything else stretches to the width the column gives it. Fields:
# FIELD_WIDTH is only their floor, kept small because their text font is larger on macOS.
# Title: wraps at the card's width (German's one-word title made the card 361 px in Linux's
# DejaVu Sans). Buttons: neither the theme's 11-character minimum nor its 14-16 px side
# padding counts, so German's "Importieren... | Exportieren..." row leaves the editor room.
FIELD_WIDTH = 16
NATURAL_BUTTON_WIDTH = 0
BUTTON_SIDE_PADDING = 6
# The title's wrap width until the card is laid out; from then on it wraps at the card's width.
# In average characters of the base font, so the first layout follows display scaling.
TITLE_WRAP_CHARACTERS = 39


class PresetsController:
    """Preset state and the flows behind the card's buttons.

    ``read_playback_values()`` returns ``(human_enabled, random_offset,
    loop_enabled)`` from the window and raises ``ValueError`` when the offset
    box does not hold a valid number. ``apply_playback_values(preset)`` puts a
    preset's options into the window. ``set_status(text, error)`` shows the
    outcome. ``ask_import_path`` and ``ask_export_path`` return ``""`` when
    the user cancels. ``save``, ``import_file`` and ``export_file`` default to
    the real :mod:`clickforme.presets` functions.

    Every change is written to ``presets.json`` before it is kept in memory,
    so a failed write leaves both unchanged. Only one file dialog can be open
    at a time: the native dialogs keep Tk events running, so a second
    Import or Export request while one is open is ignored.
    """

    def __init__(
        self,
        library: PresetLibrary,
        *,
        read_playback_values: ReadPlayback,
        apply_playback_values: ApplyPlayback,
        set_status: SetStatus,
        translate: Translate,
        ask_import_path: AskPath,
        ask_export_path: AskPath,
        save: SavePresets = save_presets,
        import_file: ImportFile = import_presets,
        export_file: ExportFile = export_presets,
    ) -> None:
        self._library = library
        self._read = read_playback_values
        self._apply = apply_playback_values
        self._set_status = set_status
        self._translate = translate
        self._ask_import = ask_import_path
        self._ask_export = ask_export_path
        self._save = save
        self._import_file = import_file
        self._export_file = export_file
        self._selected: str | None = None
        self._draft = ""
        self._listener: Callable[[], None] | None = None
        self._dialog_open = False

    @property
    def library(self) -> PresetLibrary:
        return self._library

    @property
    def selected_name(self) -> str | None:
        return self._selected

    @property
    def draft_name(self) -> str:
        """The text in the name box, kept here so a rebuilt card shows it again."""
        return self._draft

    @property
    def listener(self) -> Callable[[], None] | None:
        return self._listener

    def names(self) -> list[str]:
        return self._library.names()

    def set_listener(self, listener: Callable[[], None] | None) -> None:
        """Call ``listener`` after every change of presets or selection (one listener at a time)."""
        self._listener = listener

    def refresh_texts(self, translate: Translate) -> None:
        """Use ``translate`` for status messages from now on, for example after a language change."""
        self._translate = translate

    def select(self, name: str | None) -> None:
        """Select a preset by name (ignoring case); an unknown or empty name clears the selection.

        Selecting a preset also puts its name in the name box, ready to be
        saved again with new options.
        """
        found = self._library.get(name) if name else None
        self._selected = found.name if found is not None else None
        if found is not None:
            self._draft = found.name
        self._notify()

    def set_draft_name(self, text: str) -> None:
        self._draft = text

    def save_current(self) -> bool:
        """Save the window's playback options under the name in the name box."""
        try:
            human_enabled, random_offset, loop_enabled = self._read()
        except ValueError:
            return self._fail("random_offset_invalid")
        try:
            preset = make_preset(
                self._draft, human_enabled=human_enabled, random_offset=random_offset, loop_enabled=loop_enabled
            )
            library = self._library.add_or_replace(preset)
        except PresetValidationError as exc:
            return self._invalid(exc)
        if not self._store(library):
            return False
        self._selected = self._draft = preset.name
        return self._succeed("preset_saved", name=preset.name)

    def apply_selected(self) -> bool:
        preset = self._selected_preset()
        if preset is None:
            return self._fail("preset_select_first")
        self._apply(preset)
        return self._succeed("preset_applied", name=preset.name)

    def delete_selected(self) -> bool:
        preset = self._selected_preset()
        if preset is None:
            return self._fail("preset_select_first")
        if not self._store(self._library.remove(preset.name)):
            return False
        self._selected = None
        self._draft = ""
        return self._succeed("preset_deleted", name=preset.name)

    def import_from_file(self) -> bool:
        path = self._ask_path(self._ask_import)
        if not path:
            return False
        try:
            imported = self._import_file(Path(path))
            library, added = self._library.with_imported(imported)
        except PresetValidationError as exc:
            return self._invalid(exc)
        except Exception as exc:  # OSError, or anything a broken file still manages to raise
            if not isinstance(exc, OSError):
                logger.exception("Unexpected error while importing presets from %s", path)
            self._set_status(f"{self._translate('load_invalid')} {describe_error(exc)}", True)
            return False
        if added and not self._store(library):
            return False
        if added:
            self._selected = self._draft = added[0].name
        return self._succeed("preset_imported", count=len(added))

    def export_to_file(self) -> bool:
        # Export what the card showed when Export was pressed, whatever happens while the dialog is open.
        library = self._library
        path = self._ask_path(self._ask_export)
        if not path:
            return False
        try:
            self._export_file(Path(path), library)
        except PresetValidationError as exc:
            return self._invalid(exc)
        except Exception as exc:  # OSError, or anything unexpected from the file system
            if not isinstance(exc, OSError):
                logger.exception("Unexpected error while exporting presets to %s", path)
            self._set_status(describe_error(exc), True)
            return False
        self._set_status(self._translate("preset_exported", count=len(library)), False)
        return True

    def _ask_path(self, ask: AskPath) -> str:
        """Run a file dialog unless one is already open; ``""`` means cancelled or refused."""
        if self._dialog_open:
            return ""
        self._dialog_open = True
        try:
            return ask() or ""
        finally:
            self._dialog_open = False

    def _selected_preset(self) -> PlaybackPreset | None:
        return self._library.get(self._selected) if self._selected else None

    def _store(self, library: PresetLibrary) -> bool:
        """Write ``library`` to presets.json and keep it; report a failure and keep the old one."""
        try:
            self._save(None, library)
        except PresetValidationError as exc:
            return self._invalid(exc)
        except OSError as exc:
            self._set_status(self._translate("settings_save_failed", error=describe_error(exc)), True)
            return False
        self._library = library
        return True

    def _succeed(self, key: str, **kwargs: object) -> bool:
        self._set_status(self._translate(key, **kwargs), False)
        self._notify()
        return True

    def _fail(self, key: str) -> bool:
        self._set_status(self._translate(key), True)
        return False

    def _invalid(self, exc: PresetValidationError) -> bool:
        self._set_status(self._translate("preset_invalid", error=str(exc)), True)
        return False

    def _notify(self) -> None:
        if self._listener is not None:
            self._listener()


def playback_bridge(
    *,
    human: tk.BooleanVar,
    random_offset: tk.StringVar,
    loop: tk.BooleanVar,
    on_applied: Callable[[], None] | None = None,
) -> tuple[ReadPlayback, ApplyPlayback]:
    """Return ``(read_playback_values, apply_playback_values)`` for the window's playback variables.

    Reading accepts a decimal comma and raises ``ValueError`` for an invalid
    offset, as the window's own settings code does. ``on_applied`` runs after
    a preset was written into the variables, for widgets that only refresh
    on a click (the human-like clicks stat card).
    """

    def read() -> tuple[bool, float, bool]:
        return bool(human.get()), parse_random_offset(random_offset.get()), bool(loop.get())

    def apply(preset: PlaybackPreset) -> None:
        human.set(preset.human_enabled)
        random_offset.set(format_random_offset(preset.random_offset))
        loop.set(preset.loop_enabled)
        if on_applied is not None:
            on_applied()

    return read, apply


class PresetsPanel:
    """The card's widgets. The card is not placed; grid or pack ``card`` yourself."""

    def __init__(self, parent: tk.Misc, *, translate: Translate, controller: PresetsController) -> None:
        self._controller = controller
        card = ttk.Frame(parent, style="Card.TFrame", padding=14)
        card.columnconfigure(0, weight=1)
        self.card = card
        self.name_var = tk.StringVar(master=card, value=controller.draft_name)

        title_wrap = TITLE_WRAP_CHARACTERS * tkfont.Font(root=card, font=font(10)).measure("0")
        # A one-character requested width: the title fills the card and wraps at its width.
        self.title_label = ttk.Label(
            card, style="Section.TLabel", width=1, wraplength=title_wrap, anchor="w", justify="left"
        )
        self.title_label.grid(row=0, column=0, sticky="ew")
        self.title_label.bind("<Configure>", _wrap_to_width)
        self.preset_choice = ttk.Combobox(card, state="readonly", width=FIELD_WIDTH)
        self.preset_choice.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self.name_label = ttk.Label(card, background=CARD_BG, foreground=TEXT)
        self.name_label.grid(row=2, column=0, sticky="w", pady=(10, 0))
        limit = (card.register(lambda proposed: fits_limit(proposed, MAX_NAME_LENGTH)), "%P")
        self.name_entry = ttk.Entry(
            card, textvariable=self.name_var, width=FIELD_WIDTH, validate="key", validatecommand=limit
        )
        self.name_entry.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        self.buttons = self._build_buttons(card)

        self.preset_choice.bind("<<ComboboxSelected>>", lambda _event: controller.select(self.preset_choice.get()))
        # A read-only ttk combobox changes its value on the mouse wheel. The main window scrolls with
        # the wheel, so pass it on to the page instead of silently switching presets.
        self.preset_choice.bind("<MouseWheel>", self._scroll_page)
        self.name_entry.bind("<Return>", self._save_from_entry)
        self.name_var.trace_add("write", lambda *_args: controller.set_draft_name(self.name_var.get()))
        controller.set_listener(self.refresh)
        card.bind("<Destroy>", self._on_destroy, add="+")
        self.refresh_texts(translate)
        self.refresh()

    def refresh(self) -> None:
        """Show the controller's presets, selection and name."""
        controller = self._controller
        self.preset_choice.configure(values=controller.names())
        self.preset_choice.set(controller.selected_name or "")
        if self.name_var.get() != controller.draft_name:
            self.name_var.set(controller.draft_name)

    def refresh_texts(self, translate: Translate) -> None:
        """Relabel the card, for example after a language change."""
        self.title_label.configure(text=translate("preset_section_title"))
        self.name_label.configure(text=translate("preset_name_label"))
        for name, key in _BUTTON_KEYS.items():
            self.buttons[name].configure(text=translate(key))

    def _build_buttons(self, card: ttk.Frame) -> dict[str, ttk.Button]:
        """Save Preset across the top, then Apply | Delete and Import... | Export... in two equal columns.

        The card sits in the right column under the action editor. Three buttons
        side by side made it wider than the editor in most languages, which
        narrowed the recorded-actions table until its Delay column was clipped.
        """
        controller = self._controller
        grid = ttk.Frame(card, style="Card.TFrame")
        grid.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        grid.columnconfigure((0, 1), weight=1, uniform="preset_buttons")
        specs = [
            ("save", "Primary.TButton", controller.save_current, (0, 0), 2),
            ("apply", "Secondary.TButton", controller.apply_selected, (1, 0), 1),
            ("delete", "Danger.TButton", controller.delete_selected, (1, 1), 1),
            ("import", "Secondary.TButton", controller.import_from_file, (2, 0), 1),
            ("export", "Secondary.TButton", controller.export_to_file, (2, 1), 1),
        ]
        buttons = {}
        for name, style, command, (row, column), span in specs:
            button = ttk.Button(
                grid,
                style=style,
                command=command,
                width=NATURAL_BUTTON_WIDTH,
                # Read once: apply_theme() runs before the window builds its cards.
                padding=_side_padding(grid, style, BUTTON_SIDE_PADDING),
            )
            left_gap = 4 if column == 1 else 0
            right_gap = 4 if column == 0 and span == 1 else 0
            button.grid(
                row=row,
                column=column,
                columnspan=span,
                sticky="ew",
                padx=(left_gap, right_gap),
                pady=(0 if row == 0 else 8, 0),
            )
            buttons[name] = button
        return buttons

    def _save_from_entry(self, _event: tk.Event) -> str:
        self._controller.save_current()
        return "break"

    def _scroll_page(self, event: tk.Event) -> str:
        self.card.event_generate("<MouseWheel>", delta=event.delta)
        return "break"

    def _on_destroy(self, _event: tk.Event) -> None:
        # Stop the controller calling into destroyed widgets, unless a newer card took over already.
        if self._controller.listener == self.refresh:
            self._controller.set_listener(None)


def _side_padding(widget: tk.Misc, style_name: str, side: int) -> tuple[int, int, int, int]:
    """``style_name``'s padding with ``side`` px left and right; top and bottom stay as the theme set them.

    Tk fills in a short padding list: top defaults to left, right to left, bottom to top.
    """
    padding = widget.tk.splitlist(ttk.Style(widget).lookup(style_name, "padding"))
    values = [widget.winfo_pixels(str(value)) for value in padding]
    if not values:
        return (side, 0, side, 0)
    top = values[1] if len(values) > 1 else values[0]
    bottom = values[3] if len(values) > 3 else top
    return (side, top, side, bottom)


def _wrap_to_width(event: tk.Event) -> None:
    if event.width > WRAP_MARGIN:  # Narrower only before the card is laid out.
        event.widget.configure(wraplength=event.width - WRAP_MARGIN)


_BUTTON_KEYS = {
    "save": "btn_preset_save",
    "apply": "btn_preset_apply",
    "delete": "btn_preset_delete",
    "import": "btn_preset_import",
    "export": "btn_preset_export",
}


def build_presets_panel(parent: tk.Misc, *, translate: Translate, controller: PresetsController) -> PresetsPanel:
    """Build the Playback Presets card under ``parent`` (not placed) and connect it to ``controller``."""
    return PresetsPanel(parent, translate=translate, controller=controller)


def preset_filetypes(translate: Translate) -> list[tuple[str, str]]:
    return [(translate("preset_file_type"), f"*{PRESET_FILE_SUFFIX}"), ("JSON", "*.json")]


def ask_import_preset_path(translate: Translate) -> str:
    return filedialog.askopenfilename(
        title=_dialog_title(translate("btn_preset_import")),
        filetypes=preset_filetypes(translate),
    )


def ask_export_preset_path(translate: Translate) -> str:
    return filedialog.asksaveasfilename(
        title=_dialog_title(translate("btn_preset_export")),
        defaultextension=PRESET_FILE_SUFFIX,
        filetypes=preset_filetypes(translate),
    )


def _dialog_title(button_text: str) -> str:
    """Button text without its trailing "..." ("Import..." becomes "Import")."""
    return button_text.rstrip(".…").strip() or button_text
