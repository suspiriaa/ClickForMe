import ctypes
import importlib.util
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("raw_input_probe", ROOT / "scripts" / "raw_input_probe.py")
probe = importlib.util.module_from_spec(spec)
sys.modules["raw_input_probe"] = probe
spec.loader.exec_module(probe)

INSTANCE = "7&2b4c1e3&0&0000"
GUID = "{378de44c-56ef-11d1-bc8c-00a0c91e6bf6}"
MOUSE_NAME = rf"\\?\HID#VID_046D&PID_C08B&MI_00#{INSTANCE}#{GUID}"
VENDOR_NAME = rf"\\?\HID#VID_046D&PID_C08B&MI_01&Col04#{INSTANCE}#{GUID}"
CONSUMER_NAME = rf"\\?\HID#VID_046D&PID_C08B&MI_00&Col02#{INSTANCE}#{GUID}"
MOUSE_KEYBOARD_NAME = rf"\\?\HID#VID_046D&PID_C08B&MI_01&Col01#{INSTANCE}#{GUID}"
BLUETOOTH_NAME = rf"\\?\HID#{{00001124-0000-1000-8000-00805f9b34fb}}_VID&0002046d_PID&b023&Col01#{INSTANCE}#{GUID}"
KEYBOARD_VENDOR_NAME = rf"\\?\HID#VID_1532&PID_0227&MI_02&Col01#{INSTANCE}#{GUID}"
RDP_NAME = rf"\\?\Root#RDP_MOU#0000#{GUID}"


def mouse_info(buttons: int = 5, rate: int = 0, hwheel: bool = True) -> bytes:
    return struct.pack("<IIIIIi", 32, 0, 1, buttons, rate, int(hwheel)).ljust(32, b"\0")


def hid_info(vendor: int, product: int, page: int, usage: int) -> bytes:
    return struct.pack("<IIIIIHH", 32, 2, vendor, product, 0x0100, page, usage).ljust(32, b"\0")


KEYBOARD_INFO = struct.pack("<II", 32, 1).ljust(32, b"\0")


def raw_mouse(handle: int, flags: int, data: int = 0, raw: int = 0, wparam: int = 0, pointer_size: int = 8) -> bytes:
    header = "<IIQQ" if pointer_size == 8 else "<IIII"
    body = struct.pack("<H2xHhIiiI", 0, flags, data, raw, 5, -3, 0)
    return struct.pack(header, 0, struct.calcsize(header) + len(body), handle, wparam) + body


def raw_hid(handle: int, reports: list[bytes], wparam: int = 1) -> bytes:
    size = len(reports[0])
    body = struct.pack("<II", size, len(reports)) + b"".join(reports)
    return struct.pack("<IIQQ", 2, 24 + len(body), handle, wparam) + body


def raw_keyboard(handle: int) -> bytes:
    return struct.pack("<IIQQ", 1, 40, handle, 0) + bytes(16)


def sample_devices() -> list:
    return [
        probe.describe_device(0, probe.RIM_TYPEMOUSE, MOUSE_NAME, mouse_info(buttons=16)),
        probe.describe_device(1, probe.RIM_TYPEHID, VENDOR_NAME, hid_info(0x046D, 0xC08B, 0xFF00, 0x0001)),
        probe.describe_device(2, probe.RIM_TYPEKEYBOARD, MOUSE_KEYBOARD_NAME, KEYBOARD_INFO),
        probe.describe_device(3, probe.RIM_TYPEHID, KEYBOARD_VENDOR_NAME, hid_info(0x1532, 0x0227, 0xFF00, 0x0001)),
        probe.describe_device(4, probe.RIM_TYPEMOUSE, RDP_NAME, mouse_info()),
        probe.describe_device(5, probe.RIM_TYPEHID, CONSUMER_NAME, hid_info(0x046D, 0xC08B, 0x000C, 0x0001)),
    ]


HANDLES = {0x1000 + i: i for i in range(6)}


def make_log(max_events: int = 100):
    return probe.EventLog(sample_devices(), HANDLES, max_events=max_events)


