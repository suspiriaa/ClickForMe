"""Shared test setup."""

from __future__ import annotations

from pathlib import Path

import pytest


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
