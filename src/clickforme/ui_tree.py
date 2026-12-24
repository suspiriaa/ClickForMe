"""Pure helpers that turn recorded actions into Treeview columns and rows."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .models import RecordedAction
from .mouse_buttons import format_action_label

Translate = Callable[..., str]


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
