from __future__ import annotations

import re
import string
from pathlib import Path

import pytest

from clickforme import i18n
from clickforme.i18n import (
    LANGUAGE_OPTIONS,
    PLURAL_SEPARATOR,
    TRANSLATIONS,
    get_missing_translation_keys,
    plural_category,
    translate,
    translate_from,
)
from clickforme.locales import LOCALE_CATALOGS

LOCALES_DIR = Path(i18n.__file__).resolve().parent / "locales"
ENGLISH = LOCALE_CATALOGS["en"]
ALL_LANGUAGES = sorted(LOCALE_CATALOGS)
NON_ENGLISH = sorted(code for code in LOCALE_CATALOGS if code != "en")


def _base_key(key: str) -> str:
    """Return the key a plural variant belongs to: ``"monitor_all#one"`` -> ``"monitor_all"``."""
    return key.partition(PLURAL_SEPARATOR)[0]


def _is_variant(key: str) -> bool:
    return PLURAL_SEPARATOR in key


ENGLISH_BASE_KEYS = {key for key in ENGLISH if not _is_variant(key)}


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
    base_keys = {key for key in LOCALE_CATALOGS[language] if not _is_variant(key)}
    assert base_keys - ENGLISH_BASE_KEYS == set()


def test_language_options_match_registered_locales() -> None:
    assert set(LANGUAGE_OPTIONS.values()) == set(LOCALE_CATALOGS)
    assert set(TRANSLATIONS) == set(LOCALE_CATALOGS)


def test_every_locale_module_on_disk_is_registered() -> None:
    module_codes = {path.stem for path in LOCALES_DIR.glob("*.py") if path.stem != "__init__"}
    assert module_codes == set(LOCALE_CATALOGS)


def test_language_option_labels_are_uppercase_codes() -> None:
    for label, code in LANGUAGE_OPTIONS.items():
        assert label == code.upper()


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_placeholders_match_english(language: str) -> None:
    """Plural variants must use exactly the placeholders of the English key they belong to."""
    mismatches = {
        key: (sorted(_placeholders(text)), sorted(_placeholders(ENGLISH[_base_key(key)])))
        for key, text in LOCALE_CATALOGS[language].items()
        if _placeholders(text) != _placeholders(ENGLISH[_base_key(key)])
    }
    assert mismatches == {}


FIXED_TOKEN_PATTERN = re.compile(
    r"ClickForMe|Click For Me|\.cfm\.json|\bF\d{1,2}\b|Kreosus|Patreon|Buy Me a Coffee|GitHub"
)


