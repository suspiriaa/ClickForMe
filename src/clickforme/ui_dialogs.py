"""Native file and message dialogs used by the main window."""

from __future__ import annotations

from collections.abc import Callable
from tkinter import filedialog, messagebox

RECORDING_EXTENSION = ".cfm.json"

Translate = Callable[..., str]


def recording_filetypes(file_type_name: str) -> list[tuple[str, str]]:
    return [(file_type_name, f"*{RECORDING_EXTENSION}"), ("JSON", "*.json")]


def ask_save_recording_path(translate: Translate) -> str:
    return filedialog.asksaveasfilename(
        title=translate("save_title"),
        defaultextension=RECORDING_EXTENSION,
        filetypes=recording_filetypes(translate("file_type_name")),
    )


def ask_load_recording_path(translate: Translate) -> str:
    return filedialog.askopenfilename(
        title=translate("load_title"),
        filetypes=recording_filetypes(translate("file_type_name")),
    )


def show_error(title: str, message: str) -> None:
    messagebox.showerror(title, message)