# --- device names and info ---


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (MOUSE_NAME, (0x046D, 0xC08B, 0, None)),
        (VENDOR_NAME, (0x046D, 0xC08B, 1, 4)),
        (BLUETOOTH_NAME, (0x046D, 0xB023, None, 1)),
        (RDP_NAME, (None, None, None, None)),
        (MOUSE_NAME.lower(), (0x046D, 0xC08B, 0, None)),
        ("", (None, None, None, None)),
    ],
)
def test_parse_device_name(name: str, expected) -> None:
    assert probe.parse_device_name(name) == expected


def test_describe_mouse() -> None:
    device = probe.describe_device(7, probe.RIM_TYPEMOUSE, MOUSE_NAME, mouse_info(buttons=16, rate=1000, hwheel=False))

    assert device == probe.Device(7, "mouse", 0x046D, 0xC08B, 0, None, 0x01, 0x02, 16, 1000, False)


def test_describe_hid_uses_its_own_vendor_and_product() -> None:
    device = probe.describe_device(1, probe.RIM_TYPEHID, RDP_NAME, hid_info(0x1B1C, 0x1B2E, 0xFFC0, 0x0002))

    assert (device.kind, device.vendor_id, device.product_id) == ("hid", 0x1B1C, 0x1B2E)
    assert (device.usage_page, device.usage) == (0xFFC0, 0x0002)


def test_describe_keyboard_reads_no_keyboard_details() -> None:
    device = probe.describe_device(2, probe.RIM_TYPEKEYBOARD, MOUSE_KEYBOARD_NAME, KEYBOARD_INFO)

    assert (device.kind, device.usage_page, device.usage) == ("keyboard", 0x01, 0x06)


def test_describe_unknown_type_returns_none() -> None:
    assert probe.describe_device(0, 9, MOUSE_NAME, bytes(32)) is None


def test_describe_rejects_short_info() -> None:
    with pytest.raises(ValueError):
        probe.describe_device(0, probe.RIM_TYPEMOUSE, MOUSE_NAME, bytes(16))


# --- which collections are registered and recorded ---


def test_only_collections_of_mouse_devices_are_recorded() -> None:
    devices = sample_devices()

    assert probe.recorded_hid_indexes(devices) == {1, 5}
    assert probe.collections_to_register(devices) == [(0x01, 0x02), (0x000C, 0x0001), (0xFF00, 0x0001)]


def test_keyboard_interface_keeps_only_vendor_collections() -> None:
    def keyboard_interface(collection: int) -> str:
        return rf"\\?\HID#VID_046D&PID_C08B&MI_01&Col0{collection}#{INSTANCE}#{GUID}"

    devices = [
        probe.describe_device(0, probe.RIM_TYPEMOUSE, MOUSE_NAME, mouse_info()),
        probe.describe_device(1, probe.RIM_TYPEKEYBOARD, keyboard_interface(1), KEYBOARD_INFO),
        probe.describe_device(2, probe.RIM_TYPEHID, keyboard_interface(2), hid_info(0x046D, 0xC08B, 0x0C, 0x01)),
        probe.describe_device(3, probe.RIM_TYPEHID, keyboard_interface(3), hid_info(0x046D, 0xC08B, 0x01, 0x80)),
        probe.describe_device(4, probe.RIM_TYPEHID, keyboard_interface(4), hid_info(0x046D, 0xC08B, 0xFF00, 1)),
        probe.describe_device(5, probe.RIM_TYPEHID, CONSUMER_NAME, hid_info(0x046D, 0xC08B, 0x0C, 0x01)),
    ]

    assert probe.recorded_hid_indexes(devices) == {4, 5}


def test_keyboard_collections_reported_as_hid_also_mark_their_interface() -> None:
    devices = [
        probe.describe_device(0, probe.RIM_TYPEMOUSE, MOUSE_NAME, mouse_info()),
        probe.describe_device(1, probe.RIM_TYPEHID, MOUSE_KEYBOARD_NAME, hid_info(0x046D, 0xC08B, 0x01, 0x06)),
        probe.describe_device(2, probe.RIM_TYPEHID, VENDOR_NAME, hid_info(0x046D, 0xC08B, 0x0C, 0x01)),
    ]

    assert probe.recorded_hid_indexes(devices) == frozenset()


