"""Pure helpers for the Recording Details panel (title, notes, tags, timestamps)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime, tzinfo

from .models import RecordingMetadata
from .serializer import MAX_TAG_COUNT, MAX_TAG_LENGTH, MAX_TITLE_LENGTH, parse_recording_metadata

Translate = Callable[..., str]

EMPTY_TIMESTAMP = "—"
SUMMARY_SEPARATOR = " — "
# No-break space between date and time, so a wrapped line never splits a timestamp.
TIMESTAMP_FORMAT = "%Y-%m-%d\u00a0%H:%M"
TITLE_INPUT_LIMIT = MAX_TITLE_LENGTH
# Every allowed tag at full length plus ", " between them.
TAGS_INPUT_LIMIT = MAX_TAG_COUNT * (MAX_TAG_LENGTH + 2)


def split_tags(text: str) -> list[str]:
    """Split the comma-separated tag field; the serializer trims, lowercases and de-duplicates."""
    if not text.strip():
        return []
    return text.split(",")


def format_tags(tags: Iterable[str]) -> str:
    return ", ".join(tags)


def metadata_from_form(title: str, notes: str, tags_text: str, current: RecordingMetadata) -> RecordingMetadata:
    """Validate the form fields and return normalized metadata that keeps ``current``'s timestamps.

    Raises ``RecordingValidationError`` for values the recording file format does not allow.
    """
    return parse_recording_metadata(
        {
            "title": title,
            "notes": notes,
            "tags": split_tags(tags_text),
            "created_at": current.created_at,
            "updated_at": current.updated_at,
        }
    )


def display_title(metadata: RecordingMetadata, translate: Translate) -> str:
    return metadata.title or translate("meta_untitled")


def compose_summary(title: str | None, summary: str) -> str:
    return f"{title}{SUMMARY_SEPARATOR}{summary}" if title else summary


def format_timestamp(value: str, zone: tzinfo | None = None) -> str:
    """Show a stored UTC timestamp in ``zone`` (local time when None) as ``YYYY-MM-DD HH:MM``."""
    if not value:
        return EMPTY_TIMESTAMP
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return EMPTY_TIMESTAMP
    if moment.utcoffset() is None:
        return EMPTY_TIMESTAMP
    return moment.astimezone(zone).strftime(TIMESTAMP_FORMAT)


def format_timestamps(metadata: RecordingMetadata, translate: Translate, zone: tzinfo | None = None) -> str:
    return translate(
        "meta_timestamps",
        created=format_timestamp(metadata.created_at, zone),
        updated=format_timestamp(metadata.updated_at, zone),
    )


def fits_limit(proposed: str, limit: int) -> bool:
    """Entry validation: allow an edit only if the resulting text stays within ``limit`` characters."""
    return len(proposed) <= limit
