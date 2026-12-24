# Smoke Test Checklist

Use this checklist after meaningful UI or playback changes and before releases. Copy it into the release issue or pull request and tick items as you go. Sections marked **(Windows)** need Windows; the rest also apply to the macOS and Linux builds.

## Environment

- [ ] Create and activate a local virtual environment
- [ ] Install the project with test extras: `.\.venv\Scripts\python.exe -m pip install -e .[dev]`
- [ ] `.\.venv\Scripts\python.exe -m pytest` passes
- [ ] Launch from source: `.\.venv\Scripts\python.exe app.py`

## Startup

- [ ] The main window opens without errors, with the app icon and header logo
- [ ] The status text shows the ready message with the `F6`, `F7`, `F8` and `F10` hotkeys
- [ ] On a fresh settings folder, the quick tour opens by itself shortly after start

## Settings and Portable Mode

- [ ] Change the language, human-like clicks, random offset, loop and the window size and position, close the app, and start it again: every value comes back
- [ ] Settings are in `%APPDATA%\ClickForMe\settings.json`
- [ ] With human-like clicks on, type an invalid random offset (`abc`, `51`) and press `F8`: the app reports it instead of playing, and a restart brings back the last valid value
- [ ] Put an empty `ClickForMe.portable` file next to `ClickForMe.exe` (or `app.py`): the window shows the portable badge, and `settings.json` and `logs\` appear next to it
- [ ] Remove the marker: the app goes back to `%APPDATA%\ClickForMe`
- [ ] A broken `settings.json` (for example `{`) does not stop the app; it starts with defaults and logs a warning

## Recording and Playback

- [ ] `F6` starts recording; left, right and middle clicks, scrolls, single keys and a hotkey chord such as `Ctrl+C` are captured
- [ ] `F7` stops recording, and the actions appear in the list with monitor labels and positions
- [ ] `F8` plays and stops; `F10` pauses and resumes; `F9` clears the list
- [ ] Loop, human-like clicks and random offset visibly change playback
- [ ] Playback still hits sensible positions after changing the monitor layout

## Editing Actions

- [ ] Select an action, change its delay, and the table updates
- [ ] Delete the selected action, and the steps renumber
- [ ] **Move Up** / **Move Down** and `Alt+Up` / `Alt+Down` reorder the selected action, and the selection follows it
- [ ] **Duplicate** and `Ctrl+D` insert a copy right after the selected action
- [ ] The first action cannot move up, and the last cannot move down

## Recording Details, Save and Load

- [ ] Enter a title, notes and tags (`Work, work, Daily`), then press **Apply Details**: the tags become `work, daily`
- [ ] Save to a `.cfm.json` file, clear the list, and load it back: actions, delays, title, notes, tags and the created and updated times all return
- [ ] Load the file and save it again: title, notes and tags are kept, and only the updated time changes
- [ ] Open a recording saved by ClickForMe 0.1.0 (or a copy with `"version": 1` and no `metadata` block): it loads, with empty details
- [ ] Loading a broken or non-recording file shows an error dialog and keeps the current list

## Drag and Drop (Windows)

- [ ] Drop one `.cfm.json` file on the window: it loads as if opened with **Load File**
- [ ] Drop two files: the status says to drop one file at a time, and nothing loads
- [ ] Drop a `.txt` or `.json` file: the status says only `.cfm.json` files can be dropped
- [ ] Drop a file while recording or playing: the status asks you to stop first, and nothing loads

## Playback Presets

- [ ] Set human-like clicks, a random offset and loop, type a name, and press **Save Preset**: it appears in the list
- [ ] Change the options, choose the preset and press **Apply**: the options return, and the human-like clicks card updates
- [ ] Save again under the same name: the preset is updated, not duplicated
- [ ] **Delete** removes the selected preset; **Apply** or **Delete** with nothing selected asks you to select one
- [ ] **Export...** writes a `.cfm-presets.json` file; **Import...** of that file adds the presets, numbering clashing names (`Farm (2)`)
- [ ] Importing a `.cfm.json` recording or a broken file shows a clear error and changes nothing
- [ ] Presets survive a restart (`presets.json` in the settings folder)
- [ ] Applying a preset is refused while recording or playing

## Tray (Windows)

- [ ] With **Minimize to tray on close** on, closing the window hides it to the tray, shows the "still running" notice, and hotkeys keep working
- [ ] The tray menu's **Show ClickForMe** brings the window back, **Play / Stop** toggles playback, and **Quit** exits
- [ ] With the option off, closing the window exits the app
- [ ] The option is remembered after a restart

## Quick Tour

- [ ] The first-run tour steps through all four pages with **Next** and **Back**, and **Got it** closes it for good (it does not open on the next start)
- [ ] **Skip**, `Esc` or the close button also stop it opening on later starts
- [ ] The **Quick Tour** button opens it again at any time
- [ ] Changing the language while the tour is open relabels it

## Languages

- [ ] Switch through all 12 languages (TR, EN, DE, ES, RU, FR, IT, PT, JA, ZH, KO, PL): the window rebuilds without errors, and no key names (`btn_save`) or English leftovers appear
- [ ] In JA, ZH and KO, text renders without boxes, and stat cards, buttons and the quick tour show no clipped or stranded lines
- [ ] The tray menu follows the language change

## Packaged Build (Windows)

- [ ] Unzip `ClickForMe-<version>-win64.zip`; its SHA-256 matches the `.sha256` file (`Get-FileHash <zip> -Algorithm SHA256`)
- [ ] `ClickForMe.exe` starts from the unzipped folder; on a machine that has not seen it, SmartScreen's **More info** → **Run anyway** gets past the warning
- [ ] `ClickForMe.exe --self-test` exits with code `0` (`$LASTEXITCODE` in PowerShell)
- [ ] Repeat **Settings and Portable Mode** and **Tray** with the exe

## Logs

- [ ] `%APPDATA%\ClickForMe\logs\clickforme.log` (or `logs\` next to the exe in portable mode) records the start-up line with version, portable mode and log path
- [ ] Warnings from the checks above (broken settings, invalid offset) appear in the log
- [ ] The log rotates at 512 KB and keeps three old copies

## Current Automated Smoke Result

- 2026-03-19: App startup smoke test passed by launching `ClickForMeApp`, running the Tkinter event loop briefly, and closing cleanly
- 2026-03-19: Language-switch smoke test passed across all configured language options
- Since 0.2.0, every `v*` tag also runs `ClickForMe.exe --self-test` on the release build in CI
