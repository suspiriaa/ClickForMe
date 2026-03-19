# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog, adapted to match the current stage of the project.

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
