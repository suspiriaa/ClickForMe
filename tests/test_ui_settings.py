from __future__ import annotations

import math

import pytest

from clickforme.settings import AppSettings
from clickforme.ui_settings import (
    DEFAULT_LANGUAGE_OPTION,
    format_random_offset,
    language_option_for,
    parse_random_offset,
    restore_geometry,
    settings_from_ui,
)

VIRTUAL_BOUNDS = (0, 0, 3840, 1080)  # Two 1920x1080 monitors side by side.
MIN_SIZE = (840, 620)
DEFAULT_GEOMETRY = "1120x760"


@pytest.mark.parametrize(("code", "expected"), [("tr", "TR"), ("en", "EN"), ("pl", "PL")])
def test_language_option_for_maps_code_to_combobox_label(code: str, expected: str) -> None:
    assert language_option_for(code) == expected


def test_language_option_for_unknown_code_uses_default() -> None:
    assert language_option_for("xx") == DEFAULT_LANGUAGE_OPTION


@pytest.mark.parametrize(
    ("text", "expected"),
    [("2", 2.0), ("2.5", 2.5), ("2,5", 2.5), (" 0 ", 0.0), ("50", 50.0)],
)
def test_parse_random_offset_accepts_numbers_in_range(text: str, expected: float) -> None:
    assert parse_random_offset(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "-0.5", "50.5", "nan", "inf", "1e400"])
def test_parse_random_offset_rejects_invalid_values(text: str) -> None:
    with pytest.raises(ValueError):
        parse_random_offset(text)


def test_format_random_offset_matches_spinbox_display() -> None:
    assert format_random_offset(2.0) == "2.0"
    assert format_random_offset(7.5) == "7.5"


@pytest.mark.parametrize(
    ("saved", "expected"),
    [
        ("", DEFAULT_GEOMETRY),
        ("1200x800", "1200x800"),
        ("1200x800+100+50", "1200x800+100+50"),
        ("1200x800+2000+100", "1200x800+2000+100"),
        ("1200x800+-8+-8", "1200x800+-8+-8"),
        ("1200x800+5000+100", "1200x800"),
        ("1200x800+100+-900", "1200x800"),
        ("500x300+10+10", "840x620+10+10"),
        ("5000x2500+0+0", "3840x1080+0+0"),
        ("garbage", DEFAULT_GEOMETRY),
    ],
)
def test_restore_geometry_keeps_size_and_drops_off_screen_position(saved: str, expected: str) -> None:
    assert restore_geometry(saved, VIRTUAL_BOUNDS, min_size=MIN_SIZE, default=DEFAULT_GEOMETRY) == expected


def test_settings_from_ui_updates_ui_fields_and_keeps_the_rest() -> None:
    current = AppSettings(minimize_to_tray=True, onboarding_completed=True, window_geometry="900x700+1+2")

    updated = settings_from_ui(
        current,
        language="en",
        human_enabled=False,
        loop_enabled=False,
        random_offset_text="7,5",
        minimize_to_tray=False,
        window_geometry=None,
    )

    assert updated == AppSettings(
        language="en",
        human_enabled=False,
        random_offset=7.5,
        loop_enabled=False,
        window_geometry="900x700+1+2",
        minimize_to_tray=False,
        onboarding_completed=True,
    )


def test_settings_from_ui_keeps_last_valid_offset_and_takes_new_geometry() -> None:
    current = AppSettings(random_offset=3.0)

    updated = settings_from_ui(
        current,
        language="tr",
        human_enabled=True,
        loop_enabled=True,
        random_offset_text="abc",
        minimize_to_tray=False,
        window_geometry="1000x700+5+5",
    )

    assert updated.random_offset == 3.0
    assert updated.window_geometry == "1000x700+5+5"
    assert not math.isnan(updated.random_offset)
