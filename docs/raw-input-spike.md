# Spike: Raw Input for Vendor-Specific Mouse Buttons

Status: research only, no code changes. Roadmap item: *Explore raw input handling
for vendor-specific mouse buttons.*

## Short answer

Windows Raw Input does not reveal extra mouse buttons by itself. The mouse
report it delivers (`RIM_TYPEMOUSE`) covers the same five buttons the current
backend already records. Buttons beyond five are visible only when the mouse
exposes them in its own HID collection (`RIM_TYPEHID`), and decoding that data
is device-specific. Also, **ClickForMe could record such a button but never
play it back**: `SendInput` can only produce buttons 1-5.

Recommendation: do not build this into the recorder yet. First ship a small
diagnostic probe, collect output from real vendor mice, then decide.

## What the app captures today

`src/clickforme/input_backends/windows.py` combines:

- pynput's mouse listener for left, right, middle and wheel
- its own `WH_MOUSE_LL` hook for `WM_XBUTTONDOWN/UP` (X1 and X2, the side buttons)
- pynput's keyboard listener

A low-level hook only sees what Windows turns into mouse messages, which means
buttons 1-5 and the wheels. Any other button either never reaches Windows as a
mouse button or arrives as something else (see below).

## Where extra buttons actually go

| How the mouse handles the button | What Windows sees | Captured today? |
| --- | --- | --- |
| Vendor software (G HUB, Synapse, iCUE) maps it to a key or macro | Keyboard input | Yes, as a key press |
| Firmware maps it to button 4/5 or a key | Standard mouse or keyboard input | Yes |
| Device reports it in a vendor-defined or Consumer HID collection | HID reports on a separate collection | No; only `RIM_TYPEHID` sees it |
| Handled inside the device (DPI switch, profile button) | Nothing | No, and no API can capture it |

Only the third row is new ground for Raw Input.

## What Raw Input offers

**Setup:** call `RegisterRawInputDevices` with a `RAWINPUTDEVICE` per usage
page/usage, using `RIDEV_INPUTSINK` and a target window so input arrives while
ClickForMe is in the background. The window receives `WM_INPUT` (0x00FF); call
`GetRawInputData(..., RID_INPUT, ...)` to get a `RAWINPUT`.

**`RIM_TYPEMOUSE` (usage page 0x01, usage 0x02):**

- `usButtonFlags` has down/up bits for `RI_MOUSE_BUTTON_1` to `_5`, plus
  `RI_MOUSE_WHEEL` and `RI_MOUSE_HWHEEL`. These are the same five buttons as
  today.
- `ulRawButtons` is documented as "raw state of the mouse buttons; the Win32
  subsystem does not use this member". Whether any driver fills it with
  higher buttons is undocumented. The probe should log it.
- Every mouse movement also produces a `WM_INPUT` (up to 1000+ per second on
  gaming mice), and each one would wake a Python callback.

**`RIM_TYPEHID` (any other top-level collection):**

- `GetRawInputDeviceList` plus `GetRawInputDeviceInfo(RIDI_DEVICEINFO)` list each
  collection's `usUsagePage`/`usUsage`; `RIDI_DEVICENAME` gives the VID/PID.
  Vendor collections use pages 0xFF00-0xFFFF; media-style buttons use the
  Consumer page 0x0C.
- `RAWHID.bRawData` holds the raw HID report bytes. Decoding them takes either
  `HidP_GetUsages` (hid.dll, with `RIDI_PREPARSEDDATA`), which works when the
  descriptor declares the buttons as Button-page usages, or per-model byte
  patterns for opaque vendor reports.
- The system mouse and keyboard collections are opened exclusively by Windows,
  so `RIM_TYPEHID` never duplicates normal mouse input. Vendor collections are
  usually readable.

**Limits:**

- Raw Input is read-only. It cannot suppress a press; the LL hook can.
- It needs a window and a message loop on its own thread, as the LL hook already
  does.
- Input injected with `SendInput` (including ClickForMe's own playback) reaches
  Raw Input with `hDevice = NULL`, which makes it easy to filter out.

## How it would fit in the code

If the probe shows it is worth doing:

1. Add `input_backends/windows_raw.py` with a `RawInputListener` that creates a
   message-only window (`HWND_MESSAGE`; if background delivery fails there, a
   hidden top-level window), registers **only the vendor and Consumer
   collections found on the system**, and runs its own message loop. It should
   not register the generic mouse page: buttons 1-5 are already covered, and
   skipping it avoids the movement flood.
2. Keep decoding in pure functions, as `_event_from_windows_message` is today:
   take the previous and current report bytes plus the device id, and return
   `MouseClickEvent`s with `raw_button="win32-raw:<vid>:<pid>:<usage>"`. These
   can be unit-tested in `tests/test_windows_backend.py` without Windows.
3. `WindowsMouseBackend.start/stop` starts and stops the listener behind an
   opt-in flag, off by default; it could later live in `AppSettings`.
4. Recording: show these as a recognizable button label. Playback: mark them as
   **not replayable** and skip them with a visible note, because `SendInput` has
   no way to press them.

## Risks

- **Playback gap:** the biggest product question. Recording a button the app
  cannot replay may confuse users more than ignoring it does.
- **Double recording:** when vendor software maps a button to a key, the HID
  report and the key press both arrive. The user would need to pick one.
- **Device diversity:** report formats differ per model and firmware. There is
  no CI coverage, and testing needs physical hardware.
- **ctypes layouts:** `RAWINPUTHEADER` is 24 bytes on x64, and the `RAWMOUSE`
  union has padding. Getting these wrong corrupts data silently. Builds are
  64-bit only, which removes the WOW64 offset issue.
- **To check in the probe:** background delivery to a message-only window, and
  behaviour while an elevated window has focus (UIPI).

## Proposed next step

Add a standalone `scripts/raw_input_probe.py` that:

1. lists Raw Input devices (VID/PID, usage page/usage), then
2. logs `WM_INPUT` events for 30 seconds: `usButtonFlags` and `ulRawButtons` for
   mice, raw report bytes for HID collections.

Then ask users with Logitech, Razer, Corsair or SteelSeries mice to run it
while pressing their extra buttons and paste the output into an issue. Decide on
integration once data from three or four devices is in.
