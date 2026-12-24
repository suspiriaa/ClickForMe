# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog, adapted to match the current stage of the project.

## [Unreleased]

### Added

- Windows build: a PyInstaller spec and `scripts/build_windows.ps1` produce `ClickForMe.exe` plus a portable `ClickForMe-<version>-win64.zip` with a `.sha256` checksum
- Release workflow: pushing a `v*` tag runs the tests, builds the app, smoke-tests it with `--self-test` and attaches the zip to a draft GitHub Release
- Persistent settings for language, human-like clicks, random offset, loop mode and window size/position, stored in `%APPDATA%\ClickForMe`
- Portable mode: a `ClickForMe.portable` file next to the executable (or `CLICKFORME_PORTABLE=1`) keeps settings and logs beside the app
- Recording details: title, notes and tags are stored in the recording file and edited in a new Recording Details panel
- Playback presets core with import and export (`.cfm-presets.json`)
- System tray controller and drag-and-drop loading modules (UI wiring in progress)
- First-run quick tour dialog
- Rotating log file and crash logging for the packaged app
- Japanese, Simplified Chinese, Korean and Polish translations (machine translated, awaiting native review)
- Kreosus support link
- Pull request template and clearer bug report fields

### Changed

- Recording files are now written as format version 2. Version 1 files still load, but **older ClickForMe releases cannot open files saved by this version**
- Recording files are saved atomically, so a crash or a locked file can no longer leave a half-written recording
- The UI was split from one 889-line module into a controller, view, layout builders and small pure helper modules
- Translations moved from one large catalog into one module per language under `clickforme/locales/`
- The package version is now read from `clickforme.__version__`

### Fixed

- Loading a recording and saving it again no longer drops its title, notes and tags
- Entering a non-numeric random offset no longer leaves the app stuck in the playing state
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
