import sys
import types
from pathlib import Path

import pytest

from clickforme import main as main_module
from clickforme.models import MonitorInfo

REAL_APPLY_PATCH = main_module.macos_compat.apply_pynput_main_thread_patch
MONITORS = [MonitorInfo("DISPLAY1", "DISPLAY1 / Primary", 0, 0, 1920, 1080, True)]


@pytest.fixture(autouse=True)
def fake_monitors(monkeypatch) -> list[MonitorInfo]:
    monkeypatch.setattr(main_module.screen_utils, "list_monitors", lambda: MONITORS)
    return MONITORS


@pytest.fixture
def quiet_startup(monkeypatch, tmp_path: Path) -> list[str]:
    """Stub logging setup and the UI so main() can run in a test."""
    events: list[str] = []
    monkeypatch.setattr(main_module.app_logging, "configure_logging", lambda: events.append("logging") or tmp_path)
    monkeypatch.setattr(main_module.app_logging, "install_exception_hooks", lambda: events.append("hooks"))
    monkeypatch.setattr(main_module.screen_utils, "enable_dpi_awareness", lambda: events.append("dpi"))
    monkeypatch.setattr(
        main_module.macos_compat, "apply_pynput_main_thread_patch", lambda: events.append("pynput-patch")
    )
    monkeypatch.setattr(main_module.macos_compat, "is_pynput_patch_active", lambda: True)

    class FakeApp:
        def __init__(self) -> None:
            events.append("ui-created")

        def run(self) -> None:
            events.append("ui-run")

    fake_ui = types.ModuleType("clickforme.ui")
    fake_ui.ClickForMeApp = FakeApp
    monkeypatch.setitem(sys.modules, "clickforme.ui", fake_ui)
    return events


class FakeTray:
    start_result = True
    registered: bool | None = True
    quit_works = True
    stop_works = True

    def __init__(self, icon_path, labels, on_show, on_toggle_playback, on_quit, **kwargs) -> None:
        self.on_quit = on_quit
        self.running = False

    @property
    def is_running(self) -> bool:
        return self.running

    def start(self) -> bool:
        self.running = FakeTray.start_result
        return FakeTray.start_result

    def is_registered_with_shell(self):
        return FakeTray.registered

    def activate(self, key: str) -> bool:
        if FakeTray.quit_works:
            self.on_quit()
        return True

    def stop(self) -> bool:
        self.running = not FakeTray.stop_works
        return FakeTray.stop_works


@pytest.fixture
def fake_tray(monkeypatch):
    """A fake tray on Windows, the one platform where the self-test checks it."""
    FakeTray.start_result, FakeTray.registered = True, True
    FakeTray.quit_works, FakeTray.stop_works = True, True
    monkeypatch.setattr(main_module.tray, "TrayController", FakeTray)
    monkeypatch.setattr(sys, "platform", "win32")
    return FakeTray


def test_main_sets_up_logging_before_creating_the_ui(quiet_startup: list[str]) -> None:
    main_module.main([])

    assert quiet_startup == ["logging", "hooks", "dpi", "pynput-patch", "ui-created", "ui-run"]


def test_self_test_passes_and_skips_the_ui(quiet_startup: list[str], fake_tray) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 0
    assert "ui-created" not in quiet_startup


@pytest.mark.parametrize(
    "broken",
    ["start_result", "registered", "quit_works", "stop_works"],
)
def test_self_test_fails_when_tray_misbehaves(quiet_startup: list[str], fake_tray, broken: str) -> None:
    setattr(fake_tray, broken, False)

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 1


def test_self_test_accepts_unknown_shell_registration(quiet_startup: list[str], fake_tray) -> None:
    fake_tray.registered = None

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 0


def test_self_test_fails_when_ui_cannot_be_imported(quiet_startup: list[str], fake_tray, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "clickforme.ui", None)

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 1


@pytest.mark.parametrize("platform_name", ["darwin", "linux"])
def test_self_test_skips_tray_off_windows(quiet_startup: list[str], fake_tray, monkeypatch, platform_name: str) -> None:
    monkeypatch.setattr(sys, "platform", platform_name)
    fake_tray.start_result = False  # the tray is unsupported there

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 0


def test_self_test_still_requires_tray_on_windows(quiet_startup: list[str], fake_tray, monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    fake_tray.start_result = False

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 1


@pytest.mark.parametrize("broken", ["raises", "empty"])
def test_self_test_fails_when_monitors_cannot_be_listed(quiet_startup, fake_tray, monkeypatch, broken: str) -> None:
    def list_monitors():
        if broken == "raises":
            raise OSError("Can't connect to display")
        return []

    monkeypatch.setattr(main_module.screen_utils, "list_monitors", list_monitors)

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 1


def test_self_test_requires_the_pynput_workaround_on_macos(quiet_startup, fake_tray, monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(main_module.macos_compat, "is_pynput_patch_active", lambda: False)

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 1


@pytest.mark.parametrize("platform_name", ["win32", "linux"])
def test_self_test_ignores_the_pynput_workaround_elsewhere(
    quiet_startup, fake_tray, monkeypatch, platform_name: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform_name)
    monkeypatch.setattr(main_module.macos_compat, "is_pynput_patch_active", lambda: False)

    with pytest.raises(SystemExit) as exit_info:
        main_module.main([main_module.SELF_TEST_FLAG])

    assert exit_info.value.code == 0


def test_main_runs_the_real_pynput_workaround_as_a_no_op_off_macos(quiet_startup, monkeypatch) -> None:
    monkeypatch.setattr(main_module.macos_compat, "apply_pynput_main_thread_patch", REAL_APPLY_PATCH)
    monkeypatch.setattr(sys, "platform", "linux")

    main_module.main([])

    assert quiet_startup == ["logging", "hooks", "dpi", "ui-created", "ui-run"]
