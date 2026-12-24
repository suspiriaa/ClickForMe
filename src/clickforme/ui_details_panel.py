"""Tk builder for the Recording Details card: title, notes, tags and timestamps."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import NamedTuple

from .ui_metadata import TAGS_INPUT_LIMIT, TITLE_INPUT_LIMIT, fits_limit
from .ui_theme import BORDER, CARD_BG, TEXT, font

Translate = Callable[..., str]

NOTES_HEIGHT_LINES = 3
FIELD_WIDTH = 32
FOCUS_BORDER = "#1e6ba8"


class DetailsWidgets(NamedTuple):
    notes: tk.Text
    timestamps: ttk.Label


def build_details_card(
    parent: ttk.Frame,
    translate: Translate,
    *,
    title_var: tk.StringVar,
    tags_var: tk.StringVar,
    on_apply: Callable[[], None],
) -> DetailsWidgets:
    card = ttk.Frame(parent, style="Card.TFrame", padding=14)
    card.grid(row=1, column=1, sticky="nsew", pady=(14, 0))
    card.columnconfigure(0, weight=1)
    ttk.Label(card, text=translate("meta_section_title"), style="Section.TLabel").grid(row=0, column=0, sticky="w")

    _field_label(card, translate("meta_title_label"), row=1)
    _limited_entry(card, title_var, TITLE_INPUT_LIMIT).grid(row=2, column=0, sticky="ew", pady=(4, 0))

    _field_label(card, translate("meta_notes_label"), row=3)
    notes = tk.Text(
        card,
        height=NOTES_HEIGHT_LINES,
        width=FIELD_WIDTH,
        wrap="word",
        font=font(10),
        background=CARD_BG,
        foreground=TEXT,
        insertbackground=TEXT,
        relief="flat",
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=FOCUS_BORDER,
        undo=True,
    )
    notes.grid(row=4, column=0, sticky="ew", pady=(4, 0))

    _field_label(card, translate("meta_tags_label"), row=5)
    _limited_entry(card, tags_var, TAGS_INPUT_LIMIT).grid(row=6, column=0, sticky="ew", pady=(4, 0))

    ttk.Button(card, text=translate("btn_apply_meta"), command=on_apply, style="Secondary.TButton").grid(
        row=7, column=0, sticky="w", pady=(12, 8)
    )
    timestamps = ttk.Label(card, text="", style="Muted.TLabel")
    timestamps.grid(row=8, column=0, sticky="ew")
    # Wrap at the card's width, whatever the window size and language.
    timestamps.bind("<Configure>", lambda event: event.widget.configure(wraplength=max(event.width, 1)))
    return DetailsWidgets(notes=notes, timestamps=timestamps)


def _field_label(parent: ttk.Frame, text: str, *, row: int) -> None:
    ttk.Label(parent, text=text, background=CARD_BG, foreground=TEXT).grid(row=row, column=0, sticky="w", pady=(10, 0))


def _limited_entry(parent: ttk.Frame, variable: tk.StringVar, limit: int) -> ttk.Entry:
    """Entry that refuses typing or pasting past ``limit`` characters."""
    validate = (parent.register(lambda proposed: fits_limit(proposed, limit)), "%P")
    return ttk.Entry(parent, textvariable=variable, width=FIELD_WIDTH, validate="key", validatecommand=validate)