def test_keyboard_and_pointer_collections_are_never_registered() -> None:
    devices = [
        probe.describe_device(0, probe.RIM_TYPEMOUSE, MOUSE_NAME, mouse_info()),
        probe.describe_device(1, probe.RIM_TYPEHID, VENDOR_NAME, hid_info(0x046D, 0xC08B, 0x01, 0x06)),
        probe.describe_device(2, probe.RIM_TYPEHID, VENDOR_NAME, hid_info(0x046D, 0xC08B, 0x01, 0x07)),
        probe.describe_device(3, probe.RIM_TYPEHID, VENDOR_NAME, hid_info(0x046D, 0xC08B, 0x01, 0x01)),
    ]

    assert probe.recorded_hid_indexes(devices) == frozenset()
    assert probe.collections_to_register(devices) == [(0x01, 0x02)]


def test_mice_without_ids_do_not_make_other_devices_recorded() -> None:
    devices = [
        probe.describe_device(0, probe.RIM_TYPEMOUSE, RDP_NAME, mouse_info()),
        probe.describe_device(1, probe.RIM_TYPEHID, RDP_NAME, hid_info(0, 0, 0xFF00, 1)),
    ]

    assert probe.recorded_hid_indexes(devices) == frozenset()


def test_listed_devices_leave_out_unrelated_devices() -> None:
    listed = probe.listed_devices(sample_devices())

    assert [device.index for device in listed] == [0, 1, 2, 4, 5]


# --- RAWINPUT parsing ---


def test_parse_mouse_event() -> None:
    event = probe.parse_raw_input(raw_mouse(0x1000, 0x0040, raw=0x20, wparam=1))

    assert event == probe.RawEvent("mouse", 0x1000, 1, button_flags=0x0040, button_data=0, raw_buttons=0x20)


def test_parse_wheel_delta_is_signed() -> None:
    assert probe.parse_raw_input(raw_mouse(1, 0x0400, data=-120)).button_data == -120


def test_parse_mouse_event_with_32_bit_header() -> None:
    event = probe.parse_raw_input(raw_mouse(5, 0x0001, pointer_size=4), pointer_size=4)

    assert (event.kind, event.device_handle, event.button_flags) == ("mouse", 5, 0x0001)


def test_parse_hid_event_splits_reports() -> None:
    event = probe.parse_raw_input(raw_hid(0x1001, [b"\x11\xff\x0a\x00", b"\x11\xff\x0a\x01"]))

    assert (event.kind, event.report_size) == ("hid", 4)
    assert event.reports == (b"\x11\xff\x0a\x00", b"\x11\xff\x0a\x01")


def test_parse_keyboard_event_keeps_no_data() -> None:
    event = probe.parse_raw_input(raw_keyboard(0x1002))

    assert event == probe.RawEvent("keyboard", 0x1002, 0)


@pytest.mark.parametrize(
    "buffer",
    [
        b"\0" * 10,
        raw_mouse(1, 0x0001)[:30],
        raw_hid(1, [b"\x01\x02"])[:28],
        raw_hid(1, [b"\x01\x02\x03\x04"])[:-1],
        struct.pack("<IIQQII", 2, 32, 1, 0, 0, 3),
    ],
)
def test_parse_rejects_truncated_input(buffer: bytes) -> None:
    with pytest.raises(ValueError):
        probe.parse_raw_input(buffer)


@pytest.mark.parametrize(
    ("flags", "names"),
    [
        (0x0001, ["left_down"]),
        (0x0080 | 0x0100, ["x1_up", "x2_down"]),
        (0x0C00, ["wheel", "hwheel"]),
        (0x1000 | 0x0004, ["right_down", "0x1000"]),
        (0, []),
    ],
)
def test_decode_button_flags(flags: int, names: list[str]) -> None:
    assert probe.decode_button_flags(flags) == names


# --- the event log ---


