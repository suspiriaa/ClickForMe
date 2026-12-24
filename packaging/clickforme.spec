# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Windows build of ClickForMe.

Builds a windowed, one-folder app (dist/ClickForMe/ClickForMe.exe plus an
_internal/ folder). See docs/packaging.md for why one-folder and not onefile.

Normally run through scripts/build_windows.ps1; directly:

    python -m PyInstaller --noconfirm --clean packaging/clickforme.spec
"""

import ast
import re
from pathlib import Path

from PyInstaller.utils.win32 import versioninfo as vi

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"
LOGOS = ROOT / "logos"

APP_NAME = "ClickForMe"
# Only the logos the UI loads at runtime; cfm-app-logo.png (4096 px) stays out.
RUNTIME_LOGOS = ("app-logo.png", "app-logo-header.png")
ICON_FILE = LOGOS / "app-logo.ico"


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


VERSION = read_version()
VERSION_TUPLE = version_tuple(VERSION)

datas = []
for name in RUNTIME_LOGOS:
    path = LOGOS / name
    if path.is_file():
        datas.append((str(path), "logos"))
    else:
        warn(f"{path} is missing; the build will have no {name}")

icon = [str(ICON_FILE)] if ICON_FILE.is_file() else None
if icon is None:
    warn(f"{ICON_FILE} is missing; the exe will use the default icon")

version_info = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=VERSION_TUPLE, prodvers=VERSION_TUPLE),
    kids=[
        vi.StringFileInfo([
            vi.StringTable("040904B0", [
                vi.StringStruct("CompanyName", "Tonuce"),
                vi.StringStruct("FileDescription", "ClickForMe click recorder"),
                vi.StringStruct("FileVersion", VERSION),
                vi.StringStruct("InternalName", APP_NAME),
                vi.StringStruct("LegalCopyright", "MIT License"),
                vi.StringStruct("OriginalFilename", f"{APP_NAME}.exe"),
                vi.StringStruct("ProductName", APP_NAME),
                vi.StringStruct("ProductVersion", VERSION),
            ])
        ]),
        vi.VarFileInfo([vi.VarStruct("Translation", [0x0409, 1200])]),
    ],
)

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    # pynput and pystray pick their backend at runtime; keep the Windows ones explicit.
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32", "pystray._win32"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Pillow stays: pystray needs it to turn the PNG logo into a tray icon. Its AVIF,
    # WebP and FreeType parts (about 10 MB) are optional imports the app never uses.
    # pyscreeze imports NumPy and OpenCV optionally; the app takes no screenshots.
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
    version=version_info,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)
