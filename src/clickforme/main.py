"""Application entry point for packaged or source-based execution.

``ClickForMe.exe --self-test`` checks a build without user input: it imports
the UI modules, shows the tray icon, triggers its Quit item, and exits with 0
on success or 1 on failure. Details go to the log file.
"""

from __future__ import annotations

import importlib
import logging
import sys
import threading
from collections.abc import Sequence

from . import __version__, app_logging, resources, screen_utils, settings, tray

SELF_TEST_FLAG = "--self-test"

logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    log_file = app_logging.configure_logging()
    app_logging.install_exception_hooks()
    screen_utils.enable_dpi_awareness()  # before any window or input library starts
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
    """Return 0 when the UI imports and the tray icon starts, quits and stops."""
    failures: list[str] = []
    try:
        importlib.import_module("clickforme.ui")
    except Exception:
        logger.exception("Self-test: importing the UI failed")
        failures.append("ui-import")
    if not resources.APP_LOGO_PATH.is_file():
        logger.warning("Self-test: %s is missing", resources.APP_LOGO_PATH)

    failures.extend(_check_tray())
    if failures:
        logger.error("Self-test failed: %s", ", ".join(failures))
        return 1
    logger.info("Self-test passed")
    return 0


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
