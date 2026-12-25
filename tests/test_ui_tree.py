from __future__ import annotations

import random

import pytest

from clickforme.i18n import TRANSLATIONS
from clickforme.models import RecordedAction
from clickforme.ui_text import translate
from clickforme.ui_tree import (
    CELL_PADDING,
    MAX_COLUMN_WIDTH,
    MEASURED_TEXTS_PER_COLUMN,
    TREE_COLUMNS,
    action_index_from_values,
    build_tree_row,
    fit_column_widths,
    format_action_position,
    required_widths,
    sample_rows,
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


BASE = (70, 110, 165, 210, 100)


def test_fit_column_widths_keeps_base_widths_when_everything_fits() -> None:
    assert fit_column_widths(BASE, (50, 100, 150, 120, 60)) == BASE


def test_fit_column_widths_widens_a_column_out_of_the_others_spare_room() -> None:
    # The first column needs 50 more; the others give in proportion to their spare room (50 and 10).
    widths = fit_column_widths((100, 100, 100), (150, 50, 90))

    assert widths == (150, 58, 92)
    assert sum(widths) == 300


def test_fit_column_widths_grows_the_table_only_when_the_content_needs_it() -> None:
    assert fit_column_widths((100, 100), (180, 90)) == (180, 90)
    assert fit_column_widths((100, 100), (150, 150)) == (150, 150)  # No column has room to give.


def test_fit_column_widths_caps_a_single_long_column() -> None:
    assert fit_column_widths((100, 100), (900, 50), maximum=280) == (280, 50)
    assert fit_column_widths((100,), (MAX_COLUMN_WIDTH + 50,)) == (MAX_COLUMN_WIDTH,)


def test_fit_column_widths_never_cuts_below_the_need_and_keeps_the_total() -> None:
    generator = random.Random(7)
    for _ in range(300):
        count = generator.randint(1, 6)
        base = tuple(generator.randint(20, 250) for _ in range(count))
        required = tuple(generator.randint(10, 320) for _ in range(count))
        needed = [min(need, MAX_COLUMN_WIDTH) for need in required]

        widths = fit_column_widths(base, required)

        assert all(width >= need for width, need in zip(widths, needed)), (base, required, widths)
        assert sum(widths) == max(sum(base), sum(needed)), (base, required, widths)


def test_required_widths_takes_the_wider_of_heading_and_cells_plus_padding() -> None:
    widths = required_widths(
        ("Step", "A long heading"),
        [(1, "x"), (22, "yy")],
        measure_heading=lambda text: len(text) * 10,
        measure_cell=lambda text: len(text) * 7,
    )

    assert widths == (40 + CELL_PADDING, 140 + CELL_PADDING)


def test_required_widths_measures_each_distinct_text_once_and_only_the_longest() -> None:
    measured: list[str] = []
    rows = [(f"{'w' * length}",) for length in range(1, 41)] * 3

    def measure(text: str) -> int:
        measured.append(text)
        return len(text)

    widths = required_widths(("h",), rows, measure_heading=len, measure_cell=measure)

    assert widths == (40 + CELL_PADDING,)
    assert len(measured) == MEASURED_TEXTS_PER_COLUMN == len(set(measured))


@pytest.mark.parametrize("language", sorted(TRANSLATIONS))
def test_sample_rows_cover_the_longest_labels_in_every_language(language: str) -> None:
    def tr(key: str, **kwargs) -> str:
        return translate(language, key, **kwargs)

    rows = sample_rows(tr)
    buttons = {row[1] for row in rows}
    monitors = {row[2] for row in rows}

    assert all(len(row) == len(TREE_COLUMNS) for row in rows)
    assert tr("keyboard_hotkey_format", key_label="Ctrl+Shift+E") in buttons
    assert tr("keyboard_action_format", key_label="Page Down") in buttons
    assert tr("scroll_direction_down") in buttons
    assert monitors == {f"\\\\.\\DISPLAY1 / {tr('monitor_primary')}"}
