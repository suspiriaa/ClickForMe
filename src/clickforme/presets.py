"""Playback presets: named sets of playback options to save, share and apply.

- :class:`PlaybackPreset` holds one set of options and validates itself.
- :class:`PresetLibrary` is an immutable, name-sorted collection. Names are
  unique ignoring letter case.
- :func:`load_presets` and :func:`save_presets` keep the user's presets in
  ``presets.json`` next to the settings. Loading never raises.
- :func:`export_presets` and :func:`import_presets` share presets as
  ``.cfm-presets.json`` files. Importing is strict and raises
  :class:`PresetValidationError` with a message meant for the user.

File format, the same for both files::

    {"app": "Click For Me", "kind": "playback-presets", "version": 1,
     "presets": [{"name": ..., "human_enabled": ..., "random_offset": ...,
                  "loop_enabled": ...}]}

Readers ignore fields they do not know, so adding an optional field does
not need a new version. Raise ``version`` only for changes that older
builds would misread; they then refuse the file as "made by a newer
version".
"""

from __future__ import annotations

import itertools
import json
import logging
import math
import shutil
import unicodedata
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from .serializer import write_file_atomically
from .settings import RANDOM_OFFSET_MAX, RANDOM_OFFSET_MIN, settings_dir

logger = logging.getLogger(__name__)

PRESETS_FILENAME = "presets.json"
PRESET_FILE_SUFFIX = ".cfm-presets.json"
PRESET_FILE_APP = "Click For Me"
PRESET_FILE_KIND = "playback-presets"
PRESET_FILE_VERSION = 1

MAX_PRESETS = 50
MAX_NAME_LENGTH = 40
MAX_PRESET_FILE_BYTES = 256 * 1024

_FIELD_LABELS = {
    "name": "name",
    "human_enabled": "human-like clicks setting",
    "random_offset": "random offset",
    "loop_enabled": "loop setting",
}
# Zero-width (non-)joiners are format characters that Persian, Indic scripts
# and emoji sequences need; every other format character is invisible noise.
_ALLOWED_FORMAT_CHARACTERS = frozenset("\u200c\u200d")


class PresetValidationError(ValueError):
    """A preset, preset list or preset file breaks the rules. The message is meant for the user."""


