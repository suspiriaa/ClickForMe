"""Pure mapping from app state to mode badge text, colors and window titles."""

from __future__ import annotations

from dataclasses import dataclass

from .ui_theme import STATUS_ERROR, STATUS_OK


@dataclass(frozen=True)
class ModeStyle:
    text_key: str
    background: str
    window_state_key: str


MODE_READY = "ready"
MODE_RECORDING = "recording"
MODE_PLAYING = "playing"
MODE_PAUSED = "paused"
MODE_ERROR = "error"

MODE_STYLES: dict[str, ModeStyle] = {
    MODE_READY: ModeStyle("mode_ready", "#254e68", "window_state_ready"),
    MODE_RECORDING: ModeStyle("mode_recording", "#8b6b1f", "window_state_recording"),
    MODE_PLAYING: ModeStyle("mode_playing", "#1d6e43", "window_state_playing"),
    MODE_PAUSED: ModeStyle("mode_paused", "#7a5c1b", "window_state_paused"),
    MODE_ERROR: ModeStyle("mode_error", "#8b2740", "window_state_error"),
}


@dataclass(frozen=True)
class Transition:
    """A visible state change: mode badge, status line text and record status card text."""

    mode: str
    status_key: str
    record_status_key: str | None
    error: bool = False


TRANSITIONS: dict[str, Transition] = {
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


def resolve_mode(*, paused: bool, playing: bool, recording: bool) -> str:
    """Pick the mode badge to show; a paused player wins over playing, playing over recording."""
    if paused:
        return MODE_PAUSED
    if playing:
        return MODE_PLAYING
    if recording:
        return MODE_RECORDING
    return MODE_READY


def status_color(error: bool) -> str:
    return STATUS_ERROR if error else STATUS_OK


def window_title(app_title: str, state_text: str, recording_title: str | None = None) -> str:
    if recording_title:
        return f"{app_title} - {recording_title} - {state_text}"
    return f"{app_title} - {state_text}"


def human_status_key(enabled: bool) -> str:
    return "stat_human_on" if enabled else "stat_human_off"


def playback_jitter(random_offset: float, human_like: bool) -> float:
    """Return the pixel jitter for playback: never negative, zero unless human-like is on."""
    return max(0.0, random_offset) if human_like else 0.0
