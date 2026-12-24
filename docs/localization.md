# Localization Guide

ClickForMe keeps its UI text in one Python module per language under [src/clickforme/locales/](../src/clickforme/locales/). Each module defines a flat `STRINGS: dict[str, str]` that maps a key to its text.

[i18n.py](../src/clickforme/i18n.py) puts these modules together:

- `LANGUAGE_OPTIONS` maps the label shown in the language picker (`"TR"`) to a language code (`"tr"`).
- `TRANSLATIONS` holds every language filled up to the full English key set. A key that a locale file is missing still shows in English at runtime.
- `translate(language, key, **kwargs)` returns one string. It falls back to English for an unknown language or key, and to the key itself when English does not have it either.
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
- **Character fixes from the locale split:** `scroll_direction_up`, `scroll_direction_down`, `keyboard_action_format`, `keyboard_hotkey_format`, `stat_input`, and `stat_input_idle` in Turkish; `keyboard_hotkey_format` in German; `stat_input_idle` in Spanish; `scroll_direction_up`, `scroll_direction_down`, `stat_input`, and `stat_input_idle` in French; `scroll_direction_down` in Italian; and `stat_input_detected` in Russian.

When a native speaker has reviewed a language, update its row in the table and remove it from this list.

**Suggesting a correction:** open an issue that names the language and quotes the current text and your wording, ideally with a screenshot. Alternatively, edit the value in `src/clickforme/locales/<code>.py` and open a pull request. Keep the key and any `{placeholders}` as they are.

## Adding a String

1. Add the key and its English text to `en.py`. English is the source of truth for the key set.
2. Add the same key to every other locale file, in the same position, so the files stay easy to compare line by line.
3. Keep placeholders such as `{count}`, `{width}`, and `{delay:.2f}` exactly as they are in English, format spec included.

## Adding a Language

1. Copy `en.py` to `locales/<code>.py` (for example `nl.py`), update its docstring, and translate every value.
2. Import the module in [locales/\_\_init\_\_.py](../src/clickforme/locales/__init__.py) and add it to `LOCALE_CATALOGS`.
3. Add the picker label to `LANGUAGE_OPTIONS` in [i18n.py](../src/clickforme/i18n.py), for example `"NL": "nl"`.
4. Run the tests.

## Validation

[test_i18n.py](../tests/test_i18n.py) runs as part of `pytest` and fails when:

- a locale file is missing an English key, or has a key that English does not have
- a placeholder or its format spec differs from English
- `LANGUAGE_OPTIONS`, `LOCALE_CATALOGS`, and the files in `locales/` do not list the same languages

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_i18n.py
```

To list missing keys directly:

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); from clickforme.i18n import get_missing_translation_keys; print(get_missing_translation_keys())"
```

A result of `{}` means every language has the full key set.