class PresetNotFoundError(KeyError):
    """No preset has the given name. A ``KeyError`` with a readable message."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name

    def __str__(self) -> str:
        return f'There is no preset named "{self.name}".'


@dataclass(frozen=True)
class PlaybackPreset:
    """One named set of playback options.

    Building one validates it: the name is trimmed and NFC-normalized and the
    offset stored as a float, or :class:`PresetValidationError` is raised.
    """

    name: str
    human_enabled: bool
    random_offset: float
    loop_enabled: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _clean_name(self.name))
        _require_switch(self.human_enabled, "human_enabled")
        object.__setattr__(self, "random_offset", _clean_offset(self.random_offset))
        _require_switch(self.loop_enabled, "loop_enabled")


def make_preset(name: str, *, human_enabled: bool, random_offset: float, loop_enabled: bool) -> PlaybackPreset:
    """Keyword-only shortcut for :class:`PlaybackPreset`."""
    return PlaybackPreset(name, human_enabled, random_offset, loop_enabled)


def preset_to_dict(preset: PlaybackPreset) -> dict[str, object]:
    return {
        "name": preset.name,
        "human_enabled": preset.human_enabled,
        "random_offset": preset.random_offset,
        "loop_enabled": preset.loop_enabled,
    }


def preset_from_dict(raw: object) -> PlaybackPreset:
    """Build a preset from one entry of a preset file. Unknown fields are ignored."""
    if not isinstance(raw, Mapping):
        raise PresetValidationError("It is not a preset entry.")
    missing = [_FIELD_LABELS[field] for field in _FIELD_LABELS if field not in raw]
    if missing:
        raise PresetValidationError(f"It is missing the {', '.join(missing)}.")
    return PlaybackPreset(raw["name"], raw["human_enabled"], raw["random_offset"], raw["loop_enabled"])


@dataclass(frozen=True)
class PresetLibrary:
    """An immutable set of presets, sorted by name ignoring case.

    Every change returns a new library. Names are unique ignoring letter
    case, and a library holds at most :data:`MAX_PRESETS` presets.
    """

    presets: tuple[PlaybackPreset, ...] = ()

    def __post_init__(self) -> None:
        items = tuple(self.presets)
        if not all(isinstance(item, PlaybackPreset) for item in items):
            raise PresetValidationError("A preset library can only hold presets; something else is not a preset.")
        _ensure_unique_names(items)
        _ensure_capacity(len(items))
        object.__setattr__(self, "presets", tuple(sorted(items, key=_sort_key)))

    @classmethod
    def from_presets(cls, presets: Iterable[PlaybackPreset]) -> PresetLibrary:
        return cls(tuple(presets))

    def __len__(self) -> int:
        return len(self.presets)

    def __iter__(self) -> Iterator[PlaybackPreset]:
        return iter(self.presets)

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and self.get(name) is not None

    def names(self) -> list[str]:
        return [preset.name for preset in self.presets]

    def get(self, name: str) -> PlaybackPreset | None:
        """The preset with this name, ignoring case, normalization and surrounding spaces."""
        wanted = _name_key(name.strip())
        return next((preset for preset in self.presets if _name_key(preset.name) == wanted), None)

    def add_or_replace(self, preset: PlaybackPreset) -> PresetLibrary:
        """Add ``preset``, or replace the preset with the same name (ignoring case).

        Check ``preset.name in library`` first to tell the two apart.
        """
        others = [item for item in self.presets if _name_key(item.name) != _name_key(preset.name)]
        if len(others) == len(self.presets):
            _ensure_capacity(len(self.presets) + 1)
        return PresetLibrary((*others, preset))

    def remove(self, name: str) -> PresetLibrary:
        """Remove the preset with this name, or raise :class:`PresetNotFoundError`."""
        found = self._require(name)
        return PresetLibrary(tuple(item for item in self.presets if item is not found))

    def rename(self, old_name: str, new_name: str) -> PresetLibrary:
        """Rename a preset, keeping its options. A change of letter case alone is allowed."""
        found = self._require(old_name)
        renamed = replace(found, name=new_name)
        clash = self.get(renamed.name)
        if clash is not None and clash is not found:
            raise PresetValidationError(f'A preset named "{clash.name}" already exists.')
        return PresetLibrary(tuple(renamed if item is found else item for item in self.presets))

    def with_imported(self, presets: Iterable[PlaybackPreset]) -> tuple[PresetLibrary, list[PlaybackPreset]]:
        """Add imported presets, numbering every name already taken ("Farm" becomes "Farm (2)").

        Names are checked against the library and against earlier presets in
        the same batch. Returns the new library and the presets as added, in
        input order, so ``added[i].name != presets[i].name`` shows a rename.
        If they do not all fit, nothing is added and
        :class:`PresetValidationError` is raised.
        """
        incoming = list(presets)
        _ensure_capacity(len(self.presets) + len(incoming))
        used = {_name_key(item.name) for item in self.presets}
        added = []
        for preset in incoming:
            name = _first_free_name(preset.name, used)
            used.add(_name_key(name))
            added.append(preset if name == preset.name else replace(preset, name=name))
        return PresetLibrary((*self.presets, *added)), added

    def _require(self, name: str) -> PlaybackPreset:
        found = self.get(name)
        if found is None:
            raise PresetNotFoundError(name)
        return found


# --- files ------------------------------------------------------------------------


def presets_path() -> Path:
    """Where the user's presets are kept: ``presets.json`` in the settings folder."""
    return settings_dir() / PRESETS_FILENAME


def load_presets(path: Path | None = None) -> list[PlaybackPreset]:
    """Load the user's presets, sorted by name. Never raises.

    A missing file gives an empty list. If the file cannot be used as a
    whole (broken, not a preset file, made by a newer version), or some
    entries had to be dropped (invalid, duplicate, over the limit), a
    timestamped copy is kept next to it as ``presets.json.<time>.bad``
    before the next save replaces it.
    """
    target = path
    try:
        target = path if path is not None else presets_path()
        entries = _read_preset_entries(target)
        presets, dropped = _lenient_presets(entries, target)
    except FileNotFoundError:
        logger.info("No presets file at %s; starting with no presets", target)
        return []
    except (OSError, PresetValidationError) as exc:
        logger.warning("Could not load presets from %s (%s); starting with no presets", target, exc)
        _keep_a_copy(target)
        return []
    except Exception:  # Last-resort guard: startup must never fail on presets.
        logger.exception("Unexpected error while loading presets from %s; starting with no presets", target)
        _keep_a_copy(target)
        return []
    if dropped:
        _keep_a_copy(target)
    return presets


