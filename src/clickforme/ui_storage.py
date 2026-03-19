from __future__ import annotations

import json
from pathlib import Path

from .models import RecordedAction
from .serializer import RecordingValidationError, load_recording_with_metadata, save_recording


def save_actions(
    path: str,
    actions: list[RecordedAction],
    *,
    language: str,
    record_screen_size: tuple[int, int],
) -> None:
    save_recording(
        Path(path),
        actions,
        language=language,
        record_screen_size=record_screen_size,
    )


def load_actions(path: str) -> tuple[list[RecordedAction], tuple[int, int] | None]:
    loaded_actions, metadata = load_recording_with_metadata(Path(path))
    return loaded_actions, parse_record_screen_size(metadata.get("record_screen_size"))


def parse_record_screen_size(screen_size: object) -> tuple[int, int] | None:
    if not isinstance(screen_size, list) or len(screen_size) != 2:
        return None
    return int(screen_size[0]), int(screen_size[1])


LOAD_EXCEPTIONS = (OSError, json.JSONDecodeError, RecordingValidationError)
