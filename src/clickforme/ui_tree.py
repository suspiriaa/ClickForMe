"""Pure helpers that turn recorded actions into Treeview columns and rows."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from .models import RecordedAction
from .mouse_buttons import format_action_label

Translate = Callable[..., str]
Measure = Callable[[str], int]


@dataclass(frozen=True)
class TreeColumn:
    column_id: str
    heading_key: str
    width: int


TREE_COLUMNS: tuple[TreeColumn, ...] = (
    TreeColumn("step", "col_step", 70),
    TreeColumn("button", "col_button", 110),
    TreeColumn("monitor", "col_monitor", 165),
    TreeColumn("position", "col_position", 210),
    TreeColumn("delay", "col_delay", 100),
)

# Both sides of a cell together: ttk's own cell padding plus a little air around the text.
CELL_PADDING = 24
# A single very long label (an unusual hotkey, say) must not squeeze the other columns away.
MAX_COLUMN_WIDTH = 280
# Measuring is a Tk call per text, so only the longest few distinct texts of a column are measured.
MEASURED_TEXTS_PER_COLUMN = 16

# Widest values the table shows in practice: Windows monitor names, a two-modifier hotkey,
# a multi-word key, a negative coordinate on a large desktop, a long delay.
SAMPLE_MONITOR_DEVICE = "\\\\.\\DISPLAY1"
SAMPLE_HOTKEY = "ctrl+shift+e"
SAMPLE_KEY = "page_down"
SAMPLE_STEP = 9999
SAMPLE_POSITION = (-3840, 2160)
SAMPLE_DELAY = 999.99
SAMPLE_MOUSE_BUTTONS = ("left", "right", "middle", "x1", "x2")


def format_action_position(action: RecordedAction, translate: Translate) -> str:
    if action.action_type == "key_press":
        return translate("position_not_applicable")
    return f"{action.recorded_x}, {action.recorded_y}"


def build_tree_row(action: RecordedAction, translate: Translate) -> tuple[object, ...]:
    """Return the row values for ``action`` in ``TREE_COLUMNS`` order."""
    return (
        action.index,
        format_action_label(action, translate),
        action.monitor_label,
        format_action_position(action, translate),
        f"{action.delay:.2f}",
    )


def action_index_from_values(values: Sequence[object]) -> int:
    """Convert a row's 1-based step value into a 0-based index into the action list."""
    return int(values[0]) - 1


def sample_rows(translate: Translate) -> list[tuple[object, ...]]:
    """Rows holding the longest labels the table shows in the current language, used to size its columns."""
    monitor = f"{SAMPLE_MONITOR_DEVICE} / {translate('monitor_primary')}"
    variants: list[dict[str, object]] = [
        {"click_button": button, "click_count": 2} for button in SAMPLE_MOUSE_BUTTONS
    ]
    variants += [
        {"action_type": "mouse_scroll", "scroll_dy": 1},
        {"action_type": "mouse_scroll", "scroll_dy": -1},
        {"action_type": "key_press", "key_name": SAMPLE_KEY},
        {"action_type": "key_hotkey", "key_name": SAMPLE_HOTKEY},
    ]
    return [build_tree_row(_sample_action(monitor, **variant), translate) for variant in variants]


def _sample_action(monitor_label: str, **overrides: object) -> RecordedAction:
    x, y = SAMPLE_POSITION
    fields: dict[str, object] = {
        "index": SAMPLE_STEP,
        "recorded_x": x,
        "recorded_y": y,
        "click_button": "left",
        "delay": SAMPLE_DELAY,
        "monitor_device": SAMPLE_MONITOR_DEVICE,
        "monitor_label": monitor_label,
        "monitor_x_ratio": 0.0,
        "monitor_y_ratio": 0.0,
        "virtual_x_ratio": 0.0,
        "virtual_y_ratio": 0.0,
    }
    fields.update(overrides)
    return RecordedAction(**fields)


def required_widths(
    headings: Sequence[str],
    rows: Iterable[Sequence[object]],
    measure_heading: Measure,
    measure_cell: Measure,
) -> tuple[int, ...]:
    """Pixels each column needs to show its heading and its cells in full, padding included."""
    cells: list[set[str]] = [set() for _ in headings]
    for row in rows:
        for column, value in enumerate(row):
            cells[column].add(str(value))
    return tuple(
        max([measure_heading(heading), *map(measure_cell, _longest(texts))]) + CELL_PADDING
        for heading, texts in zip(headings, cells)
    )


def _longest(texts: set[str]) -> list[str]:
    # Character count stands in for pixels: a column's texts share their shape (digits, or one
    # label format), and the sample rows already set a floor for each column.
    return sorted(texts, key=len, reverse=True)[:MEASURED_TEXTS_PER_COLUMN]


def fit_column_widths(
    base: Sequence[int], required: Sequence[int], maximum: int = MAX_COLUMN_WIDTH
) -> tuple[int, ...]:
    """Widen the columns whose content needs more than their base width, without widening the table.

    The extra pixels come out of the columns with room to spare, in proportion to that
    room, so the table keeps its base total width whenever the content fits in it.
    No column needs more than ``maximum``.
    """
    needed = [min(need, maximum) for need in required]
    widths = [max(width, need) for width, need in zip(base, needed)]
    spare = [width - need for width, need in zip(widths, needed)]
    take = min(sum(widths) - sum(base), sum(spare))
    if take <= 0:
        return tuple(widths)
    total_spare = sum(spare)
    cuts = [take * room // total_spare for room in spare]
    # Largest remainder: the pixels lost to rounding go to the columns with the biggest fractions.
    by_fraction = sorted(range(len(spare)), key=lambda column: take * spare[column] % total_spare, reverse=True)
    for column in by_fraction[: take - sum(cuts)]:
        cuts[column] += 1
    return tuple(width - cut for width, cut in zip(widths, cuts))
