"""Read and write ClickForMe recording files."""

from __future__ import annotations

import errno
import json
import os
import secrets
import shutil
import time
import unicodedata
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import RecordedAction, RecordingMetadata


class RecordingValidationError(ValueError):
    """Raised when a recording payload is missing required structure or values."""


RECORDING_FORMAT_VERSION = 2
SUPPORTED_FORMAT_VERSIONS = (1, 2)

MAX_TITLE_LENGTH = 120
MAX_NOTES_LENGTH = 2000
MAX_TAG_COUNT = 20
MAX_TAG_LENGTH = 32

# How long save_recording keeps retrying while Windows reports the target as
# locked by another program: 10 attempts, 0.45 s of waiting in the worst case.
REPLACE_ATTEMPTS = 10
REPLACE_RETRY_DELAY_SECONDS = 0.05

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


def metadata_to_dict(metadata: RecordingMetadata) -> dict[str, object]:
    """Convert recording metadata into the JSON-safe ``metadata`` block."""
    return {
        "title": metadata.title,
        "notes": metadata.notes,
        "tags": list(metadata.tags),
        "created_at": metadata.created_at,
        "updated_at": metadata.updated_at,
    }


def parse_recording_metadata(raw: object) -> RecordingMetadata:
    """Validate and normalize a recording's ``metadata`` block.

    ``None`` (no block) gives empty metadata. Unknown fields are ignored. The
    title is trimmed and must be one line without control characters; notes
    lose trailing whitespace only; tags are trimmed, lowercased,
    de-duplicated in order, and empty tags are dropped; timestamps are
    converted to UTC with a ``Z`` suffix. Length limits apply after this
    normalization.
    """
    if raw is None:
        return RecordingMetadata()
    if not isinstance(raw, dict):
        raise RecordingValidationError("Recording metadata must be an object.")
    return RecordingMetadata(
        title=_parse_title(raw.get("title", "")),
        notes=_parse_notes(raw.get("notes", "")),
        tags=_parse_tags(raw.get("tags", [])),
        created_at=_parse_timestamp(raw.get("created_at", ""), "created_at"),
        updated_at=_parse_timestamp(raw.get("updated_at", ""), "updated_at"),
    )


def touch_metadata(metadata: RecordingMetadata, now: datetime | None = None) -> RecordingMetadata:
    """Return a copy with ``updated_at`` set to ``now`` and ``created_at`` filled if empty.

    ``now`` defaults to the current time and must be timezone-aware.
    """
    moment = now if now is not None else datetime.now(timezone.utc)
    if moment.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime.")
    timestamp = _format_utc(moment)
    return replace(metadata, created_at=metadata.created_at or timestamp, updated_at=timestamp)


def build_payload(
    actions: list[RecordedAction],
    *,
    language: str = "en",
    record_screen_size: tuple[int, int] | None = None,
    metadata: RecordingMetadata | None = None,
) -> dict[str, object]:
    """Build the persisted payload for a recording.

    ``metadata`` is validated and normalized (see
    :func:`parse_recording_metadata`) but not stamped: empty timestamps stay
    empty. :func:`save_recording` is what sets them.
    """
    checked_metadata = _check_metadata(metadata or RecordingMetadata())
    return {
        "app": "Click For Me",
        "version": RECORDING_FORMAT_VERSION,
        "language": language,
        "record_screen_size": list(record_screen_size or (0, 0)),
        "metadata": metadata_to_dict(checked_metadata),
        "actions": [action_to_dict(action) for action in actions],
    }


def parse_recording_payload(payload: dict[str, object]) -> tuple[list[RecordedAction], dict[str, object]]:
    """Validate a recording payload and return actions with metadata."""
    version_number = _validate_payload_header(payload)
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

    # Version 1 never defined a metadata block, so one in an older file is ignored.
    has_metadata_block = version_number is not None and version_number >= 2
    metadata = {
        "language": payload.get("language"),
        "record_screen_size": payload.get("record_screen_size"),
        "version": payload.get("version"),
        "recording_metadata": (
            parse_recording_metadata(payload.get("metadata")) if has_metadata_block else RecordingMetadata()
        ),
    }
    return loaded_actions, metadata


