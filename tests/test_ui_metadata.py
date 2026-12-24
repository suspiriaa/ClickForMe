from __future__ import annotations

from datetime import timedelta, timezone

import pytest

from clickforme.models import RecordingMetadata
from clickforme.serializer import MAX_NOTES_LENGTH, MAX_TAG_COUNT, MAX_TITLE_LENGTH, RecordingValidationError
from clickforme.ui_metadata import (
    EMPTY_TIMESTAMP,
    TAGS_INPUT_LIMIT,
    compose_summary,
    display_title,
    fits_limit,
    format_tags,
    format_timestamp,
    format_timestamps,
    metadata_from_form,
    split_tags,
)

CURRENT = RecordingMetadata(
    title="Old",
    notes="old notes",
    tags=("old",),
    created_at="2026-12-01T08:00:00Z",
    updated_at="2026-12-02T09:30:00Z",
)


def echo_translate(key: str, **kwargs) -> str:
    if not kwargs:
        return f"<{key}>"
    details = ",".join(f"{name}={value}" for name, value in sorted(kwargs.items()))
    return f"<{key}>[{details}]"


def test_split_tags_splits_on_commas() -> None:
    assert split_tags("work, Daily ,,game") == ["work", " Daily ", "", "game"]


def test_split_tags_of_blank_text_is_empty() -> None:
    assert split_tags("   ") == []


def test_format_tags_joins_with_comma_and_space() -> None:
    assert format_tags(("work", "daily")) == "work, daily"
    assert format_tags(()) == ""


def test_metadata_from_form_normalizes_and_keeps_timestamps() -> None:
    metadata = metadata_from_form("  My Route  ", "line 1\nline 2\n\n", "Work, daily, work, ", CURRENT)

    assert metadata == RecordingMetadata(
        title="My Route",
        notes="line 1\nline 2",
        tags=("work", "daily"),
        created_at=CURRENT.created_at,
        updated_at=CURRENT.updated_at,
    )


def test_metadata_from_form_allows_clearing_everything() -> None:
    metadata = metadata_from_form("", "", "", CURRENT)

    assert (metadata.title, metadata.notes, metadata.tags) == ("", "", ())
    assert metadata.created_at == CURRENT.created_at


@pytest.mark.parametrize(
    ("title", "notes", "tags"),
    [
        ("x" * (MAX_TITLE_LENGTH + 1), "", ""),
        ("", "n" * (MAX_NOTES_LENGTH + 1), ""),
        ("", "", ",".join(f"tag{number}" for number in range(MAX_TAG_COUNT + 1))),
        ("", "", "t" * 40),
        ("bad\ttitle", "", ""),
    ],
)
def test_metadata_from_form_rejects_values_the_file_format_does_not_allow(title: str, notes: str, tags: str) -> None:
    with pytest.raises(RecordingValidationError):
        metadata_from_form(title, notes, tags, CURRENT)


def test_display_title_falls_back_to_untitled() -> None:
    assert display_title(CURRENT, echo_translate) == "Old"
    assert display_title(RecordingMetadata(), echo_translate) == "<meta_untitled>"


def test_compose_summary_prefixes_title_when_present() -> None:
    assert compose_summary("My Route", "3 actions") == "My Route — 3 actions"
    assert compose_summary(None, "3 actions") == "3 actions"


def test_format_timestamp_converts_utc_to_given_zone() -> None:
    plus_three = timezone(timedelta(hours=3))

    assert format_timestamp("2026-12-24T10:15:30Z", plus_three) == "2026-12-24\u00a013:15"


@pytest.mark.parametrize("value", ["", "not a date", "2026-12-24T10:15:30"])
def test_format_timestamp_shows_placeholder_for_missing_or_unusable_values(value: str) -> None:
    assert format_timestamp(value, timezone.utc) == EMPTY_TIMESTAMP


def test_format_timestamps_uses_translated_line() -> None:
    metadata = RecordingMetadata(created_at="2026-12-24T10:15:30Z")

    assert format_timestamps(metadata, echo_translate, timezone.utc) == (
        f"<meta_timestamps>[created=2026-12-24\u00a010:15,updated={EMPTY_TIMESTAMP}]"
    )


@pytest.mark.parametrize(
    ("proposed", "limit", "expected"),
    [("abc", 3, True), ("abcd", 3, False), ("", 0, True)],
)
def test_fits_limit(proposed: str, limit: int, expected: bool) -> None:
    assert fits_limit(proposed, limit) is expected


def test_tags_input_limit_leaves_room_for_every_allowed_tag() -> None:
    assert TAGS_INPUT_LIMIT >= MAX_TAG_COUNT * (32 + 2)
