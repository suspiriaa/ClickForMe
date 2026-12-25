"""Keep pynput's macOS keyboard listener away from text-input calls that need the main thread.

pynput 1.7 and 1.8 start the macOS keyboard listener by calling ``keycode_context()`` on the
listener's own thread. That function asks the Text Input Sources service for the current
keyboard layout (``TISCopyCurrentKeyboardInputSource``, ``TISGetInputSourceProperty``).
macOS 14 and later expect those calls on the main thread and can abort the whole process
(``_dispatch_assert_queue_fail``) when another thread makes them.

:func:`apply_pynput_main_thread_patch` reads the layout once, on the main thread at startup,
and points pynput at a ``keycode_context`` that hands back that saved result. A saved layout
cannot go stale in a way that matters here: pynput 1.7/1.8 store the listener's context but
never read it, and ClickForMe creates no pynput keyboard ``Controller`` (the other user).

On every other platform, and for pynput versions this was not checked against, nothing changes.
"""

from __future__ import annotations

import contextlib
import importlib
import logging
import sys
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from types import ModuleType
from typing import Any

logger = logging.getLogger(__name__)

UTIL_MODULE = "pynput._util.darwin"
KEYBOARD_MODULE = "pynput.keyboard._darwin"
INFO_MODULE = "pynput._info"
# The (major, minor) series whose macOS keyboard code this patch was read against (1.7.7 and 1.8.1).
# A newer pynput is left alone and the macOS self-test then fails: re-check its
# keyboard/_darwin.py and _util/darwin.py before adding it here.
SUPPORTED_PYNPUT_SERIES = frozenset({(1, 7), (1, 8)})
_PATCH_MARKER = "_clickforme_saved_layout"


@dataclass(frozen=True)
class PatchResult:
    applied: bool
    reason: str


def apply_pynput_main_thread_patch() -> PatchResult:
    """On macOS, read the keyboard layout now and make pynput reuse it. Elsewhere, do nothing.

    Call it from the main thread before any keyboard listener starts. It never raises: if the
    patch cannot be applied, the reason is logged and pynput keeps its own behaviour.
    """
    if sys.platform != "darwin":
        return PatchResult(False, "only needed on macOS")
    if threading.current_thread() is not threading.main_thread():
        result = PatchResult(False, "must be called on the main thread")
    else:
        result = _apply()
    if result.applied:
        logger.info("pynput macOS keyboard workaround applied (%s)", result.reason)
    else:
        logger.warning("pynput macOS keyboard workaround NOT applied: %s", result.reason)
    return result


def is_pynput_patch_active() -> bool:
    """True when the loaded pynput macOS modules use the layout read on the main thread."""
    util = sys.modules.get(UTIL_MODULE)
    keyboard = sys.modules.get(KEYBOARD_MODULE)
    return util is not None and keyboard is not None and _is_patched(util, keyboard)


def patch_modules(util: ModuleType, keyboard: ModuleType, version: tuple[int, ...] | None) -> PatchResult:
    """Point both pynput modules at a ``keycode_context`` that returns a layout read now.

    Leaves the modules untouched (and says why) for an unchecked pynput version or layout.
    Errors from reading the layout propagate; the modules are then unchanged.
    """
    if _is_patched(util, keyboard):
        return PatchResult(True, "already applied")
    if version is None or tuple(version[:2]) not in SUPPORTED_PYNPUT_SERIES:
        return PatchResult(False, f"pynput {_format_version(version)} is not a version this was checked against")
    original = getattr(util, "keycode_context", None)
    if not callable(original) or getattr(keyboard, "keycode_context", None) is not original:
        return PatchResult(False, "pynput's macOS keyboard code is not laid out as expected")

    with original() as context:
        saved = context
    replacement = _saved_context(saved)
    util.keycode_context = replacement
    keyboard.keycode_context = replacement
    return PatchResult(True, f"pynput {_format_version(version)}, layout read on the main thread")


def _apply() -> PatchResult:
    try:
        version = _pynput_version()
        util = importlib.import_module(UTIL_MODULE)
        keyboard = importlib.import_module(KEYBOARD_MODULE)
        return patch_modules(util, keyboard, version)
    except Exception as exc:  # an unexpected pynput or a missing framework must not stop the app
        logger.warning("Reading the keyboard layout for pynput failed", exc_info=True)
        return PatchResult(False, f"{type(exc).__name__}: {exc}")


def _pynput_version() -> tuple[int, ...] | None:
    version = getattr(importlib.import_module(INFO_MODULE), "__version__", None)
    if not isinstance(version, tuple) or not all(isinstance(part, int) for part in version):
        return None
    return version


def _format_version(version: tuple[int, ...] | None) -> str:
    return "(unknown version)" if version is None else ".".join(str(part) for part in version)


def _saved_context(saved: Any) -> Callable[[], contextlib.AbstractContextManager[Any]]:
    @contextlib.contextmanager
    def keycode_context() -> Iterator[Any]:
        """Return the keyboard layout ClickForMe read on the main thread at startup."""
        yield saved

    setattr(keycode_context, _PATCH_MARKER, True)
    return keycode_context


def _is_patched(util: ModuleType, keyboard: ModuleType) -> bool:
    current = getattr(keyboard, "keycode_context", None)
    return getattr(current, _PATCH_MARKER, False) is True and getattr(util, "keycode_context", None) is current
