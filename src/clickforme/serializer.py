"""Read and write ClickForMe recording files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import RecordedAction


class RecordingValidationError(ValueError):
    """Raised when a recording payload is missing required structure or values."""


REQUIRED_ACTION_FIELDS = (
    "recorded_x",
    "recorded_y",
    "delay",
    "monitor_device",
    "monitor_label",
    "monitor_x_ratio",
    "monitor_y_ratio",
    "virtual_x_ratio",
    "virtual_y_ratio",
)


def action_to_dict(action: RecordedAction) -> dict[str, float | int | str]:
    """Convert a recording action into a JSON-safe dictionary."""
    return {
        "index": action.index,
        "recorded_x": action.recorded_x,
        "recorded_y": action.recorded_y,
        "click_button": action.click_button,
        "click_count": action.click_count,
        "action_type": action.action_type,
        "key_name": action.key_name,
        "scroll_dx": action.scroll_dx,
        "scroll_dy": action.scroll_dy,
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
    _validate_payload_header(payload)
    items = payload["actions"]
    if not isinstance(items, list):
        raise RecordingValidationError("Recording payload is missing an action list.")

    loaded_actions: list[RecordedAction] = []
    for action_number, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise RecordingValidationError(f"Action #{action_number} must be an object.")
        _validate_action_fields(item, action_number)
        delay = _coerce_float(item["delay"], "delay", action_number)
        if delay < 0:
            raise RecordingValidationError(f"Action #{action_number} has a negative delay.")
        loaded_actions.append(
            RecordedAction(
                index=0,
                recorded_x=_coerce_int(item["recorded_x"], "recorded_x", action_number),
                recorded_y=_coerce_int(item["recorded_y"], "recorded_y", action_number),
                click_button=_coerce_button_name(item.get("click_button", "left"), action_number),
                delay=delay,
                monitor_device=str(item["monitor_device"]),
                monitor_label=str(item["monitor_label"]),
                monitor_x_ratio=_coerce_ratio(item["monitor_x_ratio"], "monitor_x_ratio", action_number),
                monitor_y_ratio=_coerce_ratio(item["monitor_y_ratio"], "monitor_y_ratio", action_number),
                virtual_x_ratio=_coerce_ratio(item["virtual_x_ratio"], "virtual_x_ratio", action_number),
                virtual_y_ratio=_coerce_ratio(item["virtual_y_ratio"], "virtual_y_ratio", action_number),
                click_count=_coerce_click_count(item.get("click_count", 1), action_number),
                action_type=_coerce_action_type(item.get("action_type", "mouse_click"), action_number),
                key_name=_coerce_optional_string(item.get("key_name", "")),
                scroll_dx=_coerce_int(item.get("scroll_dx", 0), "scroll_dx", action_number),
                scroll_dy=_coerce_int(item.get("scroll_dy", 0), "scroll_dy", action_number),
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
        raise RecordingValidationError("Recording payload must be a JSON object.")
    return parse_recording_payload(payload)


def _validate_payload_header(payload: dict[str, object]) -> None:
    app_name = payload.get("app")
    if app_name is not None and app_name != "Click For Me":
        raise RecordingValidationError("Recording payload app name is not recognized.")

    version = payload.get("version")
    if version is not None:
        try:
            if int(version) != 1:
                raise RecordingValidationError("Recording payload version is not supported.")
        except (TypeError, ValueError) as exc:
            raise RecordingValidationError("Recording payload version must be an integer.") from exc

    screen_size = payload.get("record_screen_size")
    if screen_size is None:
        return
    if not isinstance(screen_size, list) or len(screen_size) != 2:
        raise RecordingValidationError("record_screen_size must contain width and height.")
    width = _coerce_int(screen_size[0], "record_screen_size[0]")
    height = _coerce_int(screen_size[1], "record_screen_size[1]")
    if width < 0 or height < 0:
        raise RecordingValidationError("record_screen_size values must be zero or greater.")


def _validate_action_fields(item: dict[str, Any], action_number: int) -> None:
    missing_fields = [field for field in REQUIRED_ACTION_FIELDS if field not in item]
    if missing_fields:
        missing = ", ".join(missing_fields)
        raise RecordingValidationError(f"Action #{action_number} is missing required fields: {missing}.")


def _coerce_int(value: Any, field_name: str, action_number: int | None = None) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        context = f"Action #{action_number} field '{field_name}'" if action_number is not None else field_name
        raise RecordingValidationError(f"{context} must be an integer.") from exc


def _coerce_float(value: Any, field_name: str, action_number: int | None = None) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        context = f"Action #{action_number} field '{field_name}'" if action_number is not None else field_name
        raise RecordingValidationError(f"{context} must be a number.") from exc


def _coerce_ratio(value: Any, field_name: str, action_number: int) -> float:
    ratio = _coerce_float(value, field_name, action_number)
    if not 0.0 <= ratio <= 1.0:
        raise RecordingValidationError(
            f"Action #{action_number} field '{field_name}' must be between 0 and 1."
        )
    return ratio


def _coerce_button_name(value: Any, action_number: int) -> str:
    button_name = str(value).strip().lower()
    if not button_name:
        raise RecordingValidationError(f"Action #{action_number} field 'click_button' must be a non-empty string.")
    return button_name


def _coerce_click_count(value: Any, action_number: int) -> int:
    click_count = _coerce_int(value, "click_count", action_number)
    if click_count < 1:
        raise RecordingValidationError(f"Action #{action_number} field 'click_count' must be 1 or greater.")
    return click_count


def _coerce_action_type(value: Any, action_number: int) -> str:
    action_type = str(value).strip().lower()
    if action_type not in {"mouse_click", "mouse_scroll", "key_press", "key_hotkey"}:
        raise RecordingValidationError(
            f"Action #{action_number} field 'action_type' must be mouse_click, mouse_scroll, key_press, or key_hotkey."
        )
    return action_type


def _coerce_optional_string(value: Any) -> str:
    return str(value).strip()
