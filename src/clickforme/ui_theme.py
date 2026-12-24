"""Ttk theme for the main window: palette, fonts, named styles and logo images."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .resources import APP_LOGO_PATH, HEADER_LOGO_PATH, HERO_BG
from .ui_platform import DEFAULT_FONT_FAMILY, WINDOWS_FONTS, FontChoice, choose_fonts

APP_BG = "#e7eef6"
CARD_BG = "#ffffff"
SOFT_BG = "#f3f7fb"
TREE_BG = "#fbfdff"
BORDER = "#dbe8f4"
TEXT = "#19384b"
MUTED = "#5b6e7e"
HERO_TEXT = "#ffffff"
HERO_SUBTEXT = "#d8e6f1"
SELECTED_ROW = "#d7ebff"
STATUS_OK = "#115c4f"
STATUS_ERROR = "#8b1e3f"

# Chosen once per process by apply_theme() from the installed families; Windows fonts until then.
_font_choice: FontChoice = WINDOWS_FONTS


def font(size: int, *, bold: bool = False) -> tuple:
    """Return a Tk font tuple in the app's regular or semibold (bold) face."""
    return _font_choice.bold_font(size) if bold else _font_choice.regular_font(size)


def select_fonts(root: tk.Misc, platform: str = sys.platform) -> FontChoice:
    """Pick the UI font families for this machine; ``font()`` uses them from now on."""
    global _font_choice
    choice = choose_fonts(set(tkfont.families(root)), platform)
    if choice.regular == DEFAULT_FONT_FAMILY:
        # A font tuple needs a real family name, not the name of Tk's default font.
        choice = FontChoice(tkfont.nametofont(DEFAULT_FONT_FAMILY, root=root).actual("family"))
    _font_choice = choice
    return _font_choice


def _button_style(padding: tuple[int, int], background: str, foreground: str) -> dict[str, object]:
    return {
        "font": font(10, bold=True),
        "padding": padding,
        "background": background,
        "foreground": foreground,
        "borderwidth": 0,
    }


def style_config() -> dict[str, dict[str, object]]:
    """Return every named ttk style's options, in the currently selected fonts."""
    return {
        "App.TFrame": {"background": APP_BG},
        "Hero.TFrame": {"background": HERO_BG},
        "Card.TFrame": {"background": CARD_BG},
        "Soft.TFrame": {"background": SOFT_BG},
        "TLabel": {"font": font(10), "background": APP_BG},
        "HeroTitle.TLabel": {"font": font(22, bold=True), "background": HERO_BG, "foreground": HERO_TEXT},
        "HeroSub.TLabel": {"font": font(10), "background": HERO_BG, "foreground": HERO_SUBTEXT},
        "Section.TLabel": {"font": font(14, bold=True), "background": CARD_BG, "foreground": TEXT},
        "Muted.TLabel": {"font": font(10), "background": CARD_BG, "foreground": MUTED},
        "StatValue.TLabel": {"font": font(14, bold=True), "background": SOFT_BG, "foreground": TEXT},
        "StatLabel.TLabel": {"font": font(9), "background": SOFT_BG, "foreground": MUTED},
        "Status.TLabel": {"font": font(10, bold=True), "background": CARD_BG, "foreground": STATUS_OK},
        "Treeview": {
            "rowheight": 30,
            "font": font(10),
            "background": TREE_BG,
            "fieldbackground": TREE_BG,
            "foreground": TEXT,
            "bordercolor": BORDER,
            "lightcolor": BORDER,
            "darkcolor": BORDER,
        },
        "Treeview.Heading": {"font": font(10, bold=True), "background": BORDER, "foreground": TEXT},
        "Primary.TButton": _button_style((16, 10), "#1e6ba8", "#ffffff"),
        "Secondary.TButton": _button_style((14, 10), BORDER, TEXT),
        "Danger.TButton": _button_style((14, 10), "#f6d9df", "#7d2943"),
        "TCheckbutton": {"background": CARD_BG, "font": font(10)},
        "TLabelframe": {"background": CARD_BG},
        "TLabelframe.Label": {"background": CARD_BG, "foreground": TEXT, "font": font(10, bold=True)},
    }

STYLE_MAPS: dict[str, dict[str, list[tuple[str, str]]]] = {
    "Treeview": {"background": [("selected", SELECTED_ROW)], "foreground": [("selected", TEXT)]},
    "Primary.TButton": {"background": [("active", "#175886")]},
    "Secondary.TButton": {"background": [("active", "#cbdff0")]},
    "Danger.TButton": {"background": [("active", "#f0c9d1")]},
}


def apply_theme(root: tk.Tk) -> ttk.Style:
    """Switch to the clam theme and register every named style."""
    root.configure(bg=APP_BG)
    select_fonts(root)
    style = ttk.Style(root)
    style.theme_use("clam")
    for style_name, options in style_config().items():
        style.configure(style_name, **options)
    for style_name, state_options in STYLE_MAPS.items():
        style.map(style_name, **state_options)
    return style


def load_logo_images(root: tk.Tk) -> tuple[tk.PhotoImage | None, tk.PhotoImage | None]:
    """Load the window icon and header logo; a missing or unreadable file yields None."""
    app_logo = None
    if APP_LOGO_PATH.exists():
        try:
            app_logo = tk.PhotoImage(master=root, file=str(APP_LOGO_PATH))
            root.iconphoto(True, app_logo)
        except tk.TclError:
            app_logo = None

    header_logo = None
    if HEADER_LOGO_PATH.exists():
        try:
            header_logo = tk.PhotoImage(master=root, file=str(HEADER_LOGO_PATH))
        except tk.TclError:
            header_logo = None
    return app_logo, header_logo
