"""Persistent user settings with portable-mode support.

Settings live in ``settings.json``. In portable mode (a ``ClickForMe.portable``
marker file next to the executable, or ``CLICKFORME_PORTABLE=1``) that file is
kept beside the executable; otherwise it goes to the per-user config folder
(``%APPDATA%\\ClickForMe`` on Windows).

``load_settings`` never raises: missing, unreadable, corrupt, or invalid data
falls back to safe defaults with a logged warning. ``save_settings`` writes
atomically and raises ``OSError`` if the file cannot be written.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from . import resources
from .i18n import LANGUAGE_OPTIONS

logger = logging.getLogger(__name__)

APP_DIR_NAME = "ClickForMe"
SETTINGS_FILENAME = "settings.json"
SETTINGS_VERSION = 1
PORTABLE_MARKER = "ClickForMe.portable"
PORTABLE_ENV = "CLICKFORME_PORTABLE"
MAX_SETTINGS_BYTES = 64 * 1024

SUPPORTED_LANGUAGES = frozenset(LANGUAGE_OPTIONS.values())
RANDOM_OFFSET_MIN = 0.0
RANDOM_OFFSET_MAX = 50.0

_TRUTHY = frozenset({"1", "true", "yes", "on"})
# Tk geometry: WIDTHxHEIGHT with an optional +X+Y offset (offsets may be negative).
_GEOMETRY_RE = re.compile(r"^[1-9]\d{0,4}x[1-9]\d{0,4}(?:[+-]-?\d{1,6}[+-]-?\d{1,6})?$", re.ASCII)


@dataclass(frozen=True)
class AppSettings:
    language: str = "tr"
    human_enabled: bool = True
    random_offset: float = 2.0
    loop_enabled: bool = True
    window_geometry: str = ""
    minimize_to_tray: bool = False
    onboarding_completed: bool = False


_DEFAULTS = AppSettings()


# --- location ------------------------------------------------------------------


def is_portable_mode() -> bool:
    """Return True when settings should live next to the executable."""
    if os.environ.get(PORTABLE_ENV, "").strip().lower() in _TRUTHY:
        return True
    try:
        return (resources.app_dir() / PORTABLE_MARKER).is_file()
    except OSError:
        return False


def _user_config_base() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        return Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return Path(xdg) if xdg else Path.home() / ".config"


def settings_dir() -> Path:
    """Return the folder that holds ``settings.json``."""
    if is_portable_mode():
        return resources.app_dir()
    return _user_config_base() / APP_DIR_NAME


def settings_path() -> Path:
    return settings_dir() / SETTINGS_FILENAME


# --- validation ---------------------------------------------------------------


def _warn_invalid(name: str, value: Any, fallback: Any) -> None:
    logger.warning("Ignoring invalid setting %s=%r; using %r", name, value, fallback)


def _clean_language(value: Any) -> str:
    if isinstance(value, str) and value.strip().lower() in SUPPORTED_LANGUAGES:
        return value.strip().lower()
    _warn_invalid("language", value, _DEFAULTS.language)
    return _DEFAULTS.language


def _clean_flag(name: str, value: Any) -> bool:
    if isinstance(value, bool):
        return value
    fallback = getattr(_DEFAULTS, name)
    _warn_invalid(name, value, fallback)
    return fallback


def _clean_random_offset(value: Any) -> float:
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not is_number or (isinstance(value, float) and not math.isfinite(value)):
        _warn_invalid("random_offset", value, _DEFAULTS.random_offset)
        return _DEFAULTS.random_offset
    # Clamp before converting: float() overflows on integers past ~1e308.
    return float(min(RANDOM_OFFSET_MAX, max(RANDOM_OFFSET_MIN, value)))


def _clean_geometry(value: Any) -> str:
    if isinstance(value, str) and (value == "" or _GEOMETRY_RE.fullmatch(value)):
        return value
    _warn_invalid("window_geometry", value, _DEFAULTS.window_geometry)
    return _DEFAULTS.window_geometry


def _from_mapping(raw: Mapping[str, Any]) -> AppSettings:
    known = {field.name for field in fields(AppSettings)}
    missing = sorted(known - raw.keys())
    if missing:
        logger.info("Settings file lacks %s; using defaults for them", ", ".join(missing))
    merged = {**asdict(_DEFAULTS), **{key: raw[key] for key in known & raw.keys()}}
    return AppSettings(
        language=_clean_language(merged["language"]),
        human_enabled=_clean_flag("human_enabled", merged["human_enabled"]),
        random_offset=_clean_random_offset(merged["random_offset"]),
        loop_enabled=_clean_flag("loop_enabled", merged["loop_enabled"]),
        window_geometry=_clean_geometry(merged["window_geometry"]),
        minimize_to_tray=_clean_flag("minimize_to_tray", merged["minimize_to_tray"]),
        onboarding_completed=_clean_flag("onboarding_completed", merged["onboarding_completed"]),
    )


# --- load / save ---------------------------------------------------------------


def _read_raw(path: Path) -> Mapping[str, Any] | None:
    try:
        if path.stat().st_size > MAX_SETTINGS_BYTES:
            logger.warning("Settings file %s is larger than %d bytes; ignoring it", path, MAX_SETTINGS_BYTES)
            return None
        # utf-8-sig also accepts files saved with a BOM (Notepad, PowerShell 5.1).
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        logger.info("No settings file at %s; using defaults", path)
        return None
    except (OSError, ValueError) as exc:  # ValueError covers JSON and UTF-8 decode errors.
        logger.warning("Could not read settings file %s (%s); using defaults", path, exc)
        return None
    if not isinstance(raw, dict):
        logger.warning("Settings file %s does not hold a JSON object; using defaults", path)
        return None
    return raw


def load_settings(path: Path | None = None) -> AppSettings:
    """Load settings, falling back to defaults on any problem. Never raises."""
    try:
        target = path if path is not None else settings_path()
        raw = _read_raw(target)
        return _DEFAULTS if raw is None else _from_mapping(raw)
    except Exception:  # Last-resort guard: startup must never fail on settings.
        logger.exception("Unexpected error while loading settings; using defaults")
        return _DEFAULTS


def save_settings(settings: AppSettings, path: Path | None = None) -> Path:
    """Validate and atomically write settings. Returns the written path.

    Raises ``OSError`` when the folder or file cannot be written; the previous
    file, if any, is left untouched.
    """
    target = path if path is not None else settings_path()
    clean = _from_mapping(asdict(settings))
    payload = json.dumps({"version": SETTINGS_VERSION, **asdict(clean)}, indent=2, ensure_ascii=False)

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target