def save_recording(
    path: Path,
    actions: list[RecordedAction],
    *,
    language: str = "en",
    record_screen_size: tuple[int, int] | None = None,
    metadata: RecordingMetadata | None = None,
) -> RecordingMetadata:
    """Persist recording data to a `.cfm.json` file and return the metadata written.

    ``updated_at`` is set to the current UTC time and ``created_at`` is
    filled in when empty. Invalid metadata raises
    :class:`RecordingValidationError` before anything is written, and the
    file is replaced atomically, so a failed save keeps the previous file.
    """
    payload = build_payload(
        actions,
        language=language,
        record_screen_size=record_screen_size,
        metadata=touch_metadata(metadata or RecordingMetadata()),
    )
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    write_file_atomically(path, data)
    return parse_recording_metadata(payload["metadata"])


def write_file_atomically(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` so it never holds a partial file.

    The bytes go to a short-named temporary file in the same directory, are
    flushed to disk, and are then swapped in with :func:`os.replace`. If an
    exception interrupts this, the temporary file is removed and the existing
    file is left as it was; a hard kill can leave a ``.cfm-*.tmp`` file
    behind, never a damaged file. Used for recordings and preset files.

    Kept from a plain write: writing through a symlink updates its target,
    an existing file keeps its permission bits when the file system allows
    it, and a file the user cannot write to is refused (a rename alone could
    replace it). Because the file is replaced rather than rewritten, its
    ACL, owner, creation time, and hard links are not carried over.
    """
    target = path.resolve() if path.is_symlink() else path
    if target.exists():
        _ensure_writable(target)
    temp_path = target.with_name(f".cfm-{secrets.token_hex(4)}.tmp")
    handle = open(temp_path, "xb")  # if this fails there is no temporary file to clean up
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        _copy_permission_bits(target, temp_path)
        _replace_with_retry(temp_path, target)
    except BaseException as error:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError as cleanup_error:
            error.add_note(f"Could not remove temporary file {temp_path}: {cleanup_error}")
        raise


def _ensure_writable(target: Path) -> None:
    """Refuse a file the user cannot write to, as a plain write would.

    Opening for append checks the read-only flag, POSIX permissions, and
    Windows ACLs alike without changing the file.
    """
    try:
        with open(target, "ab"):
            pass
    except PermissionError as exc:
        raise PermissionError(errno.EACCES, "Recording file is not writable", str(target)) from exc


def _copy_permission_bits(target: Path, temp_path: Path) -> None:
    if not target.exists():
        return
    try:
        shutil.copymode(target, temp_path)
    except OSError:
        # Some file systems (FAT, some network shares) reject chmod. The data
        # is already safe in the temporary file; only the old mode is lost.
        pass


def _replace_with_retry(source: Path, target: Path) -> None:
    """Call :func:`os.replace`, retrying briefly while the target is locked.

    On Windows a file cannot be replaced while another program (an antivirus
    scan, a sync client, a reader) has it open; such locks are usually short.
    """
    for attempt in range(1, REPLACE_ATTEMPTS + 1):
        try:
            os.replace(source, target)
            return
        except PermissionError as error:
            if attempt == REPLACE_ATTEMPTS:
                error.add_note(
                    f"Could not replace {target} after {REPLACE_ATTEMPTS} attempts; "
                    "the file may be open in another program."
                )
                raise
            time.sleep(REPLACE_RETRY_DELAY_SECONDS)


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


def _validate_payload_header(payload: dict[str, object]) -> int | None:
    """Validate the payload header and return its format version (``None`` if absent)."""
    app_name = payload.get("app")
    if app_name is not None and app_name != "Click For Me":
        raise RecordingValidationError("Recording payload app name is not recognized.")

    version_number = _parse_version(payload.get("version"))
    _validate_screen_size(payload.get("record_screen_size"))
    return version_number


def _parse_version(version: object) -> int | None:
    if version is None:
        return None
    try:
        version_number = int(version)
    except (TypeError, ValueError) as exc:
        raise RecordingValidationError("Recording payload version must be an integer.") from exc
    if version_number not in SUPPORTED_FORMAT_VERSIONS:
        supported = ", ".join(str(number) for number in SUPPORTED_FORMAT_VERSIONS)
        raise RecordingValidationError(
            f"Recording payload version is not supported: {version_number} (supported: {supported})."
        )
    return version_number


def _validate_screen_size(screen_size: object) -> None:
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


def _check_metadata(metadata: RecordingMetadata) -> RecordingMetadata:
    """Run in-memory metadata through the same rules as metadata read from disk."""
    return parse_recording_metadata(
        {
            "title": metadata.title,
            "notes": metadata.notes,
            "tags": metadata.tags,
            "created_at": metadata.created_at,
            "updated_at": metadata.updated_at,
        }
    )


def _require_text(value: Any, label: str) -> str:
    """Return ``value`` if it is a string that can be written as UTF-8."""
    if not isinstance(value, str):
        raise RecordingValidationError(f"Recording metadata {label} must be a string.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise RecordingValidationError(
            f"Recording metadata {label} contains invalid Unicode (unpaired surrogate)."
        ) from exc
    return value


def _check_max_length(text: str, label: str, max_length: int) -> None:
    if len(text) > max_length:
        raise RecordingValidationError(
            f"Recording metadata {label} must be at most {max_length} characters (got {len(text)})."
        )


def _has_control_characters(text: str) -> bool:
    return any(unicodedata.category(character) == "Cc" for character in text)


def _parse_title(value: Any) -> str:
    title = _require_text(value, "title").strip()
    if len(title.splitlines()) > 1:
        raise RecordingValidationError("Recording metadata title must be a single line.")
    if _has_control_characters(title):
        raise RecordingValidationError("Recording metadata title must not contain control characters.")
    _check_max_length(title, "title", MAX_TITLE_LENGTH)
    return title


def _parse_notes(value: Any) -> str:
    notes = _require_text(value, "notes").rstrip()
    _check_max_length(notes, "notes", MAX_NOTES_LENGTH)
    return notes


def _parse_tags(value: Any) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise RecordingValidationError("Recording metadata tags must be a list of strings.")
    tags: dict[str, None] = {}
    for tag_number, tag in enumerate(value, start=1):
        label = f"tag #{tag_number}"
        normalized = _require_text(tag, label).strip().lower()
        if not normalized or normalized in tags:
            continue
        if _has_control_characters(normalized):
            raise RecordingValidationError(f"Recording metadata {label} must not contain control characters.")
        _check_max_length(normalized, label, MAX_TAG_LENGTH)
        tags[normalized] = None
        if len(tags) > MAX_TAG_COUNT:
            raise RecordingValidationError(
                f"Recording metadata can have at most {MAX_TAG_COUNT} tags."
            )
    return tuple(tags)


def _parse_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise RecordingValidationError(f"Recording metadata {field_name} must be a string.")
    text = value.strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RecordingValidationError(
            f"Recording metadata {field_name} must be an ISO-8601 timestamp, got {text!r}."
        ) from exc
    if parsed.utcoffset() is None:
        raise RecordingValidationError(
            f"Recording metadata {field_name} must include a UTC offset, for example 2026-12-24T10:15:30Z."
        )
    try:
        return _format_utc(parsed)
    except OverflowError as exc:
        raise RecordingValidationError(
            f"Recording metadata {field_name} is out of range: {text!r}."
        ) from exc


def _format_utc(moment: datetime) -> str:
    """Format an aware datetime as ``YYYY-MM-DDTHH:MM:SSZ`` in UTC."""
    utc_moment = moment.astimezone(timezone.utc).replace(microsecond=0, tzinfo=None)
    return f"{utc_moment.isoformat()}Z"
