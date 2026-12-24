"""Save and load recordings for the UI, including their recording metadata."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .models import RecordedAction, RecordingMetadata
from .serializer import RecordingValidationError, load_recording_with_metadata, save_recording

LOAD_EXCEPTIONS = (OSError, json.JSONDecodeError, RecordingValidationError)
SAVE_EXCEPTIONS = (OSError, RecordingValidationError)


@dataclass(frozen=True)
class LoadedRecording:
    actions: list[RecordedAction]
    record_screen_size: tuple[int, int] | None
    metadata: RecordingMetadata


def save_actions(
    path: str,
    actions: list[RecordedAction],
    *,
    language: str,
    record_screen_size: tuple[int, int],
    metadata: RecordingMetadata,
) -> RecordingMetadata:
    """Write the recording and return the metadata as written (with fresh timestamps)."""
    return save_recording(
        Path(path),
        actions,
        language=language,
        record_screen_size=record_screen_size,
        metadata=metadata,
    )


def load_actions(path: str) -> LoadedRecording:
    loaded_actions, extras = load_recording_with_metadata(Path(path))
    metadata = extras.get("recording_metadata")
    return LoadedRecording(
        actions=loaded_actions,
        record_screen_size=parse_record_screen_size(extras.get("record_screen_size")),
        metadata=metadata if isinstance(metadata, RecordingMetadata) else RecordingMetadata(),
    )


def parse_record_screen_size(screen_size: object) -> tuple[int, int] | None:
    if not isinstance(screen_size, list) or len(screen_size) != 2:
        return None
    return int(screen_size[0]), int(screen_size[1])


def describe_error(error: BaseException) -> str:
    """Return the error text followed by any hints added with ``add_note``."""
    return "\n".join([str(error), *getattr(error, "__notes__", ())])
