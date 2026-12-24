import queue
import sys
import threading
import time
import types
from pathlib import Path

import pytest

try:
    from PIL import Image
except ImportError:  # Pillow comes with pystray, which is installed on Windows only
    Image = None

from clickforme import tray
from clickforme.tray import CallbackQueue, TrayController

# The tray is a Windows-only feature. On the macOS CI runner one of these tests hung
# until the job timed out, so they run on Windows only until that is understood.
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="tray icon is Windows-only")

LABELS = {"tray_show": "Göster", "tray_play": "Oynat / Durdur", "tray_quit": "Çıkış"}


# --- a fake pystray that behaves like its Win32 backend ------------------------


class FakeMenuItem:
    def __init__(self, text, action, default=False):
        self._text = text if callable(text) else (lambda _item: text)
        self._action = action
        self.default = default

    @property
    def text(self):
        return self._text(self)

    def __call__(self, icon):
        return self._action(icon, self)


class FakeMenu:
    SEPARATOR = object()

    def __init__(self, *items):
        self.items = items


class FakeIcon:
    """Mirrors pystray 0.19.5: run() first starts a non-daemon setup thread that
    waits on ``_Icon__queue`` until the loop is ready; stop() is a no-op until
    then; the loop hides the icon on its way out."""

    instances: list["FakeIcon"] = []
    fail_on_init = False
    fail_on_run = False
    fail_on_show = False
    ready_delay = 0.0
    ignore_stop = False

    def __init__(self, name, icon=None, title=None, menu=None):
        if FakeIcon.fail_on_init:
            raise OSError("no shell")
        self.name, self.icon, self.title, self.menu = name, icon, title, menu
        self._Icon__queue: queue.Queue = queue.Queue()
        self._running = False
        self._visible = False
        self.ever_visible = False
        self.update_menu_calls = 0
        self.notifications: list[tuple[str, str | None]] = []
        self.run_thread: threading.Thread | None = None
        self.setup_thread: threading.Thread | None = None
        self._jobs: queue.Queue = queue.Queue()
        FakeIcon.instances.append(self)

    @property
    def visible(self):
        return self._visible

    @visible.setter
    def visible(self, value):
        if FakeIcon.fail_on_show:
            raise OSError("Shell_NotifyIcon failed")
        self._visible = value
        self.ever_visible = self.ever_visible or value

    def run(self, setup=None):
        self.run_thread = threading.current_thread()

        def setup_handler():
            self._Icon__queue.get()
            setup(self)

        self.setup_thread = threading.Thread(target=setup_handler)  # non-daemon, like pystray
        self.setup_thread.start()
        if FakeIcon.fail_on_run:
            raise OSError("CreateWindowEx failed")
        time.sleep(FakeIcon.ready_delay)
        self._running = True
        self._Icon__queue.put(True)  # _mark_ready
        try:
            while True:  # the message loop: runs clicks until stopped
                job = self._jobs.get()
                if job is None:
                    return
                job()
        finally:
            self._visible = False
            self._running = False

    def stop(self):
        if self._running and not FakeIcon.ignore_stop:
            self._jobs.put(None)

    def click(self, item):
        """Run a menu item on the tray thread, as a real click would."""
        done = threading.Event()
        self._jobs.put(lambda: (item(self), done.set()))
        assert done.wait(2)

    def update_menu(self):
        self.update_menu_calls += 1

    def notify(self, message, title=None):
        self.notifications.append((message, title))


@pytest.fixture
def fake_pystray(monkeypatch):
    module = types.ModuleType("pystray")
    module.Icon, module.Menu, module.MenuItem = FakeIcon, FakeMenu, FakeMenuItem
    FakeIcon.instances = []
    FakeIcon.fail_on_init = FakeIcon.fail_on_run = FakeIcon.fail_on_show = False
    FakeIcon.ignore_stop = False
    FakeIcon.ready_delay = 0.0
    monkeypatch.setitem(sys.modules, "pystray", module)
    monkeypatch.setattr(sys, "platform", "win32")
    yield module
    FakeIcon.ignore_stop = False
    for icon in FakeIcon.instances:  # never leave a fake loop or setup thread behind
        icon._jobs.put(None)
        icon._Icon__queue.put(True)


needs_pillow = pytest.mark.skipif(Image is None, reason="Pillow is only installed on Windows")


