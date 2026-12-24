import io
import logging
import logging.handlers
import sys
import threading
from pathlib import Path

import pytest

from clickforme import app_logging


@pytest.fixture(autouse=True)
def isolated_logging(monkeypatch):
    """Restore the root logger and exception hooks after every test."""
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    saved_excepthook, saved_thread_hook = sys.excepthook, threading.excepthook
    yield
    for handler in list(root.handlers):
        if handler not in saved_handlers:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(saved_level)
    logging.captureWarnings(False)
    sys.excepthook, threading.excepthook = saved_excepthook, saved_thread_hook


def own_handlers() -> list[logging.Handler]:
    return [h for h in logging.getLogger().handlers if (h.get_name() or "").startswith(app_logging.HANDLER_PREFIX)]


def flush_all() -> None:
    for handler in own_handlers():
        handler.flush()


# --- configure_logging ---------------------------------------------------------


def test_configure_logging_writes_utf8_to_rotating_file(tmp_path: Path) -> None:
    log_file = app_logging.configure_logging(directory=tmp_path / "logs")

    logging.getLogger("clickforme.test").warning("Kayıt başladı ✓")
    flush_all()

    assert log_file == tmp_path / "logs" / app_logging.LOG_FILENAME
    assert "Kayıt başladı ✓" in log_file.read_text(encoding="utf-8")
    file_handlers = [h for h in own_handlers() if isinstance(h, logging.handlers.RotatingFileHandler)]
    assert len(file_handlers) == 1
    assert file_handlers[0].maxBytes == app_logging.MAX_LOG_BYTES
    assert file_handlers[0].backupCount == app_logging.BACKUP_COUNT


def test_configure_logging_defaults_to_settings_dir(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(app_logging.settings, "settings_dir", lambda: tmp_path)

    assert app_logging.default_log_dir() == tmp_path / "logs"
    assert app_logging.configure_logging() == tmp_path / "logs" / app_logging.LOG_FILENAME


def test_configure_logging_is_idempotent(tmp_path: Path) -> None:
    app_logging.configure_logging(directory=tmp_path)
    first = len(own_handlers())

    app_logging.configure_logging(directory=tmp_path)

    assert len(own_handlers()) == first


def test_stream_handler_only_when_stderr_exists(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "stderr", None)
    app_logging.configure_logging(directory=tmp_path)
    assert not [h for h in own_handlers() if type(h) is logging.StreamHandler]

    monkeypatch.setattr(sys, "stderr", io.StringIO())
    app_logging.configure_logging(directory=tmp_path)
    assert len([h for h in own_handlers() if type(h) is logging.StreamHandler]) == 1


def test_unwritable_dir_falls_back_to_temp_and_says_so(tmp_path: Path, monkeypatch) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(app_logging.tempfile, "gettempdir", lambda: str(tmp_path / "temp"))

    log_file = app_logging.configure_logging(directory=blocker / "logs")
    flush_all()

    assert log_file == tmp_path / "temp" / "ClickForMe" / "logs" / app_logging.LOG_FILENAME
    assert "not-a-dir" in log_file.read_text(encoding="utf-8")


def test_no_writable_location_returns_none_without_raising(tmp_path: Path, monkeypatch) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(app_logging.tempfile, "gettempdir", lambda: str(blocker))
    monkeypatch.setattr(sys, "stderr", None)

    assert app_logging.configure_logging(directory=blocker / "logs") is None
    # A NullHandler keeps logging from falling back to the missing stderr.
    assert any(isinstance(h, logging.NullHandler) for h in own_handlers())
    logging.getLogger("clickforme.test").error("still fine")


def test_no_writable_location_reports_on_stderr_when_available(tmp_path: Path, monkeypatch) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(app_logging.tempfile, "gettempdir", lambda: str(blocker))
    stderr = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stderr)

    assert app_logging.configure_logging(directory=blocker / "logs") is None
    assert "could not open a log file" in stderr.getvalue().lower()


# --- exception logging -----------------------------------------------------------


def raise_and_capture() -> tuple:
    try:
        raise ValueError("boom")
    except ValueError:
        return sys.exc_info()


def test_log_exception_writes_traceback(tmp_path: Path) -> None:
    log_file = app_logging.configure_logging(directory=tmp_path)

    app_logging.log_exception(*raise_and_capture(), context="Tk callback failed")
    flush_all()

    text = log_file.read_text(encoding="utf-8")
    assert "Tk callback failed" in text
    assert "ValueError: boom" in text
    assert "Traceback" in text


