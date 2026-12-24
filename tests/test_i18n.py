from __future__ import annotations

import re
import string
from pathlib import Path

import pytest

from clickforme import i18n
from clickforme.i18n import (
    LANGUAGE_OPTIONS,
    TRANSLATIONS,
    get_missing_translation_keys,
    translate,
)
from clickforme.locales import LOCALE_CATALOGS

LOCALES_DIR = Path(i18n.__file__).resolve().parent / "locales"
ENGLISH = LOCALE_CATALOGS["en"]
NON_ENGLISH = sorted(code for code in LOCALE_CATALOGS if code != "en")


def _placeholders(template: str) -> set[tuple[str, str]]:
    """Return the (field name, format spec) pairs used by a str.format template."""
    return {
        (field_name, format_spec)
        for _literal, field_name, format_spec, _conversion in string.Formatter().parse(template)
        if field_name is not None
    }


def test_translation_catalog_has_no_missing_keys() -> None:
    assert get_missing_translation_keys() == {}


@pytest.mark.parametrize("language", NON_ENGLISH)
def test_locale_has_no_keys_unknown_to_english(language: str) -> None:
    assert set(LOCALE_CATALOGS[language]) - set(ENGLISH) == set()


def test_language_options_match_registered_locales() -> None:
    assert set(LANGUAGE_OPTIONS.values()) == set(LOCALE_CATALOGS)
    assert set(TRANSLATIONS) == set(LOCALE_CATALOGS)


def test_every_locale_module_on_disk_is_registered() -> None:
    module_codes = {path.stem for path in LOCALES_DIR.glob("*.py") if path.stem != "__init__"}
    assert module_codes == set(LOCALE_CATALOGS)


def test_language_option_labels_are_uppercase_codes() -> None:
    for label, code in LANGUAGE_OPTIONS.items():
        assert label == code.upper()


@pytest.mark.parametrize("language", NON_ENGLISH)
def test_placeholders_match_english(language: str) -> None:
    mismatches = {
        key: (sorted(_placeholders(text)), sorted(_placeholders(ENGLISH[key])))
        for key, text in LOCALE_CATALOGS[language].items()
        if _placeholders(text) != _placeholders(ENGLISH[key])
    }
    assert mismatches == {}


FIXED_TOKEN_PATTERN = re.compile(
    r"ClickForMe|Click For Me|\.cfm\.json|\bF\d{1,2}\b|Kreosus|Patreon|Buy Me a Coffee|GitHub"
)


def _fixed_tokens(text: str) -> list[str]:
    """Return the text that must survive translation unchanged: app name, file extension, hotkeys, brands."""
    return sorted(FIXED_TOKEN_PATTERN.findall(text))


@pytest.mark.parametrize("language", NON_ENGLISH)
def test_app_name_extension_and_hotkeys_are_not_translated(language: str) -> None:
    mismatches = {
        key: (_fixed_tokens(text), _fixed_tokens(ENGLISH[key]))
        for key, text in LOCALE_CATALOGS[language].items()
        if _fixed_tokens(text) != _fixed_tokens(ENGLISH[key])
    }
    assert mismatches == {}


STAT_CARD_LABEL_KEYS = {"stat_record", "stat_monitors", "stat_human", "stat_input"}
STAT_CARD_VALUE_KEYS = sorted(
    {key for key in ENGLISH if key.startswith("stat_") and key not in STAT_CARD_LABEL_KEYS} | {"monitor_all"}
)
SPACE_BETWEEN_PLACEHOLDER_AND_CJK = re.compile(r"\}\s+[\u3000-\u9fff\uff00-\uffef]|[\u3000-\u9fff\uff00-\uffef]\s+\{")


@pytest.mark.parametrize("language", ["ja", "zh"])
def test_cjk_stat_card_values_do_not_wrap_badly(language: str) -> None:
    """Narrow stat cards wrap at spaces: a trailing "。" or a spaced-out count ends up alone on a line."""
    catalog = LOCALE_CATALOGS[language]
    trailing_period = [key for key in STAT_CARD_VALUE_KEYS if catalog[key].endswith("。")]
    spaced_placeholder = [
        key for key in STAT_CARD_VALUE_KEYS if SPACE_BETWEEN_PLACEHOLDER_AND_CJK.search(catalog[key])
    ]
    assert trailing_period == []
    assert spaced_placeholder == []


def test_translations_are_filled_to_the_full_english_key_set() -> None:
    for language, catalog in TRANSLATIONS.items():
        assert set(catalog) == set(ENGLISH), language


def test_translate_returns_the_requested_language() -> None:
    assert translate("tr", "window_state_ready") == LOCALE_CATALOGS["tr"]["window_state_ready"]
    assert translate("de", "window_state_ready") == LOCALE_CATALOGS["de"]["window_state_ready"]


def test_translate_formats_keyword_arguments() -> None:
    assert translate("en", "monitor_all", count=3) == ENGLISH["monitor_all"].format(count=3)


def test_translate_without_kwargs_returns_raw_template() -> None:
    assert translate("en", "monitor_all") == ENGLISH["monitor_all"]


def test_translate_unknown_language_falls_back_to_english() -> None:
    assert translate("xx", "window_state_ready") == ENGLISH["window_state_ready"]


def test_translate_key_missing_in_language_falls_back_to_english(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    partial = {key: value for key, value in TRANSLATIONS["tr"].items() if key != "window_state_ready"}
    monkeypatch.setitem(TRANSLATIONS, "tr", partial)
    assert translate("tr", "window_state_ready") == ENGLISH["window_state_ready"]


def test_translate_unknown_key_returns_the_key_itself() -> None:
    assert translate("tr", "no_such_key") == "no_such_key"
    assert translate("xx", "no_such_key") == "no_such_key"
