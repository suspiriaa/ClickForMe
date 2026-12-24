from __future__ import annotations

import ctypes
import dataclasses
import logging
import struct
import sys
import tkinter as tk
from pathlib import Path

import pytest

from clickforme import dragdrop
from clickforme.dragdrop import (
    GWLP_WNDPROC,
    WM_DROPFILES,
    DropDecision,
    DropOutcome,
    classify_dropped_paths,
    install_file_drop,
    is_recording_file_name,
)
from clickforme.locales import LOCALE_CATALOGS

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="file drop uses the Win32 API")

GWL_EXSTYLE = -20
WS_EX_ACCEPTFILES = 0x10


# --- classify_dropped_paths -------------------------------------------------


def test_single_recording_file_is_loaded() -> None:
    decision = classify_dropped_paths([r"C:\recordings\daily.cfm.json"])
    assert decision == DropDecision(DropOutcome.LOAD, Path(r"C:\recordings\daily.cfm.json"))
    assert decision.message_key is None


@pytest.mark.parametrize("name", ["DAILY.CFM.JSON", "kayıt ü.Cfm.Json", "日本語.cfm.json"])
def test_recording_suffix_ignores_letter_case_and_unicode_names(name: str) -> None:
    assert classify_dropped_paths([Path(name)]).outcome is DropOutcome.LOAD


@pytest.mark.parametrize("name", ["notes.json", "daily.cfm", "daily.cfm.json.bak", "folder", "cfm.json"])
def test_other_files_are_unsupported(name: str) -> None:
    decision = classify_dropped_paths([name])
    assert decision == DropDecision(DropOutcome.UNSUPPORTED)
    assert decision.message_key == "drop_unsupported"


def test_more_than_one_file_is_refused_even_if_all_are_recordings() -> None:
    decision = classify_dropped_paths(["a.cfm.json", "b.cfm.json"])
    assert decision == DropDecision(DropOutcome.MULTIPLE)
    assert decision.message_key == "drop_multiple"


def test_any_drop_is_blocked_while_busy() -> None:
    for paths in (["a.cfm.json"], ["a.txt"], ["a.cfm.json", "b.cfm.json"]):
        decision = classify_dropped_paths(paths, busy=True)
        assert decision == DropDecision(DropOutcome.BLOCKED)
        assert decision.message_key == "drop_blocked"


def test_empty_drop_does_nothing() -> None:
    for busy in (False, True):
        decision = classify_dropped_paths([], busy=busy)
        assert decision.outcome is DropOutcome.EMPTY
        assert decision.message_key is None


def test_message_keys_exist_in_every_locale() -> None:
    keys = {classify_dropped_paths(paths, busy=busy).message_key for paths, busy in [
        (["a", "b"], False), (["a.txt"], False), (["a.cfm.json"], True)
    ]}
    assert keys == {"drop_multiple", "drop_unsupported", "drop_blocked"}
    for catalog in LOCALE_CATALOGS.values():
        assert keys <= set(catalog)


def test_is_recording_file_name() -> None:
    assert is_recording_file_name("x.cfm.json")
    assert not is_recording_file_name("x.json")


# --- install_file_drop without a usable Win32 API ----------------------------


