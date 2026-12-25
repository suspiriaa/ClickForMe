# Localization Guide

ClickForMe keeps its UI text in one Python module per language under [src/clickforme/locales/](../src/clickforme/locales/). Each module defines a flat `STRINGS: dict[str, str]` that maps a key to its text.

[i18n.py](../src/clickforme/i18n.py) puts these modules together:

- `LANGUAGE_OPTIONS` maps the label shown in the language picker (`"TR"`) to a language code (`"tr"`).
- `TRANSLATIONS` holds every language filled up to the full English key set. A key that a locale file is missing still shows in English at runtime. English plural variants are not copied into other languages (see [Plural Forms](#plural-forms)).
- `translate(language, key, **kwargs)` returns one string. An integer `count` keyword picks the right plural form. It falls back to English for an unknown language or key, and to the key itself when English does not have it either.
- `translate_from(catalogs, language, key, **kwargs)` does the same lookup on catalogs you pass in. The UI and the tests use it.
- `plural_category(language, n)` returns the CLDR plural category of an integer (`"one"`, `"few"`, `"many"` or `"other"`).
- `get_missing_translation_keys()` lists the English keys that each locale file does not define.

The catalogs are Python modules, not JSON, so PyInstaller bundles them through normal imports and needs no data-file settings.

## Writing System

Translations should use the natural writing system of each language.

- Turkish should use native Turkish characters (`ç ğ ı İ ö ş ü`) consistently and avoid ASCII fallbacks or transliteration
- Russian should use Cyrillic text, not transliteration
- French, Italian, German, Spanish, Portuguese, and Polish should keep their native accented characters where appropriate
- Japanese, Chinese, and Korean should put a space after hotkeys such as `F6` (`F6 で`, `按 F6 开始`, `F6 키로`) so the hotkey stays a separate token

The app name (`ClickForMe`, `Click For Me`), the `.cfm.json` extension, and hotkeys (`F6` to `F10`) are never translated. The tests check this.

## Current Languages

| Label | Code | File | Status |
| --- | --- | --- | --- |
| `TR` | `tr` | [tr.py](../src/clickforme/locales/tr.py) | Shipped since v0.1.0; newer strings listed below |
| `EN` | `en` | [en.py](../src/clickforme/locales/en.py) | Source and fallback |
| `DE` | `de` | [de.py](../src/clickforme/locales/de.py) | Shipped since v0.1.0; newer strings listed below |
| `ES` | `es` | [es.py](../src/clickforme/locales/es.py) | Shipped since v0.1.0; newer strings listed below |
| `RU` | `ru` | [ru.py](../src/clickforme/locales/ru.py) | Shipped since v0.1.0; newer strings listed below |
| `FR` | `fr` | [fr.py](../src/clickforme/locales/fr.py) | Shipped since v0.1.0; newer strings listed below |
| `IT` | `it` | [it.py](../src/clickforme/locales/it.py) | Shipped since v0.1.0; newer strings listed below |
| `PT` | `pt` | [pt.py](../src/clickforme/locales/pt.py) | Shipped since v0.1.0; newer strings listed below |
| `JA` | `ja` | [ja.py](../src/clickforme/locales/ja.py) | Machine translation, needs native review |
| `ZH` | `zh` | [zh.py](../src/clickforme/locales/zh.py) (Simplified Chinese) | Machine translation, needs native review |
| `KO` | `ko` | [ko.py](../src/clickforme/locales/ko.py) | Machine translation, needs native review |
| `PL` | `pl` | [pl.py](../src/clickforme/locales/pl.py) | Machine translation, needs native review |

### Waiting for Native Review

These strings were machine-translated and have not been checked by a native speaker yet. Corrections are welcome as pull requests or issues.

- **Japanese, Chinese, Korean, Polish:** the whole file.
- **All non-English languages:** every key from `settings_save_failed` to the end of each file (settings, recording details, drag and drop, tray, onboarding, input validation, and playback preset text), and `link_missing`. `btn_kreosus` is a brand name and needs no review.
- **Plural forms:** every `#one`, `#few` and `#many` key, in English, German, Spanish, French, Italian, Portuguese, Russian and Polish (added after v0.2.0).
- **Character fixes from the locale split:** `scroll_direction_up`, `scroll_direction_down`, `keyboard_action_format`, `keyboard_hotkey_format`, `stat_input`, and `stat_input_idle` in Turkish; `keyboard_hotkey_format` in German; `stat_input_idle` in Spanish; `scroll_direction_up`, `scroll_direction_down`, `stat_input`, and `stat_input_idle` in French; `scroll_direction_down` in Italian; and `stat_input_detected` in Russian.

When a native speaker has reviewed a language, update its row in the table and remove it from this list.

**Suggesting a correction:** open an issue that names the language and quotes the current text and your wording, ideally with a screenshot. Alternatively, edit the value in `src/clickforme/locales/<code>.py` and open a pull request. Keep the key and any `{placeholders}` as they are.

## Adding a String

1. Add the key and its English text to `en.py`. English is the source of truth for the key set.
2. Add the same key to every other locale file, in the same position, so the files stay easy to compare line by line.
3. Keep placeholders such as `{count}`, `{width}`, and `{delay:.2f}` exactly as they are in English, format spec included.
4. If the text counts something with `{count}`, add its plural variants (see below).

## Plural Forms

A text that counts something needs a different noun form for different numbers: "1 monitor detected" but "2 monitors detected". Russian and Polish have three forms. Such a key can have variants named `<key>#<category>`, placed right after the base key:

```python
"monitor_all": "Обнаружено мониторов: {count}",
"monitor_all#one": "Обнаружен {count} монитор",
"monitor_all#few": "Обнаружено {count} монитора",
"monitor_all#many": "Обнаружено {count} мониторов",
```

When `translate` gets an integer `count`, it takes the [CLDR plural category](https://cldr.unicode.org/index/cldr-spec/plural-rules) of that number in the language and uses the matching variant. If the language has no such variant, it uses the base key. The base key is the `other` form. In Russian and Polish no integer is `other`, so there the base key is a neutral fallback that reads correctly for any number.

| Language | Categories for whole numbers | Variants to write |
| --- | --- | --- |
| English, German, Spanish, Italian | `one` = 1, `other` | `#one` |
| French, Portuguese (Brazil) | `one` = 0 and 1, `other` | `#one` |
| Russian | `one` = 1, 21, 31… (not 11); `few` = 2–4, 22–24… (not 12–14); `many` = the rest | `#one`, `#few`, `#many` |
| Polish | `one` = 1; `few` = 2–4, 22–24… (not 12–14); `many` = the rest, including 21 | `#one`, `#few`, `#many` |
| Turkish, Japanese, Chinese, Korean | the noun does not change after a number | none |

Spanish, French, Italian and Portuguese also have a `many` category for whole millions ("1 000 000 de clics"). No variant is required for it; such counts use the base text.

The keys with plural variants are `monitor_all`, `summary_with_actions`, `record_done`, `load_success`, `preset_imported` and `preset_exported`. `mouse_action_repeat_format` (`"{button} x{count}"`) is a multiplier, not a counted noun, so it has none.

## Adding a Language

1. Copy `en.py` to `locales/<code>.py` (for example `nl.py`), update its docstring, and translate every value.
2. Import the module in [locales/\_\_init\_\_.py](../src/clickforme/locales/__init__.py) and add it to `LOCALE_CATALOGS`.
3. Add the picker label to `LANGUAGE_OPTIONS` in [i18n.py](../src/clickforme/i18n.py), for example `"NL": "nl"`.
4. Add the language's CLDR rule to `PLURAL_RULES` in [i18n.py](../src/clickforme/i18n.py), its row to `EXPECTED_PLURAL_CATEGORIES` in [test_i18n.py](../tests/test_i18n.py), and the plural variants the language needs.
5. Run the tests.

## Validation

[test_i18n.py](../tests/test_i18n.py) runs as part of `pytest` and fails when:

- a locale file is missing an English key, or has a key that English does not have
- a placeholder or its format spec differs from English (plural variants are compared with their base key)
- a plural variant names a key English does not have, or a category the language never uses
- a language with plural nouns is missing a variant it needs, or an English text with `{count}` has no plural variants
- `plural_category` disagrees with the CLDR table for 0, 1, 2, 5, 11, 12, 21, 22, 25, 101, 112 and 1 000 000
- `LANGUAGE_OPTIONS`, `LOCALE_CATALOGS`, and the files in `locales/` do not list the same languages

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_i18n.py
```

To list missing keys directly:

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); from clickforme.i18n import get_missing_translation_keys; print(get_missing_translation_keys())"
```

A result of `{}` means every language has the full key set.
