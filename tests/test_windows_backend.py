from __future__ import annotations

import types

import pytest

from clickforme.input_backends import windows as windows_module
from clickforme.input_backends.windows import WindowsMouseBackend, _format_key_name


class FakeListener:
    instances: list["FakeListener"] = []

    def __init__(self, **callbacks) -> None:
        self.callbacks, self.running = callbacks, False
        FakeListener.instances.append(self)

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False


class FakeFallback:
    def __init__(self) -> None:
        self.started: list[tuple] = []
        self.stopped = 0

    def start(self, on_click, on_scroll=None, on_input=None) -> None:
        self.started.append((on_click, on_scroll, on_input))

    def stop(self) -> None:
        self.stopped += 1


@pytest.fixture
def backend(monkeypatch) -> WindowsMouseBackend:
    FakeListener.instances = []
    monkeypatch.setattr(windows_module, "keyboard", types.SimpleNamespace(Listener=FakeListener))
    instance = WindowsMouseBackend()
    instance.fallback_backend = FakeFallback()
    return instance


def test_mouse_input_is_delegated_to_the_pynput_backend(backend: WindowsMouseBackend) -> None:
    # Side buttons included: see test_generic_pynput.test_windows_side_buttons_map_to_x1_and_x2.
    def on_click(event) -> None: ...
    def on_scroll(event) -> None: ...
    def on_input(text) -> None: ...

    backend.start(on_click, on_scroll, on_input=on_input)

    assert backend.fallback_backend.started == [(on_click, on_scroll, on_input)]


def test_key_presses_are_reported_as_input(backend: WindowsMouseBackend) -> None:
    seen: list[str] = []
    backend.start(lambda event: None, on_input=seen.append)

    FakeListener.instances[0].callbacks["on_press"](types.SimpleNamespace(name="f6"))

    assert seen == ["key:f6"]
    assert FakeListener.instances[0].running is True


def test_no_keyboard_listener_without_an_input_callback(backend: WindowsMouseBackend) -> None:
    backend.start(lambda event: None)

    assert FakeListener.instances == []


def test_starting_twice_keeps_one_keyboard_listener(backend: WindowsMouseBackend) -> None:
    backend.start(lambda event: None, on_input=lambda text: None)
    backend.start(lambda event: None, on_input=lambda text: None)

    assert len(FakeListener.instances) == 1


def test_stop_releases_listeners_and_can_repeat(backend: WindowsMouseBackend) -> None:
    backend.start(lambda event: None, on_input=lambda text: None)

    backend.stop()
    backend.stop()

    assert FakeListener.instances[0].running is False
    assert backend.keyboard_listener is None
    assert backend.fallback_backend.stopped == 2


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (types.SimpleNamespace(name="shift"), "key:shift"),
        (types.SimpleNamespace(name=None, char="a"), "key:a"),
        ("<65>", "key:<65>"),
    ],
)
def test_format_key_name(key, expected: str) -> None:
    assert _format_key_name(key) == expected
