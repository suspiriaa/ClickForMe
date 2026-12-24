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

### Checking a build

`ClickForMe.exe --self-test` checks a build without any clicks. It imports the UI
modules, shows the tray icon, confirms Windows registered it, triggers its Quit
item, and exits with code 0 on success or 1 on failure. The details go to the
log file (see [Logs](#logs)). To keep that log out of `%APPDATA%`, run it in
portable mode:

```powershell
$env:CLICKFORME_PORTABLE = '1'
(Start-Process dist\ClickForMe\ClickForMe.exe --self-test -PassThru -Wait).ExitCode
Get-Content dist\ClickForMe\logs\clickforme.log
```

### What is left out on purpose

`packaging/clickforme.spec` bundles Pillow, because pystray needs it to turn the
PNG logo into the tray icon. It leaves out Pillow's AVIF, WebP and FreeType
extensions (about 10 MB), plus NumPy and OpenCV, which pyautogui only needs for
screenshots and image search. If a feature starts using `pyautogui.screenshot()`,
`locateOnScreen()` or `ImageFont`, remove the matching entries from `excludes`.

### Changing the icon

`logos/app-logo.ico` is generated from `logos/app-logo.png` and committed. After
changing the PNG, regenerate it (Pillow is installed with the project on Windows):

```powershell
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
back to defaults and writes a warning to the log.

> The UI does not read or write settings yet; that wiring is planned next.

## Logs

The app writes `clickforme.log` to a `logs` folder next to the settings:

- **Normal mode:** `%APPDATA%\ClickForMe\logs\clickforme.log`
- **Portable mode:** `logs\clickforme.log` next to `ClickForMe.exe`

If that folder cannot be written (for example a portable copy on read-only
media), the log goes to `%TEMP%\ClickForMe\logs\` instead. The file rotates at
512 KB and keeps three old copies (`clickforme.log.1` to `.3`), so it stays under
2 MB. It is UTF-8 text.

The log records startup (version, portable mode, log location), warnings such as
an ignored settings value, and the full traceback of any crash, including crashes
in background threads. When a user reports a bug, ask for this file.

When run from source, warnings and errors also appear in the console. The
packaged app has no console.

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
   `__version__`, builds on `windows-latest`, runs `--self-test` on the build
   (for now a failure only adds a warning to the run), and creates a **draft** GitHub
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
