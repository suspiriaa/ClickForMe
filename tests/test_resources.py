import sys
from pathlib import Path

from clickforme import resources


def test_resource_path_points_to_source_tree_logos() -> None:
    # Path-only check: logo files may be absent in a clean checkout.
    assert resources.APP_LOGO_PATH == resources.SOURCE_ROOT / "logos" / "app-logo.png"
    assert resources.HEADER_LOGO_PATH == resources.SOURCE_ROOT / "logos" / "app-logo-header.png"


def test_resource_root_uses_meipass_when_frozen(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    assert resources.is_frozen() is True
    assert resources.resource_path("logos", "x.png") == tmp_path / "logos" / "x.png"


def test_resource_root_uses_source_tree_when_not_frozen(monkeypatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)

    assert resources.is_frozen() is False
    assert resources.resource_root() == resources.SOURCE_ROOT


def test_app_dir_is_exe_folder_when_frozen(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ClickForMe.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "_internal"), raising=False)

    assert resources.app_dir() == tmp_path


def test_app_dir_is_source_root_when_not_frozen(monkeypatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)

    assert resources.app_dir() == resources.SOURCE_ROOT


def test_app_dir_is_folder_holding_the_macos_app_bundle(monkeypatch, tmp_path: Path) -> None:
    executable = tmp_path / "ClickForMe.app" / "Contents" / "MacOS" / "ClickForMe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "executable", str(executable))

    assert resources.app_dir() == tmp_path


def test_app_dir_on_macos_outside_a_bundle_is_the_exe_folder(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "ClickForMe" / "ClickForMe"))

    assert resources.app_dir() == tmp_path / "ClickForMe"
