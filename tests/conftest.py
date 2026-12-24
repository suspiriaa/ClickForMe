"""Shared test setup."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Test modules that open real Tk windows. On the GitHub Actions macOS runner one of
# them hangs inside Tk (see docs/roadmap.md), so they are skipped there until that is
# understood. They still run on Windows, on Linux under Xvfb, and on a developer's Mac.
TK_TEST_MODULES = frozenset(
    {
        "test_dragdrop.py",
        "test_ui_app.py",
        "test_ui_layout.py",
        "test_ui_onboarding.py",
        "test_ui_preferences.py",
        "test_ui_presets.py",
        "test_ui_presets_panel.py",
        "test_ui_theme.py",
        "test_ui_tray.py",
    }
)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if sys.platform != "darwin" or os.environ.get("GITHUB_ACTIONS") != "true":
        return
    skip_tk = pytest.mark.skip(reason="Tk window tests hang on the GitHub macOS runner")
    for item in items:
        if item.path.name in TK_TEST_MODULES:
            item.add_marker(skip_tk)


@pytest.fixture(autouse=True)
def isolate_user_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep every test away from the real user's settings, presets and logs.

    ``settings.settings_dir()`` reads APPDATA on Windows, ``~/Library`` on macOS
    and XDG_CONFIG_HOME or ``~/.config`` on Linux, so all three are pointed into
    the test's own temporary folder. Tests that need other values override these.
    """
    base = tmp_path / "user-config"
    monkeypatch.setenv("APPDATA", str(base / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(base / "xdg"))
    monkeypatch.setenv("HOME", str(base / "home"))
    monkeypatch.delenv("CLICKFORME_PORTABLE", raising=False)