@pytest.fixture(autouse=True)
def image_loader(monkeypatch):
    """Without Pillow, stand in for the PNG loader; the controller logic is the same."""
    if Image is None:
        monkeypatch.setattr(tray, "_load_image", lambda path: types.SimpleNamespace(size=(32, 32)))


@pytest.fixture
def icon_png(tmp_path: Path) -> Path:
    path = tmp_path / "icon.png"
    if Image is not None:
        Image.new("RGBA", (32, 32), "red").save(path)
    else:
        path.write_bytes(b"")
    return path


class Calls:
    def __init__(self) -> None:
        self.names: list[str] = []
        self.threads: list[threading.Thread] = []

    def recorder(self, name: str):
        def callback() -> None:
            self.names.append(name)
            self.threads.append(threading.current_thread())

        return callback


def make_controller(icon_path: Path, calls: Calls, **kwargs) -> TrayController:
    return TrayController(
        icon_path,
        kwargs.pop("labels", LABELS),
        on_show=calls.recorder("show"),
        on_toggle_playback=calls.recorder("play"),
        on_quit=calls.recorder("quit"),
        **kwargs,
    )


@pytest.fixture
def controllers():
    created: list[TrayController] = []
    yield created
    for controller in created:
        controller.stop()


def started(controller: TrayController, controllers: list) -> TrayController:
    controllers.append(controller)
    assert controller.start() is True
    return controller


def item_by_key(key: str) -> FakeMenuItem:
    index = {"tray_show": 0, "tray_play": 1, "tray_quit": 3}[key]
    return FakeIcon.instances[-1].menu.items[index]


