import importlib.util
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("generate_icon", ROOT / "scripts" / "generate_icon.py")
generate_icon = importlib.util.module_from_spec(spec)
sys.modules["generate_icon"] = generate_icon
spec.loader.exec_module(generate_icon)


@pytest.fixture
def paths(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(generate_icon, "ROOT", tmp_path)
    monkeypatch.setattr(generate_icon, "SOURCE_PNG", tmp_path / "app-logo.png")
    monkeypatch.setattr(generate_icon, "TARGET_ICO", tmp_path / "app-logo.ico")
    monkeypatch.setattr(generate_icon, "TARGET_ICNS", tmp_path / "app-logo.icns")
    return tmp_path


def test_writes_windows_and_macos_icons_from_the_png(paths: Path) -> None:
    Image.new("RGBA", (256, 256), "blue").save(paths / "app-logo.png")

    assert generate_icon.main() == 0

    with Image.open(paths / "app-logo.ico") as ico:
        assert set(generate_icon.ICON_SIZES) <= set(ico.info["sizes"])
    with Image.open(paths / "app-logo.icns") as icns:
        assert (256, 256, 1) in icns.info["sizes"]


def test_missing_source_png_fails_without_writing(paths: Path, capsys) -> None:
    assert generate_icon.main() == 1
    assert "Missing source image" in capsys.readouterr().err
    assert not (paths / "app-logo.ico").exists()