def save_presets(path: Path | None, presets: Iterable[PlaybackPreset]) -> Path:
    """Validate and atomically write the user's presets. Returns the written path.

    ``path=None`` means :func:`presets_path`. Raises
    :class:`PresetValidationError` before touching the disk if the presets
    break the rules, and ``OSError`` if the file cannot be written; the
    previous file is then left as it was.
    """
    target = path if path is not None else presets_path()
    data = _encode_preset_file(presets)
    target.parent.mkdir(parents=True, exist_ok=True)
    write_file_atomically(target, data)
    return target


def export_presets(path: Path, presets: Iterable[PlaybackPreset]) -> Path:
    """Write presets to a shareable file (use :data:`PRESET_FILE_SUFFIX` in the file dialog)."""
    write_file_atomically(path, _encode_preset_file(presets))
    return path


def import_presets(path: Path) -> list[PlaybackPreset]:
    """Read presets from a shared file, in file order and with their names unchanged.

    Pass the result to :meth:`PresetLibrary.with_imported`, which numbers
    any clashing names. Raises :class:`PresetValidationError` for a file
    that is not a valid preset file, and ``OSError`` if it cannot be read.
    """
    entries = _read_preset_entries(path)
    if len(entries) > MAX_PRESETS:
        raise PresetValidationError(
            f"A preset file can hold at most {MAX_PRESETS} presets (this one has {len(entries)})."
        )
    presets = []
    for number, raw in enumerate(entries, start=1):
        try:
            presets.append(preset_from_dict(raw))
        except PresetValidationError as exc:
            raise PresetValidationError(f"{_entry_label(number, raw)}: {exc}") from exc
    return presets


def _encode_preset_file(presets: Iterable[PlaybackPreset]) -> bytes:
    library = PresetLibrary.from_presets(presets)
    payload = {
        "app": PRESET_FILE_APP,
        "kind": PRESET_FILE_KIND,
        "version": PRESET_FILE_VERSION,
        "presets": [preset_to_dict(preset) for preset in library],
    }
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _read_preset_entries(path: Path) -> list[Any]:
    """Return the raw preset list of a preset file after checking its header."""
    if path.stat().st_size > MAX_PRESET_FILE_BYTES:
        raise PresetValidationError(f"The preset file is too large (over {MAX_PRESET_FILE_BYTES // 1024} KB).")
    try:
        # utf-8-sig also accepts files saved with a BOM (Notepad, PowerShell 5.1).
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise PresetValidationError("The file is not UTF-8 text, so it is not a preset file.") from exc
    except json.JSONDecodeError as exc:
        raise PresetValidationError(f"The file is not valid JSON (line {exc.lineno}, column {exc.colno}).") from exc
    except ValueError as exc:  # json.loads' only other ValueError: an integer past Python's digit limit
        raise PresetValidationError(
            "The file holds a value ClickForMe cannot read (a number with too many digits)."
        ) from exc
    except RecursionError as exc:
        raise PresetValidationError("The file is nested too deeply to be a preset file.") from exc
    if not isinstance(raw, Mapping) or raw.get("app") != PRESET_FILE_APP or raw.get("kind") != PRESET_FILE_KIND:
        raise PresetValidationError("This is not a ClickForMe preset file.")
    version = raw.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise PresetValidationError("The preset file version is not valid.")
    if version > PRESET_FILE_VERSION:
        raise PresetValidationError("This preset file was made by a newer version of ClickForMe.")
    entries = raw.get("presets")
    if not isinstance(entries, list):
        raise PresetValidationError("The preset file has no preset list.")
    return entries


