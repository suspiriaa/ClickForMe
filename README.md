# ClickForMe

Lightweight Windows desktop utility for recording, editing, saving, loading, and replaying mouse click workflows.

ClickForMe is designed as a practical open-source productivity tool for simple repetitive desktop tasks. It focuses on clear controls, screen-aware playback, editable timing, and a modular Python codebase that can later be packaged as a Windows executable.

Repository: [github.com/suspiriaa/ClickForMe](https://github.com/suspiriaa/ClickForMe)

## Features

- Global hotkeys for starting, stopping, replaying, and clearing recordings
- Mouse click recording with per-step timing
- Mouse button-aware recording and playback for left, right, middle, and side buttons
- Mouse wheel scroll up/down recording and playback
- Basic single-key keyboard recording and playback
- Input backend architecture prepared for Windows, macOS, and Linux platform adapters
- Windows backend now includes an additional low-level XBUTTON hook attempt for side mouse buttons
- Editable delay values between recorded actions
- Save and load recordings with a custom `.cfm.json` format
- Validation for malformed `.cfm.json` files with clearer load errors
- Resolution-aware playback using proportional coordinates
- Multi-monitor-aware action handling
- Optional human-like click variation for less rigid movement
- Built-in multi-language UI support with a translation catalog
- Lightweight Tkinter-based desktop interface

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For local development, run the thin launcher in `app.py`.

## Usage

Current local prototype:

```powershell
.\.venv\Scripts\python.exe app.py
```

Default hotkeys:

- `F6` starts recording
- `F7` stops recording
- `F8` starts or stops playback
- `F9` clears the current recording
- `F10` pauses or resumes playback

On Windows, the input inspector can also surface keyboard-style fallback events such as `key:f13` when a mouse vendor tool maps extra buttons to keyboard keys instead of native mouse buttons. Vendor-specific HID-only mouse buttons are still not guaranteed until a raw input layer is added.

## Tests

Run the current regression checks with:

```powershell
.\.venv\Scripts\python.exe tests\run_tests.py
```

Current automated coverage includes serializer round-trips, payload validation, and proportional coordinate resolution.

## Project Structure

```text
ClickForMe/
|-- app.py
|-- requirements.txt
|-- LICENSE
|-- README.md
|-- docs/
|   |-- issues.md
|   |-- localization.md
|   |-- roadmap.md
|   |-- smoke-test.md
|   `-- license-note.md
|-- logos/
|-- tests/
`-- src/
    `-- clickforme/
        |-- __init__.py
        |-- i18n.py
        |-- input_backends/
        |   |-- __init__.py
        |   |-- base.py
        |   |-- factory.py
        |   |-- generic_pynput.py
        |   |-- linux.py
        |   |-- macos.py
        |   `-- windows.py
        |-- main.py
        |-- models.py
        |-- mouse_buttons.py
        |-- player.py
        |-- recorder.py
        |-- screen_utils.py
        |-- serializer.py
        |-- ui_actions.py
        |-- ui_selection.py
        |-- ui_storage.py
        `-- ui.py
```

### Module Layout

- `models.py`: shared recording and monitor data structures
- `mouse_buttons.py`: mouse button normalization and display helpers
- `recorder.py`: mouse recording flow and event capture
- `player.py`: playback scheduling and click execution
- `serializer.py`: save and load support for `.cfm.json`
- `screen_utils.py`: monitor detection and coordinate conversion
- `i18n.py`: translation catalog, language options, and UI copy helpers
- `input_backends/base.py`: shared backend protocol and normalized click event model
- `input_backends/factory.py`: runtime backend selection by platform
- `input_backends/generic_pynput.py`: current cross-platform fallback backend
- `input_backends/windows.py`: Windows backend entry point, currently delegating to the generic backend
- `input_backends/macos.py`: macOS backend entry point, currently delegating to the generic backend
- `input_backends/linux.py`: Linux backend entry point, currently delegating to the generic backend
- `ui_actions.py`: shared button and hotkey action definitions for the desktop UI
- `ui_selection.py`: selection text and action-editing helpers for the recording list
- `ui_storage.py`: save/load helpers that bridge UI flows with serializer validation
- `ui.py`: desktop interface orchestration
- `main.py`: future package entry point

## Roadmap

See [docs/roadmap.md](docs/roadmap.md) for MVP goals, post-MVP ideas, and starter issue suggestions.
See [docs/issues.md](docs/issues.md) for a ready-to-open issue backlog and [docs/smoke-test.md](docs/smoke-test.md) for release-oriented manual test coverage.
See [docs/localization.md](docs/localization.md) for translation maintenance and [docs/project-organization.md](docs/project-organization.md) for where future additions should live.

## GitHub Metadata

Suggested repository description:

`Lightweight Windows desktop utility for recording, editing, saving, and replaying mouse click workflows.`

Suggested topics:

- `python`
- `windows`
- `desktop-app`
- `tkinter`
- `automation`
- `productivity`
- `mouse-automation`
- `open-source`

First release checklist:

- finalize MVP recording, playback, save, and load flow
- verify multi-monitor and proportional coordinate playback
- test the app on a clean Windows machine
- replace placeholder support links with real public URLs if needed
- add screenshots or a short demo GIF to the repository
- review README installation and usage steps from scratch
- confirm MIT license files are present and accurate
- create initial GitHub issues from the roadmap
- tag the first release after a smoke-tested build

## Responsible Use

ClickForMe is intended for legitimate desktop workflow automation and repetitive productivity tasks.

- Use it only on systems and workflows you control or are authorized to automate.
- Do not position or distribute it as a cheating, stealth, or malicious utility.
- Review your local rules, platform policies, or workplace requirements before using automation tools.

## Support

ClickForMe is planned as a free open-source project.

If you later want to support development:

- add a Patreon link in the app and repository
- add a Buy Me a Coffee link in the app and repository
- keep support messaging optional, clear, and non-intrusive

## License

This repository uses the MIT License. See [LICENSE](LICENSE) and [docs/license-note.md](docs/license-note.md).
