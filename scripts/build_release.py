"""Build ClickForMe for the current platform and package it for release.

    python scripts/build_release.py                # run tests, build, archive
    python scripts/build_release.py --skip-tests
    python scripts/build_release.py --smoke        # run the built app's --self-test

Writes to dist/, next to the app itself:

    Windows  ClickForMe-<version>-win64.zip             (a ClickForMe/ folder)
    macOS    ClickForMe-<version>-macos-<arch>.zip      (ClickForMe/ClickForMe.app)
    Linux    ClickForMe-<version>-linux-<arch>.tar.gz   (a ClickForMe/ folder)

plus a .sha256 file for each archive. Run it with the Python that has the
project and its build extra installed (pip install -e .[dev,build]). On Linux
without a display, run --smoke under xvfb-run.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "ClickForMe"
DIST_DIR = ROOT / "dist"
WORK_DIR = ROOT / "build" / "pyinstaller"
SPEC_FILE = ROOT / "packaging" / "clickforme.spec"
RUNTIME_ASSETS = ("logos/app-logo.png", "logos/app-logo-header.png")
SMOKE_TIMEOUT_SECONDS = 60
_ARCH_NAMES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "aarch64"}


@dataclass(frozen=True)
class AppLayout:
    bundle: Path  # what goes into the archive
    executable: Path
    log_file: Path  # where --self-test logs in portable mode


def read_version(root: Path | None = None) -> str:
    root = ROOT if root is None else root
    module = ast.parse((root / "src" / "clickforme" / "__init__.py").read_text(encoding="utf-8"))
    for node in module.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "__version__" for t in node.targets):
            return str(ast.literal_eval(node.value))
    raise SystemExit("clickforme.__version__ not found")


def platform_tag(system: str | None = None, machine: str | None = None) -> str:
    system = sys.platform if system is None else system
    machine = platform.machine() if machine is None else machine
    arch = _ARCH_NAMES.get(machine.lower(), machine.lower())
    if system == "win32":
        return "win64" if arch == "x86_64" else f"win-{arch}"
    if system == "darwin":
        return f"macos-{arch}"
    return f"linux-{arch}"


def archive_name(version: str, tag: str, system: str | None = None) -> str:
    system = sys.platform if system is None else system
    extension = ".tar.gz" if system.startswith("linux") else ".zip"
    return f"{APP_NAME}-{version}-{tag}{extension}"


def app_layout(dist: Path, system: str | None = None) -> AppLayout:
    system = sys.platform if system is None else system
    if system == "darwin":
        bundle = dist / f"{APP_NAME}.app"
        # In portable mode the app writes next to the .app bundle (resources.app_dir).
        return AppLayout(bundle, bundle / "Contents" / "MacOS" / APP_NAME, dist / "logs" / "clickforme.log")
    bundle = dist / APP_NAME
    executable = bundle / (f"{APP_NAME}.exe" if system == "win32" else APP_NAME)
    return AppLayout(bundle, executable, bundle / "logs" / "clickforme.log")


def write_zip(folder: Path, archive: Path) -> None:
    """Zip ``folder`` under a single top-level folder of the same name."""
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                bundle.write(path, (Path(folder.name) / path.relative_to(folder)).as_posix())


def write_tar_gz(folder: Path, archive: Path) -> None:
    """Tar ``folder`` keeping file modes and symlinks (PyInstaller uses both on Linux).

    Owners are reset to root, so extracting as root does not create files owned
    by the build machine's user id.
    """

    def as_root(member: tarfile.TarInfo) -> tarfile.TarInfo:
        member.uid = member.gid = 0
        member.uname = member.gname = "root"
        return member

    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(folder, arcname=folder.name, filter=as_root)


def write_mac_zip(app_bundle: Path, license_file: Path, archive: Path) -> None:
    """Zip ClickForMe.app with ditto, which keeps its symlinks and code signature."""
    staging = archive.parent / "package" / APP_NAME
    shutil.rmtree(staging.parent, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        _run("Stage app bundle", ["ditto", str(app_bundle), str(staging / app_bundle.name)])
        shutil.copyfile(license_file, staging / "LICENSE.txt")
        _run("Create zip", ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(staging), str(archive)])
    finally:
        shutil.rmtree(staging.parent, ignore_errors=True)


def write_checksum(archive: Path) -> Path:
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_name(archive.name + ".sha256")
    checksum.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return checksum


def run_smoke_test(layout: AppLayout, timeout: float = SMOKE_TIMEOUT_SECONDS) -> int:
    """Run the built app with --self-test in portable mode; print its log; return its exit code."""
    if not layout.executable.is_file():
        print(f"Smoke test: {layout.executable} does not exist; build first.")
        return 1
    env = {**os.environ, "CLICKFORME_PORTABLE": "1"}
    try:
        result = subprocess.run([str(layout.executable), "--self-test"], env=env, timeout=timeout, check=False)
        exit_code = result.returncode
    except subprocess.TimeoutExpired:
        print(f"Smoke test: no exit within {timeout:.0f} s.")
        exit_code = 1
    if layout.log_file.is_file():
        print(layout.log_file.read_text(encoding="utf-8", errors="replace"))
    else:
        print(f"Smoke test: no log at {layout.log_file}.")
    print(f"Smoke test: {'passed' if exit_code == 0 else f'failed (exit code {exit_code})'}.")
    return exit_code


def build(skip_tests: bool) -> int:
    version, tag = read_version(), platform_tag()
    layout = app_layout(DIST_DIR)
    print(f"Building {APP_NAME} {version} for {tag} with {sys.executable}")
    for asset in RUNTIME_ASSETS:
        if not (ROOT / asset).is_file():
            _warn(f"{asset} is missing; the build continues without it.")

    if not skip_tests:
        _run("Run tests", [sys.executable, "-m", "pytest", "-q"])
    print("==> Clean previous build output", flush=True)
    for path in (WORK_DIR, DIST_DIR):
        shutil.rmtree(path, ignore_errors=True)
    _run(
        "PyInstaller build",
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--workpath", str(WORK_DIR), "--distpath", str(DIST_DIR), str(SPEC_FILE)],
    )
    if not layout.executable.is_file():
        raise SystemExit(f"Build finished but {layout.executable} is missing.")

    archive = DIST_DIR / archive_name(version, tag)
    license_file = ROOT / "LICENSE"
    print(f"==> Create {archive.name}", flush=True)
    if sys.platform == "darwin":
        write_mac_zip(layout.bundle, license_file, archive)
    else:
        shutil.copyfile(license_file, layout.bundle / "LICENSE.txt")
        (write_tar_gz if archive.name.endswith(".tar.gz") else write_zip)(layout.bundle, archive)
    checksum = write_checksum(archive)

    app_bytes = sum(path.stat().st_size for path in layout.bundle.rglob("*") if path.is_file())
    print()
    print(f"App        : {layout.bundle} ({app_bytes / 2**20:.1f} MB)")
    print(f"Executable : {layout.executable}")
    print(f"Archive    : {archive} ({archive.stat().st_size / 2**20:.1f} MB)")
    print(f"SHA256     : {checksum.read_text(encoding='utf-8').split()[0]}")
    return 0


def _run(step: str, command: Sequence[str]) -> None:
    print(f"==> {step}", flush=True)
    try:
        subprocess.run(list(command), check=True)
    except FileNotFoundError as exc:
        raise SystemExit(f"{step} failed: {exc}") from exc
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"{step} failed (exit code {exc.returncode}).") from exc


def _warn(message: str) -> None:
    print(f"WARNING: {message}")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{message}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-tests", action="store_true", help="do not run pytest before building")
    parser.add_argument("--smoke", action="store_true", help="only run the built app's --self-test")
    parser.add_argument("--smoke-timeout", type=float, default=SMOKE_TIMEOUT_SECONDS, help="seconds to wait")
    args = parser.parse_args(argv)
    if args.smoke:
        return run_smoke_test(app_layout(DIST_DIR), timeout=args.smoke_timeout)
    return build(skip_tests=args.skip_tests)


if __name__ == "__main__":
    raise SystemExit(main())
