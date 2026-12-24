from __future__ import annotations

import pytest

from clickforme.ui_platform import (
    DEFAULT_FONT_FAMILY,
    FontChoice,
    choose_fonts,
    extra_wheel_events,
    wheel_scroll_units,
)


@pytest.mark.parametrize(
    ("delta", "expected"),
    [(120, -1), (-120, 1), (240, -2), (-360, 3), (60, 0)],
)
def test_windows_wheel_keeps_the_delta_over_120_rule(delta: int, expected: int) -> None:
    assert wheel_scroll_units("win32", delta=delta, button=None) == expected


@pytest.mark.parametrize(("delta", "expected"), [(1, -1), (-3, 3), (0, 0)])
def test_macos_wheel_uses_the_delta_directly(delta: int, expected: int) -> None:
    assert wheel_scroll_units("darwin", delta=delta, button=None) == expected


@pytest.mark.parametrize(("button", "expected"), [(4, -1), (5, 1)])
def test_linux_buttons_four_and_five_scroll_one_unit(button: int, expected: int) -> None:
    assert wheel_scroll_units("linux", delta=0, button=button) == expected


def test_extra_wheel_events_only_on_linux() -> None:
    assert extra_wheel_events("linux") == ("<Button-4>", "<Button-5>")
    # On Windows Button-4/5 are the side mouse buttons, which the recorder captures: never bind them there.
    assert extra_wheel_events("win32") == ()
    assert extra_wheel_events("darwin") == ()


def test_windows_keeps_segoe_ui_and_its_semibold_face() -> None:
    choice = choose_fonts({"Segoe UI", "Segoe UI Semibold", "Arial"}, "win32")

    assert choice == FontChoice("Segoe UI", "Segoe UI Semibold")
    assert choice.regular_font(10) == ("Segoe UI", 10)
    assert choice.bold_font(14) == ("Segoe UI Semibold", 14)


def test_windows_without_semibold_face_uses_bold_weight() -> None:
    choice = choose_fonts({"Segoe UI"}, "win32")

    assert choice.bold_font(10) == ("Segoe UI", 10, "bold")


@pytest.mark.parametrize(
    ("available", "platform", "family"),
    [
        ({"Helvetica Neue", "SF Pro Text"}, "darwin", "SF Pro Text"),
        ({"Helvetica Neue", "Times"}, "darwin", "Helvetica Neue"),
        ({"DejaVu Sans", "Noto Sans"}, "linux", "Noto Sans"),
        ({"DejaVu Sans"}, "linux", "DejaVu Sans"),
    ],
)
def test_other_platforms_pick_the_first_available_family(available: set[str], platform: str, family: str) -> None:
    choice = choose_fonts(available, platform)

    assert choice.regular_font(10) == (family, 10)
    assert choice.bold_font(10) == (family, 10, "bold")


def test_no_known_family_falls_back_to_tk_default() -> None:
    choice = choose_fonts({"Comic Sans MS"}, "linux")

    assert choice.regular_font(9) == (DEFAULT_FONT_FAMILY, 9)
