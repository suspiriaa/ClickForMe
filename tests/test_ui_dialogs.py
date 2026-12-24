from __future__ import annotations

import pytest

from clickforme import ui_dialogs
from clickforme.ui_dialogs import (
    RECORDING_EXTENSION,
    ask_load_recording_path,
    ask_save_recording_path,
    recording_filetypes,
    show_error,
)


def echo_translate(key: str, **_kwargs) -> str:
    return f"<{key}>"


def test_recording_filetypes_lists_recording_then_json() -> None:
    assert recording_filetypes("Recording") == [("Recording", "*.cfm.json"), ("JSON", "*.json")]


def test_ask_save_recording_path_uses_translated_title_and_extension(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_save(**kwargs) -> str:
        calls.append(kwargs)
        return "C:/route.cfm.json"

    monkeypatch.setattr(ui_dialogs.filedialog, "asksaveasfilename", fake_save)

    assert ask_save_recording_path(echo_translate) == "C:/route.cfm.json"
    assert calls == [
        {
            "title": "<save_title>",
            "defaultextension": RECORDING_EXTENSION,
            "filetypes": [("<file_type_name>", "*.cfm.json"), ("JSON", "*.json")],
        }
    ]


def test_ask_load_recording_path_uses_translated_title(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_open(**kwargs) -> str:
        calls.append(kwargs)
        return ""

    monkeypatch.setattr(ui_dialogs.filedialog, "askopenfilename", fake_open)

    assert ask_load_recording_path(echo_translate) == ""
    assert calls == [
        {
            "title": "<load_title>",
            "filetypes": [("<file_type_name>", "*.cfm.json"), ("JSON", "*.json")],
        }
    ]


def test_show_error_delegates_to_messagebox(monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(ui_dialogs.messagebox, "showerror", lambda title, message: shown.append((title, message)))

    show_error("Title", "Message")

    assert shown == [("Title", "Message")]