def test_log_records_buttons_and_skips_movement() -> None:
    log = make_log()

    log.add_raw(raw_mouse(0x1000, 0), 0.1)
    log.add_raw(raw_mouse(0x1000, 0x0040, raw=0x08, wparam=1), 0.25)

    assert log.skipped == {"mouse_movement": 1}
    assert log.events == [
        {
            "t": 0.25,
            "kind": "mouse",
            "device": 0,
            "injected": False,
            "background": True,
            "button_flags": "0x0040",
            "buttons": ["x1_down"],
            "raw_buttons": "0x00000008",
        }
    ]


def test_log_keeps_changes_in_raw_buttons_without_button_flags() -> None:
    log = make_log()

    for raw in (0x00, 0x20, 0x20, 0x00):
        log.add_raw(raw_mouse(0x1000, 0, raw=raw), 0.1)

    assert [event["raw_buttons"] for event in log.events] == ["0x00000020", "0x00000000"]
    assert [event["buttons"] for event in log.events] == [[], []]
    assert log.skipped == {"mouse_movement": 2}


def test_log_reads_only_the_low_byte_of_wparam() -> None:
    log = make_log()

    log.add_raw(raw_mouse(0x1000, 0x0001, wparam=0x0101), 0.1)

    assert log.events[0]["background"] is True


def test_log_marks_injected_input_and_wheel_delta() -> None:
    log = make_log()

    log.add_raw(raw_mouse(0, 0x0400, data=-240), 1.0)

    assert log.events[0]["injected"] is True
    assert log.events[0]["device"] is None
    assert log.events[0]["wheel_delta"] == -240


def test_log_keeps_reports_from_mouse_collections_only() -> None:
    log = make_log()

    log.add_raw(raw_hid(0x1001, [b"\x11\x01"]), 0.1)  # vendor collection of the mouse
    log.add_raw(raw_hid(0x1003, [b"\x04\x00\x17"]), 0.2)  # a keyboard's vendor collection
    log.add_raw(raw_hid(0x9999, [b"\x01"]), 0.3)  # a device that appeared later

    assert [event["device"] for event in log.events] == [1]
    assert log.events[0]["reports"] == ["11 01"]
    assert log.skipped == {"hid_other_device": 1, "hid_unknown_device": 1}
    assert "17" not in json.dumps(log.events)


def test_log_skips_repeated_reports() -> None:
    log = make_log()

    for report in (b"\x01\x00", b"\x01\x00", b"\x01\x08", b"\x01\x00"):
        log.add_raw(raw_hid(0x1001, [report]), 0.1)

    assert [event["reports"] for event in log.events] == [["01 00"], ["01 08"], ["01 00"]]
    assert log.skipped == {"hid_repeated": 1}


def test_log_cuts_long_reports() -> None:
    log = make_log()

    log.add_raw(raw_hid(0x1001, [bytes(range(256)) + b"\xff"]), 0.1)

    assert log.events[0]["reports"] == [bytes(range(256)).hex(" ") + " ..."]
    assert log.events[0]["report_size"] == 257


def test_log_caps_reports_per_event() -> None:
    log = make_log()

    log.add_raw(raw_hid(0x1001, [bytes([i]) for i in range(20)]), 0.1)

    assert len(log.events[0]["reports"]) == probe.MAX_REPORTS_PER_EVENT
    assert log.events[0]["reports_cut"] == 4


def test_log_drops_keyboard_and_malformed_input() -> None:
    log = make_log()

    log.add_raw(raw_keyboard(0x1002), 0.1)
    log.add_raw(b"\0" * 5, 0.2)

    assert log.events == []
    assert log.skipped == {"keyboard": 1, "malformed": 1}


def test_log_stops_at_the_event_limit() -> None:
    log = make_log(max_events=2)

    for _ in range(4):
        log.add_raw(raw_mouse(0x1000, 0x0001), 0.1)

    assert len(log.events) == 2
    assert log.skipped == {"over_limit": 2}


def test_event_limit_is_per_device_so_buttons_still_get_through() -> None:
    log = make_log(max_events=2)

    for i in range(5):
        log.add_raw(raw_hid(0x1001, [bytes([i])]), 0.1)  # a chatty vendor collection
    log.add_raw(raw_mouse(0x1000, 0x0040), 0.2)

    assert [event["kind"] for event in log.events] == ["hid", "hid", "mouse"]
    assert log.skipped == {"over_limit": 3}


