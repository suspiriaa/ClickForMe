import ctypes
import importlib
import sys

import pytest

PACKAGE = "clickforme.input_backends"


@pytest.fixture
def fresh_backends(monkeypatch):
    """Import clickforme.input_backends from scratch, restoring the originals after."""
    saved = {name: module for name, module in sys.modules.items() if name.startswith(PACKAGE)}
    for name in saved:
        monkeypatch.delitem(sys.modules, name)
    yield lambda: importlib.import_module(PACKAGE)
    for name in [name for name in sys.modules if name.startswith(PACKAGE)]:
        del sys.modules[name]
    sys.modules.update(saved)


@pytest.mark.parametrize(("system", "backend"), [("Darwin", "MacOSMouseBackend"), ("Linux", "LinuxMouseBackend")])
def test_package_imports_without_windows_ctypes(fresh_backends, monkeypatch, system: str, backend: str) -> None:
    # On macOS and Linux, ctypes has no WINFUNCTYPE and no windll. pynput loads its
    # own platform backend there, so import it first and simulate only our code.
    importlib.import_module("pynput.mouse")
    importlib.import_module("pynput.keyboard")
    monkeypatch.delattr(ctypes, "WINFUNCTYPE", raising=False)
    monkeypatch.delattr(ctypes, "windll", raising=False)
    monkeypatch.setattr("platform.system", lambda: system)

    package = fresh_backends()

    assert type(package.create_mouse_input_backend()).__name__ == backend
    assert f"{PACKAGE}.windows" not in sys.modules


@pytest.mark.skipif(sys.platform != "win32", reason="Windows backend needs Win32 ctypes")
def test_windows_backend_is_still_exported_on_windows(fresh_backends) -> None:
    package = fresh_backends()

    assert package.WindowsMouseBackend.backend_name == "windows-pynput"
    assert type(package.create_mouse_input_backend()).__name__ == "WindowsMouseBackend"


def test_unknown_attribute_raises_attribute_error(fresh_backends) -> None:
    package = fresh_backends()

    with pytest.raises(AttributeError):
        package.NoSuchBackend  # noqa: B018


@pytest.mark.parametrize(("module_name", "class_name"), [("macos", "MacOSMouseBackend"), ("linux", "LinuxMouseBackend")])
def test_macos_and_linux_backends_delegate_to_pynput(module_name: str, class_name: str) -> None:
    backend = getattr(importlib.import_module(f"{PACKAGE}.{module_name}"), class_name)()
    calls: list = []
    backend.fallback_backend = type(
        "FakeFallback",
        (),
        {"start": lambda self, *args, **kwargs: calls.append(("start", args, kwargs)), "stop": lambda self: calls.append(("stop",))},
    )()

    def on_click(event) -> None: ...
    def on_input(text) -> None: ...

    backend.start(on_click, None, on_input=on_input)
    backend.stop()

    assert calls == [("start", (on_click,), {"on_scroll": None, "on_input": on_input}), ("stop",)]
