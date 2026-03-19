# ClickForMe Roadmap

## Vision
ClickForMe is a lightweight Windows utility for recording and replaying simple mouse-click workflows with editable timing, screen-aware playback, and practical desktop ergonomics.

## MVP

- Global hotkeys for record, stop, play, and clear
- Mouse click recording with per-step delay tracking
- Editable delays in the desktop UI
- Save and load `.cfm.json` recording files
- Resolution-aware and multi-monitor-aware playback
- Optional human-like movement variation
- Basic error handling and status feedback

## Post-MVP

- Better packaging for Windows executable distribution
- Tray icon support and minimize-to-tray behavior
- Import/export presets
- Per-recording metadata such as title, notes, and tags
- Pause and resume playback
- Optional keyboard action support
- Theme polish and accessibility improvements

## Nice-to-Have

- Localization packs beyond the default languages
- Drag-and-drop loading for recording files
- Simple onboarding overlay for first-time users
- Portable mode for running without installation

## Suggested Issue Ideas

1. Add unit tests for serializer and screen coordinate conversion
2. Add JSON schema validation for `.cfm.json` recording files
3. Improve playback status feedback and error handling
4. Implement Windows tray icon support
5. Add packaging metadata for Windows executable builds
6. Add CI for linting and smoke tests
7. Document contributor setup and release workflow
8. Add drag-and-drop loading for recording files
9. Add per-recording metadata such as title and notes
10. Add pause and resume support during playback
