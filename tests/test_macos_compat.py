import contextlib
import importlib
import sys
import threading
import types

import pytest

from clickforme import macos_compat

LAYOUT = (40, b"layout-bytes")


class FakePynput:
    """Stand-ins for pynput's macOS modules, laid out like pynput 1.7/1.8."""

    def __init__(self, version=(1, 8, 1), context=LAYOUT) -> None:
        self.calls: list[str] = []

        @contextlib.contextmanager
        def keycode_context():
            self.calls.append(threading.current_thread().name)
            yield context

        self.original = keycode_context
        self.util = types.ModuleType(macos_compat.UTIL_MODULE)
        self.util.keycode_context = keycode_context
        self.keyboard = types.ModuleType(macos_compat.KEYBOARD_MODULE)
        self.keyboard.keycode_context = keycode_context  # pynput does "from ... import keycode_context"
        self.info = types.ModuleType(macos_compat.INFO_MODULE)
        self.info.__version__ = version

    def install(self, monkeypatch) -> None:
        monkeypatch.setitem(sys.modules, macos_compat.UTIL_MODULE, self.util)
        monkeypatch.setitem(sys.modules, macos_compat.KEYBOARD_MODULE, self.keyboard)
        monkeypatch.setitem(sys.modules, macos_compat.INFO_MODULE, self.info)


def enter(context_factory):
    with context_factory() as context:
        return context


def test_patch_reads_the_layout_once_and_both_modules_reuse_it() -> None:
    fake = FakePynput()

    result = macos_compat.patch_modules(fake.util, fake.keyboard, (1, 8, 1))

    assert result.applied
    assert fake.util.keycode_context is fake.keyboard.keycode_context
    assert fake.util.keycode_context is not fake.original
    assert len(fake.calls) == 1
    assert enter(fake.keyboard.keycode_context) == LAYOUT
    assert enter(fake.util.keycode_context) == LAYOUT
    assert len(fake.calls) == 1, "the saved layout must not query macOS again"


def test_listener_thread_gets_the_saved_layout_without_calling_macos() -> None:
    fake = FakePynput()
    macos_compat.patch_modules(fake.util, fake.keyboard, (1, 8, 1))
    seen: list[object] = []

    worker = threading.Thread(target=lambda: seen.append(enter(fake.keyboard.keycode_context)), name="listener")
    worker.start()
    worker.join(5)

    assert seen == [LAYOUT]
    assert fake.calls == [threading.current_thread().name]


@pytest.mark.parametrize("version", [(1, 7, 7), (1, 8, 0), (1, 8, 1)])
def test_patch_accepts_checked_pynput_series(version) -> None:
    fake = FakePynput(version=version)

    assert macos_compat.patch_modules(fake.util, fake.keyboard, version).applied


@pytest.mark.parametrize("version", [(1, 6, 8), (1, 9, 0), (2, 0), None])
def test_patch_leaves_unchecked_pynput_versions_alone(version) -> None:
    fake = FakePynput(version=version)

    result = macos_compat.patch_modules(fake.util, fake.keyboard, version)

    assert not result.applied
    assert "checked" in result.reason
    assert fake.keyboard.keycode_context is fake.original
    assert fake.calls == []


def test_patch_leaves_pynput_alone_when_the_keyboard_module_has_its_own_function() -> None:
    fake = FakePynput()
    fake.keyboard.keycode_context = contextlib.contextmanager(lambda: (yield LAYOUT))

    result = macos_compat.patch_modules(fake.util, fake.keyboard, (1, 8, 1))

    assert not result.applied
    assert fake.util.keycode_context is fake.original
    assert fake.calls == []


def test_patch_leaves_pynput_alone_when_the_function_is_missing() -> None:
    fake = FakePynput()
    del fake.util.keycode_context

    assert not macos_compat.patch_modules(fake.util, fake.keyboard, (1, 8, 1)).applied


def test_patch_is_idempotent() -> None:
    fake = FakePynput()
    macos_compat.patch_modules(fake.util, fake.keyboard, (1, 8, 1))
    patched = fake.keyboard.keycode_context

    result = macos_compat.patch_modules(fake.util, fake.keyboard, (1, 8, 1))

    assert result.applied
    assert fake.keyboard.keycode_context is patched
    assert len(fake.calls) == 1


def test_patch_reports_a_layout_query_that_fails() -> None:
    fake = FakePynput()

    @contextlib.contextmanager
    def broken():
        raise ValueError("no keyboard input source")
        yield

    fake.util.keycode_context = fake.keyboard.keycode_context = broken

    with pytest.raises(ValueError):
        macos_compat.patch_modules(fake.util, fake.keyboard, (1, 8, 1))
    assert fake.keyboard.keycode_context is broken


@pytest.mark.parametrize("platform_name", ["win32", "linux"])
def test_apply_does_nothing_off_macos(monkeypatch, platform_name: str) -> None:
    fake = FakePynput()
    fake.install(monkeypatch)
    monkeypatch.setattr(sys, "platform", platform_name)

    result = macos_compat.apply_pynput_main_thread_patch()

    assert not result.applied
    assert fake.keyboard.keycode_context is fake.original
    assert fake.calls == []


