"""Record what Windows Raw Input reports for your mouse buttons, for a bug report.

Usage (Windows, Python 3.10 or newer, no extra packages):

    py raw_input_probe.py [--seconds 30] [--output raw-input-probe.json]

The probe lists the mice and the HID collections of mouse devices, then for the
given number of seconds records, from an invisible window:

* mouse button and wheel events (``usButtonFlags``, ``usButtonData``, ``ulRawButtons``)
* raw report bytes from the other HID collections of mouse devices, such as
  vendor-defined pages (0xFF00-0xFFFF) and the Consumer page (0x0C)

What it leaves out on purpose: it never registers for keyboard input, it skips the
Consumer and System Control collections of a keyboard interface (media and power
keys), it drops HID reports from devices that are not mice without storing them, it
does not log pointer movement or positions, and it writes devices only as
vendor/product IDs, not their instance paths or serial numbers. Press Ctrl+C to stop
early and still save what was recorded. See docs/raw-input-spike.md.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import json
import platform
import re
import struct
import sys
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1
DEFAULT_SECONDS = 30.0
MAX_SECONDS = 600.0
DEFAULT_MAX_EVENTS = 5000  # per device and kind, so a chatty collection cannot crowd out buttons
MAX_REPORT_BYTES = 256  # per HID report; longer reports are cut and marked
MAX_REPORTS_PER_EVENT = 16
DEVICE_LIST_ATTEMPTS = 3
POINTER_SIZE = struct.calcsize("P")

RIM_TYPEMOUSE, RIM_TYPEKEYBOARD, RIM_TYPEHID = 0, 1, 2
RIM_INPUTSINK = 1  # WM_INPUT wParam: the input arrived while another window had focus
RIDEV_REMOVE = 0x00000001
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIDI_DEVICEINFO = 0x2000000B
RID_DEVICE_INFO_SIZE = 32
WM_INPUT = 0x00FF
PM_REMOVE = 0x0001
QS_ALLINPUT = 0x04FF
HWND_MESSAGE = -3
UINT_ERROR = 0xFFFFFFFF
WAIT_FAILED = 0xFFFFFFFF

GENERIC_DESKTOP = 0x01
USAGE_POINTER, USAGE_MOUSE, USAGE_KEYBOARD, USAGE_KEYPAD = 0x01, 0x02, 0x06, 0x07
VENDOR_PAGE_START = 0xFF00
MOUSE_COLLECTION = (GENERIC_DESKTOP, USAGE_MOUSE)
KEYBOARD_COLLECTIONS = frozenset({(GENERIC_DESKTOP, USAGE_KEYBOARD), (GENERIC_DESKTOP, USAGE_KEYPAD)})
# Never registered: keyboards (privacy) and the pointer/mouse collections Windows owns.
EXCLUDED_COLLECTIONS = frozenset(
    (GENERIC_DESKTOP, usage) for usage in (USAGE_POINTER, USAGE_MOUSE, USAGE_KEYBOARD, USAGE_KEYPAD)
)

BUTTON_FLAG_NAMES = (
    (0x0001, "left_down"),
    (0x0002, "left_up"),
    (0x0004, "right_down"),
    (0x0008, "right_up"),
    (0x0010, "middle_down"),
    (0x0020, "middle_up"),
    (0x0040, "x1_down"),
    (0x0080, "x1_up"),
    (0x0100, "x2_down"),
    (0x0200, "x2_up"),
    (0x0400, "wheel"),
    (0x0800, "hwheel"),
)
WHEEL_FLAGS = 0x0400 | 0x0800

_VID = re.compile(r"VID[_&]([0-9A-F]{4,8})", re.IGNORECASE)
_PID = re.compile(r"PID[_&]([0-9A-F]{4,8})", re.IGNORECASE)
_INTERFACE = re.compile(r"MI_([0-9A-F]{2})", re.IGNORECASE)
_COLLECTION = re.compile(r"Col([0-9A-F]{2,4})", re.IGNORECASE)


# --- Pure parsing: no Windows calls, unit-tested on every platform ---------------------------


@dataclass(frozen=True)
class Device:
    index: int
    kind: str  # "mouse", "keyboard" or "hid"
    vendor_id: int | None
    product_id: int | None
    interface: int | None
    collection: int | None
    usage_page: int
    usage: int
    buttons: int | None = None
    sample_rate: int | None = None
    horizontal_wheel: bool | None = None

    @property
    def product_key(self) -> tuple[int, int] | None:
        if self.vendor_id is None or self.product_id is None:
            return None
        return (self.vendor_id, self.product_id)


@dataclass(frozen=True)
class RawEvent:
    kind: str  # "mouse", "keyboard" or "hid"
    device_handle: int
    wparam: int
    button_flags: int = 0
    button_data: int = 0
    raw_buttons: int = 0
    report_size: int = 0
    reports: tuple[bytes, ...] = ()


def _hex_id(pattern: re.Pattern[str], name: str) -> int | None:
    match = pattern.search(name)
    # Bluetooth names carry an 8-digit vendor id with a source prefix ("VID&0002046d").
    return int(match.group(1)[-4:], 16) if match else None


def parse_device_name(name: str) -> tuple[int | None, int | None, int | None, int | None]:
    """Return (vendor id, product id, interface, collection) from a Raw Input device name."""
    interface = _INTERFACE.search(name)
    collection = _COLLECTION.search(name)
    return (
        _hex_id(_VID, name),
        _hex_id(_PID, name),
        int(interface.group(1), 16) if interface else None,
        int(collection.group(1), 16) if collection else None,
    )


def describe_device(index: int, device_type: int, name: str, info: bytes) -> Device | None:
    """Build a Device from GetRawInputDeviceInfo results; None for unknown device types."""
    if len(info) < RID_DEVICE_INFO_SIZE:
        raise ValueError(f"RID_DEVICE_INFO is {len(info)} bytes, expected {RID_DEVICE_INFO_SIZE}")
    vendor_id, product_id, interface, collection = parse_device_name(name)
    if device_type == RIM_TYPEMOUSE:
        _device_id, buttons, sample_rate, has_hwheel = struct.unpack_from("<IIIi", info, 8)
        return Device(
            index, "mouse", vendor_id, product_id, interface, collection, *MOUSE_COLLECTION,
            buttons=buttons, sample_rate=sample_rate, horizontal_wheel=bool(has_hwheel),
        )  # fmt: skip
    if device_type == RIM_TYPEKEYBOARD:
        return Device(
            index, "keyboard", vendor_id, product_id, interface, collection, GENERIC_DESKTOP, USAGE_KEYBOARD
        )
    if device_type == RIM_TYPEHID:
        hid_vendor, hid_product, _version, usage_page, usage = struct.unpack_from("<IIIHH", info, 8)
        return Device(index, "hid", hid_vendor, hid_product, interface, collection, usage_page, usage)
    return None


def recorded_hid_indexes(devices: Iterable[Device]) -> frozenset[int]:
    """HID collections whose reports are kept.

    A collection qualifies when its device (vendor and product ID) is also a mouse. On an
    interface that also carries a keyboard, only vendor-defined pages qualify: its Consumer
    and System Control collections report media and power keys. Logitech mice put their
    vendor (HID++) collections on such an interface, so those stay.
    """
    devices = list(devices)
    mice = {device.product_key for device in devices if device.kind == "mouse"} - {None}
    keyboard_interfaces = {
        (device.product_key, device.interface)
        for device in devices
        if device.kind == "keyboard" or (device.usage_page, device.usage) in KEYBOARD_COLLECTIONS
    }
    return frozenset(
        device.index
        for device in devices
        if device.kind == "hid"
        and device.product_key in mice
        and (device.usage_page, device.usage) not in EXCLUDED_COLLECTIONS
        and (
            device.usage_page >= VENDOR_PAGE_START
            or (device.product_key, device.interface) not in keyboard_interfaces
        )
    )


def collections_to_register(devices: Sequence[Device]) -> list[tuple[int, int]]:
    """The mouse collection plus each (usage page, usage) of a recorded HID collection."""
    recorded = recorded_hid_indexes(devices)
    pages = {(device.usage_page, device.usage) for device in devices if device.index in recorded}
    return [MOUSE_COLLECTION, *sorted(pages)]


def decode_button_flags(flags: int) -> list[str]:
    names = [name for bit, name in BUTTON_FLAG_NAMES if flags & bit]
    unknown = flags & ~sum(bit for bit, _name in BUTTON_FLAG_NAMES)
    return [*names, f"0x{unknown:04X}"] if unknown else names


def parse_raw_input(buffer: bytes, pointer_size: int = POINTER_SIZE) -> RawEvent:
    """Parse a RAWINPUT structure as GetRawInputData returns it. Keyboard data is never read."""
    header_format = "<IIQQ" if pointer_size == 8 else "<IIII"
    header_size = struct.calcsize(header_format)
    if len(buffer) < header_size:
        raise ValueError("RAWINPUT is shorter than its header")
    device_type, _size, handle, wparam = struct.unpack_from(header_format, buffer)
    if device_type == RIM_TYPEMOUSE:
        if len(buffer) < header_size + 12:
            raise ValueError("RAWMOUSE is truncated")
        _flags, button_flags, button_data, raw_buttons = struct.unpack_from("<H2xHhI", buffer, header_size)
        return RawEvent("mouse", handle, wparam, button_flags, button_data, raw_buttons)
    if device_type == RIM_TYPEHID:
        if len(buffer) < header_size + 8:
            raise ValueError("RAWHID is truncated")
        size, count = struct.unpack_from("<II", buffer, header_size)
        start = header_size + 8
        if size == 0 or len(buffer) < start + size * count:
            raise ValueError("RAWHID reports are truncated")
        reports = tuple(buffer[start + i * size : start + (i + 1) * size] for i in range(count))
        return RawEvent("hid", handle, wparam, report_size=size, reports=reports)
    return RawEvent("keyboard" if device_type == RIM_TYPEKEYBOARD else "unknown", handle, wparam)


@dataclass
class EventLog:
    """Collects the events worth keeping, with counts of what was dropped and why."""

    devices: Sequence[Device]
    handles: dict[int, int]  # device handle -> Device.index
    max_events: int = DEFAULT_MAX_EVENTS
    events: list[dict[str, Any]] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)
    stopped_early: bool = False
    _last_reports: dict[int, tuple[bytes, ...]] = field(default_factory=dict)
    _last_raw_buttons: dict[int, int] = field(default_factory=dict)
    _per_source: Counter[tuple[str, int | None]] = field(default_factory=Counter)

    def __post_init__(self) -> None:
        self._recorded_hid = recorded_hid_indexes(self.devices)

    def add_raw(self, buffer: bytes, seconds: float) -> None:
        try:
            event = parse_raw_input(buffer)
        except ValueError:
            self.skipped["malformed"] += 1
            return
        self.add(event, seconds)

    def add(self, event: RawEvent, seconds: float) -> None:
        entry = self._entry(event)
        if entry is None:
            return
        source = (entry["kind"], entry["device"])
        if self._per_source[source] >= self.max_events:
            self.skipped["over_limit"] += 1
            return
        self._per_source[source] += 1
        self.events.append({"t": round(seconds, 4), **entry})

    def _entry(self, event: RawEvent) -> dict[str, Any] | None:
        background = (event.wparam & 0xFF) == RIM_INPUTSINK  # GET_RAWINPUT_CODE_WPARAM
        if event.kind == "mouse":
            return self._mouse_entry(event, background)
        if event.kind == "hid":
            return self._hid_entry(event, background)
        self.skipped[event.kind] += 1
        return None

    def _mouse_entry(self, event: RawEvent, background: bool) -> dict[str, Any] | None:
        previous_raw = self._last_raw_buttons.get(event.device_handle, 0)
        self._last_raw_buttons[event.device_handle] = event.raw_buttons
        # A change in ulRawButtons alone is kept: a driver might report extra buttons only there.
        if not event.button_flags and event.raw_buttons == previous_raw:
            self.skipped["mouse_movement"] += 1
            return None
        entry: dict[str, Any] = {
            "kind": "mouse",
            "device": self.handles.get(event.device_handle),
            "injected": event.device_handle == 0,  # SendInput, e.g. ClickForMe's own playback
            "background": background,
            "button_flags": f"0x{event.button_flags:04X}",
            "buttons": decode_button_flags(event.button_flags),
            "raw_buttons": f"0x{event.raw_buttons:08X}",
        }
        if event.button_flags & WHEEL_FLAGS:
            entry["wheel_delta"] = event.button_data
        return entry

    def _hid_entry(self, event: RawEvent, background: bool) -> dict[str, Any] | None:
        index = self.handles.get(event.device_handle)
        if index is None:
            self.skipped["hid_unknown_device"] += 1  # plugged in after the device list was read
            return None
        if index not in self._recorded_hid:
            self.skipped["hid_other_device"] += 1  # e.g. a keyboard's vendor collection: not kept
            return None
        if self._last_reports.get(index) == event.reports:
            self.skipped["hid_repeated"] += 1
            return None
        self._last_reports[index] = event.reports
        entry: dict[str, Any] = {
            "kind": "hid",
            "device": index,
            "background": background,
            "report_size": event.report_size,
            "reports": [_report_hex(report) for report in event.reports[:MAX_REPORTS_PER_EVENT]],
        }
        if len(event.reports) > MAX_REPORTS_PER_EVENT:
            entry["reports_cut"] = len(event.reports) - MAX_REPORTS_PER_EVENT
        return entry


def _report_hex(report: bytes) -> str:
    text = report[:MAX_REPORT_BYTES].hex(" ")
    return text + " ..." if len(report) > MAX_REPORT_BYTES else text


def device_json(device: Device, recorded_hid: frozenset[int]) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "index": device.index,
        "kind": device.kind,
        "vendor_id": None if device.vendor_id is None else f"{device.vendor_id:04X}",
        "product_id": None if device.product_id is None else f"{device.product_id:04X}",
        "interface": device.interface,
        "collection": device.collection,
        "usage_page": f"0x{device.usage_page:04X}",
        "usage": f"0x{device.usage:04X}",
    }
    if device.kind == "mouse":
        entry.update(buttons=device.buttons, sample_rate=device.sample_rate, horizontal_wheel=device.horizontal_wheel)
    else:
        entry["recorded"] = device.index in recorded_hid
    return entry


def listed_devices(devices: Sequence[Device]) -> list[Device]:
    """Mice and every other collection of a mouse device; unrelated devices are not listed."""
    mice = {device.product_key for device in devices if device.kind == "mouse"} - {None}
    return [device for device in devices if device.kind == "mouse" or device.product_key in mice]


def build_report(
    log: EventLog, *, seconds: float, elapsed: float, window: str, registered: Sequence[tuple[int, int]]
) -> dict:
    listed = listed_devices(log.devices)
    return {
        "tool": "ClickForMe raw input probe",
        "format": FORMAT_VERSION,
        "system": {
            "windows": platform.version(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "pointer_bits": POINTER_SIZE * 8,
        },
        "window": window,
        "seconds": seconds,
        "elapsed": round(elapsed, 2),
        "stopped_early": log.stopped_early,
        "registered": [f"0x{page:04X}/0x{usage:04X}" for page, usage in registered],
        "devices": [device_json(device, log._recorded_hid) for device in listed],
        "unlisted_devices": len(log.devices) - len(listed),
        "events": log.events,
        "skipped": dict(sorted(log.skipped.items())),
    }


# --- Windows: Raw Input registration and the message loop -----------------------------------


@dataclass(frozen=True)
class _Win32:
    user32: Any
    kernel32: Any
    device_list: Any  # RAWINPUTDEVICELIST
    device: Any  # RAWINPUTDEVICE
    header: Any  # RAWINPUTHEADER
    msg: Any
    uint: Any


def _load_win32() -> _Win32:
    from ctypes import wintypes

    class RAWINPUTDEVICELIST(ctypes.Structure):
        _fields_ = [("hDevice", wintypes.HANDLE), ("dwType", wintypes.DWORD)]

    class RAWINPUTDEVICE(ctypes.Structure):
        _fields_ = [
            ("usUsagePage", wintypes.USHORT),
            ("usUsage", wintypes.USHORT),
            ("dwFlags", wintypes.DWORD),
            ("hwndTarget", wintypes.HWND),
        ]

    class RAWINPUTHEADER(ctypes.Structure):
        _fields_ = [
            ("dwType", wintypes.DWORD),
            ("dwSize", wintypes.DWORD),
            ("hDevice", wintypes.HANDLE),
            ("wParam", wintypes.WPARAM),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    puint = ctypes.POINTER(wintypes.UINT)
    pmsg = ctypes.POINTER(wintypes.MSG)
    signatures = {
        "GetRawInputDeviceList": (wintypes.UINT, [ctypes.c_void_p, puint, wintypes.UINT]),
        "GetRawInputDeviceInfoW": (wintypes.UINT, [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, puint]),
        "RegisterRawInputDevices": (wintypes.BOOL, [ctypes.c_void_p, wintypes.UINT, wintypes.UINT]),
        "GetRawInputData": (wintypes.UINT, [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, puint, wintypes.UINT]),
        "CreateWindowExW": (
            wintypes.HWND,
            [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
             ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID],
        ),  # fmt: skip
        "DestroyWindow": (wintypes.BOOL, [wintypes.HWND]),
        "PeekMessageW": (wintypes.BOOL, [pmsg, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]),
        "TranslateMessage": (wintypes.BOOL, [pmsg]),
        "DispatchMessageW": (ctypes.c_ssize_t, [pmsg]),
        "MsgWaitForMultipleObjects": (
            wintypes.DWORD,
            [wintypes.DWORD, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, wintypes.DWORD],
        ),
    }
    for name, (restype, argtypes) in signatures.items():
        function = getattr(user32, name)
        function.restype, function.argtypes = restype, argtypes
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    return _Win32(user32, kernel32, RAWINPUTDEVICELIST, RAWINPUTDEVICE, RAWINPUTHEADER, wintypes.MSG, wintypes.UINT)


def _handle(value: int) -> ctypes.c_void_p:
    return ctypes.c_void_p(value & ((1 << (POINTER_SIZE * 8)) - 1))


def _last_error(what: str) -> OSError:
    code = ctypes.get_last_error()
    return OSError(code, f"{what} failed: {ctypes.FormatError(code).strip()}")


def _list_device_handles(api: _Win32) -> list[Any]:
    count = api.uint(0)
    entry_size = ctypes.sizeof(api.device_list)
    for _attempt in range(DEVICE_LIST_ATTEMPTS):  # a device plugged in between the calls grows the list
        if api.user32.GetRawInputDeviceList(None, ctypes.byref(count), entry_size) == UINT_ERROR:
            raise _last_error("GetRawInputDeviceList")
        entries = (api.device_list * count.value)()
        found = api.user32.GetRawInputDeviceList(entries, ctypes.byref(count), entry_size)
        if found != UINT_ERROR:
            return list(entries[:found])
    raise _last_error("GetRawInputDeviceList")


def _enumerate_devices(api: _Win32) -> tuple[list[Device], dict[int, int]]:
    devices: list[Device] = []
    handles: dict[int, int] = {}
    for entry in _list_device_handles(api):
        handle = entry.hDevice or 0
        device = describe_device(len(devices), entry.dwType, _device_name(api, handle), _device_info(api, handle))
        if device is not None:
            handles[handle] = device.index
            devices.append(device)
    return devices, handles


def _device_name(api: _Win32, handle: int) -> str:
    size = api.uint(0)
    api.user32.GetRawInputDeviceInfoW(_handle(handle), RIDI_DEVICENAME, None, ctypes.byref(size))
    buffer = ctypes.create_unicode_buffer(size.value + 1)
    if api.user32.GetRawInputDeviceInfoW(_handle(handle), RIDI_DEVICENAME, buffer, ctypes.byref(size)) == UINT_ERROR:
        return ""
    return buffer.value


def _device_info(api: _Win32, handle: int) -> bytes:
    buffer = ctypes.create_string_buffer(RID_DEVICE_INFO_SIZE)
    struct.pack_into("<I", buffer, 0, RID_DEVICE_INFO_SIZE)  # cbSize
    size = api.uint(RID_DEVICE_INFO_SIZE)
    if api.user32.GetRawInputDeviceInfoW(_handle(handle), RIDI_DEVICEINFO, buffer, ctypes.byref(size)) == UINT_ERROR:
        return bytes(RID_DEVICE_INFO_SIZE)
    return buffer.raw


def _register(api: _Win32, collections: Sequence[tuple[int, int]], flags: int, hwnd: Any) -> None:
    device = api.device
    entries = (device * len(collections))(*(device(page, usage, flags, hwnd) for page, usage in collections))
    if not api.user32.RegisterRawInputDevices(entries, len(collections), ctypes.sizeof(device)):
        raise _last_error("RegisterRawInputDevices")


def _read_raw_input(api: _Win32, lparam: int) -> bytes | None:
    size = api.uint(0)
    raw_input = _handle(lparam)
    header_size = ctypes.sizeof(api.header)
    api.user32.GetRawInputData(raw_input, RID_INPUT, None, ctypes.byref(size), header_size)
    if not size.value:
        return None
    buffer = ctypes.create_string_buffer(size.value)
    copied = api.user32.GetRawInputData(raw_input, RID_INPUT, buffer, ctypes.byref(size), header_size)
    return None if copied in (0, UINT_ERROR) else buffer.raw[:copied]


def _pump(api: _Win32, log: EventLog, seconds: float) -> float:
    """Handle messages until ``seconds`` pass or Ctrl+C; return the seconds actually recorded."""
    start = time.monotonic()
    try:
        _pump_until(api, log, start, start + seconds)
    except KeyboardInterrupt:
        log.stopped_early = True
    return time.monotonic() - start


def _pump_until(api: _Win32, log: EventLog, start: float, deadline: float) -> None:
    user32 = api.user32
    msg = api.msg()
    while (remaining := deadline - time.monotonic()) > 0:
        timeout_ms = int(min(remaining, 0.2) * 1000) + 1  # short slices keep Ctrl+C responsive
        if user32.MsgWaitForMultipleObjects(0, None, False, timeout_ms, QS_ALLINPUT) == WAIT_FAILED:
            time.sleep(timeout_ms / 1000)
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            if msg.message == WM_INPUT:
                data = _read_raw_input(api, msg.lParam)
                if data is None:
                    log.skipped["unreadable"] += 1
                else:
                    log.add_raw(data, time.monotonic() - start)
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))  # DefWindowProc frees the WM_INPUT data


def run_probe(seconds: float, *, window: str = "message", max_events: int = DEFAULT_MAX_EVENTS) -> dict:
    """List devices, record Raw Input for ``seconds`` and return the report (Windows only)."""
    api = _load_win32()
    devices, handles = _enumerate_devices(api)
    log = EventLog(devices, handles, max_events=max_events)
    registered = collections_to_register(devices)
    parent = _handle(HWND_MESSAGE) if window == "message" else None  # neither window is ever shown
    hwnd = api.user32.CreateWindowExW(
        0, "STATIC", "ClickForMe raw input probe", 0, 0, 0, 0, 0, parent, None,
        api.kernel32.GetModuleHandleW(None), None,
    )  # fmt: skip
    if not hwnd:
        raise _last_error("CreateWindowExW")
    try:
        _register(api, registered, RIDEV_INPUTSINK, hwnd)
        try:
            elapsed = _pump(api, log, seconds)
        finally:
            # Windows drops the registration when the process exits; a failure here must
            # not hide the error that got us here.
            with contextlib.suppress(OSError):
                _register(api, registered, RIDEV_REMOVE, None)
    finally:
        api.user32.DestroyWindow(hwnd)
    return build_report(log, seconds=seconds, elapsed=elapsed, window=window, registered=registered)


# --- Command line ---------------------------------------------------------------------------


def _seconds(text: str) -> float:
    value = float(text)
    if not 1 <= value <= MAX_SECONDS:
        raise argparse.ArgumentTypeError(f"must be between 1 and {MAX_SECONDS:g}")
    return value


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Record Windows Raw Input from mouse buttons into a JSON file.")
    parser.add_argument("--seconds", type=_seconds, default=DEFAULT_SECONDS, help="how long to record (1-600)")
    parser.add_argument("--output", default="raw-input-probe.json", help='JSON file to write, or "-" for stdout')
    parser.add_argument(
        "--window",
        choices=("message", "hidden"),
        default="message",
        help="receive input in a message-only window (default) or a hidden top-level window",
    )
    parser.add_argument(
        "--max-events", type=_positive, default=DEFAULT_MAX_EVENTS, help="most events kept per device and kind"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if sys.platform != "win32":
        print("raw_input_probe only works on Windows.", file=sys.stderr)
        return 2
    print(
        f"Recording for {args.seconds:g} seconds. Press each extra mouse button a few times, slowly.\n"
        "Do not type while it runs.",
        file=sys.stderr,
    )
    try:
        report = run_probe(args.seconds, window=args.window, max_events=args.max_events)
    except OSError as error:
        print(f"Raw Input failed: {error}", file=sys.stderr)
        return 1
    _warn_about_gaps(report)
    text = json.dumps(report, indent=2)
    if args.output == "-":
        print(text)
        return 0
    try:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    except OSError as error:
        print(f"Could not write {args.output} ({error}); here is the report instead:", file=sys.stderr)
        print(text)
        return 1
    print(
        f"Saved {len(report['events'])} events from {len(report['devices'])} device entries to {args.output}.\n"
        "Read it before attaching it to an issue.",
        file=sys.stderr,
    )
    return 0


def _warn_about_gaps(report: dict) -> None:
    if report.get("stopped_early"):
        print(f"Stopped early after {report['elapsed']:g} seconds; saving what was recorded.", file=sys.stderr)
    if report.get("skipped", {}).get("over_limit"):
        print("Some events were left out: a device hit --max-events. Run again with a higher one.", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
