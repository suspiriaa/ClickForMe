# Spike: Raw Input for Vendor-Specific Mouse Buttons

Status: research, plus a diagnostic probe (`scripts/raw_input_probe.py`, see
[The probe](#the-probe)); the recorder is unchanged. Roadmap item: *Explore raw
input handling for vendor-specific mouse buttons.*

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

- pynput's mouse listener for left, right, middle, the side buttons (X1 and X2,
  from `WM_XBUTTONDOWN/UP`) and the wheel
- pynput's keyboard listener

pynput uses a low-level mouse hook, which only sees what Windows turns into
mouse messages: buttons 1-5 and the wheels. Any other button either never reaches Windows as a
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
2. Keep decoding in pure functions:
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

## The probe

`scripts/raw_input_probe.py` is the "collect data first" step. It needs Windows
and Python 3.10 or newer, and no other packages, so a user can download that one
file and run it:

```powershell
py raw_input_probe.py                      # 30 seconds, writes raw-input-probe.json
py raw_input_probe.py --seconds 60 --output g502.json
py raw_input_probe.py --output -           # print the JSON instead
py raw_input_probe.py --window hidden      # hidden top-level window instead of message-only
```

While it runs, press each extra mouse button a few times, slowly, and do not
type. It works in the background, so any window can have focus. Ctrl+C stops it
early and still saves what was recorded (`stopped_early`, `elapsed`).

**What it records:**

- `devices`: every mouse, plus every other collection on the same device
  (matched by vendor and product ID). Each entry has the vendor/product ID,
  interface (`MI_xx`), collection (`Colxx`), usage page and usage. Mice add their
  button count, sample rate and horizontal-wheel flag. HID entries say whether
  their reports are `recorded`.
- `registered`: the usage pages/usages it registered: the generic mouse
  (0x01/0x02) and each recorded collection's page/usage.
- `events`, with `t` in seconds from the start:
  - `mouse`: `button_flags` (`usButtonFlags`) and their names, `raw_buttons`
    (`ulRawButtons`), `wheel_delta` for wheel events, `injected` (no device
    handle, as with `SendInput` playback) and `background` (`RIM_INPUTSINK`).
    An event is kept when it has button flags or when `ulRawButtons` changed,
    in case a driver reports extra buttons only there.
  - `hid`: the device index, `report_size` and each report as hex bytes (at
    most 16 reports per event and 256 bytes per report). A report identical to
    the previous one from that collection is counted, not repeated.
- `skipped`: counts of what was left out (`mouse_movement`, `hid_repeated`,
  `hid_other_device`, `hid_unknown_device`, `over_limit`, `malformed`,
  `unreadable`). `--max-events` (default 5000) applies per device and kind, so
  a busy vendor collection cannot crowd out button presses.

**What it leaves out on purpose:**

- It never registers keyboard or keypad collections, so it receives no key
  presses. A mouse's own keyboard interface is listed but not recorded.
- On an interface that carries a keyboard, only vendor-defined collections
  (0xFF00-0xFFFF) are recorded; its Consumer and System Control collections
  (media and power keys) are not. Logitech mice keep their vendor (HID++)
  collections on such an interface, which is why vendor pages stay. A mouse
  button that onboard memory maps to a media key therefore does not show up.
- HID reports from devices that are not mice (for example a keyboard's vendor
  collection that shares a usage page with the mouse) are dropped unread and only
  counted as `hid_other_device`.
- No pointer movement or positions, no device instance paths or serial numbers,
  no user or computer names. `system` holds only the Windows version, CPU
  architecture and Python version.

One caveat remains: a wireless receiver that serves both a mouse and a keyboard
has one vendor/product ID, so its vendor-defined collections are recorded, and
on some models they could carry keyboard data. That is why the probe says not to
type, and why users should read the JSON before attaching it.

**Already answered:** with `RIDEV_INPUTSINK`, both a message-only window and a
hidden top-level window receive mouse input while another window has focus
(checked on Windows 11 with injected mouse input; HID reports not yet checked).

## Proposed next step

Ask users with Logitech, Razer, Corsair or SteelSeries mice to run
[the probe](#the-probe) while pressing their extra buttons and attach the JSON
to an issue. Decide on integration once data from three or four devices is in.
