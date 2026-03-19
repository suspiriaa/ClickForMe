from __future__ import annotations

import ctypes
import threading
from collections.abc import Callable
from ctypes import wintypes

from pynput import keyboard

from .base import MouseClickEvent, MouseScrollEvent
from .generic_pynput import PynputMouseBackend

WH_MOUSE_LL = 14
WM_QUIT = 0x0012
WM_XBUTTONDOWN = 0x020B
WM_XBUTTONUP = 0x020C
HC_ACTION = 0
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


LowLevelMouseProc = ctypes.WINFUNCTYPE(
    wintypes.LPARAM,
    ctypes.c_int,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


class WindowsMouseBackend:
    backend_name = "windows-ll-hook"

    def __init__(self) -> None:
        self.fallback_backend = PynputMouseBackend()
        self.keyboard_listener: keyboard.Listener | None = None
        self.hook_thread: threading.Thread | None = None
        self.hook_thread_id: int | None = None
        self.hook_handle = None
        self.hook_callback = None
        self.stop_event = threading.Event()

    def start(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_scroll: Callable[[MouseScrollEvent], None] | None = None,
        on_input: Callable[[str], None] | None = None,
    ) -> None:
        self.fallback_backend.start(on_click, on_scroll=on_scroll, on_input=on_input)
        if on_input is not None and self.keyboard_listener is None:
            self.keyboard_listener = keyboard.Listener(on_press=lambda key: on_input(_format_key_name(key)))
            self.keyboard_listener.start()
        if self.hook_thread is None:
            self.stop_event.clear()
            self.hook_thread = threading.Thread(
                target=self._run_xbutton_hook,
                args=(on_click, on_input),
                daemon=True,
            )
            self.hook_thread.start()

    def stop(self) -> None:
        self.fallback_backend.stop()
        if self.keyboard_listener is not None:
            self.keyboard_listener.stop()
            self.keyboard_listener = None
        self.stop_event.set()
        if self.hook_thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self.hook_thread_id, WM_QUIT, 0, 0)
        if self.hook_thread is not None:
            self.hook_thread.join(timeout=1.0)
            self.hook_thread = None

    def _run_xbutton_hook(
        self,
        on_click: Callable[[MouseClickEvent], None],
        on_input: Callable[[str], None] | None,
    ) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self.hook_thread_id = kernel32.GetCurrentThreadId()

        def low_level_handler(n_code: int, w_param: int, l_param: int) -> int:
            if n_code == HC_ACTION:
                hook_struct = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                event = _event_from_windows_message(w_param, hook_struct)
                if event is not None:
                    if on_input is not None and event.pressed:
                        on_input(event.raw_button)
                    on_click(event)
            return user32.CallNextHookEx(self.hook_handle, n_code, w_param, l_param)

        self.hook_callback = LowLevelMouseProc(low_level_handler)
        self.hook_handle = user32.SetWindowsHookExW(
            WH_MOUSE_LL,
            self.hook_callback,
            kernel32.GetModuleHandleW(None),
            0,
        )

        msg = wintypes.MSG()
        try:
            while not self.stop_event.is_set():
                result = user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
                if result in (0, -1):
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self.hook_handle:
                user32.UnhookWindowsHookEx(self.hook_handle)
                self.hook_handle = None
            self.hook_callback = None
            self.hook_thread_id = None


def _event_from_windows_message(message: int, hook_struct: MSLLHOOKSTRUCT) -> MouseClickEvent | None:
    if message not in {WM_XBUTTONDOWN, WM_XBUTTONUP}:
        return None
    xbutton = _extract_xbutton(hook_struct.mouseData)
    button_name = "x1" if xbutton == XBUTTON1 else "x2"
    return MouseClickEvent(
        x=hook_struct.pt.x,
        y=hook_struct.pt.y,
        button_name=button_name,
        raw_button=f"win32:{button_name}",
        pressed=message == WM_XBUTTONDOWN,
    )


def _extract_xbutton(mouse_data: int) -> int:
    return (mouse_data >> 16) & 0xFFFF


def _format_key_name(key: object) -> str:
    key_name = getattr(key, "name", None)
    if isinstance(key_name, str) and key_name:
        return f"key:{key_name}"
    key_char = getattr(key, "char", None)
    if isinstance(key_char, str) and key_char:
        return f"key:{key_char}"
    return f"key:{key}"
