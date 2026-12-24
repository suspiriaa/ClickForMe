"""Playback presets: named sets of playback options to save, share and apply.

- :class:`PlaybackPreset` holds one set of options.
- :class:`PresetLibrary` is an immutable, name-sorted collection. Names are
  unique ignoring letter case.
- :func:`load_presets` and :func:`save_presets` keep the user's presets in
  ``presets.json`` next to the settings. Loading never raises.
- :func:`export_presets` and :func:`import_presets` share presets as
  ``.cfm-presets.json`` files. Importing is strict and raises
  :class:`PresetValidationError` with a clear message.
"""

from __future__ import annotations

import itertools
import json
import logging
import math
import unicodedata
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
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


class PresetValidationError(ValueError):
    """Raised when a preset, a preset list or a preset file breaks the rules."""


@dataclass(frozen=True)
class PlaybackPreset:
    """One named set of playback options.

    Build it with :func:`make_preset` to get a validated, normalized preset.
    """

    name: str
    human_enabled: bool
    random_offset: float
    loop_enabled: bool


def make_preset(name: str, *, human_enabled: bool, random_offset: float, loop_enabled: bool) -> PlaybackPreset:
    """Return a validated preset; the name is trimmed and the offset stored as a float."""
    return PlaybackPreset(
        name=_clean_name(name),
        human_enabled=_require_flag(human_enabled, "human_enabled"),
        random_offset=_clean_offset(random_offset),
        loop_enabled=_require_flag(loop_enabled, "loop_enabled"),
    )


def validate_preset(preset: PlaybackPreset) -> PlaybackPreset:
    """Check a preset built by hand and return its normalized form."""
    return make_preset(
        preset.name,
        human_enabled=preset.human_enabled,
        random_offset=preset.random_offset,
        loop_enabled=preset.loop_enabled,
    )


def preset_to_dict(preset: PlaybackPreset) -> dict[str, object]:
    return {
        "name": preset.name,
        "human_enabled": preset.human_enabled,
        "random_offset": preset.random_offset,
        "loop_enabled": preset.loop_enabled,
    }


def preset_from_dict(raw: object) -> PlaybackPreset:
    """Validate one preset object from a file. Unknown fields are ignored."""
    if not isinstance(raw, Mapping):
        raise PresetValidationError("must be an object")
    missing = [field for field in ("name", "human_enabled", "random_offset", "loop_enabled") if field not in raw]
    if missing:
        raise PresetValidationError(f"is missing {', '.join(missing)}")
    return make_preset(
        raw["name"],
        human_enabled=raw["human_enabled"],
        random_offset=raw["random_offset"],
        loop_enabled=raw["loop_enabled"],
    )


@dataclass(frozen=True)
class PresetLibrary:
    """An immutable set of presets, sorted by name ignoring case.

    Every change returns a new library. Names are unique ignoring letter
    case, and a library holds at most :data:`MAX_PRESETS` presets.
    """

    presets: tuple[PlaybackPreset, ...] = ()

    def __post_init__(self) -> None:
        checked = [validate_preset(preset) for preset in self.presets]
        _ensure_unique_names(checked)
        _ensure_capacity(len(checked))
        object.__setattr__(self, "presets", tuple(sorted(checked, key=_sort_key)))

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
        """The preset with this name, ignoring case and surrounding spaces."""
        wanted = name.strip().casefold()
        return next((preset for preset in self.presets if preset.name.casefold() == wanted), None)

    def save(self, preset: PlaybackPreset) -> PresetLibrary:
        """Add ``preset``, or replace the preset with the same name (ignoring case)."""
        checked = validate_preset(preset)
        others = [item for item in self.presets if item.name.casefold() != checked.name.casefold()]
        if len(others) == len(self.presets):
            _ensure_capacity(len(self.presets) + 1)
        return PresetLibrary((*others, checked))

    def remove(self, name: str) -> PresetLibrary:
        """Remove the preset with this name. Raises ``KeyError`` if there is none."""
        found = self._require(name)
        return PresetLibrary(tuple(item for item in self.presets if item is not found))

    def rename(self, old_name: str, new_name: str) -> PresetLibrary:
        """Rename a preset, keeping its options. A change of letter case alone is allowed."""
        found = self._require(old_name)
        renamed = replace(found, name=_clean_name(new_name))
        clash = self.get(renamed.name)
        if clash is not None and clash is not found:
            raise PresetValidationError(f'A preset named "{clash.name}" already exists.')
        return PresetLibrary(tuple(renamed if item is found else item for item in self.presets))

    def with_imported(self, presets: Iterable[PlaybackPreset]) -> tuple[PresetLibrary, list[PlaybackPreset]]:
        """Add imported presets, numbering any name already taken ("Farm" becomes "Farm (2)").

        Returns the new library and the presets as they were added. If they
        do not all fit, nothing is added and :class:`PresetValidationError`
        is raised.
        """
        incoming = [validate_preset(preset) for preset in presets]
        _ensure_capacity(len(self.presets) + len(incoming))
        taken = {item.name.casefold() for item in self.presets}
        added = _number_duplicates(incoming, taken)
        return PresetLibrary((*self.presets, *added)), added

    def _require(self, name: str) -> PlaybackPreset:
        found = self.get(name)
        if found is None:
            raise KeyError(name)
        return found


