"""Tk builder for the Action Editor card and the step table's editing shortcuts."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk

from .ui_theme import CARD_BG, TEXT, font

Translate = Callable[..., str]
Command = Callable[[], None]

BUTTON_GAP = (0, 8)
# Wrap width until the card is laid out; from then on the label wraps at its own width.
SELECTION_WRAP = 280
# ttk's label padding (4 px with the bundled themes) plus slack, so a full line is not clipped.
WRAP_MARGIN = 8


@dataclass(frozen=True)
class EditorCommands:
    update_delay: Command
    delete: Command
    move_up: Command
    move_down: Command
    duplicate: Command
    is_blocked: Callable[[], bool] = lambda: False  # True while recording or playback runs


@dataclass(frozen=True)
class EditorWidgets:
    selection_label: ttk.Label
    step_buttons: tuple[ttk.Button, ...]  # every button that changes steps; disabled while running


def build_editor_card(
    parent: ttk.Frame, translate: Translate, delay_var: tk.StringVar, commands: EditorCommands
) -> EditorWidgets:
    editor = ttk.Frame(parent, style="Card.TFrame", padding=14)
    editor.grid(row=0, column=1, sticky="nsew")
    editor.columnconfigure(0, weight=1)
    ttk.Label(editor, text=translate("editor_title"), style="Section.TLabel").pack(anchor="w")
    ttk.Label(editor, text=translate("editor_subtitle"), style="Muted.TLabel", wraplength=280).pack(
        anchor="w", pady=(4, 14)
    )
    selection_label = ttk.Label(
        editor,
        text=translate("selection_empty"),
        background=CARD_BG,
        foreground=TEXT,
        font=font(10, bold=True),
        # A one-character requested width keeps a long selection from widening the card and
        # squeezing the table; the label still fills the card and wraps at its width.
        width=1,
        wraplength=SELECTION_WRAP,
        anchor="w",
        justify="left",
    )
    selection_label.pack(anchor="w", fill="x")
    selection_label.bind("<Configure>", _wrap_to_width)

    form = ttk.Frame(editor, style="Card.TFrame")
    form.pack(fill="x", pady=(16, 0))
    ttk.Label(form, text=translate("delay_label"), background=CARD_BG).grid(row=0, column=0, sticky="w")
    ttk.Entry(form, textvariable=delay_var, width=14).grid(row=1, column=0, sticky="w", pady=(6, 0))
    update = ttk.Button(
        editor, text=translate("btn_update_delay"), command=commands.update_delay, style="Secondary.TButton"
    )
    update.pack(anchor="w", pady=(12, 8))
    move_up, move_down, duplicate = _build_step_buttons(editor, translate, commands)
    delete = ttk.Button(editor, text=translate("btn_delete_action"), command=commands.delete, style="Danger.TButton")
    delete.pack(anchor="w")
    return EditorWidgets(
        selection_label=selection_label, step_buttons=(update, move_up, move_down, duplicate, delete)
    )


def _wrap_to_width(event: tk.Event) -> None:
    if event.width > WRAP_MARGIN:  # Narrower only before the card is laid out.
        event.widget.configure(wraplength=event.width - WRAP_MARGIN)


def _build_step_buttons(editor: ttk.Frame, translate: Translate, commands: EditorCommands) -> tuple[ttk.Button, ...]:
    move_row = ttk.Frame(editor, style="Card.TFrame")
    move_row.pack(anchor="w", pady=BUTTON_GAP)
    move_up = ttk.Button(move_row, text=translate("btn_move_up"), command=commands.move_up, style="Secondary.TButton")
    move_up.pack(side="left", padx=BUTTON_GAP)
    move_down = ttk.Button(move_row, text=translate("btn_move_down"), command=commands.move_down, style="Secondary.TButton")
    move_down.pack(side="left")
    duplicate = ttk.Button(
        editor, text=translate("btn_duplicate_action"), command=commands.duplicate, style="Secondary.TButton"
    )
    duplicate.pack(anchor="w", pady=BUTTON_GAP)
    return (move_up, move_down, duplicate)


def bind_step_shortcuts(tree: ttk.Treeview, commands: EditorCommands) -> None:
    """Alt+Up / Alt+Down move the selected step, Ctrl+D duplicates it (only while the table has focus).

    While editing is blocked (recording or playback), the keys are left alone so
    they reach the window's other bindings, including the recorder.
    """
    shortcuts = (
        ("<Alt-Up>", commands.move_up),
        ("<Alt-Down>", commands.move_down),
        ("<Control-d>", commands.duplicate),
        ("<Control-D>", commands.duplicate),
    )
    for sequence, command in shortcuts:
        tree.bind(sequence, _shortcut_handler(command, commands.is_blocked))


def _shortcut_handler(command: Command, is_blocked: Callable[[], bool]) -> Callable[[tk.Event], str | None]:
    def handle(_event: tk.Event) -> str | None:
        if is_blocked():
            return None
        command()
        return "break"  # Keep the Treeview's own Up/Down bindings from moving the selection too.

    return handle
