"""Playback behaviour: what the player sends to pyautogui, and when."""

import dataclasses
import sys
import threading
import time
import types

import pytest

from clickforme import player as player_module
from clickforme.models import MonitorInfo, RecordedAction
from clickforme.player import Player

MONITOR = MonitorInfo("DISPLAY1", "DISPLAY1 / Primary", 0, 0, 1920, 1080, True)
BASE = RecordedAction(
    index=1,
    recorded_x=960,
    recorded_y=540,
    click_button="left",
    delay=0.0,
    monitor_device="DISPLAY1",
    monitor_label="DISPLAY1 / Primary",
    monitor_x_ratio=0.5,
    monitor_y_ratio=0.25,
    virtual_x_ratio=0.5,
    virtual_y_ratio=0.25,
)


def action(**changes) -> RecordedAction:
    return dataclasses.replace(BASE, **changes)


class FakePyautogui:
    easeInOutQuad = "ease"

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def moveTo(self, x, y, duration, tween):
        self.calls.append(("move", x, y, duration))

    def click(self, button, clicks, interval):
        self.calls.append(("click", button, clicks, interval))

    def scroll(self, amount):
        self.calls.append(("scroll", amount))

    def press(self, key):
        self.calls.append(("press", key))

    def hotkey(self, *keys):
        self.calls.append(("hotkey", *keys))


class Run:
    """A player wired to record its callbacks."""

    def __init__(self) -> None:
        self.statuses: list[tuple] = []
        self.errors: list[Exception] = []
        self.finished: list[bool] = []
        self.done = threading.Event()
        self.player = Player(
            on_status=lambda a, x, y: self.statuses.append((a.action_type, x, y)),
            on_error=self.errors.append,
            on_finished=self._finish,
        )

    def _finish(self, completed: bool) -> None:
        self.finished.append(completed)
        self.done.set()

    def play(self, actions, **options) -> "Run":
        self.player.play(actions, **options)
        return self

    def wait(self, timeout: float = 3.0) -> "Run":
        assert self.done.wait(timeout), "playback did not finish"
        return self


@pytest.fixture
def gui(monkeypatch) -> FakePyautogui:
    fake = FakePyautogui()
    monkeypatch.setattr(player_module, "pyautogui", fake)
    monkeypatch.setattr(player_module, "list_monitors", lambda primary_suffix="Primary": [MONITOR])
    monkeypatch.setattr(player_module, "get_virtual_bounds", lambda: (0, 0, 1920, 1080))
    monkeypatch.setattr(sys, "platform", "win32")
    return fake


def test_plays_every_action_type_in_order(gui: FakePyautogui) -> None:
    actions = [
        action(action_type="key_press", key_name="page_down"),
        action(action_type="key_hotkey", key_name="ctrl+c"),
        action(action_type="mouse_scroll", scroll_dy=-1),
        action(click_button="right", click_count=2),
    ]

    run = Run().play(actions, human_like=False).wait()

    assert gui.calls == [
        ("press", "pgdn"),
        ("hotkey", "ctrl", "c"),
        ("move", 960, 270, 0),
        ("scroll", -120),
        ("move", 960, 270, 0),
        ("click", "right", 2, 0.12),
    ]
    assert run.statuses == [("key_press", 0, 0), ("key_hotkey", 0, 0), ("mouse_scroll", 960, 270), ("mouse_click", 960, 270)]
    assert run.finished == [True] and run.errors == []
    assert run.player.playing is False


def test_human_like_moves_use_an_eased_duration(gui: FakePyautogui) -> None:
    Run().play([action()], human_like=True).wait()

    (_, _, _, duration) = next(call for call in gui.calls if call[0] == "move")
    assert 0.08 <= duration <= 0.22


@pytest.mark.parametrize(("value", "offset", "expected"), [(0, -5, 0), (1919, 5, 1919), (100, 3.7, 103)])
def test_jitter_never_leaves_the_virtual_desktop(monkeypatch, value: int, offset: float, expected: int) -> None:
    monkeypatch.setattr(player_module.random, "uniform", lambda low, high: offset)

    assert Player._apply_jitter(value, 0, 1919, jitter=5) == expected


def test_no_jitter_keeps_the_exact_point() -> None:
    assert Player._apply_jitter(250, 0, 1919, jitter=0) == 250


@pytest.mark.parametrize(
    "bad_action",
    [
        action(click_button="button9"),
        action(action_type="key_press", key_name=""),
        action(action_type="key_hotkey", key_name="+"),
    ],
)
def test_a_failing_action_reports_the_error_and_stops(gui: FakePyautogui, bad_action: RecordedAction) -> None:
    run = Run().play([bad_action, action()], human_like=False).wait()

    assert [type(error) for error in run.errors] == [ValueError]
    assert run.finished == [False]
    assert not any(call[0] == "click" for call in gui.calls)
    assert run.player.playing is False


def test_stop_during_a_delay_skips_the_rest(gui: FakePyautogui) -> None:
    run = Run().play([action(delay=5.0), action()], human_like=False)
    time.sleep(0.1)

    began = time.monotonic()
    run.player.stop()
    run.wait()

    assert time.monotonic() - began < 1.0
    assert run.finished == [False]
    assert gui.calls == []


def test_loop_repeats_until_stopped(gui: FakePyautogui) -> None:
    run = Run().play([action(delay=0.01)], loop=True, human_like=False)
    deadline = time.monotonic() + 3
    while sum(call[0] == "click" for call in gui.calls) < 3 and time.monotonic() < deadline:
        time.sleep(0.01)

    run.player.stop()
    run.wait()

    assert sum(call[0] == "click" for call in gui.calls) >= 3
    assert run.finished == [False]


def test_play_while_playing_is_ignored(gui: FakePyautogui) -> None:
    run = Run().play([action(delay=0.3)], human_like=False)
    run.player.play([action(click_button="right")], human_like=False)
    run.wait()

    assert [call for call in gui.calls if call[0] == "click"] == [("click", "left", 1, 0.0)]


def test_pause_and_resume_only_while_playing() -> None:
    player = Player()

    assert player.pause() is False
    assert player.resume() is False
