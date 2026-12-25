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
- Playback presets with import and export
- Step editing: move up, move down, and duplicate
- Tray icon with minimize-to-tray, drag-and-drop loading, and a first-run quick tour (Windows)
- Twelve UI languages, one translation module per language
- Windows, macOS (experimental), and Linux (experimental) builds with PyInstaller
- CI on Windows, macOS, and Linux, and a tag-triggered release workflow with a packaged-app smoke test
- Rotating log file and crash logging for the packaged app
- UI split into a composition root, per-flow controllers, a view, layout builders, and pure helper modules with automated tests

## Next Priorities

- Confirm the macOS build on real hardware, including the startup workaround that reads the keyboard layout on the main thread for pynput (see [packaging.md](packaging.md#keyboard-listener-on-macos-14-and-later)), then make its release smoke test blocking
- Measure the right-hand cards on a real Mac: with the larger macOS text font the Recording Details card (and the presets card's 28-character fields) can widen the right column. A Windows simulation at 72 dpi with a 16 pt TkTextFont reproduces the runner's 301 px presets card, while the editor card stays at 290-312 px
- Tray icon and drag and drop on macOS and Linux. On Linux the tray needs AppIndicator through the system's PyGObject, so it belongs in a distribution package (deb, Flatpak or AUR); pystray's dependency-free xorg backend has no menu and stays invisible without an XEmbed tray. Drag and drop needs the native tkdnd extension.
- Plural-aware strings (English shows "1 monitors detected") and a wider Button column for long labels such as Russian hotkey names
- Native-speaker review for the Japanese, Chinese, Korean, and Polish translations and for the newer strings in every language
- Refresh screenshots and demo GIFs for the new UI
- Collect real vendor-mouse data with `scripts/raw_input_probe.py` before deciding on vendor-specific button support (see [raw-input-spike.md](raw-input-spike.md#the-probe))

## Later Improvements

- Code signing for Windows and notarization for macOS
- Wayland support on Linux, where global input capture is restricted
- Playback speed multiplier
- Multi-select editing in the action list

## Suggested Issue Ideas

1. Native-speaker translation review for one language
2. Refresh screenshots and demo GIFs
3. Collect raw input data from vendor mice with extra side buttons
4. Add a playback speed multiplier
5. Test the macOS build and report what works
6. Investigate Windows code signing options for an open-source project
