# Packaging and Releases

How the Windows build of ClickForMe is made, how portable mode works, and how a
release is cut.

## What gets built

`scripts/build_windows.ps1` runs PyInstaller with `packaging/clickforme.spec` and
writes to `dist/`:

| Output | What it is |
| --- | --- |
| `dist/ClickForMe/ClickForMe.exe` | The app, with its `_internal/` folder next to it |
| `dist/ClickForMe-<version>-win64.zip` | Portable zip of the `ClickForMe/` folder |
| `dist/ClickForMe-<version>-win64.zip.sha256` | SHA-256 checksum of the zip |

The build is windowed (no console), carries the app icon and Windows version
information, and bundles `logos/app-logo.png` and `logos/app-logo-header.png`.
If a logo is missing the build prints a warning and goes on; the app then starts
without it.

### Why one folder and not a single exe

- **Startup:** a onefile exe unpacks about 30 MB to `%TEMP%` on every launch.
- **Antivirus:** a self-extracting exe that also hooks the mouse and keyboard is
  exactly what antivirus heuristics flag. One-folder builds trigger this less.
- **Portable mode:** settings live next to a stable exe folder. A onefile build
  runs from a temporary folder that is deleted on exit.

The cost is that users unzip a folder instead of downloading one file.

## Build locally

Requirements: Windows and Python 3.11 or newer (CI uses 3.12).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev,build]
.\scripts\build_windows.ps1
```

The script uses `.venv\Scripts\python.exe` when it exists. Options:

- `-Python <path>` builds with another interpreter.
- `-SkipTests` skips `pytest`.

If PowerShell refuses to run the script, start it with
`powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1`.

Each run deletes `build/pyinstaller/` and `dist/` first. Run the result with
`dist\ClickForMe\ClickForMe.exe`; the exe must stay in its folder next to `_internal/`.

### What is left out on purpose

`packaging/clickforme.spec` excludes Pillow, NumPy and OpenCV. pyautogui only needs
them for screenshots and image search, which ClickForMe does not use. If a
feature starts using `pyautogui.screenshot()` or `locateOnScreen()`, remove them
from `excludes`.

### Changing the icon

`logos/app-logo.ico` is generated from `logos/app-logo.png` and committed, so
builds do not need Pillow. After changing the PNG:

```powershell
.\.venv\Scripts\python.exe -m pip install pillow
.\.venv\Scripts\python.exe scripts\generate_icon.py
```

## Where settings are stored

`clickforme.settings` keeps a `settings.json` file:

- **Normal mode:** `%APPDATA%\ClickForMe\settings.json`
- **Portable mode:** next to `ClickForMe.exe` (from source: the repository root)

Portable mode is on when either of these is true:

- an empty file named `ClickForMe.portable` sits next to `ClickForMe.exe`
- the environment variable `CLICKFORME_PORTABLE` is `1`, `true`, `yes` or `on`

The release zip does not include the marker, so settings go to `%APPDATA%` by
default and survive moving to a new version's folder. To run from a USB stick,
create `ClickForMe.portable` in the unzipped `ClickForMe` folder. The folder must
be writable.

A missing, unreadable or invalid settings file never stops the app: it falls
back to defaults and logs a warning.

> The UI does not read or write settings yet; that wiring is planned next.

## Cut a release

1. Set the version in `src/clickforme/__init__.py` (`__version__`). It is the
   only place the version is defined; `pyproject.toml` reads it from there.
2. Update `CHANGELOG.md` and add `docs/release-notes-v<version>.md`.
3. Work through [release-checklist.md](release-checklist.md).
4. Commit, then tag and push:

   ```powershell
   git tag v0.2.0
   git push origin v0.2.0
   ```

5. The **Release** workflow runs the tests, checks that the tag matches
   `__version__`, builds on `windows-latest`, and creates a **draft** GitHub
   Release with the zip and its `.sha256` attached. It uses
   `docs/release-notes-<tag>.md` as the notes when that file exists, and
   generated notes otherwise. Tags like `v0.2.0a1`, `v0.2.0b2` or `v0.2.0rc1` are
   marked as pre-releases.
6. Download the zip from the draft, test it on a clean Windows machine, and
   publish the draft.

To test the workflow without a tag, run **Actions → Release → Run workflow**. It
builds and attaches the zip as a workflow artifact, but creates no release.

If a release for the tag already exists, the workflow replaces its zip and
checksum and leaves the notes alone.

## Known limitations

- The exe is not code-signed. Windows SmartScreen may show "Windows protected
  your PC"; users choose **More info → Run anyway**. Some antivirus products may
  flag the global mouse and keyboard hooks.
- Only Windows builds exist. macOS and Linux users run from source.
