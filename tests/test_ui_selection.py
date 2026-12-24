from __future__ import annotations

import queue

import pytest

from clickforme.models import RecordedAction
from clickforme.ui_selection import (
    build_selection_text,
    delete_action,
    drain_action_queue,
    duplicate_action,
    move_action,
    parse_delay_input,
    reindex_actions,
    update_action_delay,
)


def make_action(index: int = 1, delay: float = 0.5, **overrides) -> RecordedAction:
    fields = {
        "index": index,
        "recorded_x": 100 * index,
        "recorded_y": 50 * index,
        "click_button": "left",
        "delay": delay,
        "monitor_device": "DISPLAY1",
        "monitor_label": "Display 1",
        "monitor_x_ratio": 0.1,
        "monitor_y_ratio": 0.2,
        "virtual_x_ratio": 0.1,
        "virtual_y_ratio": 0.2,
    }
    fields.update(overrides)
    return RecordedAction(**fields)


def echo_translate(key: str, **kwargs) -> str:
    if not kwargs:
        return key
    details = ",".join(f"{name}={value}" for name, value in sorted(kwargs.items()))
    return f"{key}[{details}]"


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("1.5", 1.5),
        ("1,5", 1.5),
        ("0", 0.0),
        (" 2.25 ", 2.25),
        ("10", 10.0),
    ],
)
def test_parse_delay_input_accepts_dot_and_comma_decimals(raw_value: str, expected: float) -> None:
    assert parse_delay_input(raw_value) == pytest.approx(expected)


@pytest.mark.parametrize("raw_value", ["-0.1", "-1,5", "", "abc", "1,2,3", "1.2.3"])
def test_parse_delay_input_rejects_negative_and_invalid_values(raw_value: str) -> None:
    with pytest.raises(ValueError):
        parse_delay_input(raw_value)


def test_update_action_delay_changes_only_target_action() -> None:
    actions = [make_action(1, delay=0.5), make_action(2, delay=0.75)]

    update_action_delay(actions, 1, 3.0)

    assert [action.delay for action in actions] == [0.5, 3.0]


def test_delete_action_removes_action_at_index() -> None:
    actions = [make_action(1), make_action(2), make_action(3)]

    delete_action(actions, 1)

    assert [action.index for action in actions] == [1, 3]


def test_delete_action_raises_for_missing_index() -> None:
    with pytest.raises(IndexError):
        delete_action([make_action(1)], 5)


def test_build_selection_text_passes_action_details_to_translator() -> None:
    action = make_action(2, monitor_label="Display 2")

    text = build_selection_text(action, echo_translate)

    # The echo translator has no "mouse_button_left" entry, so the label falls back to the raw name.
    assert text == "selection_format[button=left,index=2,monitor=Display 2,x=200,y=100]"


def test_reindex_actions_numbers_actions_from_one() -> None:
    actions = [make_action(5), make_action(9), make_action(2)]

    reindex_actions(actions)

    assert [action.index for action in actions] == [1, 2, 3]


def test_drain_action_queue_appends_recorded_actions_with_next_index() -> None:
    actions = [make_action(1)]
    pending: queue.Queue[object] = queue.Queue()
    pending.put(make_action(0, delay=0.1))
    pending.put(make_action(0, delay=0.2))

    refreshed = drain_action_queue(pending, actions)

    assert refreshed is True
    assert [(action.index, action.delay) for action in actions] == [(1, 0.5), (2, 0.1), (3, 0.2)]
    assert pending.empty()


def test_drain_action_queue_treats_other_items_as_refresh_requests() -> None:
    actions: list[RecordedAction] = []
    pending: queue.Queue[object] = queue.Queue()
    pending.put("refresh")

    assert drain_action_queue(pending, actions) is True
    assert actions == []


def test_drain_action_queue_reports_no_refresh_for_empty_queue() -> None:
    assert drain_action_queue(queue.Queue(), []) is False


def snapshot(actions: list[RecordedAction]) -> list[tuple[int, float]]:
    return [(action.index, action.delay) for action in actions]


@pytest.mark.parametrize(
    ("index", "offset", "expected_delays", "expected_index"),
    [
        (1, -1, [0.2, 0.1, 0.3], 0),
        (1, 1, [0.1, 0.3, 0.2], 2),
        (0, -1, [0.1, 0.2, 0.3], 0),  # first step: no-op
        (2, 1, [0.1, 0.2, 0.3], 2),  # last step: no-op
    ],
)
def test_move_action_returns_a_reindexed_new_list(index, offset, expected_delays, expected_index) -> None:
    actions = [make_action(1, delay=0.1), make_action(2, delay=0.2), make_action(3, delay=0.3)]
    before = snapshot(actions)

    moved, new_index = move_action(actions, index, offset)

    assert [action.delay for action in moved] == expected_delays
    assert [action.index for action in moved] == [1, 2, 3]
    assert new_index == expected_index
    assert moved is not actions
    assert snapshot(actions) == before  # the input list and its actions are untouched


def test_move_action_rejects_an_index_outside_the_list() -> None:
    with pytest.raises(IndexError):
        move_action([make_action(1)], 3, -1)


def test_duplicate_action_inserts_an_independent_copy_after_the_original() -> None:
    actions = [make_action(1, delay=0.1), make_action(2, delay=0.2)]
    before = snapshot(actions)

    duplicated, new_index = duplicate_action(actions, 0)

    assert [action.delay for action in duplicated] == [0.1, 0.1, 0.2]
    assert [action.index for action in duplicated] == [1, 2, 3]
    assert new_index == 1
    assert duplicated[0] is not duplicated[1]
    duplicated[1].delay = 9.0
    assert duplicated[0].delay == 0.1
    assert snapshot(actions) == before


def test_duplicate_action_of_the_last_step_appends() -> None:
    duplicated, new_index = duplicate_action([make_action(1, delay=0.1), make_action(2, delay=0.2)], 1)

    assert [action.delay for action in duplicated] == [0.1, 0.2, 0.2]
    assert new_index == 2


def test_duplicate_action_rejects_an_index_outside_the_list() -> None:
    with pytest.raises(IndexError):
        duplicate_action([], 0)
