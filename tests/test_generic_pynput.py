import sys
import types

import pytest

from clickforme.input_backends import generic_pynput
from clickforme.input_backends.generic_pynput import PynputMouseBackend


class FakeListener:
    instances: list["FakeListener"] = []

    def __init__(self, on_click, on_scroll) -> None:
        self.on_click, self.on_scroll, self.running = on_click, on_scroll, False
        FakeListener.instances.append(self)

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False


class Recorded:
    def __init__(self) -> None:
        self.clicks, self.scrolls, self.inputs = [], [], []


@pytest.fixture
def started(monkeypatch):
    FakeListener.instances = []
    monkeypatch.setattr(generic_pynput, "mouse", types.SimpleNamespace(Listener=FakeListener))
    backend, recorded = PynputMouseBackend(), Recorded()
    backend.start(recorded.clicks.append, recorded.scrolls.append, on_input=recorded.inputs.append)
    return backend, recorded, FakeListener.instances[0]


def test_clicks_become_events_and_presses_are_shown_as_input(started) -> None:
    _backend, recorded, listener = started
    button = types.SimpleNamespace(name="left")

    listener.on_click(10, 20, button, True)
    listener.on_click(10, 20, button, False)

    assert [(e.x, e.y, e.button_name, e.pressed) for e in recorded.clicks] == [(10, 20, "left", True), (10, 20, "left", False)]
    assert recorded.inputs == [str(button)]


@pytest.mark.parametrize(("dy", "direction"), [(1, "up"), (-2, "down"), (0, "none")])
def test_scrolls_become_events_with_direction(started, dy: int, direction: str) -> None:
    _backend, recorded, listener = started

    listener.on_scroll(5, 6, 0, dy)

    assert [(e.dx, e.dy, e.raw_direction) for e in recorded.scrolls] == [(0, dy, f"scroll:{direction}")]
    assert recorded.inputs == [f"scroll:{direction}"]


def test_scrolls_are_dropped_without_a_scroll_callback(monkeypatch) -> None:
    FakeListener.instances = []
    monkeypatch.setattr(generic_pynput, "mouse", types.SimpleNamespace(Listener=FakeListener))
    inputs: list[str] = []
    PynputMouseBackend().start(lambda event: None, on_input=inputs.append)

    FakeListener.instances[0].on_scroll(0, 0, 0, 1)

    assert inputs == []


def test_start_twice_keeps_one_listener_and_stop_releases_it(started) -> None:
    backend, recorded, listener = started

    backend.start(recorded.clicks.append)
    backend.stop()
    backend.stop()

    assert len(FakeListener.instances) == 1
    assert listener.running is False
    assert backend.listener is None


@pytest.mark.skipif(sys.platform != "win32", reason="pynput's Windows buttons")
def test_windows_side_buttons_map_to_x1_and_x2(started) -> None:
    # pynput reports WM_XBUTTONDOWN/UP as Button.x1/x2; the recorder and player use "x1"/"x2".
    from pynput.mouse import Button

    _backend, recorded, listener = started

    listener.on_click(0, 0, Button.x1, True)
    listener.on_click(0, 0, Button.x2, True)

    assert [e.button_name for e in recorded.clicks] == ["x1", "x2"]