# --- files ------------------------------------------------------------------------


def presets_path() -> Path:
    """Where the user's presets are kept: ``presets.json`` in the settings folder."""
    return settings_dir() / PRESETS_FILENAME


def load_presets(path: Path | None = None) -> list[PlaybackPreset]:
    """Load the user's presets, sorted by name. Never raises.

    A missing or unreadable file gives an empty list. In a readable file,
    presets that break the rules are skipped with a warning, so one bad
    entry does not lose the others.
    """
    target = path
    try:
        target = path if path is not None else presets_path()
        entries = _read_preset_entries(target)
    except FileNotFoundError:
        logger.info("No presets file at %s; starting with no presets", target)
        return []
    except (OSError, PresetValidationError) as exc:
        logger.warning("Could not load presets from %s (%s); starting with no presets", target, exc)
        return []
    except Exception:  # Last-resort guard: startup must never fail on presets.
        logger.exception("Unexpected error while loading presets; starting with no presets")
        return []
    return _lenient_presets(entries, target)


def save_presets(path: Path | None, presets: Iterable[PlaybackPreset]) -> Path:
    """Validate and atomically write the user's presets. Returns the written path.

    ``path=None`` means :func:`presets_path`. Raises
    :class:`PresetValidationError` before writing anything if the presets
    break the rules, and ``OSError`` if the file cannot be written; the
    previous file is then left as it was.
    """
    target = path if path is not None else presets_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    _write_preset_file(target, presets)
    return target


def export_presets(path: Path, presets: Iterable[PlaybackPreset]) -> Path:
    """Write presets to a shareable file (use :data:`PRESET_FILE_SUFFIX` in the file dialog)."""
    _write_preset_file(path, presets)
    return path


def import_presets(path: Path) -> list[PlaybackPreset]:
    """Read presets from a shared file, in file order.

    Duplicate names inside the file are numbered. Pass the result to
    :meth:`PresetLibrary.with_imported`. Raises
    :class:`PresetValidationError` for a file that is not a valid preset
    file, and ``OSError`` if it cannot be read.
    """
    entries = _read_preset_entries(path)
    if len(entries) > MAX_PRESETS:
        raise PresetValidationError(f"A preset file can hold at most {MAX_PRESETS} presets (this one has {len(entries)}).")
    presets = []
    for number, raw in enumerate(entries, start=1):
        try:
            presets.append(preset_from_dict(raw))
        except PresetValidationError as exc:
            raise PresetValidationError(f"Preset #{number}: {exc}") from exc
    return _number_duplicates(presets, set())


def _write_preset_file(path: Path, presets: Iterable[PlaybackPreset]) -> None:
    library = PresetLibrary.from_presets(presets)
    payload = {
        "app": PRESET_FILE_APP,
        "kind": PRESET_FILE_KIND,
        "version": PRESET_FILE_VERSION,
        "presets": [preset_to_dict(preset) for preset in library],
    }
    data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    write_file_atomically(path, data)