# --- the report ---


def test_report_lists_devices_without_instance_paths() -> None:
    log = make_log()
    log.add_raw(raw_mouse(0x1000, 0x0100), 0.5)
    registered = probe.collections_to_register(log.devices)

    report = probe.build_report(log, seconds=30.0, elapsed=12.345, window="message", registered=registered)
    text = json.dumps(report)

    assert report["format"] == probe.FORMAT_VERSION
    assert (report["elapsed"], report["stopped_early"]) == (12.35, False)
    assert report["registered"] == ["0x0001/0x0002", "0x000C/0x0001", "0xFF00/0x0001"]
    assert report["unlisted_devices"] == 1
    assert report["devices"][0] == {
        "index": 0,
        "kind": "mouse",
        "vendor_id": "046D",
        "product_id": "C08B",
        "interface": 0,
        "collection": None,
        "usage_page": "0x0001",
        "usage": "0x0002",
        "buttons": 16,
        "sample_rate": 0,
        "horizontal_wheel": True,
    }
    assert [device.get("recorded") for device in report["devices"][1:]] == [True, False, None, True]
    assert report["devices"][3]["vendor_id"] is None
    assert INSTANCE not in text and GUID not in text and "RDP_MOU" not in text


# --- command line ---


@pytest.fixture
def fake_probe(monkeypatch):
    calls = []

    def run_probe(seconds, *, window, max_events):
        calls.append((seconds, window, max_events))
        return {"events": [{"kind": "mouse"}], "devices": [{"index": 0}]}

    monkeypatch.setattr(probe, "run_probe", run_probe)
    monkeypatch.setattr(sys, "platform", "win32")
    return calls


def test_main_writes_the_report(fake_probe, tmp_path: Path, capsys) -> None:
    output = tmp_path / "probe.json"

    code = probe.main(["--seconds", "5", "--window", "hidden", "--max-events", "10", "--output", str(output)])

    assert code == 0
    assert fake_probe == [(5.0, "hidden", 10)]
    assert json.loads(output.read_text(encoding="utf-8"))["events"] == [{"kind": "mouse"}]
    assert "Do not type" in capsys.readouterr().err


def test_main_prints_to_stdout(fake_probe, capsys) -> None:
    assert probe.main(["--output", "-"]) == 0

    assert json.loads(capsys.readouterr().out)["devices"] == [{"index": 0}]
    assert fake_probe == [(probe.DEFAULT_SECONDS, "message", probe.DEFAULT_MAX_EVENTS)]


def test_main_reports_raw_input_errors(monkeypatch, capsys) -> None:
    def run_probe(*args, **kwargs):
        raise OSError(5, "RegisterRawInputDevices failed: Access is denied.")

    monkeypatch.setattr(probe, "run_probe", run_probe)
    monkeypatch.setattr(sys, "platform", "win32")

    assert probe.main(["--output", "-"]) == 1
    assert "Access is denied" in capsys.readouterr().err


