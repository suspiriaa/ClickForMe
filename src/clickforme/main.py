"""Application entry point for packaged or source-based execution.

``ClickForMe --self-test`` checks a build without user input: it imports the
UI modules, lists the monitors, on macOS checks the pynput keyboard workaround
(see ``macos_compat``), and on Windows shows the tray icon and triggers its Quit
item. It exits with 0 on success or 1 on failure; details go to the log.
"""

from __future__ import annotations

import importlib
import logging
import sys
import threading
from collections.abc import Sequence

from . import __version__, app_logging, macos_compat, resources, screen_utils, settings, tray

SELF_TEST_FLAG = "--self-test"

logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    log_file = app_logging.configure_logging()
    app_logging.install_exception_hooks()
    screen_utils.enable_dpi_awareness()  # before any window or input library starts
    macos_compat.apply_pynput_main_thread_patch()  # main thread, before any keyboard listener
    logger.info(
        "Starting ClickForMe %s (frozen=%s, portable=%s, log=%s)",
        __version__,
        resources.is_frozen(),
        settings.is_portable_mode(),
        log_file,
    )
    if SELF_TEST_FLAG in args:
        raise SystemExit(run_self_test())

    # Imported here, after logging is set up, so import errors in a build get logged.
    from .ui import ClickForMeApp

    ClickForMeApp().run()


def run_self_test() -> int:
    """Return 0 when the UI imports, monitors are found, and the platform checks pass."""
    failures: list[str] = []
    try:
        importlib.import_module("clickforme.ui")
    except Exception:
        logger.exception("Self-test: importing the UI failed")
        failures.append("ui-import")
    if not resources.APP_LOGO_PATH.is_file():
        logger.warning("Self-test: %s is missing", resources.APP_LOGO_PATH)

    failures.extend(_check_monitors())
    failures.extend(_check_macos_keyboard())
    failures.extend(_check_tray())
    if failures:
        logger.error("Self-test failed: %s", ", ".join(failures))
        return 1
    logger.info("Self-test passed")
    return 0


def _check_monitors() -> list[str]:
    try:
        monitors = screen_utils.list_monitors()
    except Exception:
        logger.exception("Self-test: listing monitors failed")
        return ["monitors"]
    logger.info(
        "Self-test: monitors: %s",
        "; ".join(f"{m.label} {m.width}x{m.height} at {m.left},{m.top}" for m in monitors) or "none",
    )
    return [] if monitors else ["monitors"]


def _check_macos_keyboard() -> list[str]:
    if sys.platform != "darwin":
        return []
    active = macos_compat.is_pynput_patch_active()
    logger.info("Self-test: pynput keyboard layout read on the main thread: %s", active)
    return [] if active else ["pynput-main-thread"]


def _check_tray() -> list[str]:
    if sys.platform != "win32":
        logger.info("Self-test: tray skipped (only supported on Windows)")
        return []
    quit_requested = threading.Event()
    controller = tray.TrayController(
        resources.APP_LOGO_PATH,
        tray.DEFAULT_LABELS,
        on_show=lambda: None,
        on_toggle_playback=lambda: None,
        on_quit=quit_requested.set,
    )
    if not controller.start():
        return ["tray-start"]

    failures: list[str] = []
    registered = controller.is_registered_with_shell()
    logger.info("Self-test: tray icon registered with the shell: %s", registered)
    if registered is False:
        failures.append("tray-shell")
    controller.activate(tray.MENU_QUIT)
    if not quit_requested.is_set():
        failures.append("tray-quit")
    if not controller.stop() or controller.is_running:
        failures.append("tray-stop")
    return failures


if __name__ == "__main__":
    main()
