"""Translation lookup and summary texts shown in the main window."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from .i18n import TRANSLATIONS
from .models import RecordedAction

FALLBACK_LANGUAGE = "en"

Translate = Callable[..., str]


def translate(language: str, key: str, **kwargs) -> str:
    """Look up ``key`` in ``language``, falling back to English and then to the key itself."""
    fallback_pack = TRANSLATIONS[FALLBACK_LANGUAGE]
    language_pack = TRANSLATIONS.get(language, fallback_pack)
    text = language_pack.get(key, fallback_pack.get(key, key))
    return text.format(**kwargs) if kwargs else text


def format_monitor_summary(monitor_count: int, translate_text: Translate) -> str:
    if not monitor_count:
        return translate_text("monitor_unknown")
    return translate_text("monitor_all", count=monitor_count)


def format_actions_summary(
    actions: Sequence[RecordedAction],
    record_screen_size: tuple[int, int],
    translate_text: Translate,
) -> str:
    if not actions:
        return translate_text("summary_empty")
    width, height = record_screen_size
    monitors_used = ", ".join(dict.fromkeys(action.monitor_label for action in actions))
    return translate_text(
        "summary_with_actions",
        count=len(actions),
        width=width,
        height=height,
        delay=sum(action.delay for action in actions),
        monitors=monitors_used,
    )
