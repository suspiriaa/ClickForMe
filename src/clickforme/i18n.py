"""Localization helpers for ClickForMe.

The strings themselves live in :mod:`clickforme.locales`, one module per
language. This module assembles them into the runtime catalog the UI uses.
"""

from __future__ import annotations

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

_ENGLISH = LOCALE_CATALOGS[FALLBACK_LANGUAGE]

# Every language is filled up to the full English key set, so a key that a
# locale file is missing still resolves (in English) at runtime.
TRANSLATIONS: dict[str, dict[str, str]] = {
    language: _ENGLISH | catalog for language, catalog in LOCALE_CATALOGS.items()
}


def translate(language: str, key: str, **kwargs: object) -> str:
    """Return the UI string for ``key`` in ``language``.

    Falls back to English for an unknown language or a key the language lacks,
    and to the key itself when English does not know it either. Keyword
    arguments are applied with :meth:`str.format`.
    """
    catalog = TRANSLATIONS.get(language, TRANSLATIONS[FALLBACK_LANGUAGE])
    text = catalog.get(key, _ENGLISH.get(key, key))
    return text.format(**kwargs) if kwargs else text


def get_missing_translation_keys() -> dict[str, set[str]]:
    """Return, per language, the English keys its locale file does not define."""
    baseline = set(_ENGLISH)
    return {
        language: baseline.difference(catalog)
        for language, catalog in LOCALE_CATALOGS.items()
        if baseline.difference(catalog)
    }
