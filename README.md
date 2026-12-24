# ClickForMe

[![CI](https://github.com/suspiriaa/ClickForMe/actions/workflows/ci.yml/badge.svg)](https://github.com/suspiriaa/ClickForMe/actions/workflows/ci.yml)
[![Downloads](https://img.shields.io/github/downloads/suspiriaa/ClickForMe/total)](https://github.com/suspiriaa/ClickForMe/releases)
[![Latest release](https://img.shields.io/github/v/release/suspiriaa/ClickForMe)](https://github.com/suspiriaa/ClickForMe/releases/latest)
[![License: MIT](https://img.shields.io/github/license/suspiriaa/ClickForMe)](LICENSE)

Record your mouse clicks, scrolls and key presses, adjust the timing, and replay them with one key. ClickForMe is a small, free, open-source desktop app for repetitive tasks on Windows, with experimental macOS and Linux builds.

![ClickForMe main window with a recording loaded, its details, and playback presets](screenshots/ss-2.png)

| Recording and playback | Language switching |
| --- | --- |
| ![Recording and playback demo](screenshots/click.gif) | ![Language switching demo](screenshots/lang.gif) |

## Download

Get the latest version from [GitHub Releases](https://github.com/suspiriaa/ClickForMe/releases/latest). No Python is needed.

| Platform | File | Status |
| --- | --- | --- |
| Windows 10 and 11, 64-bit | `ClickForMe-<version>-win64.zip` | Supported |
| macOS 11 or newer, Apple silicon | `ClickForMe-<version>-macos-arm64.zip` (`ClickForMe.app`) | Experimental, not yet tested on a real Mac, no tray icon |
| Linux x86_64, X11 | `ClickForMe-<version>-linux-x86_64.tar.gz` | Experimental, no tray icon |

The macOS and Linux builds are experimental: CI builds them for the first time in v0.2.0, and they have had far less real-world use than the Windows build. Every download has a `.sha256` file next to it for checking.

**Windows.** Unzip, open the `ClickForMe` folder, and start `ClickForMe.exe`. The app is not code-signed, so SmartScreen may warn the first time: choose **More info**, then **Run anyway**.

**macOS.** Unzip and move `ClickForMe.app` to Applications. The app is not notarized, so the first launch needs an extra step:

- **macOS 14 and earlier:** Control-click the app, choose **Open**, then **Open** again.
- **macOS 15 and later:** open it once, then click **Open Anyway** in **System Settings → Privacy & Security**.

Then allow **Accessibility** (to replay) and **Input Monitoring** (to record and to use the hotkeys) in the same settings page, and reopen the app.

**Linux.** Unpack with `tar -xzf ClickForMe-<version>-linux-x86_64.tar.gz` and run `./ClickForMe/ClickForMe`. It works only in X11 sessions, not Wayland, and needs glibc 2.35 or newer (Ubuntu 22.04, Debian 12, Fedora 36 or later).

**Portable mode.** Put an empty file named `ClickForMe.portable` next to the app. Settings, presets and logs then stay in that folder instead of your user profile, so you can run ClickForMe from a USB stick.

See [docs/packaging.md](docs/packaging.md) for details on every platform, where files are stored, and how releases are built.

## Features

- Record left, right, middle and side mouse buttons, scrolling, single keys and key combinations, with the delay before each step
- Replay with one key; pause, resume, or repeat in a loop
- Optional human-like clicks that land within a random offset of up to 50 pixels
- Playback that follows your monitor layout and screen resolution
- Edit each step's delay, and delete, move or duplicate steps
- Recording details: a title, notes and tags saved with each `.cfm.json` file
- Playback presets: save your playback options under a name, and share them as `.cfm-presets.json` files
- Drag a recording onto the window to load it (Windows)
- Tray icon: closing the window can keep ClickForMe running, with its hotkeys still active (Windows)
- A quick tour on first start, and a **Quick Tour** button to see it again
- Remembers your language, playback options and window position; portable mode for USB sticks
- Twelve languages: Turkish, English, German, Spanish, Russian, French, Italian, Portuguese, Japanese, Simplified Chinese, Korean and Polish
- Safe saving: a crash or a locked file never leaves a half-written recording
- A log file for troubleshooting

## Hotkeys

| Key | Action |
| --- | --- |
| `F6` | Start recording |
| `F7` | Stop recording |
| `F8` | Play or stop |
| `F9` | Clear the recording |
| `F10` | Pause or resume playback |
| `Alt+Up` / `Alt+Down` | Move the selected step up or down |
| `Ctrl+D` | Duplicate the selected step |

`F6` to `F10` work even while another window is in front. The other shortcuts work in the ClickForMe window.

## Run from Source

You need Python 3.11 or newer.

```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev]
.\.venv\Scripts\python.exe app.py
```

```bash
# macOS and Linux
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python app.py
```

## Development

Run the tests:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Build the app and its release archive into `dist/` (this also runs the tests):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .[dev,build]
.\scripts\build_windows.ps1          # Windows
python scripts/build_release.py      # macOS and Linux (on a Linux server: xvfb-run -a python ...)
```

`ClickForMe --self-test` checks a build without any clicks, and `python scripts/release_stats.py` shows download counts per release. [docs/packaging.md](docs/packaging.md) covers both, and how a release is cut.

## Project Structure

```text
ClickForMe/
|-- app.py                     # launcher for running from source
|-- pyproject.toml
|-- requirements.txt
|-- CHANGELOG.md
|-- .github/                   # CI and release workflows, issue and PR templates
|-- docs/
|-- packaging/
|   `-- clickforme.spec        # PyInstaller spec for all platforms
|-- scripts/
|   |-- build_release.py
|   |-- build_windows.ps1
|   |-- generate_icon.py
|   `-- release_stats.py
|-- logos/
|-- screenshots/
|-- tests/
`-- src/clickforme/
    |-- main.py                # entry point and --self-test
    |-- app_logging.py
    |-- dragdrop.py
    |-- i18n.py
    |-- locales/               # one module per language: en.py, tr.py, ja.py ...
    |-- input_backends/        # base, factory, windows, macos, linux, generic_pynput, xbuttons
    |-- models.py
    |-- mouse_buttons.py
    |-- player.py
    |-- presets.py
    |-- recorder.py
    |-- resources.py
    |-- screen_utils.py
    |-- serializer.py
    |-- settings.py
    |-- tray.py
    |-- ui.py
    |-- ui_actions.py
    |-- ui_details_panel.py
    |-- ui_dialogs.py
    |-- ui_layout.py
    |-- ui_metadata.py
    |-- ui_onboarding.py
    |-- ui_platform.py
    |-- ui_preferences.py
    |-- ui_presets_panel.py
    |-- ui_selection.py
    |-- ui_settings.py
    |-- ui_state.py
    |-- ui_storage.py
    |-- ui_text.py
    |-- ui_theme.py
    |-- ui_tray.py
    |-- ui_tree.py
    `-- ui_view.py
```

| Area | Modules |
| --- | --- |
| Recording and playback | `recorder.py`, `player.py`, `input_backends/`, `mouse_buttons.py`, `screen_utils.py`, `models.py` |
| Files and settings | `serializer.py` (`.cfm.json`), `presets.py` (`.cfm-presets.json`), `settings.py` (settings and portable mode) |
| App services | `main.py`, `app_logging.py`, `tray.py`, `dragdrop.py`, `resources.py` |
| Translations | `i18n.py`, `locales/` |
| User interface | `ui.py` runs the window. `ui_view.py` and `ui_layout.py` build it, with `ui_*_panel.py` and `ui_onboarding.py` for its cards and dialogs. The other `ui_*.py` modules are small helpers. |

## Documentation

- [Roadmap](docs/roadmap.md)
- [Packaging and releases](docs/packaging.md)
- [Localization guide](docs/localization.md), including how to suggest a translation fix
- [Smoke test checklist](docs/smoke-test.md)
- [Release checklist](docs/release-checklist.md)
- [Raw input research for extra mouse buttons](docs/raw-input-spike.md)
- [Changelog](CHANGELOG.md)

## Responsible Use

ClickForMe is intended for legitimate desktop workflow automation and repetitive productivity tasks.

- Use it only on systems and workflows you control or are authorized to automate.
- Do not position or distribute it as a cheating, stealth, or malicious utility.
- Review your local rules, platform policies, or workplace requirements before using automation tools.

## Support

ClickForMe is free. If it saves you time, you can support its development on [Patreon](https://www.patreon.com/cw/Tonuce) or [Kreosus](https://kreosus.com/tonuce).

Found a bug or have an idea? [Open an issue](https://github.com/suspiriaa/ClickForMe/issues).

## License

This repository uses the MIT License. See [LICENSE](LICENSE).
