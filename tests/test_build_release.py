import hashlib
import importlib.util
import os
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_release", ROOT / "scripts" / "build_release.py")
build_release = importlib.util.module_from_spec(spec)
sys.modules["build_release"] = build_release  # dataclasses look the module up by name
spec.loader.exec_module(build_release)


@pytest.mark.parametrize(
    ("system", "machine", "tag"),
    [
        ("win32", "AMD64", "win64"),
        ("win32", "ARM64", "win-arm64"),
        ("darwin", "arm64", "macos-arm64"),
        ("darwin", "x86_64", "macos-x86_64"),
        ("linux", "x86_64", "linux-x86_64"),
        ("linux", "aarch64", "linux-aarch64"),
    ],
)
def test_platform_tag(system: str, machine: str, tag: str) -> None:
    assert build_release.platform_tag(system, machine) == tag


@pytest.mark.parametrize(
    ("system", "name"),
    [
        ("win32", "ClickForMe-1.2.0-win64.zip"),
        ("darwin", "ClickForMe-1.2.0-macos-arm64.zip"),
        ("linux", "ClickForMe-1.2.0-linux-x86_64.tar.gz"),
    ],
)
def test_archive_name(system: str, name: str) -> None:
    tag = {"win32": "win64", "darwin": "macos-arm64", "linux": "linux-x86_64"}[system]

    assert build_release.archive_name("1.2.0", tag, system) == name


def test_read_version_matches_package() -> None:
    import clickforme

    assert build_release.read_version(ROOT) == clickforme.__version__


@pytest.mark.parametrize(
    ("system", "bundle", "executable", "log_dir"),
    [
        ("win32", "ClickForMe", "ClickForMe/ClickForMe.exe", "ClickForMe/logs"),
        ("linux", "ClickForMe", "ClickForMe/ClickForMe", "ClickForMe/logs"),
        ("darwin", "ClickForMe.app", "ClickForMe.app/Contents/MacOS/ClickForMe", "logs"),
    ],
)
def test_app_layout(tmp_path: Path, system: str, bundle: str, executable: str, log_dir: str) -> None:
    layout = build_release.app_layout(tmp_path, system)

    assert layout.bundle == tmp_path / bundle
    assert layout.executable == tmp_path / executable
    assert layout.log_file == tmp_path / log_dir / "clickforme.log"


def fake_app(dist: Path) -> Path:
    app = dist / "ClickForMe"
    (app / "_internal").mkdir(parents=True)
    (app / "ClickForMe").write_bytes(b"\x7fELF")
    (app / "_internal" / "lib.so").write_bytes(b"lib")
    (app / "LICENSE.txt").write_text("MIT", encoding="utf-8")
    return app


def test_zip_archive_has_one_clickforme_root(tmp_path: Path) -> None:
    app = fake_app(tmp_path)
    archive = tmp_path / "out.zip"

    build_release.write_zip(app, archive)

    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
    assert all(name.startswith("ClickForMe/") for name in names)
    assert {"ClickForMe/ClickForMe", "ClickForMe/_internal/lib.so", "ClickForMe/LICENSE.txt"} <= set(names)
    assert not any("\\" in name for name in names)


def test_tar_archive_keeps_modes_and_symlinks(tmp_path: Path) -> None:
    app = fake_app(tmp_path)
    (app / "ClickForMe").chmod(0o755)
    symlink_made = False
    if hasattr(os, "symlink"):
        try:
            os.symlink("lib.so", app / "_internal" / "lib-link.so")
            symlink_made = True
        except OSError:  # Windows without symlink rights
            pass
    archive = tmp_path / "out.tar.gz"

    build_release.write_tar_gz(app, archive)

    with tarfile.open(archive) as bundle:
        members = {member.name: member for member in bundle.getmembers()}
    assert all(name == "ClickForMe" or name.startswith("ClickForMe/") for name in members)
    if sys.platform != "win32":
        assert members["ClickForMe/ClickForMe"].mode & 0o111
    if symlink_made:
        assert members["ClickForMe/_internal/lib-link.so"].issym()


