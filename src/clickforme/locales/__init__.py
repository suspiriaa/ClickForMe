"""Per-language UI string catalogs.

Each module exposes a flat ``STRINGS: dict[str, str]``. They are plain Python
modules (not JSON) so PyInstaller bundles them through normal static imports.
"""

from __future__ import annotations

from . import de, en, es, fr, it, ja, ko, pl, pt, ru, tr, zh

LOCALE_CATALOGS: dict[str, dict[str, str]] = {
    "tr": tr.STRINGS,
    "en": en.STRINGS,
    "de": de.STRINGS,
    "es": es.STRINGS,
    "ru": ru.STRINGS,
    "fr": fr.STRINGS,
    "it": it.STRINGS,
    "pt": pt.STRINGS,
    "ja": ja.STRINGS,
    "zh": zh.STRINGS,
    "ko": ko.STRINGS,
    "pl": pl.STRINGS,
}
