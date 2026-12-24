# ClickForMe Roadmap

## Vision

ClickForMe is a lightweight desktop utility for recording and replaying simple click workflows with editable timing, screen-aware playback, and practical desktop ergonomics.

## Current Baseline

- Global hotkeys for record, stop, play, clear, and pause/resume
- Mouse click, scroll, keyboard key, and hotkey chord recording with per-step delays
- Editable delays in the desktop UI
- Save and load `.cfm.json` recording files (format version 2, with title, notes, and tags)
- Validation for malformed recording files, and atomic saves that never leave a half-written file
- Resolution-aware and multi-monitor-aware playback
- Optional human-like movement variation
- Persistent settings with an opt-in portable mode
- Playback presets with import and export (core module)
- Twelve UI languages, one translation module per language
- Windows executable and portable zip built with PyInstaller
- Tag-triggered release workflow with a packaged-app smoke test
- Rotating log file and crash logging for the packaged app
- UI split into a controller, view, layout builders, and pure helper modules with automated tests

## In Progress

- Tray icon with minimize-to-tray, drag-and-drop loading, and the first-run quick tour: modules are done, UI wiring is in progress
- Playback presets panel in the UI
- macOS and Linux builds: cross-platform screen handling, a three-OS CI test matrix, and per-platform release archives

## Next Priorities

- Run the release workflow on GitHub once as a dry run, then cut the first multi-platform release
- Native-speaker review for the Japanese, Chinese, Korean, and Polish translations and for the newer strings in every language
- Refresh screenshots and demo GIFs for the new UI
- Collect real vendor-mouse data with a raw input probe before deciding on vendor-specific button support (see [raw-input-spike.md](raw-input-spike.md))

## Later Improvements

- Code signing for Windows and notarization for macOS
- Wayland support on Linux, where global input capture is restricted
- Per-step editing beyond delays, such as moving or duplicating actions
- Playback speed multiplier

## Suggested Issue Ideas

1. Native-speaker translation review for one language
2. Refresh screenshots and demo GIFs
3. Collect raw input data from vendor mice with extra side buttons
4. Add a playback speed multiplier
5. Add move up / move down / duplicate for recorded actions
6. Investigate Windows code signing options for an open-source project