def test_apply_patches_pynput_on_macos(monkeypatch, caplog) -> None:
    fake = FakePynput()
    fake.install(monkeypatch)
    monkeypatch.setattr(sys, "platform", "darwin")

    with caplog.at_level("INFO", logger=macos_compat.__name__):
        result = macos_compat.apply_pynput_main_thread_patch()

    assert result.applied
    assert macos_compat.is_pynput_patch_active()
    assert "applied" in caplog.text


def test_apply_refuses_to_run_off_the_main_thread(monkeypatch) -> None:
    fake = FakePynput()
    fake.install(monkeypatch)
    monkeypatch.setattr(sys, "platform", "darwin")
    results = []

    worker = threading.Thread(target=lambda: results.append(macos_compat.apply_pynput_main_thread_patch()))
    worker.start()
    worker.join(5)

    assert not results[0].applied
    assert "main thread" in results[0].reason
    assert fake.calls == []


def test_apply_logs_and_continues_on_an_unexpected_pynput_version(monkeypatch, caplog) -> None:
    fake = FakePynput(version=(1, 9, 0))
    fake.install(monkeypatch)
    monkeypatch.setattr(sys, "platform", "darwin")

    with caplog.at_level("WARNING", logger=macos_compat.__name__):
        result = macos_compat.apply_pynput_main_thread_patch()

    assert not result.applied
    assert "NOT applied" in caplog.text
    assert "1.9.0" in caplog.text
    assert not macos_compat.is_pynput_patch_active()


def test_apply_logs_and_continues_when_pynput_cannot_be_imported(monkeypatch, caplog) -> None:
    FakePynput().install(monkeypatch)
    monkeypatch.setitem(sys.modules, macos_compat.UTIL_MODULE, None)  # importing it raises ImportError
    monkeypatch.setattr(sys, "platform", "darwin")

    with caplog.at_level("WARNING", logger=macos_compat.__name__):
        result = macos_compat.apply_pynput_main_thread_patch()

    assert not result.applied
    assert macos_compat.UTIL_MODULE in result.reason
    assert "NOT applied" in caplog.text


def test_apply_logs_and_continues_when_the_layout_query_fails(monkeypatch) -> None:
    fake = FakePynput()

    @contextlib.contextmanager
    def broken():
        raise ValueError("no keyboard input source")
        yield

    fake.util.keycode_context = fake.keyboard.keycode_context = broken
    fake.install(monkeypatch)
    monkeypatch.setattr(sys, "platform", "darwin")

    result = macos_compat.apply_pynput_main_thread_patch()

    assert not result.applied
    assert "ValueError" in result.reason


def test_apply_reports_an_unknown_pynput_version(monkeypatch) -> None:
    fake = FakePynput()
    fake.install(monkeypatch)
    del fake.info.__version__
    monkeypatch.setattr(sys, "platform", "darwin")

    result = macos_compat.apply_pynput_main_thread_patch()

    assert not result.applied
    assert "unknown" in result.reason


def test_patch_is_inactive_before_pynput_is_loaded(monkeypatch) -> None:
    monkeypatch.delitem(sys.modules, macos_compat.KEYBOARD_MODULE, raising=False)

    assert not macos_compat.is_pynput_patch_active()


@pytest.mark.skipif(sys.platform != "darwin", reason="pynput's macOS modules only import on macOS")
def test_real_pynput_matches_the_layout_the_patch_expects() -> None:
    util = importlib.import_module(macos_compat.UTIL_MODULE)
    keyboard = importlib.import_module(macos_compat.KEYBOARD_MODULE)
    version = tuple(importlib.import_module(macos_compat.INFO_MODULE).__version__)

    assert version[:2] in macos_compat.SUPPORTED_PYNPUT_SERIES
    assert keyboard.keycode_context is util.keycode_context
    with util.keycode_context() as context:  # the main thread is where the app reads it
        keyboard_type, _layout = context
    assert isinstance(keyboard_type, int)


@pytest.mark.skipif(sys.platform != "darwin", reason="pynput's macOS modules only import on macOS")
def test_real_listener_uses_the_saved_layout_after_the_patch(monkeypatch) -> None:
    util = importlib.import_module(macos_compat.UTIL_MODULE)
    keyboard = importlib.import_module(macos_compat.KEYBOARD_MODULE)
    # Setting each attribute to itself makes monkeypatch restore pynput after the test.
    monkeypatch.setattr(util, "keycode_context", util.keycode_context)
    monkeypatch.setattr(keyboard, "keycode_context", keyboard.keycode_context)

    result = macos_compat.apply_pynput_main_thread_patch()

    assert result.applied, result.reason
    assert macos_compat.is_pynput_patch_active()
    assert keyboard.Listener._run.__globals__["keycode_context"] is util.keycode_context
