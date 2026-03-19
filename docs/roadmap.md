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
- Multi-language UI support with a maintainable translation catalog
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

- Additional localization packs and translation review passes
- Drag-and-drop loading for recording files
- Simple onboarding overlay for first-time users
- Portable mode for running without installation

## Suggested Issue Ideas

1. Add unit tests for serializer and screen coordinate conversion
2. Add JSON schema validation for `.cfm.json` recording files
3. Add localization QA checks and translation review workflow
4. Improve playback status feedback and error handling
5. Implement Windows tray icon support
6. Add packaging metadata for Windows executable builds
7. Add CI for linting and smoke tests
8. Document contributor setup and release workflow
9. Add drag-and-drop loading for recording files
10. Add pause and resume support during playback