def test_install_returns_none_off_windows(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(dragdrop.sys, "platform", "linux")
    caplog.set_level(logging.INFO, logger="clickforme.dragdrop")
    assert install_file_drop(object(), lambda _paths: None) is None
    assert "only available on Windows" in caplog.text


def test_install_returns_none_when_the_api_cannot_load(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken_api() -> None:
        raise OSError("user32 is not available")

    monkeypatch.setattr(dragdrop.sys, "platform", "win32")
    monkeypatch.setattr(dragdrop, "_load_win32_api", broken_api)
    caplog.set_level(logging.WARNING, logger="clickforme.dragdrop")
    assert install_file_drop(object(), lambda _paths: None) is None
    assert "Could not enable file drop: user32 is not available" in caplog.text


# --- real Win32 hook on a Tk window --------------------------------------------


@pytest.fixture
def tk_root(capsys):
    # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
    try:
        with capsys.disabled():
            root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    root.withdraw()
    yield root
    try:
        root.destroy()
    except tk.TclError:
        pass


def _send_simulated_drop(hwnd: int, paths: list[str]) -> None:
    """Send WM_DROPFILES with an HDROP built the way Explorer builds it (a DROPFILES block)."""
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = ctypes.c_ssize_t

    header = struct.pack("<IiiII", 20, 0, 0, 0, 1)  # pFiles, pt.x, pt.y, fNC, fWide
    payload = header + ("\0".join(paths) + "\0\0").encode("utf-16-le")
    hglobal = kernel32.GlobalAlloc(0x0042, len(payload))  # GHND: movable, zeroed
    assert hglobal, ctypes.get_last_error()
    pointer = kernel32.GlobalLock(hglobal)
    ctypes.memmove(pointer, payload, len(payload))
    kernel32.GlobalUnlock(hglobal)
    # The hook calls DragFinish, which frees hglobal.
    user32.SendMessageW(hwnd, WM_DROPFILES, hglobal, 0)


@windows_only
def test_simulated_drop_reaches_the_callback_on_the_tk_thread(tk_root: tk.Tk, tmp_path: Path) -> None:
    received: list[list[Path]] = []
    handle = install_file_drop(tk_root, received.append)
    assert handle is not None
    dropped = [str(tmp_path / "kayıt ü.cfm.json"), str(tmp_path / "日本語.cfm.json")]
    try:
        _send_simulated_drop(handle.hwnd, dropped)
        assert received == []  # delivered through after(0), not inside the window procedure
        tk_root.update()
        assert received == [[Path(path) for path in dropped]]
    finally:
        handle.uninstall()


@windows_only
def test_install_hooks_the_window_and_uninstall_restores_it(tk_root: tk.Tk) -> None:
    api = dragdrop._load_win32_api()
    hwnd = tk_root.winfo_id()
    original_proc = api.get_window_long(hwnd, GWLP_WNDPROC)

    child = tk.Frame(tk_root)
    handle = install_file_drop(child, lambda _paths: None)
    assert handle is not None
    assert handle.hwnd == hwnd  # a child widget installs on its toplevel
    assert api.get_window_long(hwnd, GWLP_WNDPROC) != original_proc
    assert api.get_window_long(hwnd, GWL_EXSTYLE) & WS_EX_ACCEPTFILES

    tk_root.title("still handled by Tk")
    tk_root.geometry("320x200")
    tk_root.update()
    assert tk_root.title() == "still handled by Tk"

    handle.uninstall()
    assert not handle.installed
    assert api.get_window_long(hwnd, GWLP_WNDPROC) == original_proc
    assert not api.get_window_long(hwnd, GWL_EXSTYLE) & WS_EX_ACCEPTFILES
    handle.uninstall()  # a second call is a no-op


@windows_only
def test_uninstall_after_the_window_is_destroyed_does_not_raise(tk_root: tk.Tk) -> None:
    handle = install_file_drop(tk_root, lambda _paths: None)
    assert handle is not None
    tk_root.destroy()
    handle.uninstall()
    assert not handle.installed


@windows_only
def test_hook_install_failure_returns_none(
    tk_root: tk.Tk, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    real_api = dragdrop._load_win32_api()
    failing_api = dataclasses.replace(real_api, set_window_long=lambda *_args: None)
    monkeypatch.setattr(dragdrop, "_load_win32_api", lambda: failing_api)
    caplog.set_level(logging.WARNING, logger="clickforme.dragdrop")

    assert install_file_drop(tk_root, lambda _paths: None) is None
    assert "Could not enable file drop" in caplog.text


@windows_only
def test_unreadable_drop_is_logged_and_still_released(
    tk_root: tk.Tk, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    real_api = dragdrop._load_win32_api()
    finished: list[int] = []

    def broken_query(*_args: object) -> int:
        raise OSError("DragQueryFileW failed")

    def recording_finish(hdrop: int) -> None:
        finished.append(hdrop)
        real_api.drag_finish(hdrop)

    patched_api = dataclasses.replace(real_api, drag_query_file=broken_query, drag_finish=recording_finish)
    monkeypatch.setattr(dragdrop, "_load_win32_api", lambda: patched_api)
    caplog.set_level(logging.ERROR, logger="clickforme.dragdrop")
    received: list[list[Path]] = []
    handle = install_file_drop(tk_root, received.append)
    assert handle is not None
    try:
        _send_simulated_drop(handle.hwnd, ["a.cfm.json"])
        tk_root.update()
    finally:
        handle.uninstall()

    assert len(finished) == 1
    assert received == []
    assert "Could not read the dropped files" in caplog.text
