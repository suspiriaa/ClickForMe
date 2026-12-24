"""Core data models shared across ClickForMe modules."""

from dataclasses import dataclass


@dataclass
class MonitorInfo:
    device: str
    label: str
    left: int
    top: int
    width: int
    height: int
    is_primary: bool


@dataclass
class RecordedAction:
    index: int
    recorded_x: int
    recorded_y: int
    click_button: str
    delay: float
    monitor_device: str
    monitor_label: str
    monitor_x_ratio: float
    monitor_y_ratio: float
    virtual_x_ratio: float
    virtual_y_ratio: float
    click_count: int = 1
    action_type: str = "mouse_click"
    key_name: str = ""
    scroll_dx: int = 0
    scroll_dy: int = 0


@dataclass(frozen=True)
class RecordingMetadata:
    """User-facing details stored with a recording (file format version 2).

    Timestamps are ISO-8601 in UTC with a ``Z`` suffix, for example
    ``"2026-12-24T10:15:30Z"``; an empty string means "not set".
    """

    title: str = ""
    notes: str = ""
    tags: tuple[str, ...] = ()
    created_at: str = ""
    updated_at: str = ""
