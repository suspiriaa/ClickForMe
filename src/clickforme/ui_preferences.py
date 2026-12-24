"""Keep user settings in step with the window and write them to disk."""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace

from .i18n import LANGUAGE_OPTIONS
from .settings import AppSettings
from .ui_layout import UIVariables
from .ui_settings import format_random_offset, language_option_for, settings_from_ui
from .ui_storage import describe_error

logger = logging.getLogger(__name__)

# Spinbox typing and arrow clicks come in bursts; write once they settle.
SETTINGS_SAVE_DELAY_MS = 500


class SettingsPersistence:
    """Copies ``AppSettings`` into the window and saves changes back, debounced.

    Fields the window edits are read from its variables on every save. Anything
    else (such as ``onboarding_completed``) must be changed through
    :meth:`update`, or the next save would write the start-up value back.
    ``save`` may raise ``OSError``: while the app runs the error goes to
    ``on_error``, on close it is logged.
    """

    def __init__(
        self,
        root: tk.Misc,
        variables: UIVariables,
        settings: AppSettings,
        *,
        save: Callable[[AppSettings], object],
        on_error: Callable[[OSError], None],
        delay_ms: int | None = None,
    ) -> None:
        self.root = root
        self.variables = variables
        self.settings = settings
        self._save = save
        self._on_error = on_error
        self._delay_ms = SETTINGS_SAVE_DELAY_MS if delay_ms is None else delay_ms
        self._job: str | None = None
        self._error_reported = False

    def apply_to_ui(self) -> None:
        variables = self.variables
        variables.language.set(language_option_for(self.settings.language))
        variables.human.set(self.settings.human_enabled)
        variables.loop.set(self.settings.loop_enabled)
        variables.random_offset.set(format_random_offset(self.settings.random_offset))
        variables.minimize_to_tray.set(self.settings.minimize_to_tray)

    def watch(self) -> None:
        """Save whenever an option in the window changes. Call after ``apply_to_ui``."""
        variables = self.variables
        for variable in (variables.human, variables.loop, variables.random_offset, variables.minimize_to_tray):
            variable.trace_add("write", lambda *_args: self.schedule_save())

    def update(self, **changes: object) -> None:
        """Change settings the window does not show (e.g. ``onboarding_completed``) and save now.

        The change is kept for every later save even if this write fails.
        Raises ``TypeError`` for a field ``AppSettings`` does not have.
        """
        self.settings = replace(self.settings, **changes)
        self.cancel()
        self.save_now()

    def schedule_save(self) -> None:
        self.cancel()
        self._job = self.root.after(self._delay_ms, self.save_now)

    def cancel(self) -> None:
        if self._job is not None:
            self.root.after_cancel(self._job)
            self._job = None

    def save_now(self) -> None:
        """Save the window's settings; report a failure once until a save succeeds again."""
        self._job = None
        try:
            self._write(window_geometry=None)
        except OSError as error:
            if not self._error_reported:
                self._error_reported = True
                self._on_error(error)
            return
        self._error_reported = False

    def save_on_close(self, window_geometry: str | None) -> None:
        """Final save with the window's size and position; never raises ``OSError``."""
        self.cancel()
        try:
            self._write(window_geometry=window_geometry)
        except OSError as error:
            logger.warning("Could not save settings on exit: %s", describe_error(error))

    def _write(self, *, window_geometry: str | None) -> None:
        variables = self.variables
        updated = settings_from_ui(
            self.settings,
            language=LANGUAGE_OPTIONS.get(variables.language.get(), self.settings.language),
            human_enabled=variables.human.get(),
            loop_enabled=variables.loop.get(),
            random_offset_text=variables.random_offset.get(),
            minimize_to_tray=variables.minimize_to_tray.get(),
            window_geometry=window_geometry,
        )
        self._save(updated)
        self.settings = updated
