from __future__ import annotations

import pytest

from clickforme.i18n import TRANSLATIONS
from clickforme.models import RecordedAction
from clickforme.ui_tree import (
    TREE_COLUMNS,
    action_index_from_values,
    build_tree_row,
    format_action_position,
)


def make_action(**overrides) -> RecordedAction:
    fields = {
        "index": 4,
        "recorded_x": 640,
        "recorded_y": 360,
        "click_button": "left",
        "delay": 1.234,
        "monitor_device": "DISPLAY2",
        "monitor_label": "Display 2",
        "monitor_x_ratio": 0.5,
        "monitor_y_ratio": 0.5,
        "virtual_x_ratio": 0.5,
        "virtual_y_ratio": 0.5,
    }
    fields.update(overrides)
    return RecordedAction(**fields)


def echo_translate(key: str, **kwargs) -> str:
    if not kwargs:
        return key
    details = ",".join(f"{name}={value}" for name, value in sorted(kwargs.items()))
    return f"{key}[{details}]"


def test_tree_columns_keep_order_headings_and_widths() -> None:
    assert [(column.column_id, column.heading_key, column.width) for column in TREE_COLUMNS] == [
        ("step", "col_step", 70),
        ("button", "col_button", 110),
        ("monitor", "col_monitor", 165),
        ("position", "col_position", 210),
        ("delay", "col_delay", 100),
    ]


def test_every_column_heading_has_an_english_translation() -> None:
    for column in TREE_COLUMNS:
        assert column.heading_key in TRANSLATIONS["en"]


def test_format_action_position_for_mouse_action() -> None:
    assert format_action_position(make_action(), echo_translate) == "640, 360"


def test_format_action_position_for_key_press_is_not_applicable() -> None:
    action = make_action(action_type="key_press", key_name="enter")

    assert format_action_position(action, echo_translate) == "position_not_applicable"


def test_build_tree_row_matches_column_order() -> None:
    row = build_tree_row(make_action(), echo_translate)

    assert row == (4, "left", "Display 2", "640, 360", "1.23")
    assert len(row) == len(TREE_COLUMNS)


def test_build_tree_row_uses_action_label_formatter() -> None:
    action = make_action(action_type="mouse_scroll", scroll_dy=2, delay=0.5)

    assert build_tree_row(action, echo_translate) == (4, "scroll_direction_up", "Display 2", "640, 360", "0.50")


@pytest.mark.parametrize(("values", "expected"), [(("3", "left"), 2), ((1,), 0), (("12",), 11)])
def test_action_index_from_values_converts_step_to_zero_based_index(values: tuple, expected: int) -> None:
    assert action_index_from_values(values) == expected
