from __future__ import annotations

import pytest

from clickforme.i18n import TRANSLATIONS
from clickforme.ui_state import (
    MODE_ERROR,
    MODE_PAUSED,
    MODE_PLAYING,
    MODE_READY,
    MODE_RECORDING,
    MODE_STYLES,
    TRANSITIONS,
    ModeStyle,
    Transition,
    human_status_key,
    playback_jitter,
    resolve_mode,
    status_color,
    window_title,
)


@pytest.mark.parametrize(
    ("paused", "playing", "recording", "expected"),
    [
        (False, False, False, MODE_READY),
        (False, False, True, MODE_RECORDING),
        (False, True, False, MODE_PLAYING),
        (False, True, True, MODE_PLAYING),
        (True, True, False, MODE_PAUSED),
        (True, False, True, MODE_PAUSED),
    ],
)
def test_resolve_mode_prefers_paused_then_playing_then_recording(
    paused: bool, playing: bool, recording: bool, expected: str
) -> None:
    assert resolve_mode(paused=paused, playing=playing, recording=recording) == expected


def test_mode_styles_keep_existing_keys_and_badge_colors() -> None:
    assert MODE_STYLES == {
        MODE_READY: ModeStyle("mode_ready", "#254e68", "window_state_ready"),
        MODE_RECORDING: ModeStyle("mode_recording", "#8b6b1f", "window_state_recording"),
        MODE_PLAYING: ModeStyle("mode_playing", "#1d6e43", "window_state_playing"),
        MODE_PAUSED: ModeStyle("mode_paused", "#7a5c1b", "window_state_paused"),
        MODE_ERROR: ModeStyle("mode_error", "#8b2740", "window_state_error"),
    }


def test_every_mode_key_has_an_english_translation() -> None:
    english = TRANSLATIONS["en"]

    for mode_style in MODE_STYLES.values():
        assert mode_style.text_key in english
        assert mode_style.window_state_key in english


def test_status_color_distinguishes_errors() -> None:
    assert status_color(False) == "#115c4f"
    assert status_color(True) == "#8b1e3f"


def test_window_title_joins_app_title_and_state() -> None:
    assert window_title("Click For Me", "Ready") == "Click For Me - Ready"


def test_human_status_key_reflects_toggle() -> None:
    assert human_status_key(True) == "stat_human_on"
    assert human_status_key(False) == "stat_human_off"


@pytest.mark.parametrize(
    ("random_offset", "human_like", "expected"),
    [
        (2.0, True, 2.0),
        (0.0, True, 0.0),
        (-3.0, True, 0.0),
        (5.0, False, 0.0),
    ],
)
def test_playback_jitter_is_clamped_and_only_used_for_human_like_playback(
    random_offset: float, human_like: bool, expected: float
) -> None:
    assert playback_jitter(random_offset, human_like) == expected


def test_transitions_keep_existing_mode_status_and_card_keys() -> None:
    assert TRANSITIONS == {
        "cleared": Transition(MODE_READY, "cleared", "stat_record_cleared"),
        "recording_started": Transition(MODE_RECORDING, "record_started", "stat_record_recording"),
        "recording_done": Transition(MODE_READY, "record_done", "stat_record_recorded"),
        "recording_empty": Transition(MODE_READY, "record_none", "stat_record_value", error=True),
        "playback_started": Transition(MODE_PLAYING, "play_started", "stat_record_playing"),
        "playback_resumed": Transition(MODE_PLAYING, "play_resumed", "stat_record_playing"),
        "playback_paused": Transition(MODE_PAUSED, "play_paused", "stat_record_paused"),
        "playback_stopped": Transition(MODE_READY, "play_stopped", "stat_record_stopped"),
        "playback_done": Transition(MODE_READY, "play_done", "stat_record_recorded"),
        "playback_failed": Transition(MODE_ERROR, "play_error", None, error=True),
    }


def test_every_transition_key_has_an_english_translation() -> None:
    english = TRANSLATIONS["en"]

    for transition in TRANSITIONS.values():
        assert transition.mode in MODE_STYLES
        assert transition.status_key in english
        if transition.record_status_key is not None:
            assert transition.record_status_key in english


def test_window_title_includes_recording_title_when_given() -> None:
    assert window_title("Click For Me", "Ready", "Morning route") == "Click For Me - Morning route - Ready"
    assert window_title("Click For Me", "Ready", None) == "Click For Me - Ready"
    assert window_title("Click For Me", "Ready", "") == "Click For Me - Ready"