@pytest.mark.parametrize("platform_name", ["linux", "darwin"])
def test_main_refuses_other_platforms(monkeypatch, capsys, platform_name: str) -> None:
    monkeypatch.setattr(sys, "platform", platform_name)

    assert probe.main([]) == 2
    assert "only works on Windows" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [["--seconds", "0"], ["--seconds", "601"], ["--seconds", "abc"], ["--max-events", "0"], ["--window", "visible"]],
)
def test_main_rejects_bad_arguments(args: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        probe.parse_args(args)

    assert exit_info.value.code == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Raw Input exists only on Windows")
@pytest.mark.parametrize("window", ["message", "hidden"])
def test_real_probe_runs_briefly(window: str) -> None:
    report = probe.run_probe(0.3, window=window)

    assert report["window"] == window
    assert report["registered"][0] == "0x0001/0x0002"
    assert isinstance(report["devices"], list)
    assert all(device["kind"] in ("mouse", "keyboard", "hid") for device in report["devices"])
    assert "keyboard" not in report["skipped"]


# --- the message loop, with a fake user32 ---


class FakeMsg(ctypes.Structure):
    _fields_ = [("message", ctypes.c_uint), ("lParam", ctypes.c_ssize_t)]


class FakeHeader(ctypes.Structure):
    _fields_ = [
        ("dwType", ctypes.c_uint32),
        ("dwSize", ctypes.c_uint32),
        ("hDevice", ctypes.c_void_p),
        ("wParam", ctypes.c_size_t),
    ]


class FakeUser32:
    """Posts each queued (message, lParam) once and serves the raw input data for each lParam."""

    def __init__(
        self, messages: list, data: dict[int, bytes], copy_fails: bool = False, wait_result: int = 0
    ) -> None:
        self.queue = list(messages)
        self.data = data
        self.copy_fails = copy_fails
        self.wait_result = wait_result
        self.dispatched: list[int] = []

    def MsgWaitForMultipleObjects(self, *args) -> int:
        return self.wait_result

    def PeekMessageW(self, msg_ref, *args) -> bool:
        if not self.queue:
            return False
        item = self.queue.pop(0)
        if item == "ctrl-c":
            raise KeyboardInterrupt
        msg_ref._obj.message, msg_ref._obj.lParam = item
        return True

    def GetRawInputData(self, handle, command, buffer, size_ref, header_size) -> int:
        assert command == probe.RID_INPUT and header_size == ctypes.sizeof(FakeHeader)
        data = self.data.get(handle.value or 0, b"")
        if buffer is None:
            size_ref._obj.value = len(data)
            return 0
        if self.copy_fails:
            return probe.UINT_ERROR
        ctypes.memmove(buffer, data, len(data))
        return len(data)

    def TranslateMessage(self, msg_ref) -> bool:
        return True

    def DispatchMessageW(self, msg_ref) -> int:
        self.dispatched.append(msg_ref._obj.message)
        return 0


def fake_api(user32: FakeUser32):
    return probe._Win32(user32, None, None, None, FakeHeader, FakeMsg, ctypes.c_uint)


def test_pump_reads_wm_input_and_dispatches_every_message() -> None:
    user32 = FakeUser32(
        [(probe.WM_INPUT, 0x50), (0x0113, 0), (probe.WM_INPUT, 0x51), (probe.WM_INPUT, 0x52)],
        {0x50: raw_mouse(0x1000, 0x0040), 0x51: raw_hid(0x1001, [b"\x11\x02"])},  # 0x52 has no data
    )
    log = make_log()

    probe._pump(fake_api(user32), log, 0.05)

    assert [event["kind"] for event in log.events] == ["mouse", "hid"]
    assert log.skipped == {"unreadable": 1}
    assert user32.dispatched == [probe.WM_INPUT, 0x0113, probe.WM_INPUT, probe.WM_INPUT]


def test_read_raw_input_returns_none_when_the_copy_fails() -> None:
    user32 = FakeUser32([], {0x50: raw_mouse(1, 1)}, copy_fails=True)

    assert probe._read_raw_input(fake_api(user32), 0x50) is None


def test_pump_stops_on_ctrl_c_and_keeps_what_it_has() -> None:
    user32 = FakeUser32([(probe.WM_INPUT, 0x50), "ctrl-c"], {0x50: raw_mouse(0x1000, 0x0001)})
    log = make_log()

    elapsed = probe._pump(fake_api(user32), log, 30.0)

    assert elapsed < 5
    assert log.stopped_early
    assert len(log.events) == 1


def test_pump_does_not_spin_when_waiting_fails() -> None:
    user32 = FakeUser32([], {}, wait_result=probe.WAIT_FAILED)
    log = make_log()

    assert probe._pump(fake_api(user32), log, 0.05) >= 0.05
    assert not log.stopped_early


class FakeDeviceList(ctypes.Structure):
    _fields_ = [("hDevice", ctypes.c_void_p), ("dwType", ctypes.c_uint32)]


class GrowingDeviceList:
    """GetRawInputDeviceList whose device count grows between the two calls ``grow`` times."""

    def __init__(self, grow: int) -> None:
        self.count = 2
        self.grow = grow

    def GetRawInputDeviceList(self, entries, count_ref, entry_size) -> int:
        assert entry_size == ctypes.sizeof(FakeDeviceList)
        if entries is None:
            count_ref._obj.value = self.count
            return 0
        if self.grow:
            self.grow -= 1
            self.count += 1
            count_ref._obj.value = self.count
            return probe.UINT_ERROR
        for i in range(self.count):
            entries[i].hDevice, entries[i].dwType = 0x10 + i, probe.RIM_TYPEMOUSE
        return self.count


def device_list_api(user32):
    return probe._Win32(user32, None, FakeDeviceList, None, FakeHeader, FakeMsg, ctypes.c_uint)


def test_device_list_is_read_again_when_a_device_appears() -> None:
    entries = probe._list_device_handles(device_list_api(GrowingDeviceList(grow=2)))

    assert [entry.hDevice for entry in entries] == [0x10, 0x11, 0x12, 0x13]


def test_device_list_gives_up_after_repeated_changes(monkeypatch) -> None:
    monkeypatch.setattr(probe, "_last_error", lambda what: OSError(what))

    with pytest.raises(OSError, match="GetRawInputDeviceList"):
        probe._list_device_handles(device_list_api(GrowingDeviceList(grow=probe.DEVICE_LIST_ATTEMPTS)))


class NativeButtons(ctypes.Structure):
    _fields_ = [("usButtonFlags", ctypes.c_ushort), ("usButtonData", ctypes.c_short)]


class NativeButtonsUnion(ctypes.Union):
    _fields_ = [("ulButtons", ctypes.c_uint32), ("buttons", NativeButtons)]


class NativeRawMouse(ctypes.Structure):
    """RAWMOUSE as declared in winuser.h, laid out by ctypes rather than by the parser's format."""

    _fields_ = [
        ("usFlags", ctypes.c_ushort),
        ("u", NativeButtonsUnion),
        ("ulRawButtons", ctypes.c_uint32),
        ("lLastX", ctypes.c_int32),
        ("lLastY", ctypes.c_int32),
        ("ulExtraInformation", ctypes.c_uint32),
    ]


def test_parser_matches_the_native_rawmouse_layout() -> None:
    native = NativeRawMouse(usFlags=1, ulRawButtons=0x1234, lLastX=-7, lLastY=9, ulExtraInformation=0xAB)
    native.u.buttons.usButtonFlags, native.u.buttons.usButtonData = 0x0400, -120
    header = struct.pack("<IIQQ", probe.RIM_TYPEMOUSE, 24 + ctypes.sizeof(native), 0x77, 0)

    event = probe.parse_raw_input(header + bytes(native), pointer_size=8)

    assert ctypes.sizeof(NativeRawMouse) == 24
    assert (event.button_flags, event.button_data, event.raw_buttons) == (0x0400, -120, 0x1234)


@pytest.mark.skipif(sys.platform != "win32" or probe.POINTER_SIZE != 8, reason="64-bit Windows structures")
def test_win64_structure_sizes() -> None:
    api = probe._load_win32()

    assert ctypes.sizeof(api.header) == 24
    assert ctypes.sizeof(api.device_list) == 16
    assert ctypes.sizeof(api.device) == 16


def test_main_prints_the_report_when_the_file_cannot_be_written(fake_probe, tmp_path: Path, capsys) -> None:
    code = probe.main(["--output", str(tmp_path)])  # a directory, not a file

    captured = capsys.readouterr()
    assert code == 1
    assert "Could not write" in captured.err
    assert json.loads(captured.out)["events"] == [{"kind": "mouse"}]


def test_main_warns_about_an_early_stop_and_dropped_events(monkeypatch, capsys) -> None:
    report = {"events": [], "devices": [], "stopped_early": True, "elapsed": 4.2, "skipped": {"over_limit": 3}}
    monkeypatch.setattr(probe, "run_probe", lambda *args, **kwargs: report)
    monkeypatch.setattr(sys, "platform", "win32")

    assert probe.main(["--output", "-"]) == 0
    err = capsys.readouterr().err
    assert "Stopped early after 4.2 seconds" in err
    assert "--max-events" in err
