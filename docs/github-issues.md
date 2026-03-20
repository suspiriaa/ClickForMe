# GitHub Issue Drafts

Use these drafts to create the first public issues in GitHub.

## Recommended Labels

Create these labels first in GitHub:

- `bug`
- `enhancement`
- `good first issue`

## Issue 1

Title: `Build a Windows executable packaging flow`

Labels:

- `enhancement`

Body:

```md
## Summary

Add a packaging workflow so ClickForMe can be distributed as a Windows executable for non-technical users.

## Motivation

The app is already usable from source, but the current distribution path still requires a local Python setup. A packaged build is the next major usability step.

## Scope

- choose a packaging tool such as PyInstaller
- add the build configuration for ClickForMe
- verify the packaged app starts correctly
- verify global hotkeys, playback, and file save/load still work
- document the packaging command in the repository

## Acceptance Criteria

- a documented command exists to build a Windows executable
- the packaged app starts on a clean Windows environment
- recording, playback, save, and load work in the packaged build
```

## Issue 2

Title: `Add drag-and-drop loading for .cfm.json files`

Labels:

- `enhancement`

Body:

```md
## Summary

Allow users to drag a `.cfm.json` file onto the app window to load a recording.

## Motivation

This would make the desktop workflow faster and reduce friction for common load operations.

## Scope

- detect supported file drops on the main window
- validate that the file extension is supported
- reuse the existing serializer and load validation flow
- show a clear error if the file is invalid

## Acceptance Criteria

- dragging a valid `.cfm.json` file into the app loads the recording
- invalid files show a user-friendly error
- the existing menu/button based load flow keeps working
```

## Issue 3

Title: `Add UI-focused tests for extracted helper modules`

Labels:

- `good first issue`
- `enhancement`

Body:

```md
## Summary

Expand automated coverage for helper modules extracted from `ui.py`, especially selection and storage logic.

## Motivation

The project already has baseline regression tests, but the UI helper modules still have limited direct coverage.

## Scope

- add tests for `ui_selection.py`
- add tests for `ui_storage.py`
- verify action editing flows such as delay updates and delete behavior
- verify serializer-backed load/save helpers handle success and validation errors correctly

## Acceptance Criteria

- helper module tests run in `pytest`
- failure cases are covered as well as happy paths
- no existing test coverage regresses
```

## Issue 4

Title: `Explore raw input handling for vendor-specific mouse buttons`

Labels:

- `enhancement`

Body:

```md
## Summary

Investigate a lower-level input path for extra mouse buttons that do not appear through the current standard event flow.

## Motivation

Some vendor-specific mouse buttons are not exposed through the current input stack, which limits automation coverage for certain devices.

## Scope

- research Windows raw input options for extra mouse buttons
- compare raw input behavior with the current backend approach
- document technical tradeoffs and limitations
- if practical, add an experimental implementation behind the Windows backend

## Acceptance Criteria

- the repository documents what was tested and what was learned
- the project has a clear next step for vendor-specific mouse input support
- any prototype remains stable for standard mouse input
```

## Issue 5

Title: `Add tray icon and minimize-to-tray behavior`

Labels:

- `enhancement`

Body:

```md
## Summary

Add a system tray icon and support minimizing ClickForMe to the tray instead of closing the app window.

## Motivation

This would make the app more practical for longer-running desktop workflows.

## Scope

- add a tray icon entry point
- support hiding the main window to tray
- provide restore and exit actions from the tray menu
- make sure playback and hotkeys remain understandable while minimized

## Acceptance Criteria

- the app can be minimized to the tray
- the tray menu can restore and exit the app
- the normal close flow remains predictable
```