def test_checksum_file_uses_sha256sum_format(tmp_path: Path) -> None:
    archive = tmp_path / "ClickForMe-1.0.0-win64.zip"
    archive.write_bytes(b"payload")

    checksum = build_release.write_checksum(archive)

    expected = hashlib.sha256(b"payload").hexdigest()
    assert checksum == tmp_path / "ClickForMe-1.0.0-win64.zip.sha256"
    assert checksum.read_text(encoding="utf-8") == f"{expected}  ClickForMe-1.0.0-win64.zip\n"


def test_smoke_reports_missing_executable(tmp_path: Path) -> None:
    layout = build_release.app_layout(tmp_path, sys.platform)

    assert build_release.run_smoke_test(layout, timeout=1) == 1


def test_smoke_passes_portable_flag_and_reads_log(tmp_path: Path, monkeypatch, capsys) -> None:
    layout = build_release.app_layout(tmp_path, "linux")
    layout.executable.parent.mkdir(parents=True)
    layout.executable.write_text("", encoding="utf-8")
    seen = {}

    def fake_run(command, env, timeout, check):
        seen.update(command=command, portable=env.get("CLICKFORME_PORTABLE"))
        layout.log_file.parent.mkdir(parents=True, exist_ok=True)
        layout.log_file.write_text("Self-test passed\n", encoding="utf-8")
        return type("Result", (), {"returncode": 0})()

    monkeypatch.setattr(build_release.subprocess, "run", fake_run)

    assert build_release.run_smoke_test(layout, timeout=5) == 0
    assert seen == {"command": [str(layout.executable), "--self-test"], "portable": "1"}
    assert "Self-test passed" in capsys.readouterr().out


def test_smoke_timeout_fails(tmp_path: Path, monkeypatch) -> None:
    layout = build_release.app_layout(tmp_path, "linux")
    layout.executable.parent.mkdir(parents=True)
    layout.executable.write_text("", encoding="utf-8")

    def hanging_run(command, env, timeout, check):
        raise build_release.subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(build_release.subprocess, "run", hanging_run)

    assert build_release.run_smoke_test(layout, timeout=1) == 1


def test_tar_archive_does_not_carry_the_builders_user(tmp_path: Path) -> None:
    app = fake_app(tmp_path)
    archive = tmp_path / "out.tar.gz"

    build_release.write_tar_gz(app, archive)

    with tarfile.open(archive) as bundle:
        owners = {(m.uid, m.gid, m.uname, m.gname) for m in bundle.getmembers()}
    assert owners == {(0, 0, "root", "root")}


# --- the build() orchestration, with tools faked --------------------------------------


@pytest.fixture
def project(tmp_path: Path, monkeypatch):
    """A throwaway project root with the build constants pointed at it."""
    root = tmp_path / "project"
    (root / "src" / "clickforme").mkdir(parents=True)
    (root / "src" / "clickforme" / "__init__.py").write_text('__version__ = "9.8.7"\n', encoding="utf-8")
    (root / "LICENSE").write_text("MIT", encoding="utf-8")
    (root / "logos").mkdir()
    for asset in build_release.RUNTIME_ASSETS:
        (root / asset).write_bytes(b"png")
    monkeypatch.setattr(build_release, "ROOT", root)
    monkeypatch.setattr(build_release, "DIST_DIR", root / "dist")
    monkeypatch.setattr(build_release, "WORK_DIR", root / "build" / "pyinstaller")
    monkeypatch.setattr(build_release.platform, "machine", lambda: "x86_64")
    return root


class FakeTools:
    """Stands in for pytest, PyInstaller and ditto; records every command."""

    def __init__(self, dist: Path, system: str, make_executable: bool = True, fail_step: str | None = None) -> None:
        self.dist, self.system, self.make_executable, self.fail_step = dist, system, make_executable, fail_step
        self.commands: list[list[str]] = []

    def __call__(self, command, check):
        self.commands.append(list(command))
        if self.fail_step and self.fail_step in " ".join(command):
            raise build_release.subprocess.CalledProcessError(3, command)
        if "PyInstaller" in command and self.make_executable:
            layout = build_release.app_layout(self.dist, self.system)
            layout.executable.parent.mkdir(parents=True, exist_ok=True)
            layout.executable.write_bytes(b"app")
        if command[0] == "ditto" and "-c" in command:
            Path(command[-1]).write_bytes(b"zip")  # the final mac zip
        elif command[0] == "ditto":
            Path(command[-1]).mkdir(parents=True)  # staging a copy of the .app


