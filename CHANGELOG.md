# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog, adapted to match the current stage of the project.

## [Unreleased]

### Fixed

- The Playback Presets card no longer widens the right-hand column with wider Linux and macOS fonts: its title wraps to the card, its buttons use their natural width, its fields start narrower, and the German title is shorter ("Voreinstellungen")

### Changed

- The Tk window tests run on the GitHub macOS runner again. They hung there because of a Tk 8.6.16 (aqua) bug: in a process's second Tk interpreter, `update()` never returns for a withdrawn window that holds a canvas with embedded windows. The app uses one interpreter, so users are not affected; the test fixture now keeps its windows shown on macOS

## [0.2.1] - 2026-12-25

### Added

- `scripts/raw_input_probe.py`, a Windows tool that records what vendor mice with extra buttons send, for attaching to an issue. It never records keyboard input
- Plural-aware strings: counts pick the right word form in every language, including the three Russian and Polish forms

### Fixed

- Possible crash on macOS 14 and later: the keyboard listener read the keyboard layout off the main thread. ClickForMe now reads it once on the main thread at startup, and `--self-test` checks that the workaround is active. Not yet confirmed on a real Mac
- "1 monitors detected" and similar singular messages
- The Button column and other step-table columns are sized to their labels in every language, and the selection label wraps instead of being cut off

### Changed

- pynput is kept below 1.9, the last version range the macOS workaround supports
- On the GitHub macOS runner, Tk window tests are skipped while a Tcl hang there is investigated, and every test has a 120-second timeout

## [0.2.0] - 2026-12-24

### Added

- Ready-to-run builds: a PyInstaller spec and `scripts/build_release.py` (with `scripts/build_windows.ps1` as a Windows wrapper) produce a Windows zip, a macOS `.app` zip and a Linux tar.gz, each with a `.sha256` checksum
- Experimental macOS (Apple silicon) and Linux (X11) support: monitor detection through Quartz and RandR, and side-button replay on every platform
- Release workflow: pushing a `v*` tag runs the tests, builds all three platforms, smoke-tests each build with `--self-test` and attaches the archives to a draft GitHub Release
- CI runs the test suite on Windows, macOS and Linux, with a coverage report on each (96% line and branch coverage on Windows)
- `scripts/release_stats.py` reports release download counts per platform
- Persistent settings for language, human-like clicks, random offset, loop mode, tray behaviour and window size/position
- Portable mode: a `ClickForMe.portable` file next to the app (or `CLICKFORME_PORTABLE=1`) keeps settings, presets and logs beside it
- Recording details: title, notes and tags, saved in the recording file and edited in a Recording Details panel
- Playback presets: save, apply, delete, import and export named playback options (`.cfm-presets.json`)
- Step editing: move a step up or down (`Alt+Up` / `Alt+Down`) or duplicate it (`Ctrl+D`)
- Drag and drop a `.cfm.json` file onto the window to load it (Windows)
- Tray icon with an optional minimize-to-tray on close, and a tray menu to show, play/stop or quit (Windows)
- First-run quick tour and a **Quick Tour** button
- Rotating log file and crash logging, including errors raised inside UI callbacks
- Japanese, Simplified Chinese, Korean and Polish translations (machine translated, awaiting native review)
- Kreosus support link; support buttons without a link are hidden
- Pull request template and clearer bug report fields

### Changed

- Recording files are now written as format version 2. Version 1 files still load, but **ClickForMe 0.1.0 cannot open files saved by this version**
- Recording, settings and preset files are saved atomically, so a crash or a locked file can no longer leave a half-written file
- The UI moved from one 889-line module into a composition root, per-flow controllers, a view, layout builders and small pure helper modules
- Translations moved from one large catalog into one module per language under `clickforme/locales/`
- UI fonts and mouse-wheel scrolling are chosen per platform; the Windows look is unchanged
- The package version is now read from `clickforme.__version__`
- Removed the Windows low-level side-button hook: it never installed on 64-bit Python, and side buttons were already recorded through pynput, which still handles them

### Fixed

- Loading a recording and saving it again no longer drops its title, notes and tags
- Entering a non-numeric random offset no longer leaves the app stuck in the playing state
- On macOS, recorded `Cmd` shortcuts replayed as bare letters
- On macOS and Linux, one scroll notch replayed as 120 lines
- A single unpaired surrogate character in recording text could empty an existing recording file on save
- Unsupported recording versions were reported as "version must be an integer"
- Several Turkish, French, German, Spanish, Italian and Russian strings that had lost their native characters or stayed in English

## [0.1.0] - 2026-03-20

### Added

- Initial Tkinter desktop UI for recording, editing, saving, loading, and replaying actions
- Save and load support for `.cfm.json` recording files
- Validation for malformed or incomplete recording payloads
- Multi-monitor-aware coordinate playback helpers
- Playback pause and resume controls
- Mouse button support for left, right, middle, and standard side buttons
- Scroll recording and playback
- Keyboard key and hotkey chord recording and playback
- Input backend architecture with generic, Windows, macOS, and Linux entry points
- Translation catalog with multi-language UI support
- Baseline automated tests for serializer, recorder, player, screen utilities, Windows backend helpers, and translation completeness
- GitHub Actions CI workflow for syntax checks and automated tests

### Changed

- Refactored the UI into smaller helper modules for actions, storage, and selection editing
- Moved translation data out of `ui.py` into a dedicated `i18n.py` module
- Standardized local testing on `pytest`
- Added packaging metadata via `pyproject.toml`

### Fixed

- Improved playback error handling and user-facing validation flow
- Normalized control-character hotkeys from global input so combinations like `Ctrl+C` and `Ctrl+V` record correctly in external apps
- Prevented repeated held-key events from flooding the recorder
