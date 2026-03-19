from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clickforme import recorder as recorder_module
from clickforme.models import MonitorInfo
from clickforme.recorder import Recorder


class FakeButton:
    def __init__(self, name: str) -> None:
        self.name = name


def test_recorder_merges_double_clicks() -> None:
    recorded = []
    original_get_monitor_for_point = recorder_module.get_monitor_for_point
    original_get_virtual_bounds = recorder_module.get_virtual_bounds

    try:
        recorder_module.get_monitor_for_point = lambda x, y, primary_suffix="Primary": MonitorInfo(
            "DISPLAY1", "Display 1", 0, 0, 1920, 1080, True
        )
        recorder_module.get_virtual_bounds = lambda: (0, 0, 1920, 1080)

        recorder = Recorder(recorded.append)
        recorder.recording = True
        recorder.last_action_time = time.perf_counter() - 1

        recorder._on_mouse_click(100, 100, FakeButton("left"), True)
        time.sleep(0.05)
        recorder._on_mouse_click(102, 101, FakeButton("left"), True)
        time.sleep(0.05)

        assert len(recorded) == 1
        assert recorded[0].click_button == "left"
        assert recorded[0].click_count == 2
    finally:
        recorder.stop()
        recorder_module.get_monitor_for_point = original_get_monitor_for_point
        recorder_module.get_virtual_bounds = original_get_virtual_bounds


def run() -> None:
    test_recorder_merges_double_clicks()


if __name__ == "__main__":
    run()