def _fixed_tokens(text: str) -> list[str]:
    """Return the text that must survive translation unchanged: app name, file extension, hotkeys, brands."""
    return sorted(FIXED_TOKEN_PATTERN.findall(text))


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_app_name_extension_and_hotkeys_are_not_translated(language: str) -> None:
    mismatches = {
        key: (_fixed_tokens(text), _fixed_tokens(ENGLISH[_base_key(key)]))
        for key, text in LOCALE_CATALOGS[language].items()
        if _fixed_tokens(text) != _fixed_tokens(ENGLISH[_base_key(key)])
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
        assert {key for key in catalog if not _is_variant(key)} == ENGLISH_BASE_KEYS, language


def test_english_plural_variants_are_not_copied_into_other_languages() -> None:
    """A language without its own "#one" text must fall back to its own base text, never to English."""
    for language, catalog in TRANSLATIONS.items():
        own_variants = {key for key in LOCALE_CATALOGS[language] if _is_variant(key)}
        assert {key for key in catalog if _is_variant(key)} == own_variants, language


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


# --- Plural forms -----------------------------------------------------------

PLURAL_SAMPLES = (0, 1, 2, 5, 11, 12, 21, 22, 25, 101, 111, 112, 1000, 1_000_000)
_ONE_OTHER = ("other", "one") + ("other",) * 12
_ONE_OTHER_MILLION_MANY = ("other", "one") + ("other",) * 11 + ("many",)
_ZERO_AND_ONE_ONE_MILLION_MANY = ("one", "one") + ("other",) * 11 + ("many",)

EXPECTED_PLURAL_CATEGORIES = {
    "en": _ONE_OTHER,
    "de": _ONE_OTHER,
    "tr": _ONE_OTHER,
    "es": _ONE_OTHER_MILLION_MANY,
    "it": _ONE_OTHER_MILLION_MANY,
    "fr": _ZERO_AND_ONE_ONE_MILLION_MANY,
    "pt": _ZERO_AND_ONE_ONE_MILLION_MANY,
    "ja": ("other",) * 14,
    "zh": ("other",) * 14,
    "ko": ("other",) * 14,
    #       0       1      2      5       11      12      21     22     25      101     111     112     1000    1e6
    "ru": ("many", "one", "few", "many", "many", "many", "one", "few", "many", "one", "many", "many", "many", "many"),
    "pl": ("many", "one", "few", "many", "many", "many", "many", "few", "many", "many", "many", "many", "many", "many"),
}


def test_every_language_has_an_expected_plural_table() -> None:
    assert set(EXPECTED_PLURAL_CATEGORIES) == set(LOCALE_CATALOGS)


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_plural_category_follows_cldr(language: str) -> None:
    actual = tuple(plural_category(language, n) for n in PLURAL_SAMPLES)
    assert actual == EXPECTED_PLURAL_CATEGORIES[language]


def test_plural_category_uses_the_absolute_value() -> None:
    assert plural_category("ru", -21) == plural_category("ru", 21) == "one"


def test_plural_category_of_unknown_language_uses_english_rules() -> None:
    assert [plural_category("xx", n) for n in (0, 1, 2)] == ["other", "one", "other"]


@pytest.mark.parametrize("value", [True, 1.0, "1", None])
def test_plural_category_rejects_non_integers(value: object) -> None:
    with pytest.raises(TypeError):
        plural_category("en", value)  # type: ignore[arg-type]


def _reachable_categories(language: str) -> set[str]:
    return {plural_category(language, n) for n in (*range(1000), 1_000_000)}


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_plural_variants_belong_to_an_english_key_and_a_reachable_category(language: str) -> None:
    reachable = _reachable_categories(language)
    malformed = [
        key
        for key in LOCALE_CATALOGS[language]
        if _is_variant(key)
        and (_base_key(key) not in ENGLISH_BASE_KEYS or key.partition(PLURAL_SEPARATOR)[2] not in reachable)
    ]
    assert malformed == []


PLURAL_KEYS = sorted({_base_key(key) for key in ENGLISH if _is_variant(key)})
# "{button} x{count}" is a multiplier, not a counted noun, so it has no plural forms.
COUNT_KEYS_WITHOUT_PLURALS = {"mouse_action_repeat_format"}
# Nouns stay in the same form after any number in these languages ("5 monitör", "5台"), so one text is enough.
LANGUAGES_WITHOUT_PLURAL_NOUNS = {"tr", "ja", "zh", "ko"}


def test_every_counted_english_key_has_plural_variants() -> None:
    counted = {key for key in ENGLISH_BASE_KEYS if ("count", "") in _placeholders(ENGLISH[key])}
    assert counted - COUNT_KEYS_WITHOUT_PLURALS == set(PLURAL_KEYS)
    assert PLURAL_KEYS == [
        "load_success",
        "monitor_all",
        "preset_exported",
        "preset_imported",
        "record_done",
        "summary_with_actions",
    ]


@pytest.mark.parametrize("language", sorted(set(LOCALE_CATALOGS) - LANGUAGES_WITHOUT_PLURAL_NOUNS))
def test_plural_keys_have_every_variant_the_language_needs(language: str) -> None:
    """The base text covers "other"; whole-million "many" (es/fr/it/pt) may fall back to it too."""
    needed = {plural_category(language, n) for n in range(1000)} - {"other"}
    catalog = LOCALE_CATALOGS[language]
    missing = [
        f"{key}{PLURAL_SEPARATOR}{category}"
        for key in PLURAL_KEYS
        for category in sorted(needed)
        if f"{key}{PLURAL_SEPARATOR}{category}" not in catalog
    ]
    assert missing == []


@pytest.mark.parametrize("language", sorted(LANGUAGES_WITHOUT_PLURAL_NOUNS))
def test_languages_without_plural_nouns_define_no_variants(language: str) -> None:
    assert [key for key in LOCALE_CATALOGS[language] if _is_variant(key)] == []


@pytest.mark.parametrize(
    ("count", "expected"),
    [(1, "1 monitor detected"), (2, "2 monitors detected"), (0, "0 monitors detected")],
)
def test_translate_picks_the_english_plural_form(count: int, expected: str) -> None:
    assert translate("en", "monitor_all", count=count) == expected


@pytest.mark.parametrize(
    ("count", "category"),
    [(1, "one"), (3, "few"), (11, "many"), (21, "one"), (22, "few"), (25, "many")],
)
def test_translate_picks_the_russian_plural_form(count: int, category: str) -> None:
    expected = LOCALE_CATALOGS["ru"][f"load_success#{category}"].format(count=count)
    assert translate("ru", "load_success", count=count) == expected


@pytest.mark.parametrize(
    ("language", "key", "count", "expected"),
    [
        ("de", "monitor_all", 1, "1 Monitor erkannt"),
        ("fr", "record_done", 0, "Enregistrement terminé. 0 action est prête."),
        ("fr", "record_done", 2, "Enregistrement terminé. 2 actions sont prêtes."),
        ("pt", "load_success", 0, "0 ação carregada do arquivo."),
        ("pl", "preset_imported", 1, "Zaimportowano 1 preset."),
        ("pl", "preset_imported", 2, "Zaimportowano 2 presety."),
        ("pl", "preset_imported", 5, "Zaimportowano 5 presetów."),
        ("pl", "preset_imported", 21, "Zaimportowano 21 presetów."),
        ("pl", "preset_imported", 22, "Zaimportowano 22 presety."),
        ("ru", "monitor_all", 111, "Обнаружено 111 мониторов"),
        # Whole millions are "many" in Spanish; there is no "#many" text, so the base text is used.
        ("es", "preset_exported", 1_000_000, "1000000 preajustes exportados."),
    ],
)
def test_translate_shows_the_grammatical_form(language: str, key: str, count: int, expected: str) -> None:
    assert translate(language, key, count=count) == expected


def test_translate_never_mixes_an_english_plural_into_another_language() -> None:
    assert translate("tr", "monitor_all", count=1) == LOCALE_CATALOGS["tr"]["monitor_all"].format(count=1)
    assert translate("ja", "monitor_all", count=1) == LOCALE_CATALOGS["ja"]["monitor_all"].format(count=1)


def test_translate_unknown_language_uses_english_plural_forms() -> None:
    assert translate("xx", "monitor_all", count=1) == "1 monitor detected"


FAKE_CATALOGS = {
    "en": {
        "apples": "{count} apples",
        "apples#one": "{count} apple",
        "pears": "{count} pears",
        "pears#one": "{count} pear",
    },
    "de": {"apples": "{count} Äpfel"},
}


def test_translate_from_falls_back_to_the_base_text_of_the_same_language() -> None:
    assert translate_from(FAKE_CATALOGS, "de", "apples", count=1) == "1 Äpfel"


def test_translate_from_uses_english_plural_rules_when_the_language_lacks_the_key() -> None:
    assert translate_from(FAKE_CATALOGS, "de", "pears", count=1) == "1 pear"
    assert translate_from(FAKE_CATALOGS, "de", "pears", count=2) == "2 pears"


@pytest.mark.parametrize("count", ["1", 1.0, True])
def test_translate_from_only_treats_integers_as_counts(count: object) -> None:
    assert translate_from(FAKE_CATALOGS, "en", "apples", count=count) == f"{count} apples"


def test_translate_from_without_kwargs_returns_the_base_template() -> None:
    assert translate_from(FAKE_CATALOGS, "en", "apples") == "{count} apples"


def test_translate_from_returns_the_key_when_nothing_matches() -> None:
    assert translate_from(FAKE_CATALOGS, "de", "plums", count=1) == "plums"