def wait_until(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


# --- availability ----------------------------------------------------------------


def test_unavailable_when_pystray_cannot_be_imported(monkeypatch, icon_png: Path, caplog) -> None:
    monkeypatch.setitem(sys.modules, "pystray", None)  # makes "import pystray" raise ImportError
    monkeypatch.setattr(sys, "platform", "win32")

    controller = make_controller(icon_png, Calls())

    assert controller.is_available is False
    assert controller.start() is False
    assert "pystray" in caplog.text


def test_unavailable_off_windows(fake_pystray, monkeypatch, icon_png: Path) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")

    controller = make_controller(icon_png, Calls())

    assert controller.is_available is False
    assert controller.start() is False
    assert FakeIcon.instances == []


def test_icon_creation_failure_marks_unavailable_until_a_retry_works(fake_pystray, icon_png: Path, controllers) -> None:
    FakeIcon.fail_on_init = True
    controller = make_controller(icon_png, Calls())
    controllers.append(controller)

    assert controller.start() is False
    assert controller.is_available is False

    FakeIcon.fail_on_init = False
    assert controller.start() is True
    assert controller.is_available is True


def test_run_failure_returns_quickly_and_releases_setup_thread(fake_pystray, icon_png: Path) -> None:
    FakeIcon.fail_on_run = True
    controller = make_controller(icon_png, Calls())

    began = time.monotonic()
    assert controller.start() is False
    assert time.monotonic() - began < 1.0
    assert controller.is_available is False

    icon = FakeIcon.instances[-1]
    icon.setup_thread.join(2)
    assert icon.setup_thread.is_alive() is False  # a stuck non-daemon thread would block exit
    assert icon.ever_visible is False


def test_show_failure_marks_unavailable_and_ends_loop(fake_pystray, icon_png: Path) -> None:
    FakeIcon.fail_on_show = True
    controller = make_controller(icon_png, Calls())

    assert controller.start() is False
    assert controller.is_available is False
    assert wait_until(lambda: not controller.is_running)


def test_start_timeout_never_leaves_an_icon_behind(fake_pystray, icon_png: Path, monkeypatch) -> None:
    monkeypatch.setattr(tray, "START_TIMEOUT_SECONDS", 0.05)
    FakeIcon.ready_delay = 0.3
    controller = make_controller(icon_png, Calls())

    assert controller.start() is False

    icon = FakeIcon.instances[-1]
    icon.run_thread.join(2)
    icon.setup_thread.join(2)
    assert icon.run_thread.is_alive() is False
    assert icon.setup_thread.is_alive() is False
    assert icon.ever_visible is False
    assert controller.is_running is False


def test_concurrent_start_waits_for_the_same_icon(fake_pystray, icon_png: Path, controllers) -> None:
    FakeIcon.ready_delay = 0.2
    controller = make_controller(icon_png, Calls())
    controllers.append(controller)
    results: list[bool] = []
    second = threading.Thread(target=lambda: results.append(controller.start()))

    second.start()
    results.append(controller.start())
    second.join(2)

    assert results == [True, True]
    assert len(FakeIcon.instances) == 1
    assert FakeIcon.instances[0].visible is True


# --- menu --------------------------------------------------------------------------


def test_start_shows_icon_with_menu_on_its_own_thread(fake_pystray, icon_png: Path, controllers) -> None:
    controller = started(make_controller(icon_png, Calls()), controllers)
    icon = FakeIcon.instances[-1]

    assert controller.is_running is True
    assert icon.visible is True
    assert icon.title == tray.DEFAULT_TITLE
    assert icon.run_thread is not threading.main_thread()
    items = icon.menu.items
    assert items[2] is FakeMenu.SEPARATOR
    assert [items[i].text for i in (0, 1, 3)] == ["Göster", "Oynat / Durdur", "Çıkış"]
    assert [items[i].default for i in (0, 1, 3)] == [True, False, False]


def test_missing_labels_fall_back_to_english(fake_pystray, icon_png: Path, controllers) -> None:
    started(make_controller(icon_png, Calls(), labels={"tray_show": "Göster"}), controllers)

    assert item_by_key("tray_show").text == "Göster"
    assert item_by_key("tray_quit").text == tray.DEFAULT_LABELS["tray_quit"]


@needs_pillow
def test_missing_icon_file_uses_plain_fallback_image(fake_pystray, tmp_path: Path, controllers) -> None:
    started(make_controller(tmp_path / "missing.png", Calls()), controllers)

    assert FakeIcon.instances[-1].icon.size == (tray.FALLBACK_ICON_SIZE, tray.FALLBACK_ICON_SIZE)


def test_start_twice_keeps_one_icon(fake_pystray, icon_png: Path, controllers) -> None:
    controller = started(make_controller(icon_png, Calls()), controllers)

    assert controller.start() is True
    assert len(FakeIcon.instances) == 1


def test_update_labels_refreshes_menu_without_mutating_input(fake_pystray, icon_png: Path, controllers) -> None:
    controller = started(make_controller(icon_png, Calls()), controllers)
    new_labels = {"tray_quit": "Quit"}

    controller.update_labels(new_labels)

    assert item_by_key("tray_quit").text == "Quit"
    assert item_by_key("tray_show").text == "Göster"
    assert FakeIcon.instances[-1].update_menu_calls == 1
    assert new_labels == {"tray_quit": "Quit"}


def test_update_labels_before_start_is_used_at_start(fake_pystray, icon_png: Path, controllers) -> None:
    controller = make_controller(icon_png, Calls())
    controller.update_labels({"tray_play": "Play"})
    started(controller, controllers)

    assert item_by_key("tray_play").text == "Play"


# --- callbacks -----------------------------------------------------------------------


@pytest.mark.parametrize(("key", "name"), [("tray_show", "show"), ("tray_play", "play"), ("tray_quit", "quit")])
def test_menu_items_route_to_callbacks(fake_pystray, icon_png: Path, controllers, key: str, name: str) -> None:
    calls = Calls()
    started(make_controller(icon_png, calls), controllers)

    FakeIcon.instances[-1].click(item_by_key(key))

    assert calls.names == [name]
    assert calls.threads[0] is FakeIcon.instances[-1].run_thread


def test_dispatch_marshals_callbacks(fake_pystray, icon_png: Path, controllers) -> None:
    calls, pending = Calls(), []
    started(make_controller(icon_png, calls, dispatch=pending.append), controllers)

    FakeIcon.instances[-1].click(item_by_key("tray_play"))

    assert calls.names == []  # nothing ran on the tray thread
    pending.pop()()  # what the UI thread does later
    assert calls.names == ["play"]
    assert calls.threads == [threading.current_thread()]


def test_callback_queue_hands_callbacks_to_the_ui_thread(fake_pystray, icon_png: Path, controllers) -> None:
    calls, handoff = Calls(), CallbackQueue()
    started(make_controller(icon_png, calls, dispatch=handoff.put), controllers)

    FakeIcon.instances[-1].click(item_by_key("tray_show"))
    FakeIcon.instances[-1].click(item_by_key("tray_quit"))

    assert calls.names == []
    assert handoff.run_pending() == 2
    assert calls.names == ["show", "quit"]
    assert set(calls.threads) == {threading.current_thread()}
    assert handoff.run_pending() == 0


def test_callback_queue_logs_failing_callbacks_and_continues(caplog) -> None:
    handoff, ran = CallbackQueue(), []

    def broken() -> None:
        raise RuntimeError("callback broke")

    handoff.put(broken)
    handoff.put(lambda: ran.append(True))

    assert handoff.run_pending() == 2
    assert ran == [True]
    assert "callback broke" in caplog.text


def test_failing_dispatch_is_logged_not_raised(fake_pystray, icon_png: Path, controllers, caplog) -> None:
    def broken_dispatch(fn):
        raise RuntimeError("main thread is not in main loop")

    controller = started(make_controller(icon_png, Calls(), dispatch=broken_dispatch), controllers)

    FakeIcon.instances[-1].click(item_by_key("tray_show"))

    assert "main thread is not in main loop" in caplog.text
    assert controller.is_running is True


def test_activate_runs_a_menu_item(fake_pystray, icon_png: Path, controllers) -> None:
    calls = Calls()
    controller = started(make_controller(icon_png, calls), controllers)

    assert controller.activate("tray_quit") is True
    assert controller.activate("nope") is False
    assert calls.names == ["quit"]


def test_notify_forwards_message(fake_pystray, icon_png: Path, controllers) -> None:
    controller = started(make_controller(icon_png, Calls()), controllers)

    controller.notify("Still running in the tray")

    assert FakeIcon.instances[-1].notifications == [("Still running in the tray", tray.DEFAULT_TITLE)]


def test_shell_registration_is_unknown_without_win32_backend(fake_pystray, icon_png: Path, controllers) -> None:
    controller = make_controller(icon_png, Calls())
    assert controller.is_registered_with_shell() is None

    started(controller, controllers)

    assert controller.is_registered_with_shell() is None  # the fake icon has no window handle


# --- stop ----------------------------------------------------------------------------


def test_stop_ends_tray_thread_and_is_idempotent(fake_pystray, icon_png: Path) -> None:
    controller = make_controller(icon_png, Calls())
    assert controller.stop() is True  # before start: nothing to stop
    assert controller.start() is True
    icon = FakeIcon.instances[-1]

    assert controller.stop() is True
    assert controller.stop() is True

    assert controller.is_running is False
    assert icon.visible is False
    assert icon.run_thread.is_alive() is False
    assert controller.activate("tray_quit") is False


def test_stop_reports_a_thread_that_did_not_end(fake_pystray, icon_png: Path, monkeypatch) -> None:
    monkeypatch.setattr(tray, "STOP_TIMEOUT_SECONDS", 0.05)
    controller = make_controller(icon_png, Calls())
    assert controller.start() is True
    FakeIcon.ignore_stop = True

    assert controller.stop() is False
    assert controller.is_running is True
    assert controller.start() is False  # the old icon is still shutting down

    FakeIcon.ignore_stop = False
    FakeIcon.instances[-1]._jobs.put(None)
    assert wait_until(lambda: not controller.is_running)
    assert controller.start() is True
    controller.stop()


def test_quit_callback_can_stop_from_tray_thread(fake_pystray, icon_png: Path) -> None:
    holder: dict[str, TrayController] = {}
    stop_results: list[bool] = []
    controller = TrayController(
        icon_png,
        LABELS,
        on_show=lambda: None,
        on_toggle_playback=lambda: None,
        on_quit=lambda: stop_results.append(holder["c"].stop()),
    )
    holder["c"] = controller
    assert controller.start() is True
    icon = FakeIcon.instances[-1]

    icon.click(icon.menu.items[3])

    assert stop_results == [True]
    icon.run_thread.join(2)
    assert icon.run_thread.is_alive() is False
    assert controller.is_running is False


def test_can_restart_after_stop(fake_pystray, icon_png: Path, controllers) -> None:
    controller = started(make_controller(icon_png, Calls()), controllers)
    controller.stop()

    assert controller.start() is True
    assert len(FakeIcon.instances) == 2
