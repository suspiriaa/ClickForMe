from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clickforme.models import MonitorInfo, RecordedAction
from clickforme.screen_utils import resolve_playback_target


def test_resolve_playback_target_prefers_matching_monitor() -> None:
    action = RecordedAction(
        index=1,
        recorded_x=0,
        recorded_y=0,
        click_button="left",
        delay=0.1,
        monitor_device="DISPLAY2",
        monitor_label="Display 2",
        monitor_x_ratio=0.25,
        monitor_y_ratio=0.5,
        virtual_x_ratio=0.8,
        virtual_y_ratio=0.8,
        click_count=1,
    )
    monitors = [
        MonitorInfo("DISPLAY1", "Display 1", 0, 0, 1920, 1080, True),
        MonitorInfo("DISPLAY2", "Display 2", 1920, 0, 2560, 1440, False),
    ]

    target = resolve_playback_target(action, monitors)
    assert target == (1920 + int(0.25 * 2560), int(0.5 * 1440))


def run() -> None:
    test_resolve_playback_target_prefers_matching_monitor()


if __name__ == "__main__":
    run()
