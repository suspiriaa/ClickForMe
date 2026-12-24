from __future__ import annotations

import ctypes
import importlib
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clickforme.models import RecordedAction
from clickforme import player as player_module
from clickforme.player import Player


def sample_action() -> RecordedAction:
    return RecordedAction(
        index=1,
        recorded_x=100,
        recorded_y=100,
        click_button="right",
        delay=0.2,
        monitor_device="DISPLAY1",
        monitor_label="Display 1",
        monitor_x_ratio=0.5,
        monitor_y_ratio=0.5,
        virtual_x_ratio=0.5,
        virtual_y_ratio=0.5,
        click_count=2,
    )


def _wait_for(condition, timeout: float = 1.0) -> None:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("Timed out waiting for condition.")


def test_pause_blocks_click_until_resume() -> None:
    clicks: list[tuple[str, object]] = []
    statuses: list[tuple[int, int]] = []
    original_list_monitors = player_module.list_monitors
    original_resolve_target = player_module.resolve_playback_target
    original_get_virtual_bounds = player_module.get_virtual_bounds
    original_move_to = player_module.pyautogui.moveTo
    original_click = player_module.pyautogui.click
    original_tween = player_module.pyautogui.easeInOutQuad

    try:
        player_module.list_monitors = lambda primary_suffix="Primary": []
        player_module.resolve_playback_target = lambda action, monitors: (action.recorded_x, action.recorded_y)
        player_module.get_virtual_bounds = lambda: (0, 0, 1920, 1080)
        player_module.pyautogui.moveTo = lambda x, y, duration=0, tween=None: clicks.append(("move", (x, y, duration)))
        player_module.pyautogui.click = lambda **kwargs: clicks.append(("click", kwargs))
        player_module.pyautogui.easeInOutQuad = lambda value: value

        player = Player(on_status=lambda action, x, y: statuses.append((x, y)))
        player.play([sample_action()], loop=False, human_like=False, jitter=0.0)
        assert player.pause() is True
        time.sleep(0.3)
        assert [item for item in clicks if item[0] == "click"] == []
        assert statuses == []
        assert player.resume() is True
        _wait_for(lambda: any(item[0] == "click" for item in clicks))
        _wait_for(lambda: not player.playing)
        assert statuses == [(100, 100)]
        assert ("click", {"button": "right", "clicks": 2, "interval": 0.12}) in clicks
    finally:
        player.stop()
        player_module.list_monitors = original_list_monitors
        player_module.resolve_playback_target = original_resolve_target
        player_module.get_virtual_bounds = original_get_virtual_bounds
        player_module.pyautogui.moveTo = original_move_to
        player_module.pyautogui.click = original_click
        player_module.pyautogui.easeInOutQuad = original_tween


def test_side_button_uses_windows_click_path() -> None:
    performed: list[tuple[int, int]] = []
    player = Player()
    original_send_xbutton_click = player_module._send_xbutton_click
    try:
        player_module._send_xbutton_click = lambda button_number, click_count=1: performed.append((button_number, click_count))
        player._perform_click("x2", 2)
        assert performed == [(2, 2)]
    finally:
        player_module._send_xbutton_click = original_send_xbutton_click


@pytest.mark.parametrize(("platform_name", "expected"), [("win32", [-240]), ("darwin", [-2]), ("linux", [-2])])
def test_scroll_action_uses_pyautogui_scroll(monkeypatch, platform_name: str, expected: list[int]) -> None:
    # pyautogui scrolls in 120-unit wheel deltas on Windows, in lines/clicks elsewhere.
    scrolled = []
    monkeypatch.setattr(sys, "platform", platform_name)
    monkeypatch.setattr(player_module.pyautogui, "scroll", lambda amount: scrolled.append(amount))

    Player()._perform_scroll(-2)

    assert scrolled == expected


def test_key_action_uses_pyautogui_press() -> None:
    pressed = []
    player = Player()
    original_press = player_module.pyautogui.press
    try:
        player_module.pyautogui.press = lambda key_name: pressed.append(key_name)
        player._perform_key_press("page_down")
        assert pressed == ["pgdn"]
    finally:
        player_module.pyautogui.press = original_press


def test_hotkey_action_uses_pyautogui_hotkey() -> None:
    triggered = []
    player = Player()
    original_hotkey = player_module.pyautogui.hotkey
    try:
        player_module.pyautogui.hotkey = lambda *keys: triggered.append(keys)
        player._perform_hotkey("ctrl+c")
        assert triggered == [("ctrl", "c")]
    finally:
        player_module.pyautogui.hotkey = original_hotkey


@pytest.mark.parametrize(
    ("platform_name", "key_name", "expected"),
    [
        ("win32", "cmd", "win"),
        ("win32", "command", "win"),
        ("linux", "cmd", "win"),
        ("darwin", "cmd", "command"),
        ("darwin", "command", "command"),
        ("darwin", "ctrl_l", "ctrlleft"),
        ("win32", "page_down", "pgdn"),
        # The recorder stores Cmd as "win"; pyautogui on macOS only knows "command".
        ("darwin", "win", "command"),
        ("darwin", "winleft", "command"),
        ("darwin", "cmd_r", "command"),
        ("win32", "win", "win"),
        ("linux", "win", "win"),
    ],
)
def test_key_names_map_per_platform(monkeypatch, platform_name: str, key_name: str, expected: str) -> None:
    monkeypatch.setattr(sys, "platform", platform_name)

    assert player_module._map_key_name_to_pyautogui(key_name) == expected


def test_cmd_hotkey_recorded_as_win_replays_as_command_on_macos(monkeypatch) -> None:
    triggered = []
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(player_module.pyautogui, "hotkey", lambda *keys: triggered.append(keys))

    Player()._perform_hotkey("win+c")

    assert triggered == [("command", "c")]


def test_side_buttons_go_through_the_cross_platform_sender(monkeypatch) -> None:
    sent: list[tuple[int, int]] = []
    monkeypatch.setattr(player_module, "send_xbutton_click", lambda number, click_count=1: sent.append((number, click_count)))

    player_module._send_xbutton_click(1, 3)

    assert sent == [(1, 3)]


def test_player_imports_where_ctypes_has_no_windll(monkeypatch) -> None:
    monkeypatch.delattr(ctypes, "windll", raising=False)  # as on macOS and Linux

    importlib.reload(player_module)


def run() -> None:
    test_pause_blocks_click_until_resume()
    test_side_button_uses_windows_click_path()
    test_key_action_uses_pyautogui_press()
    test_hotkey_action_uses_pyautogui_hotkey()


if __name__ == "__main__":
    run()
