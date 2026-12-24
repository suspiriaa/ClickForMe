from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from pathlib import Path

import pytest

from clickforme import ui_theme
from clickforme.ui_actions import FILE_ACTION_SPECS, PRIMARY_ACTION_SPECS
from clickforme.ui_state import status_color
from clickforme.ui_platform import WINDOWS_FONTS
from clickforme.ui_theme import APP_BG, STYLE_MAPS, apply_theme, font, load_logo_images, select_fonts, style_config

LAYOUT_STYLES = (
    "App.TFrame",
    "Hero.TFrame",
    "Card.TFrame",
    "Soft.TFrame",
    "HeroTitle.TLabel",
    "HeroSub.TLabel",
    "Section.TLabel",
    "Muted.TLabel",
    "StatValue.TLabel",
    "StatLabel.TLabel",
    "Status.TLabel",
    "Treeview",
    "Treeview.Heading",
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
    yield root
    root.destroy()


def test_font_helper_picks_regular_or_semibold_family(monkeypatch) -> None:
    monkeypatch.setattr(ui_theme, "_font_choice", WINDOWS_FONTS)

    assert font(10) == ("Segoe UI", 10)
    assert font(14, bold=True) == ("Segoe UI Semibold", 14)


def test_select_fonts_uses_an_installed_family_for_the_platform(monkeypatch, tk_root) -> None:
    monkeypatch.setattr(ui_theme, "_font_choice", WINDOWS_FONTS)

    choice = select_fonts(tk_root, "linux")

    assert font(10) == choice.regular_font(10)
    assert font(10, bold=True)[-1] == "bold"
    assert style_config()["Section.TLabel"]["font"] == choice.bold_font(14)


def test_apply_theme_keeps_segoe_ui_on_windows(monkeypatch, tk_root) -> None:
    if "Segoe UI" not in tkfont.families(tk_root):
        pytest.skip("Segoe UI is not installed here")
    monkeypatch.setattr(ui_theme, "_font_choice", WINDOWS_FONTS)

    style = apply_theme(tk_root)

    assert font(14, bold=True) == ("Segoe UI Semibold", 14)
    assert style.lookup("Section.TLabel", "font") in ("{Segoe UI Semibold} 14", ("Segoe UI Semibold", 14))


def test_every_button_style_is_defined() -> None:
    for spec in (*PRIMARY_ACTION_SPECS, *FILE_ACTION_SPECS):
        assert spec.style in style_config()


def test_layout_styles_are_defined() -> None:
    for style_name in LAYOUT_STYLES:
        assert style_name in style_config()


def test_style_maps_only_target_configured_styles() -> None:
    assert set(STYLE_MAPS) <= set(style_config())


def test_status_label_default_color_matches_ok_status() -> None:
    assert style_config()["Status.TLabel"]["foreground"] == status_color(False)


def test_apply_theme_configures_root_and_named_styles(tk_root) -> None:
    style = apply_theme(tk_root)

    assert tk_root.cget("bg") == APP_BG
    assert style.theme_use() == "clam"
    assert style.lookup("Primary.TButton", "background") == "#1e6ba8"
    assert style.lookup("Danger.TButton", "foreground") == "#7d2943"


def test_load_logo_images_returns_none_for_missing_files(monkeypatch, tmp_path: Path, tk_root) -> None:
    monkeypatch.setattr(ui_theme, "APP_LOGO_PATH", tmp_path / "missing.png")
    monkeypatch.setattr(ui_theme, "HEADER_LOGO_PATH", tmp_path / "missing-header.png")

    assert load_logo_images(tk_root) == (None, None)


def test_load_logo_images_returns_none_for_unreadable_images(monkeypatch, tmp_path: Path, tk_root) -> None:
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not an image")
    monkeypatch.setattr(ui_theme, "APP_LOGO_PATH", broken)
    monkeypatch.setattr(ui_theme, "HEADER_LOGO_PATH", broken)

    assert load_logo_images(tk_root) == (None, None)


def test_load_logo_images_loads_valid_png(monkeypatch, tmp_path: Path, tk_root) -> None:
    logo_path = tmp_path / "logo.png"
    image = tk.PhotoImage(master=tk_root, width=4, height=4)
    image.write(str(logo_path), format="png")
    monkeypatch.setattr(ui_theme, "APP_LOGO_PATH", logo_path)
    monkeypatch.setattr(ui_theme, "HEADER_LOGO_PATH", logo_path)

    app_logo, header_logo = load_logo_images(tk_root)

    assert app_logo is not None and app_logo.width() == 4
    assert header_logo is not None and header_logo.height() == 4


def test_unknown_platform_falls_back_to_the_real_default_family(monkeypatch, tk_root) -> None:
    monkeypatch.setattr(ui_theme, "_font_choice", WINDOWS_FONTS)

    choice = select_fonts(tk_root, "plan9")

    assert choice.regular == tkfont.nametofont("TkDefaultFont", root=tk_root).actual("family")
    assert choice.regular != "TkDefaultFont"
