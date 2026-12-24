from __future__ import annotations

from dataclasses import replace
from enum import Enum

import pytest

from clickforme.i18n import TRANSLATIONS
from clickforme.models import RecordedAction
from clickforme.mouse_buttons import (
    button_translation_key,
    format_action_label,
    format_mouse_action_label,
    format_mouse_button_label,
    normalize_mouse_button,
)

LABELS = {
    "mouse_button_left": "Left",
    "mouse_button_x1": "Side 1",
    "mouse_button_unknown": "Unknown",
    "mouse_action_repeat_format": "{button} x{count}",
    "scroll_direction_up": "Scroll Up",
    "scroll_direction_down": "Scroll Down",
    "keyboard_action_format": "Key: {key_label}",
    "keyboard_hotkey_format": "Hotkey: {key_label}",
}


def translate(key: str, **kwargs) -> str:
    """Like the app's translate: falls back to the key itself when there is no text."""
    text = LABELS.get(key, key)
    return text.format(**kwargs) if kwargs else text


class FakeButton(Enum):
    """Shaped like pynput's mouse.Button: members with a ``name``."""

    LEFT = 1
    X1 = 8


class NamelessButton:
    """A button object without a usable ``name``, printed the way pynput prints buttons."""

    name = ""

    def __str__(self) -> str:
        return "Button.Middle"


def make_action(**overrides) -> RecordedAction:
    fields = {
        "index": 1,
        "recorded_x": 10,
        "recorded_y": 20,
        "click_button": "left",
        "delay": 0.5,
        "monitor_device": "DISPLAY1",
        "monitor_label": "Display 1",
        "monitor_x_ratio": 0.1,
        "monitor_y_ratio": 0.2,
        "virtual_x_ratio": 0.1,
        "virtual_y_ratio": 0.2,
    }
    fields.update(overrides)
    return RecordedAction(**fields)


# --- normalize_mouse_button ----------------------------------------------------------------


@pytest.mark.parametrize(("button", "expected"), [(FakeButton.LEFT, "left"), (FakeButton.X1, "x1")])
def test_normalize_uses_the_lowercased_member_name(button, expected: str) -> None:
    assert normalize_mouse_button(button) == expected


@pytest.mark.parametrize(
    ("button", "expected"),
    [("Button.Right", "right"), ("X2", "x2"), (NamelessButton(), "middle"), (4, "4")],
)
def test_normalize_falls_back_to_the_printed_value(button, expected: str) -> None:
    assert normalize_mouse_button(button) == expected


# --- button_translation_key --------------------------------------------------------------------


@pytest.mark.parametrize(("name", "expected"), [("left", "mouse_button_left"), ("  X1 ", "mouse_button_x1")])
def test_translation_key_is_built_from_the_trimmed_lowercase_name(name: str, expected: str) -> None:
    assert button_translation_key(name) == expected


@pytest.mark.parametrize("name", ["", "   "])
def test_translation_key_for_a_blank_name_is_unknown(name: str) -> None:
    assert button_translation_key(name) == "mouse_button_unknown"


# --- format_mouse_button_label ------------------------------------------------------------------


def test_button_label_uses_the_translation() -> None:
    assert format_mouse_button_label("LEFT", translate) == "Left"
    assert format_mouse_button_label("x1", translate) == "Side 1"


def test_button_label_without_a_translation_shows_the_raw_name() -> None:
    assert format_mouse_button_label(" Button9 ", translate) == "button9"


def test_button_label_for_a_blank_name_is_unknown() -> None:
    assert format_mouse_button_label("  ", translate) == "Unknown"


def test_button_label_for_a_blank_name_without_any_text_falls_back_to_the_key() -> None:
    assert format_mouse_button_label("", lambda key, **_kwargs: key) == "mouse_button_unknown"


# --- format_mouse_action_label ------------------------------------------------------------------


@pytest.mark.parametrize("click_count", [0, 1])
def test_single_click_shows_only_the_button(click_count: int) -> None:
    assert format_mouse_action_label("left", click_count, translate) == "Left"


def test_repeated_clicks_show_the_count() -> None:
    assert format_mouse_action_label("left", 3, translate) == "Left x3"
    assert format_mouse_action_label("mystery", 2, translate) == "mystery x2"


# --- format_action_label --------------------------------------------------------------------------


def test_click_action_uses_its_button_and_count() -> None:
    assert format_action_label(make_action(), translate) == "Left"
    assert format_action_label(make_action(click_button="x1", click_count=2), translate) == "Side 1 x2"


@pytest.mark.parametrize(("scroll_dy", "expected"), [(3, "Scroll Up"), (-1, "Scroll Down"), (0, "Scroll Down")])
def test_scroll_action_shows_its_direction(scroll_dy: int, expected: str) -> None:
    # The recorder drops scrolls with dy == 0; such a step can only come from an edited file.
    action = make_action(action_type="mouse_scroll", click_button="scroll_up", scroll_dy=scroll_dy)

    assert format_action_label(action, translate) == expected


@pytest.mark.parametrize(
    ("key_name", "expected"),
    [("a", "Key: A"), ("enter", "Key: Enter"), ("page_up", "Key: Page Up"), ("  ", "Key: ?"), ("", "Key: ?")],
)
def test_key_press_action_formats_the_key(key_name: str, expected: str) -> None:
    assert format_action_label(make_action(action_type="key_press", key_name=key_name), translate) == expected


@pytest.mark.parametrize(
    ("hotkey", "expected"),
    [
        ("ctrl+shift+s", "Hotkey: Ctrl+Shift+S"),
        ("alt+page_down", "Hotkey: Alt+Page Down"),
        ("ctrl++c", "Hotkey: Ctrl+C"),  # empty parts are skipped
        (" ctrl + v ", "Hotkey: Ctrl+V"),
    ],
)
def test_hotkey_action_formats_each_key(hotkey: str, expected: str) -> None:
    assert format_action_label(make_action(action_type="key_hotkey", key_name=hotkey), translate) == expected


def test_unknown_action_type_is_shown_as_a_click() -> None:
    action = replace(make_action(), action_type="something_new")

    assert format_action_label(action, translate) == "Left"


def test_every_label_key_exists_in_the_english_catalog() -> None:
    english = TRANSLATIONS["en"]

    for key in LABELS:
        assert key in english, key