def test_excepthook_logs_and_chains_to_previous_hook(tmp_path: Path, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: calls.append(args))
    log_file = app_logging.configure_logging(directory=tmp_path)

    app_logging.install_exception_hooks()
    sys.excepthook(*raise_and_capture())
    flush_all()

    assert "ValueError: boom" in log_file.read_text(encoding="utf-8")
    assert len(calls) == 1


def test_excepthook_does_not_log_keyboard_interrupt(tmp_path: Path, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: calls.append(args))
    log_file = app_logging.configure_logging(directory=tmp_path)

    app_logging.install_exception_hooks()
    sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
    flush_all()

    assert "KeyboardInterrupt" not in log_file.read_text(encoding="utf-8")
    assert len(calls) == 1


def test_install_exception_hooks_is_idempotent(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: calls.append(args))

    app_logging.install_exception_hooks()
    app_logging.install_exception_hooks()
    sys.excepthook(*raise_and_capture())

    assert len(calls) == 1


def test_thread_exceptions_are_logged(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(threading, "excepthook", lambda args: None)
    log_file = app_logging.configure_logging(directory=tmp_path)
    app_logging.install_exception_hooks()

    def worker() -> None:
        raise RuntimeError("worker died")

    thread = threading.Thread(target=worker, name="cfm-worker")
    thread.start()
    thread.join()
    flush_all()

    text = log_file.read_text(encoding="utf-8")
    assert "RuntimeError: worker died" in text
    assert "cfm-worker" in text


# --- review follow-ups ---------------------------------------------------------


def write_lines(count: int) -> list[str]:
    lines = [f"line-{index:04d}-" + "x" * 40 for index in range(count)]
    log = logging.getLogger("clickforme.test")
    for line in lines:
        log.warning(line)
    flush_all()
    return lines


def logged_text(log_file: Path) -> str:
    return "".join(path.read_text(encoding="utf-8") for path in sorted(log_file.parent.glob(log_file.name + "*")))


def test_failed_rotation_keeps_appending(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(app_logging, "MAX_LOG_BYTES", 500)
    log_file = app_logging.configure_logging(directory=tmp_path)
    (file_handler,) = [h for h in own_handlers() if isinstance(h, logging.handlers.RotatingFileHandler)]

    def locked_rotate(source, dest):
        raise PermissionError(32, "The process cannot access the file")

    monkeypatch.setattr(file_handler, "rotate", locked_rotate)

    lines = write_lines(40)

    text = log_file.read_text(encoding="utf-8")
    assert all(line in text for line in lines)


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows blocks renaming an open file")
def test_log_survives_another_handle_on_the_file(tmp_path: Path, monkeypatch) -> None:
    # On Windows a second open handle (e.g. a second ClickForMe) blocks the rename.
    monkeypatch.setattr(app_logging, "MAX_LOG_BYTES", 500)
    log_file = app_logging.configure_logging(directory=tmp_path)
    with open(log_file, "a", encoding="utf-8"):
        lines = write_lines(40)

    text = logged_text(log_file)
    assert all(line in text for line in lines)


def test_unresolvable_log_locations_do_not_raise(monkeypatch) -> None:
    def no_home():
        raise RuntimeError("Could not determine home directory.")

    def no_temp():
        raise FileNotFoundError("No usable temporary directory found")

    monkeypatch.setattr(app_logging.settings, "settings_dir", no_home)
    monkeypatch.setattr(app_logging.tempfile, "gettempdir", no_temp)
    monkeypatch.setattr(sys, "stderr", None)

    assert app_logging.configure_logging() is None


def test_hooks_still_chain_when_logging_breaks(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: calls.append("main"))
    monkeypatch.setattr(threading, "excepthook", lambda args: calls.append("thread"))

    def broken_log(*args, **kwargs):
        raise RuntimeError("formatter broke")

    monkeypatch.setattr(app_logging, "log_exception", broken_log)
    app_logging.install_exception_hooks()

    sys.excepthook(*raise_and_capture())
    exc_type, exc, tb = raise_and_capture()
    threading.excepthook(threading.ExceptHookArgs([exc_type, exc, tb, threading.current_thread()]))

    assert calls == ["main", "thread"]

