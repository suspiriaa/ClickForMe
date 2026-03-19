"""Read and write ClickForMe recording files."""

from __future__ import annotations

import json
from pathlib import Path

from .models import RecordedAction


def action_to_dict(action: RecordedAction) -> dict[str, float | int | str]:
    """Convert a recording action into a JSON-safe dictionary."""
    return {
        "index": action.index,
        "recorded_x": action.recorded_x,
        "recorded_y": action.recorded_y,
        "delay": action.delay,
        "monitor_device": action.monitor_device,
        "monitor_label": action.monitor_label,
        "monitor_x_ratio": action.monitor_x_ratio,
        "monitor_y_ratio": action.monitor_y_ratio,
        "virtual_x_ratio": action.virtual_x_ratio,
        "virtual_y_ratio": action.virtual_y_ratio,
    }


def build_payload(
    actions: list[RecordedAction],
    *,
    language: str = "en",
    record_screen_size: tuple[int, int] | None = None,
) -> dict[str, object]:
    """Build the persisted payload for a recording."""
    return {
        "app": "Click For Me",
        "version": 1,
        "language": language,
        "record_screen_size": list(record_screen_size or (0, 0)),
        "actions": [action_to_dict(action) for action in actions],
    }


def parse_recording_payload(payload: dict[str, object]) -> tuple[list[RecordedAction], dict[str, object]]:
    """Validate a recording payload and return actions with metadata."""
    items = payload["actions"]
    if not isinstance(items, list):
        raise ValueError("Recording payload is missing an action list.")

    loaded_actions: list[RecordedAction] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Recording action must be an object.")
        loaded_actions.append(
            RecordedAction(
                index=0,
                recorded_x=int(item["recorded_x"]),
                recorded_y=int(item["recorded_y"]),
                delay=float(item["delay"]),
                monitor_device=str(item["monitor_device"]),
                monitor_label=str(item["monitor_label"]),
                monitor_x_ratio=float(item["monitor_x_ratio"]),
                monitor_y_ratio=float(item["monitor_y_ratio"]),
                virtual_x_ratio=float(item["virtual_x_ratio"]),
                virtual_y_ratio=float(item["virtual_y_ratio"]),
            )
        )

    metadata = {
        "language": payload.get("language"),
        "record_screen_size": payload.get("record_screen_size"),
        "version": payload.get("version"),
    }
    return loaded_actions, metadata


def save_recording(
    path: Path,
    actions: list[RecordedAction],
    *,
    language: str = "en",
    record_screen_size: tuple[int, int] | None = None,
) -> None:
    """Persist recording data to a `.cfm.json` file."""
    payload = build_payload(
        actions,
        language=language,
        record_screen_size=record_screen_size,
    )
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_recording(path: Path) -> list[RecordedAction]:
    """Load recording data from a `.cfm.json` file."""
    actions, _metadata = load_recording_with_metadata(path)
    return actions


def load_recording_with_metadata(path: Path) -> tuple[list[RecordedAction], dict[str, object]]:
    """Load recording data and extra metadata from disk."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Recording payload must be a JSON object.")
    return parse_recording_payload(payload)