@pytest.mark.parametrize(
    ("system", "archive"),
    [
        ("win32", "ClickForMe-9.8.7-win64.zip"),
        ("linux", "ClickForMe-9.8.7-linux-x86_64.tar.gz"),
        ("darwin", "ClickForMe-9.8.7-macos-x86_64.zip"),
    ],
)
def test_build_tests_builds_and_archives(project: Path, monkeypatch, capsys, system: str, archive: str) -> None:
    monkeypatch.setattr(build_release.sys, "platform", system)
    tools = FakeTools(project / "dist", system)
    monkeypatch.setattr(build_release.subprocess, "run", tools)
    (project / "dist" / "stale").mkdir(parents=True)

    assert build_release.build(skip_tests=False) == 0

    steps = [command[2] if command[1] == "-m" else command[0] for command in tools.commands]
    assert steps[:2] == ["pytest", "PyInstaller"]
    assert not (project / "dist" / "stale").exists()  # dist is cleaned first
    assert (project / "dist" / archive).is_file()
    assert (project / "dist" / f"{archive}.sha256").is_file()
    if system == "darwin":
        assert [command[0] for command in tools.commands[2:]] == ["ditto", "ditto"]
    else:
        assert (project / "dist" / "ClickForMe" / "LICENSE.txt").read_text(encoding="utf-8") == "MIT"
    assert archive in capsys.readouterr().out


def test_build_can_skip_tests(project: Path, monkeypatch) -> None:
    monkeypatch.setattr(build_release.sys, "platform", "linux")
    tools = FakeTools(project / "dist", "linux")
    monkeypatch.setattr(build_release.subprocess, "run", tools)

    build_release.build(skip_tests=True)

    assert not any("pytest" in command for command in tools.commands)


def test_build_fails_when_pyinstaller_leaves_no_executable(project: Path, monkeypatch) -> None:
    monkeypatch.setattr(build_release.sys, "platform", "linux")
    monkeypatch.setattr(build_release.subprocess, "run", FakeTools(project / "dist", "linux", make_executable=False))

    with pytest.raises(SystemExit, match="is missing"):
        build_release.build(skip_tests=True)


def test_a_failing_step_names_itself(project: Path, monkeypatch) -> None:
    monkeypatch.setattr(build_release.sys, "platform", "linux")
    monkeypatch.setattr(build_release.subprocess, "run", FakeTools(project / "dist", "linux", fail_step="PyInstaller"))

    with pytest.raises(SystemExit, match=r"PyInstaller build failed \(exit code 3\)"):
        build_release.build(skip_tests=True)


def test_missing_tool_is_reported(project: Path, monkeypatch) -> None:
    def no_such_tool(command, check):
        raise FileNotFoundError(command[0])

    monkeypatch.setattr(build_release.subprocess, "run", no_such_tool)

    with pytest.raises(SystemExit, match="Run tests failed"):
        build_release.build(skip_tests=False)


def test_missing_logo_warns_and_annotates_ci(project: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(build_release.sys, "platform", "linux")
    monkeypatch.setattr(build_release.subprocess, "run", FakeTools(project / "dist", "linux"))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    (project / build_release.RUNTIME_ASSETS[0]).unlink()

    build_release.build(skip_tests=True)

    out = capsys.readouterr().out
    assert f"WARNING: {build_release.RUNTIME_ASSETS[0]} is missing" in out
    assert "::warning::" in out


def test_main_smoke_runs_the_self_test_only(project: Path, monkeypatch) -> None:
    seen = {}
    monkeypatch.setattr(build_release, "run_smoke_test", lambda layout, timeout: seen.update(layout=layout, timeout=timeout) or 7)
    monkeypatch.setattr(build_release, "build", lambda skip_tests: pytest.fail("must not build"))

    assert build_release.main(["--smoke", "--smoke-timeout", "12"]) == 7
    assert seen == {"layout": build_release.app_layout(project / "dist"), "timeout": 12.0}


def test_main_builds_by_default(monkeypatch) -> None:
    monkeypatch.setattr(build_release, "build", lambda skip_tests: 0 if skip_tests else 5)

    assert build_release.main([]) == 5
    assert build_release.main(["--skip-tests"]) == 0
