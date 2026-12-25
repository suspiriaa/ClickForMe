# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for ClickForMe on Windows, macOS and Linux.

Builds a windowed, one-folder app for the platform it runs on:

- Windows: dist/ClickForMe/ClickForMe.exe plus _internal/
- macOS:   dist/ClickForMe.app (and the dist/ClickForMe folder it is built from)
- Linux:   dist/ClickForMe/ClickForMe plus _internal/

See docs/packaging.md for why one-folder and not onefile. Normally run through
scripts/build_release.py; directly:

    python -m PyInstaller --noconfirm --clean packaging/clickforme.spec
"""

import ast
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"
LOGOS = ROOT / "logos"

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"

APP_NAME = "ClickForMe"
DISPLAY_NAME = "Click For Me"
BUNDLE_ID = "io.github.suspiriaa.clickforme"
# Only the logos the UI loads at runtime; cfm-app-logo.png (4096 px) stays out.
RUNTIME_LOGOS = ("app-logo.png", "app-logo-header.png")
ICON_FILE = LOGOS / ("app-logo.ico" if IS_WINDOWS else "app-logo.icns")


def read_version() -> str:
    module = ast.parse((SRC / "clickforme" / "__init__.py").read_text(encoding="utf-8"))
    for node in module.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "__version__" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("clickforme.__version__ not found")


def version_tuple(version: str) -> tuple[int, int, int, int]:
    numbers = [int(part) for part in re.findall(r"\d+", version.split("+")[0])[:3]]
    return tuple((numbers + [0, 0, 0, 0])[:4])


def warn(message: str) -> None:
    # A missing logo must not break the build: the app starts without it.
    print(f"WARNING: {message}")


def windows_version_info(version: str):
    from PyInstaller.utils.win32 import versioninfo as vi

    numbers = version_tuple(version)
    return vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            vi.StringFileInfo([
                vi.StringTable("040904B0", [
                    vi.StringStruct("CompanyName", "Tonuce"),
                    vi.StringStruct("FileDescription", "ClickForMe click recorder"),
                    vi.StringStruct("FileVersion", version),
                    vi.StringStruct("InternalName", APP_NAME),
                    vi.StringStruct("LegalCopyright", "MIT License"),
                    vi.StringStruct("OriginalFilename", f"{APP_NAME}.exe"),
                    vi.StringStruct("ProductName", APP_NAME),
                    vi.StringStruct("ProductVersion", version),
                ])
            ]),
            vi.VarFileInfo([vi.VarStruct("Translation", [0x0409, 1200])]),
        ],
    )


def platform_hidden_imports() -> list[str]:
    # pynput (and pystray on Windows) pick their backend at runtime.
    if IS_WINDOWS:
        return ["pynput.keyboard._win32", "pynput.mouse._win32", "pystray._win32"]
    if IS_MACOS:
        # macos_compat checks pynput._info's version before patching; pynput never imports it.
        return ["pynput.keyboard._darwin", "pynput.mouse._darwin", "pynput._info"]
    # python-xlib loads its connection and extension modules (RandR, XTest,
    # RECORD) by name, so PyInstaller cannot see them.
    return ["pynput.keyboard._xorg", "pynput.mouse._xorg", *collect_submodules("Xlib")]


VERSION = read_version()

datas = []
for name in RUNTIME_LOGOS:
    path = LOGOS / name
    if path.is_file():
        datas.append((str(path), "logos"))
    else:
        warn(f"{path} is missing; the build will have no {name}")

icon = None
if IS_WINDOWS or IS_MACOS:  # Linux executables carry no icon
    icon = [str(ICON_FILE)] if ICON_FILE.is_file() else None
    if icon is None:
        warn(f"{ICON_FILE} is missing; the app will use the default icon")

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=platform_hidden_imports(),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Pillow ships only on Windows, where pystray needs it for the tray icon. Its
    # AVIF, WebP and FreeType parts (about 10 MB) are optional imports the app never
    # uses. pyscreeze imports NumPy and OpenCV optionally; the app takes no screenshots.
    excludes=[
        "PIL._avif", "PIL.AvifImagePlugin", "PIL._webp", "PIL.WebPImagePlugin", "PIL._imagingft",
        "numpy", "cv2", "pytest", "_pytest",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX-packed binaries trip antivirus heuristics more often.
    console=False,
    icon=icon,
    version=windows_version_info(VERSION) if IS_WINDOWS else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)

if IS_MACOS:
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=icon[0] if icon else None,
        bundle_identifier=BUNDLE_ID,
        version=VERSION,
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": DISPLAY_NAME,
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHumanReadableCopyright": "MIT License",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            # Shown if macOS asks before ClickForMe sends events to other apps.
            "NSAppleEventsUsageDescription": (
                "Click For Me replays the clicks and keys you recorded in other apps."
            ),
            # Accessibility and Input Monitoring have no Info.plist description key:
            # macOS shows its own prompt and the user enables ClickForMe in
            # System Settings > Privacy & Security (see docs/packaging.md).
        },
    )
