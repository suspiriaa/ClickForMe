from __future__ import annotations

from .mouse_buttons import format_mouse_action_label
from .models import RecordedAction


def build_selection_text(
    action: RecordedAction,
    translate,
) -> str:
    return translate(
        "selection_format",
        index=action.index,
        x=action.recorded_x,
        y=action.recorded_y,
        monitor=action.monitor_label,
        button=format_mouse_action_label(action.click_button, action.click_count, translate),
    )


def parse_delay_input(raw_value: str) -> float:
    delay = float(raw_value.replace(",", "."))
    if delay < 0:
        raise ValueError("Delay must be zero or greater.")
    return delay


def update_action_delay(actions: list[RecordedAction], index: int, delay: float) -> None:
    actions[index].delay = delay


def delete_action(actions: list[RecordedAction], index: int) -> None:
    del actions[index]
