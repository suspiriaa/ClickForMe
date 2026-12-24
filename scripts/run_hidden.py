"""Run a command on a hidden Windows desktop.

GUI windows opened by the command (Tk test windows, the app itself) live on a
separate desktop, so they never appear on screen or steal keyboard focus.
Output is captured to a temporary file and printed when the command ends.

Usage:
    python scripts/run_hidden.py -- python -m pytest -q
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

GENERIC_ALL = 0x10000000
CREATE_NO_WINDOW = 0x08000000
INFINITE = 0xFFFFFFFF
WAIT_TIMEOUT = 0x00000102


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("lpReserved", wt.LPWSTR),
        ("lpDesktop", wt.LPWSTR),
        ("lpTitle", wt.LPWSTR),
        ("dwX", wt.DWORD),
        ("dwY", wt.DWORD),
        ("dwXSize", wt.DWORD),
        ("dwYSize", wt.DWORD),
        ("dwXCountChars", wt.DWORD),
        ("dwYCountChars", wt.DWORD),
        ("dwFillAttribute", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("wShowWindow", wt.WORD),
        ("cbReserved2", wt.WORD),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wt.HANDLE),
        ("hStdOutput", wt.HANDLE),
        ("hStdError", wt.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wt.HANDLE),
        ("hThread", wt.HANDLE),
        ("dwProcessId", wt.DWORD),
        ("dwThreadId", wt.DWORD),
    ]


def run_on_hidden_desktop(command: list[str], *, cwd: Path, timeout_s: float | None) -> int:
    """Run ``command`` on a fresh hidden desktop, print its output, return its exit code."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.CreateDesktopW.restype = wt.HANDLE
    user32.CreateDesktopW.argtypes = [
        wt.LPCWSTR, wt.LPCWSTR, ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.c_void_p,
    ]
    user32.CloseDesktop.argtypes = [wt.HANDLE]
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    kernel32.WaitForSingleObject.restype = wt.DWORD
    kernel32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]

    desktop_name = f"clickforme-hidden-{uuid.uuid4().hex[:8]}"
    desktop = user32.CreateDesktopW(desktop_name, None, None, 0, GENERIC_ALL, None)
    if not desktop:
        raise OSError(ctypes.get_last_error(), "CreateDesktopW failed")

    log_fd, log_name = tempfile.mkstemp(prefix="run-hidden-", suffix=".log")
    os.close(log_fd)
    log_path = Path(log_name)
    inner = subprocess.list2cmdline(command)
    cmdline = ctypes.create_unicode_buffer(f'cmd.exe /d /s /c "{inner} > "{log_path}" 2>&1"')

    startup = STARTUPINFOW()
    startup.cb = ctypes.sizeof(STARTUPINFOW)
    startup.lpDesktop = f"WinSta0\\{desktop_name}"
    process = PROCESS_INFORMATION()
    try:
        created = kernel32.CreateProcessW(
            None, cmdline, None, None, False, CREATE_NO_WINDOW, None, str(cwd),
            ctypes.byref(startup), ctypes.byref(process),
        )
        if not created:
            raise OSError(ctypes.get_last_error(), "CreateProcessW failed")
        wait_ms = INFINITE if timeout_s is None else int(timeout_s * 1000)
        if kernel32.WaitForSingleObject(process.hProcess, wait_ms) == WAIT_TIMEOUT:
            kernel32.TerminateProcess(process.hProcess, 124)
            kernel32.WaitForSingleObject(process.hProcess, INFINITE)
        exit_code = wt.DWORD()
        kernel32.GetExitCodeProcess(process.hProcess, ctypes.byref(exit_code))
        sys.stdout.write(log_path.read_text(encoding="utf-8", errors="replace"))
        return int(exit_code.value)
    finally:
        for handle in (process.hThread, process.hProcess):
            if handle:
                kernel32.CloseHandle(handle)
        user32.CloseDesktop(desktop)
        log_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--timeout", type=float, default=None, help="kill the command after this many seconds")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="command to run, after --")
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("give the command to run after --")
    if sys.platform != "win32":
        return subprocess.call(command)
    executable = shutil.which(command[0]) or command[0]
    command = [str(Path(executable).resolve()) if Path(executable).exists() else executable, *command[1:]]
    return run_on_hidden_desktop(command, cwd=Path.cwd(), timeout_s=args.timeout)


if __name__ == "__main__":
    sys.exit(main())
