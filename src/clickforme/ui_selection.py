from __future__ import annotations

import queue

from .mouse_buttons import format_action_label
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
        button=format_action_label(action, translate),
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


def reindex_actions(actions: list[RecordedAction]) -> None:
    for action_index, action in enumerate(actions, start=1):
        action.index = action_index


def drain_action_queue(pending: queue.Queue[object], actions: list[RecordedAction]) -> bool:
    """Move queued recorded actions into ``actions``; return True if the view needs a refresh.

    Any queued item that is not a ``RecordedAction`` is a plain refresh request.
    """
    refreshed = False
    while True:
        try:
            item = pending.get_nowait()
        except queue.Empty:
            return refreshed
        if isinstance(item, RecordedAction):
            item.index = len(actions) + 1
            actions.append(item)
        refreshed = True
