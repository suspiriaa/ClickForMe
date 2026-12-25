# Packaging and Releases

How ClickForMe is built for Windows, macOS and Linux, what each build needs on
the user's machine, how portable mode and logs work, how a release is cut, and
how to see download counts.

## Platform support

| Platform | Release file | Status | Notes |
| --- | --- | --- | --- |
| Windows 10 and 11, x64 | `ClickForMe-<version>-win64.zip` | Full | Tray icon included. Not code-signed: SmartScreen may warn. |
| macOS 11 or newer, Apple silicon | `ClickForMe-<version>-macos-arm64.zip` | Supported, no tray | Not signed or notarized: see [First launch on macOS](#first-launch-on-macos). Needs the Accessibility and Input Monitoring permissions. |
| Linux x86_64 with X11 | `ClickForMe-<version>-linux-x86_64.tar.gz` | Supported, no tray | X11 sessions only; see [Linux](#linux). Needs glibc 2.35 or newer. |

There is no build for Intel Macs; they can run ClickForMe from source.

### First launch on macOS

The app is not signed with an Apple Developer ID or notarized, so Gatekeeper
blocks the first launch. Unzip the download, move `ClickForMe.app` to
Applications, then:

- **macOS 14 and earlier:** Control-click (right-click) `ClickForMe.app`,
  choose **Open**, then **Open** again.
- **macOS 15 and later:** open it once and dismiss the warning, then go to
  **System Settings → Privacy & Security** and click **Open Anyway**.
- **Either, from Terminal:** `xattr -dr com.apple.quarantine /Applications/ClickForMe.app`

ClickForMe then needs two permissions in **System Settings → Privacy & Security**:

- **Accessibility**, to replay clicks and keys.
- **Input Monitoring**, to record clicks and keys and to react to the F6 to F10
  hotkeys.

macOS asks for them itself; Info.plist has no setting for their wording. After
granting them, quit and reopen ClickForMe. Because the app has no stable
signing identity, macOS may ask again after an update.

#### Keyboard listener on macOS 14 and later

pynput 1.7 and 1.8 read the current keyboard layout on their listener thread.
macOS 14 and later expect that call (the Text Input Sources API) on the main
thread and may abort the app when it comes from another thread. At startup,
before any listener starts, `clickforme.macos_compat` reads the layout once on
the main thread and makes pynput reuse it. The log says
`pynput macOS keyboard workaround applied`, or `NOT applied` with the reason;
it is not applied for an unchecked pynput version (outside 1.7 and 1.8), and the
app then runs with pynput's own behaviour. On macOS, `--self-test` fails with
`pynput-main-thread` when the workaround is not active. This has not yet been
confirmed on a real Mac.

Removing these steps takes an Apple Developer Program membership: the app would
be signed with a Developer ID certificate and notarized with `notarytool`. That
is not set up.

### Linux

Unpack and run:

```bash
tar -xzf ClickForMe-<version>-linux-x86_64.tar.gz
./ClickForMe/ClickForMe
```

- **X11 only.** In a Wayland session, global hotkeys and recording only see
  windows of X11 apps (XWayland), and playback may not reach native Wayland
  apps. Choose an "Xorg" or "X11" session on the login screen.
- **glibc 2.35 or newer:** Ubuntu 22.04, Debian 12, Fedora 36, Linux Mint 21 or
  newer. The build bundles Python and Tk; it uses the X11 and font libraries
  every desktop already has.
- Monitors come from X11 RandR, so multi-monitor layouts are detected.

## What gets built

`scripts/build_release.py` runs the tests, runs PyInstaller with
`packaging/clickforme.spec`, and packages the result for the platform it runs on.
The output goes to `dist/`:

| Platform | App | Archive |
| --- | --- | --- |
| Windows | `dist/ClickForMe/ClickForMe.exe` with `_internal/` | `ClickForMe-<version>-win64.zip` (a `ClickForMe/` folder) |
| macOS | `dist/ClickForMe.app` | `ClickForMe-<version>-macos-arm64.zip` (`ClickForMe/ClickForMe.app`) |
| Linux | `dist/ClickForMe/ClickForMe` with `_internal/` | `ClickForMe-<version>-linux-x86_64.tar.gz` (a `ClickForMe/` folder) |

Each archive gets a `.sha256` file next to it, and contains `LICENSE.txt`.

- **Windows:** the exe carries the app icon and Windows version information.
- **macOS:** the `.app` has the icon, bundle id `io.github.suspiriaa.clickforme`,
  and macOS 11 as its minimum version. PyInstaller signs it ad hoc. The zip is
  made with `ditto`, which keeps the bundle's symlinks and signature.
- **Linux:** the tarball keeps file modes and symlinks.

All builds are windowed and bundle `logos/app-logo.png` and
`logos/app-logo-header.png`. A missing logo only prints a warning; the app then
starts without it.

### Why one folder and not a single file

- **Startup:** a onefile build unpacks about 30 MB to a temp folder on every launch.
- **Antivirus:** a self-extracting exe that also hooks the mouse and keyboard is
  exactly what antivirus heuristics flag. One-folder builds trigger this less.
- **Portable mode:** settings live next to a stable app folder. A onefile build
  runs from a temporary folder that is deleted on exit.

The cost is that users unzip a folder instead of downloading one file.

## Build locally

Use Python 3.11 or newer (CI uses 3.12). Each platform builds only its own app.

**Windows** (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev,build]
.\scripts\build_windows.ps1
```

`build_windows.ps1` uses `.venv\Scripts\python.exe` when it exists and runs
`scripts/build_release.py` with it. `-Python <path>` picks another interpreter,
`-SkipTests` skips `pytest`. If PowerShell refuses to run the script, start it
with `powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1`.

**macOS:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev,build]"
.venv/bin/python scripts/build_release.py
```

**Linux** (Debian or Ubuntu packages shown):

```bash
sudo apt-get install libtk8.6 gcc xvfb xauth   # gcc builds pynput's evdev dependency
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev,build]"
xvfb-run -a .venv/bin/python scripts/build_release.py
```

`xvfb-run` is only needed without a desktop session: pynput needs an X server
even to be imported. Build on the oldest distribution you want to support. A
build only runs on its build machine's glibc version or newer.

Each run deletes `build/pyinstaller/` and `dist/` first. On Windows, `python scripts/run_hidden.py -- <command>` runs the tests or the app on a hidden desktop, so test windows never appear on screen.

### Checking a build

`--self-test` checks a build without any clicks. It does these checks:

- imports the UI modules
- lists the monitors
- on Windows, shows the tray icon, confirms Windows registered it, and triggers
  its Quit item

It exits with code 0 on success or 1 on failure, and writes details to the log
(see [Logs](#logs)). To run it on the build in `dist/` in portable mode and print
its log:

```bash
python scripts/build_release.py --smoke          # Linux without a desktop: xvfb-run -a python ...
```

### What is left out on purpose

Pillow is installed, and bundled, only on Windows: pystray needs it to turn the
PNG logo into the tray icon. Its AVIF, WebP and FreeType extensions (about 10 MB)
stay out. NumPy and OpenCV stay out on every platform; pyautogui only needs them
for screenshots and image search. If a feature starts using
`pyautogui.screenshot()`, `locateOnScreen()` or `ImageFont`, remove the matching
entries from `excludes` in the spec.

### Changing the icon

`logos/app-logo.ico` (Windows) and `logos/app-logo.icns` (macOS) are generated
from `logos/app-logo.png` and committed. After changing the PNG, regenerate both
(Pillow is installed with the project on Windows):

```powershell
.\.venv\Scripts\python.exe scripts\generate_icon.py
```

The `.icns` sizes above 256 px are upscaled from the 256 px PNG. A 1024 px
source would look sharper on Retina screens.

## Where settings are stored

`clickforme.settings` keeps a `settings.json` file in this folder:

| | Normal mode | Portable mode |
| --- | --- | --- |
| Windows | `%APPDATA%\ClickForMe` | next to `ClickForMe.exe` |
| macOS | `~/Library/Application Support/ClickForMe` | next to `ClickForMe.app` |
| Linux | `$XDG_CONFIG_HOME/ClickForMe` (usually `~/.config/ClickForMe`) | next to the `ClickForMe` executable |

When run from source, portable mode uses the repository root.

Portable mode is on when either of these is true:

- an empty file named `ClickForMe.portable` sits in that portable folder
- the environment variable `CLICKFORME_PORTABLE` is `1`, `true`, `yes` or `on`

The release archives do not include the marker, so settings go to the normal
folder by default and survive moving to a new version. To run from a USB stick,
create `ClickForMe.portable` next to the app. The folder must be writable.

A missing, unreadable or invalid settings file never stops the app: it falls
back to defaults and writes a warning to the log.

## Logs

The app writes `clickforme.log` to a `logs` folder inside the settings folder
above, for example `%APPDATA%\ClickForMe\logs\clickforme.log` on Windows. If that
folder cannot be written (for example a portable copy on read-only media), the
log goes to `ClickForMe/logs` in the temp folder (`%TEMP%` on Windows, `$TMPDIR`
on macOS, `/tmp` on Linux).

The file rotates at 512 KB and keeps three old copies (`clickforme.log.1` to
`.3`), so it stays under 2 MB. It is UTF-8 text.

The log records startup (version, portable mode, log location), warnings such as
an ignored settings value or an unavailable display API, and the full traceback
of any crash, including crashes in background threads. When a user reports a
bug, ask for this file.

When run from source, warnings and errors also appear in the console. The
packaged apps have no console.

## Cut a release

1. Set the version in `src/clickforme/__init__.py` (`__version__`). It is the
   only place the version is defined; `pyproject.toml` reads it from there.
2. Update `CHANGELOG.md` and add `docs/release-notes-v<version>.md`.
3. Work through [release-checklist.md](release-checklist.md).
4. Commit, then tag and push:

   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

5. The **Release** workflow builds on `windows-latest`, `macos-latest` (Apple
   silicon) and `ubuntu-22.04`. On each it does the following:
   - runs the tests and checks that the tag matches `__version__`
   - builds and archives the app
   - runs `--self-test` on the build. A failure stops the release on Windows and
     Linux. On macOS it only adds a warning for now, until a hosted Mac has been
     seen passing it; then set `smoke_required: true` for macOS in the workflow.
     On macOS the self-test also checks the
     [keyboard listener workaround](#keyboard-listener-on-macos-14-and-later).

   It then creates one **draft** GitHub Release with the three archives and their
   `.sha256` files. It publishes nothing unless all three platforms built.
   It uses `docs/release-notes-<tag>.md` as the notes when that file exists, and
   generated notes otherwise. Tags like `v0.2.0a1`, `v0.2.0b2` or `v0.2.0rc1` are
   marked as pre-releases.
6. Download each archive from the draft, test it on a clean machine of that
   platform, and publish the draft.

To test the workflow without a tag, run **Actions → Release → Run workflow**. It
builds all three and attaches them as workflow artifacts, but creates no
release.

If a release for the tag already exists, the workflow replaces its archives and
checksums and leaves the notes alone.

## Download counts

GitHub counts downloads of every file attached to a release (not of the
"Source code" archives). For the raw numbers:

```bash
gh api repos/suspiriaa/ClickForMe/releases \
  --jq '.[] | {tag: .tag_name, assets: [.assets[] | {name, download_count}]}'
```

For totals per release and platform:

```bash
python scripts/release_stats.py            # table
python scripts/release_stats.py --json     # for scripts
```

It uses the public GitHub API and needs no token, which allows 60 requests an
hour per IP address (one request covers 100 releases). Set `GITHUB_TOKEN` to raise
that to 5,000. Checksum downloads are left out of the totals. The counts include
repeated downloads and automated ones, so read them as a trend, not as a number
of users.

## Known limitations

- None of the builds are code-signed. Windows SmartScreen may show "Windows
  protected your PC"; users choose **More info → Run anyway**. macOS needs the
  steps in [First launch on macOS](#first-launch-on-macos). Some antivirus
  products may flag the global mouse and keyboard hooks.
- The tray icon exists only on Windows.
- Linux builds need an X11 session; Wayland sessions are not supported.
