# ClickForMe v0.1.0

Initial public release candidate for the ClickForMe desktop utility.

## Highlights

- Record, edit, save, load, and replay desktop click workflows
- Multi-monitor-aware playback with proportional coordinate targeting
- Mouse button, scroll, keyboard key, and hotkey chord support
- Playback pause and resume controls
- `.cfm.json` validation with clearer load failures
- Baseline automated tests and GitHub Actions CI

## Notes

- Standard mouse buttons, scroll, and common keyboard input are supported today
- Vendor-specific HID-only mouse buttons are still best-effort until a raw input layer is added
- The current app ships as a Python desktop project; executable packaging is planned next
