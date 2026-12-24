"""Application logging: a rotating log file plus hooks for uncaught exceptions.

Call :func:`configure_logging` and :func:`install_exception_hooks` once, before
the UI starts. The log goes to ``<settings dir>/logs/clickforme.log`` (next to
the exe in portable mode, ``%APPDATA%\\ClickForMe\\logs`` otherwise). If that
folder cannot be written, the temp folder is tried next. A windowed PyInstaller
build has no stderr, so console output is added only when stderr exists.

For Tk, route callback errors here as well::

    root.report_callback_exception = lambda *exc: log_exception(*exc, context="Tk callback failed")
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
import tempfile
import threading
from pathlib import Path
from types import TracebackType

from . import settings

LOG_DIR_NAME = "logs"
LOG_FILENAME = "clickforme.log"
MAX_LOG_BYTES = 512 * 1024
BACKUP_COUNT = 3
HANDLER_PREFIX = "clickforme."
LOG_FORMAT = "%(asctime)s %(levelname)-8s [%(threadName)s] %(name)s: %(message)s"
CONSOLE_LEVEL = logging.WARNING

_HOOK_MARKER = "_clickforme_exception_hook"

logger = logging.getLogger(__name__)


def default_log_dir() -> Path:
    return settings.settings_dir() / LOG_DIR_NAME


def _fallback_log_dir() -> Path:
    return Path(tempfile.gettempdir()) / settings.APP_DIR_NAME / LOG_DIR_NAME


def _open_file_handler(directory: Path) -> logging.Handler:
    directory.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        directory / LOG_FILENAME,
        maxBytes=MAX_LOG_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.set_name(f"{HANDLER_PREFIX}file")
    return handler


def _remove_own_handlers(root: logging.Logger) -> None:
    for handler in list(root.handlers):
        if (handler.get_name() or "").startswith(HANDLER_PREFIX):
            root.removeHandler(handler)
            handler.close()


def configure_logging(level: int = logging.INFO, directory: Path | None = None) -> Path | None:
    """Set up file (and, when stderr exists, console) logging. Never raises.

    Returns the log file path, or ``None`` when no log file could be opened.
    Calling it again replaces the handlers it added before.
    """
    root = logging.getLogger()
    _remove_own_handlers(root)

    preferred = directory if directory is not None else default_log_dir()
    candidates = list(dict.fromkeys([preferred, _fallback_log_dir()]))
    failures: list[tuple[Path, OSError]] = []
    handlers: list[logging.Handler] = []
    log_file: Path | None = None
    for candidate in candidates:
        try:
            file_handler = _open_file_handler(candidate)
        except OSError as exc:
            failures.append((candidate, exc))
            continue
        handlers.append(file_handler)
        log_file = candidate / LOG_FILENAME
        break

    if sys.stderr is not None:
        console = logging.StreamHandler(sys.stderr)
        console.set_name(f"{HANDLER_PREFIX}console")
        console.setLevel(CONSOLE_LEVEL)
        handlers.append(console)
    if not handlers:
        # Nowhere to write: keep logging from falling back to the missing stderr.
        null = logging.NullHandler()
        null.set_name(f"{HANDLER_PREFIX}null")
        handlers.append(null)

    formatter = logging.Formatter(LOG_FORMAT)
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)
    root.setLevel(level)
    logging.captureWarnings(True)

    for path, exc in failures:
        logger.warning("Could not open a log file in %s (%s)", path, exc)
    return log_file


def log_exception(
    exc_type: type[BaseException],
    exc: BaseException | None,
    tb: TracebackType | None,
    *,
    context: str = "Unhandled exception",
) -> None:
    """Write an exception with its traceback to the application log."""
    logging.getLogger("clickforme").critical(context, exc_info=(exc_type, exc, tb))


def install_exception_hooks() -> None:
    """Log uncaught exceptions from the main thread and from other threads.

    The previous hooks still run afterwards. Safe to call more than once.
    """
    if not getattr(sys.excepthook, _HOOK_MARKER, False):
        previous = sys.excepthook

        def excepthook(exc_type, exc, tb) -> None:
            if not issubclass(exc_type, KeyboardInterrupt):
                log_exception(exc_type, exc, tb)
            previous(exc_type, exc, tb)

        setattr(excepthook, _HOOK_MARKER, True)
        sys.excepthook = excepthook

    if not getattr(threading.excepthook, _HOOK_MARKER, False):
        previous_thread_hook = threading.excepthook

        def thread_excepthook(args: threading.ExceptHookArgs) -> None:
            if not issubclass(args.exc_type, SystemExit):
                name = args.thread.name if args.thread is not None else "unknown"
                log_exception(
                    args.exc_type,
                    args.exc_value,
                    args.exc_traceback,
                    context=f"Unhandled exception in thread {name}",
                )
            previous_thread_hook(args)

        setattr(thread_excepthook, _HOOK_MARKER, True)
        threading.excepthook = thread_excepthook