def _lenient_presets(entries: list[Any], source: Path) -> tuple[list[PlaybackPreset], bool]:
    """Keep the valid, unique presets (at most MAX_PRESETS); report whether any were dropped."""
    kept: list[PlaybackPreset] = []
    taken: set[str] = set()
    dropped = False
    for number, raw in enumerate(entries, start=1):
        if len(kept) == MAX_PRESETS:
            logger.warning("Presets file %s holds more than %d presets; ignoring the rest", source, MAX_PRESETS)
            dropped = True
            break
        try:
            preset = preset_from_dict(raw)
        except PresetValidationError as exc:
            logger.warning("Skipping preset #%d in %s: %s", number, source, exc)
            dropped = True
            continue
        if _name_key(preset.name) in taken:
            logger.warning('Skipping preset #%d in %s: the name "%s" is used twice', number, source, preset.name)
            dropped = True
            continue
        taken.add(_name_key(preset.name))
        kept.append(preset)
    return sorted(kept, key=_sort_key), dropped


def _keep_a_copy(path: Path | None) -> None:
    """Copy a presets file that could not be fully loaded, so the next save does not lose it."""
    if path is None or not path.is_file():
        return
    backup = path.with_name(f"{path.name}.{datetime.now():%Y%m%d-%H%M%S}.bad")
    try:
        shutil.copy2(path, backup)
    except OSError as exc:
        logger.warning("Could not keep a copy of %s (%s)", path, exc)
        return
    logger.warning("Kept a copy of %s as %s; the next save will replace the original", path, backup.name)


def _entry_label(number: int, raw: object) -> str:
    name = raw.get("name") if isinstance(raw, Mapping) else None
    if isinstance(name, str) and name.strip():
        return f'Preset #{number} ("{name.strip()[:MAX_NAME_LENGTH]}")'
    return f"Preset #{number}"


# --- rules --------------------------------------------------------------------------


def _clean_name(value: Any) -> str:
    if not isinstance(value, str):
        raise PresetValidationError("The name must be text.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise PresetValidationError("The name contains characters that cannot be saved.") from exc
    name = unicodedata.normalize("NFC", value).strip()
    if not name:
        raise PresetValidationError("The name must not be empty.")
    if len(name.splitlines()) > 1:
        raise PresetValidationError("The name must be a single line.")
    if any(_is_hidden_character(character) for character in name):
        raise PresetValidationError("The name must not contain control or invisible characters.")
    if len(name) > MAX_NAME_LENGTH:
        raise PresetValidationError(f"The name must be at most {MAX_NAME_LENGTH} characters (it has {len(name)}).")
    return name


def _is_hidden_character(character: str) -> bool:
    category = unicodedata.category(character)
    return category == "Cc" or (category == "Cf" and character not in _ALLOWED_FORMAT_CHARACTERS)


def _require_switch(value: Any, field: str) -> None:
    if not isinstance(value, bool):
        raise PresetValidationError(f"The {_FIELD_LABELS[field]} must be on or off (true or false).")


def _clean_offset(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and math.isnan(value)):
        raise PresetValidationError("The random offset must be a number.")
    # Compare before converting: float() overflows on huge integers, and
    # math.isfinite() raises OverflowError for them.
    if not RANDOM_OFFSET_MIN <= value <= RANDOM_OFFSET_MAX:
        raise PresetValidationError(
            f"The random offset must be from {RANDOM_OFFSET_MIN:g} to {RANDOM_OFFSET_MAX:g} (got {_describe_number(value)})."
        )
    return float(value)


def _describe_number(value: int | float) -> str:
    if isinstance(value, int) and abs(value) >= 10**9:
        return "a very large number"
    return f"{value:g}"


def _ensure_unique_names(presets: tuple[PlaybackPreset, ...]) -> None:
    seen: set[str] = set()
    for preset in presets:
        key = _name_key(preset.name)
        if key in seen:
            raise PresetValidationError(f'The preset name "{preset.name}" is used more than once.')
        seen.add(key)


def _ensure_capacity(count: int) -> None:
    if count > MAX_PRESETS:
        raise PresetValidationError(f"You can keep at most {MAX_PRESETS} presets.")


def _first_free_name(name: str, used: set[str]) -> str:
    if _name_key(name) not in used:
        return name
    for number in itertools.count(2):
        suffix = f" ({number})"
        candidate = name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        if _name_key(candidate) not in used:
            return candidate
    raise AssertionError("unreachable")  # itertools.count never ends


def _name_key(name: str) -> str:
    """Comparison key for names: NFC-normalized and case-folded ("Straße" matches "STRASSE")."""
    return unicodedata.normalize("NFC", name).casefold()


def _sort_key(preset: PlaybackPreset) -> tuple[str, str]:
    return _name_key(preset.name), preset.name
