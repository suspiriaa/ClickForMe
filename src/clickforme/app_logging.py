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
import time
from collections.abc import Callable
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
ROLLOVER_RETRY_SECONDS = 60.0

_HOOK_MARKER = "_clickforme_exception_hook"

logger = logging.getLogger(__name__)


def default_log_dir() -> Path:
    return settings.settings_dir() / LOG_DIR_NAME


def _fallback_log_dir() -> Path:
    return Path(tempfile.gettempdir()) / settings.APP_DIR_NAME / LOG_DIR_NAME


class _SafeRotatingFileHandler(logging.handlers.RotatingFileHandler):
    """A rotating handler that keeps appending when rotation fails.

    On Windows, renaming the log fails while another process has it open (a
    second ClickForMe, say). The stock handler then drops every later record,
    silently when there is no stderr. This one keeps writing to the current
    file and retries rotation after ``ROLLOVER_RETRY_SECONDS``.
    """

    _retry_after = 0.0

    def shouldRollover(self, record: logging.LogRecord) -> bool:
        if time.monotonic() < self._retry_after:
            return False
        return bool(super().shouldRollover(record))

    def doRollover(self) -> None:
        try:
            super().doRollover()
        except OSError:
            self._retry_after = time.monotonic() + ROLLOVER_RETRY_SECONDS
            if self.stream is None:
                self.stream = self._open()


def _open_file_handler(directory: Path) -> logging.Handler:
    directory.mkdir(parents=True, exist_ok=True)
    handler = _SafeRotatingFileHandler(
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

    preferred: Callable[[], Path] = default_log_dir if directory is None else (lambda: directory)
    file_handler, log_file, problems = _open_first_writable([preferred, _fallback_log_dir])
    handlers: list[logging.Handler] = [file_handler] if file_handler is not None else []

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

    for problem in problems:
        logger.warning("Could not open a log file: %s", problem)
    return log_file


def _open_first_writable(
    resolvers: list[Callable[[], Path]],
) -> tuple[logging.Handler | None, Path | None, list[str]]:
    """Open a log file in the first folder that works; collect why others failed."""
    problems: list[str] = []
    tried: set[Path] = set()
    for resolve in resolvers:
        try:
            candidate = resolve()  # may fail too: no home folder, no temp folder
        except Exception as exc:
            problems.append(f"no folder available ({exc})")
            continue
        if candidate in tried:
            continue
        tried.add(candidate)
        try:
            return _open_file_handler(candidate), candidate / LOG_FILENAME, problems
        except OSError as exc:
            problems.append(f"{candidate} ({exc})")
    return None, None, problems


def log_exception(
    exc_type: type[BaseException],
    exc: BaseException | None,
    tb: TracebackType | None,
    *,
    context: str = "Unhandled exception",
) -> None:
    """Write an exception with its traceback to the application log."""
    logging.getLogger("clickforme").critical(context, exc_info=(exc_type, exc, tb))


def _log_safely(exc_type, exc, tb, context: str) -> None:
    try:
        log_exception(exc_type, exc, tb, context=context)
    except Exception:  # never let a logging failure stop the previous hook from reporting
        pass


def install_exception_hooks() -> None:
    """Log uncaught exceptions from the main thread and from other threads.

    The previous hooks still run afterwards. Safe to call more than once.
    """
    if not getattr(sys.excepthook, _HOOK_MARKER, False):
        previous = sys.excepthook

        def excepthook(exc_type, exc, tb) -> None:
            if not issubclass(exc_type, KeyboardInterrupt):
                _log_safely(exc_type, exc, tb, "Unhandled exception")
            previous(exc_type, exc, tb)

        setattr(excepthook, _HOOK_MARKER, True)
        sys.excepthook = excepthook

    if not getattr(threading.excepthook, _HOOK_MARKER, False):
        previous_thread_hook = threading.excepthook

        def thread_excepthook(args: threading.ExceptHookArgs) -> None:
            if not issubclass(args.exc_type, SystemExit):
                name = args.thread.name if args.thread is not None else "unknown"
                _log_safely(args.exc_type, args.exc_value, args.exc_traceback, f"Unhandled exception in thread {name}")
            previous_thread_hook(args)

        setattr(thread_excepthook, _HOOK_MARKER, True)
        threading.excepthook = thread_excepthook
