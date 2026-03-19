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
