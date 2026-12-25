from __future__ import annotations

import pytest

from clickforme import ui_text
from clickforme.models import RecordedAction
from clickforme.ui_text import format_actions_summary, format_monitor_summary, translate

FAKE_TRANSLATIONS = {
    "en": {
        "greeting": "Hello {name}",
        "only_english": "English only",
        "title": "Title",
        "apples": "{count} apples",
        "apples#one": "{count} apple",
    },
    "tr": {
        "greeting": "Merhaba {name}",
        "title": "Başlık",
    },
}


def make_action(index: int, delay: float, monitor_label: str) -> RecordedAction:
    return RecordedAction(
        index=index,
        recorded_x=0,
        recorded_y=0,
        click_button="left",
        delay=delay,
        monitor_device="DISPLAY",
        monitor_label=monitor_label,
        monitor_x_ratio=0.0,
        monitor_y_ratio=0.0,
        virtual_x_ratio=0.0,
        virtual_y_ratio=0.0,
    )


def echo_translate(key: str, **kwargs) -> str:
    if not kwargs:
        return key
    details = ",".join(f"{name}={value}" for name, value in sorted(kwargs.items()))
    return f"{key}[{details}]"


@pytest.fixture
def fake_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui_text, "TRANSLATIONS", FAKE_TRANSLATIONS)


def test_translate_uses_selected_language(fake_catalog) -> None:
    assert translate("tr", "title") == "Başlık"


def test_translate_formats_keyword_arguments(fake_catalog) -> None:
    assert translate("tr", "greeting", name="Onur") == "Merhaba Onur"


def test_translate_falls_back_to_english_for_missing_key(fake_catalog) -> None:
    assert translate("tr", "only_english") == "English only"


def test_translate_falls_back_to_english_for_unknown_language(fake_catalog) -> None:
    assert translate("xx", "title") == "Title"


def test_translate_returns_key_when_nothing_matches(fake_catalog) -> None:
    assert translate("tr", "missing_key") == "missing_key"


def test_translate_picks_the_plural_variant_of_the_catalog(fake_catalog) -> None:
    assert translate("en", "apples", count=1) == "1 apple"
    assert translate("en", "apples", count=2) == "2 apples"


def test_translate_reads_real_catalog() -> None:
    assert translate("en", "app_title") == "Click For Me"


def test_translate_picks_the_plural_form_for_an_integer_count() -> None:
    assert translate("en", "monitor_all", count=1) == "1 monitor detected"
    assert translate("en", "monitor_all", count=2) == "2 monitors detected"


def test_monitor_summary_uses_russian_plural_forms() -> None:
    def russian(key: str, **kwargs) -> str:
        return translate("ru", key, **kwargs)

    assert format_monitor_summary(1, russian) == "Обнаружен 1 монитор"
    assert format_monitor_summary(3, russian) == "Обнаружено 3 монитора"
    assert format_monitor_summary(5, russian) == "Обнаружено 5 мониторов"


def test_format_monitor_summary_reports_count() -> None:
    assert format_monitor_summary(2, echo_translate) == "monitor_all[count=2]"


def test_format_monitor_summary_reports_unknown_without_monitors() -> None:
    assert format_monitor_summary(0, echo_translate) == "monitor_unknown"


def test_format_actions_summary_without_actions() -> None:
    assert format_actions_summary([], (1920, 1080), echo_translate) == "summary_empty"


def test_format_actions_summary_totals_delay_and_lists_unique_monitors_in_order() -> None:
    actions = [
        make_action(1, 0.5, "Display 2"),
        make_action(2, 0.25, "Display 1"),
        make_action(3, 1.0, "Display 2"),
    ]

    summary = format_actions_summary(actions, (2560, 1440), echo_translate)

    assert summary == (
        "summary_with_actions[count=3,delay=1.75,height=1440,"
        "monitors=Display 2, Display 1,width=2560]"
    )
