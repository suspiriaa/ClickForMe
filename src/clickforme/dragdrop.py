"""Load recordings by dropping files onto the main window (Windows only).

Two parts:

- :func:`classify_dropped_paths` is pure. It decides what a drop means: load
  one recording, or show the ``drop_multiple``, ``drop_unsupported`` or
  ``drop_blocked`` message.
- :func:`install_file_drop` uses only the standard library (``ctypes``). It
  registers the Tk window with ``DragAcceptFiles`` and subclasses its window
  procedure to receive ``WM_DROPFILES``. Every other message is passed on to
  Tk's own procedure. It returns ``None`` instead of raising when drops are
  not available.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

RECORDING_SUFFIX = ".cfm.json"

WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4
_QUERY_FILE_COUNT = 0xFFFFFFFF


class DropOutcome(Enum):
    """What the UI should do with a drop."""

    LOAD = "load"
    MULTIPLE = "multiple"
    UNSUPPORTED = "unsupported"
    BLOCKED = "blocked"
    EMPTY = "empty"


_MESSAGE_KEYS = {
    DropOutcome.MULTIPLE: "drop_multiple",
    DropOutcome.UNSUPPORTED: "drop_unsupported",
    DropOutcome.BLOCKED: "drop_blocked",
}


@dataclass(frozen=True)
class DropDecision:
    """Result of :func:`classify_dropped_paths`."""

    outcome: DropOutcome
    path: Path | None = None

    @property
    def message_key(self) -> str | None:
        """Translation key of the message to show, or ``None`` when there is nothing to say."""
        return _MESSAGE_KEYS.get(self.outcome)


def is_recording_file_name(path: str | Path) -> bool:
    """Return True when the file name ends with ``.cfm.json`` (any letter case)."""
    return Path(path).name.lower().endswith(RECORDING_SUFFIX)


def classify_dropped_paths(paths: Sequence[str | Path], *, busy: bool = False) -> DropDecision:
    """Decide what a drop of ``paths`` should do.

    ``busy`` is True while recording or playback runs; any drop is then
    refused. Only the file name is checked here: a dropped folder whose
    name ends in ``.cfm.json`` is reported by the normal load error.
    """
    if not paths:
        return DropDecision(DropOutcome.EMPTY)
    if busy:
        return DropDecision(DropOutcome.BLOCKED)
    if len(paths) > 1:
        return DropDecision(DropOutcome.MULTIPLE)
    path = Path(paths[0])
    if not is_recording_file_name(path):
        return DropDecision(DropOutcome.UNSUPPORTED)
    return DropDecision(DropOutcome.LOAD, path)


@dataclass(frozen=True)
class _Win32Api:
    window_proc_type: Any
    set_window_long: Callable[..., Any]
    get_window_long: Callable[..., Any]
    call_window_proc: Callable[..., Any]
    drag_accept_files: Callable[..., Any]
    drag_query_file: Callable[..., Any]
    drag_finish: Callable[..., Any]


def _load_win32_api() -> _Win32Api:
    """Bind the user32/shell32 functions on private DLL handles (no global ctypes state is changed)."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    lresult = ctypes.c_ssize_t

    # 32-bit Windows has no *LongPtrW exports; the plain versions are the same there.
    set_window_long = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
    set_window_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    set_window_long.restype = ctypes.c_void_p
    get_window_long = getattr(user32, "GetWindowLongPtrW", None) or user32.GetWindowLongW
    get_window_long.argtypes = [wintypes.HWND, ctypes.c_int]
    get_window_long.restype = ctypes.c_void_p
    call_window_proc = user32.CallWindowProcW
    call_window_proc.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    call_window_proc.restype = lresult

    shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    shell32.DragAcceptFiles.restype = None
    shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    shell32.DragQueryFileW.restype = wintypes.UINT
    shell32.DragFinish.argtypes = [ctypes.c_void_p]
    shell32.DragFinish.restype = None

    return _Win32Api(
        window_proc_type=ctypes.WINFUNCTYPE(lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
        set_window_long=set_window_long,
        get_window_long=get_window_long,
        call_window_proc=call_window_proc,
        drag_accept_files=shell32.DragAcceptFiles,
        drag_query_file=shell32.DragQueryFileW,
        drag_finish=shell32.DragFinish,
    )


class FileDropHandle:
    """An installed file-drop hook. Keep it alive; call :meth:`uninstall` to remove it."""

    def __init__(self, api: _Win32Api, hwnd: int, original_proc: int, window_proc: object) -> None:
        self._api = api
        self._hwnd = hwnd
        self._original_proc = original_proc
        # ctypes frees the C callback when this object is collected, so it must
        # outlive the subclass. It is kept even after uninstall() in case a
        # message that is already being dispatched still reaches it.
        self._window_proc = window_proc
        self._installed = True

    @property
    def hwnd(self) -> int:
        """The window handle that receives the drops."""
        return self._hwnd

    @property
    def installed(self) -> bool:
        return self._installed

    def uninstall(self) -> None:
        """Stop accepting drops and restore Tk's window procedure. Safe to call twice."""
        if not self._installed:
            return
        self._installed = False
        try:
            self._api.drag_accept_files(self._hwnd, False)
            ctypes.set_last_error(0)
            previous = self._api.set_window_long(self._hwnd, GWLP_WNDPROC, self._original_proc)
        except OSError as exc:
            logger.warning("Could not remove the file-drop hook: %s", exc)
            return
        error_code = ctypes.get_last_error()
        if not previous and error_code:
            # Expected after the window was destroyed (ERROR_INVALID_WINDOW_HANDLE).
            logger.debug("Window %s was already gone when removing the file-drop hook (error %s).", self._hwnd, error_code)


def install_file_drop(root: tk.Misc, on_files: Callable[[list[Path]], None]) -> FileDropHandle | None:
    """Let the user drop files onto ``root``'s window.

    ``on_files`` receives the dropped paths on the Tk thread, through
    ``after(0, ...)``, so it may update widgets or show dialogs. Pass them to
    :func:`classify_dropped_paths`. Returns ``None``, and logs why, when not
    running on Windows or when the hook cannot be installed. Never raises for
    those cases.
    """
    if sys.platform != "win32":
        logger.info("File drop is only available on Windows; not enabled on %s.", sys.platform)
        return None
    try:
        api = _load_win32_api()
        window = root.winfo_toplevel()
        return _subclass_window(api, window, int(window.winfo_id()), on_files)
    except (OSError, AttributeError, ValueError, tk.TclError) as exc:
        logger.warning("Could not enable file drop: %s", exc)
        return None


def _subclass_window(
    api: _Win32Api, window: tk.Misc, hwnd: int, on_files: Callable[[list[Path]], None]
) -> FileDropHandle:
    state: dict[str, int] = {}

    def window_proc(hwnd_arg: int, message: int, wparam: int, lparam: int) -> int:
        if message == WM_DROPFILES:
            _handle_drop(api, window, wparam, on_files)
            return 0
        return api.call_window_proc(state["original"], hwnd_arg, message, wparam, lparam)

    callback = api.window_proc_type(window_proc)
    ctypes.set_last_error(0)
    original = api.set_window_long(hwnd, GWLP_WNDPROC, ctypes.cast(callback, ctypes.c_void_p))
    if not original:
        raise OSError(ctypes.get_last_error(), "SetWindowLongPtrW failed to install the file-drop hook")
    state["original"] = original
    api.drag_accept_files(hwnd, True)
    logger.debug("File drop enabled on window %s.", hwnd)
    return FileDropHandle(api, hwnd, original, callback)


def _handle_drop(api: _Win32Api, window: tk.Misc, hdrop: int, on_files: Callable[[list[Path]], None]) -> None:
    # This runs inside the Windows message loop: an exception escaping here
    # would only be printed by ctypes, so it is logged instead.
    try:
        paths = _query_dropped_paths(api, hdrop)
    except Exception:
        logger.exception("Could not read the dropped files.")
        return
    finally:
        api.drag_finish(hdrop)
    try:
        window.after(0, lambda: on_files(paths))
    except tk.TclError:
        logger.exception("Could not deliver dropped files to the window.")


def _query_dropped_paths(api: _Win32Api, hdrop: int) -> list[Path]:
    count = api.drag_query_file(hdrop, _QUERY_FILE_COUNT, None, 0)
    paths: list[Path] = []
    for index in range(count):
        length = api.drag_query_file(hdrop, index, None, 0)
        buffer = ctypes.create_unicode_buffer(length + 1)
        api.drag_query_file(hdrop, index, buffer, length + 1)
        paths.append(Path(buffer.value))
    return paths
