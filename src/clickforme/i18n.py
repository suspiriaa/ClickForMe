"""Localization helpers for ClickForMe.

The strings themselves live in :mod:`clickforme.locales`, one module per
language. This module assembles them into the runtime catalog the UI uses.

Plural forms: a key whose text counts something (``"{count} monitors
detected"``) may have variants named ``"<key>#<category>"``, where the category
is a CLDR plural category (``one``, ``few``, ``many``, ``other``). When
:func:`translate` gets an integer ``count`` it uses the variant for that
count's category in the language, and the base key otherwise. The base key is
the ``other`` form, so a language whose nouns never change after a number
(Turkish, Japanese, Chinese, Korean) needs no variants at all.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType

from .locales import LOCALE_CATALOGS

FALLBACK_LANGUAGE = "en"

LANGUAGE_OPTIONS = {
    "TR": "tr",
    "EN": "en",
    "DE": "de",
    "ES": "es",
    "RU": "ru",
    "FR": "fr",
    "IT": "it",
    "PT": "pt",
    "JA": "ja",
    "ZH": "zh",
    "KO": "ko",
    "PL": "pl",
}

PLURAL_SEPARATOR = "#"

PluralRule = Callable[[int], str]


def _one_when(is_one: Callable[[int], bool]) -> PluralRule:
    return lambda n: "one" if is_one(n) else "other"


def _one_when_or_million_many(is_one: Callable[[int], bool]) -> PluralRule:
    """CLDR rule of es/fr/it/pt: whole millions are "many" ("1 000 000 de clics")."""

    def rule(n: int) -> str:
        if is_one(n):
            return "one"
        return "many" if n != 0 and n % 1_000_000 == 0 else "other"

    return rule


def _few_when_ends_in_two_to_four(n: int) -> bool:
    return 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14


def _russian(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "one"
    return "few" if _few_when_ends_in_two_to_four(n) else "many"


def _polish(n: int) -> str:
    if n == 1:
        return "one"
    return "few" if _few_when_ends_in_two_to_four(n) else "many"


def _is_exactly_one(n: int) -> bool:
    return n == 1


def _is_zero_or_one(n: int) -> bool:
    return n in (0, 1)


def _always_other(_n: int) -> str:
    return "other"


# CLDR plural rules restricted to non-negative integers (no fractions, no
# compact exponents). Portuguese is the Brazilian rule: the strings say "Tela"
# and "arquivo", and pt-BR treats 0 as singular.
PLURAL_RULES: Mapping[str, PluralRule] = MappingProxyType({
    "tr": _one_when(_is_exactly_one),
    "en": _one_when(_is_exactly_one),
    "de": _one_when(_is_exactly_one),
    "es": _one_when_or_million_many(_is_exactly_one),
    "ru": _russian,
    "fr": _one_when_or_million_many(_is_zero_or_one),
    "it": _one_when_or_million_many(_is_exactly_one),
    "pt": _one_when_or_million_many(_is_zero_or_one),
    "ja": _always_other,
    "zh": _always_other,
    "ko": _always_other,
    "pl": _polish,
})


def _is_count(value: object) -> bool:
    """Only a real int is a count: ``True``, ``1.0`` and ``"1"`` are not."""
    return isinstance(value, int) and not isinstance(value, bool)


def plural_category(language: str, n: int) -> str:
    """Return the CLDR plural category of the integer ``n`` in ``language``.

    An unknown language uses the English rule, as :func:`translate` falls back
    to English text for it.
    """
    if not _is_count(n):
        raise TypeError(f"plural_category needs an int, got {type(n).__name__}")
    rule = PLURAL_RULES.get(language, PLURAL_RULES[FALLBACK_LANGUAGE])
    return rule(abs(n))


def _is_plural_variant(key: str) -> bool:
    return PLURAL_SEPARATOR in key


_ENGLISH = LOCALE_CATALOGS[FALLBACK_LANGUAGE]
_ENGLISH_BASE = {key: text for key, text in _ENGLISH.items() if not _is_plural_variant(key)}

# Every language is filled up to the full English key set, so a key that a
# locale file is missing still resolves (in English) at runtime. Plural
# variants are not copied: a language without its own "#one" text uses its own
# base text rather than an English sentence.
TRANSLATIONS: dict[str, dict[str, str]] = {
    language: _ENGLISH_BASE | catalog for language, catalog in LOCALE_CATALOGS.items()
}


def _lookup(catalog: Mapping[str, str], language: str, key: str, count: object) -> str | None:
    if _is_count(count):
        variant = catalog.get(f"{key}{PLURAL_SEPARATOR}{plural_category(language, count)}")
        if variant is not None:
            return variant
    return catalog.get(key)


def translate_from(
    catalogs: Mapping[str, Mapping[str, str]],
    language: str,
    key: str,
    **kwargs: object,
) -> str:
    """Return the text for ``key`` in ``language`` from ``catalogs``.

    An integer ``count`` keyword picks the plural variant of the key, if the
    language has one. Falls back to English (with English plural rules) for an
    unknown language or a key the language lacks, and to the key itself when
    English does not know it either. Keyword arguments are applied with
    :meth:`str.format`.

    In :data:`TRANSLATIONS` a key the language lacks is already filled with the
    English base text, so there it shows the English ``other`` form for every
    count; the tests keep every locale complete so a release never does that.
    """
    if language not in catalogs:
        language = FALLBACK_LANGUAGE
    count = kwargs.get("count")
    text = _lookup(catalogs[language], language, key, count)
    if text is None and language != FALLBACK_LANGUAGE:
        text = _lookup(catalogs[FALLBACK_LANGUAGE], FALLBACK_LANGUAGE, key, count)
    if text is None:
        text = key
    return text.format(**kwargs) if kwargs else text


def translate(language: str, key: str, **kwargs: object) -> str:
    """Return the UI string for ``key`` in ``language``; see :func:`translate_from`."""
    return translate_from(TRANSLATIONS, language, key, **kwargs)


def get_missing_translation_keys() -> dict[str, set[str]]:
    """Return, per language, the English base keys its locale file does not define."""
    baseline = set(_ENGLISH_BASE)
    return {
        language: baseline.difference(catalog)
        for language, catalog in LOCALE_CATALOGS.items()
        if baseline.difference(catalog)
    }