def _read_preset_entries(path: Path) -> list[Any]:
    """Return the raw preset list of a preset file after checking its header."""
    if path.stat().st_size > MAX_PRESET_FILE_BYTES:
        raise PresetValidationError(f"The preset file is too large (over {MAX_PRESET_FILE_BYTES // 1024} KB).")
    try:
        # utf-8-sig also accepts files saved with a BOM (Notepad, PowerShell 5.1).
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:  # JSON and UTF-8 decode errors
        raise PresetValidationError(f"This is not a valid preset file ({exc}).") from exc
    if not isinstance(raw, Mapping):
        raise PresetValidationError("This is not a valid preset file (it does not hold a JSON object).")
    if raw.get("app") != PRESET_FILE_APP or raw.get("kind") != PRESET_FILE_KIND:
        raise PresetValidationError("This is not a ClickForMe preset file.")
    version = raw.get("version")
    if not isinstance(version, int) or isinstance(version, bool):
        raise PresetValidationError("The preset file version must be a whole number.")
    if version > PRESET_FILE_VERSION:
        raise PresetValidationError("This preset file was made by a newer version of ClickForMe.")
    entries = raw.get("presets")
    if not isinstance(entries, list):
        raise PresetValidationError("The preset file's presets must be a list.")
    return entries


def _lenient_presets(entries: list[Any], source: Path) -> list[PlaybackPreset]:
    kept: list[PlaybackPreset] = []
    taken: set[str] = set()
    for number, raw in enumerate(entries, start=1):
        if len(kept) == MAX_PRESETS:
            logger.warning("Presets file %s holds more than %d presets; ignoring the rest", source, MAX_PRESETS)
            break
        try:
            preset = preset_from_dict(raw)
        except PresetValidationError as exc:
            logger.warning("Skipping preset #%d in %s: %s", number, source, exc)
            continue
        if preset.name.casefold() in taken:
            logger.warning('Skipping preset #%d in %s: the name "%s" is used twice', number, source, preset.name)
            continue
        taken.add(preset.name.casefold())
        kept.append(preset)
    return sorted(kept, key=_sort_key)


# --- rules --------------------------------------------------------------------------


def _clean_name(value: Any) -> str:
    if not isinstance(value, str):
        raise PresetValidationError("The preset name must be a string.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise PresetValidationError("The preset name contains invalid Unicode.") from exc
    name = value.strip()
    if not name:
        raise PresetValidationError("The preset name must not be empty.")
    if len(name.splitlines()) > 1:
        raise PresetValidationError("The preset name must be a single line.")
    if any(unicodedata.category(character) == "Cc" for character in name):
        raise PresetValidationError("The preset name must not contain control characters.")
    if len(name) > MAX_NAME_LENGTH:
        raise PresetValidationError(f"The preset name must be at most {MAX_NAME_LENGTH} characters (got {len(name)}).")
    return name


def _require_flag(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise PresetValidationError(f"{field} must be true or false.")
    return value


def _clean_offset(value: Any) -> float:
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not is_number or not math.isfinite(value):
        raise PresetValidationError("random_offset must be a number.")
    if not RANDOM_OFFSET_MIN <= value <= RANDOM_OFFSET_MAX:
        raise PresetValidationError(
            f"random_offset must be between {RANDOM_OFFSET_MIN:g} and {RANDOM_OFFSET_MAX:g} (got {value:g})."
        )
    return float(value)


def _ensure_unique_names(presets: list[PlaybackPreset]) -> None:
    seen: set[str] = set()
    for preset in presets:
        key = preset.name.casefold()
        if key in seen:
            raise PresetValidationError(f'The preset name "{preset.name}" is used more than once.')
        seen.add(key)


def _ensure_capacity(count: int) -> None:
    if count > MAX_PRESETS:
        raise PresetValidationError(f"You can keep at most {MAX_PRESETS} presets.")


def _number_duplicates(presets: list[PlaybackPreset], taken: set[str]) -> list[PlaybackPreset]:
    """Rename presets whose name is in ``taken`` (or earlier in the list) to "Name (2)", "Name (3)"..."""
    result: list[PlaybackPreset] = []
    used = set(taken)
    for preset in presets:
        name = _first_free_name(preset.name, used)
        used.add(name.casefold())
        result.append(preset if name == preset.name else replace(preset, name=name))
    return result


def _first_free_name(name: str, used: set[str]) -> str:
    if name.casefold() not in used:
        return name
    for number in itertools.count(2):
        suffix = f" ({number})"
        candidate = name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        if candidate.casefold() not in used:
            return candidate
    raise AssertionError("unreachable")  # itertools.count never ends


def _sort_key(preset: PlaybackPreset) -> tuple[str, str]:
    return preset.name.casefold(), preset.name
