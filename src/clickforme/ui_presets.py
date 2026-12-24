"""Connect the Playback Presets card (ui_presets_panel) to the main window and session."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from .presets import PresetLibrary, load_presets
from .ui_layout import UIVariables
from .ui_presets_panel import PresetsController, ask_export_preset_path, ask_import_preset_path, playback_bridge

Translate = Callable[..., str]


class PresetView(Protocol):
    def set_status(self, text: str, *, error: bool = False) -> None: ...

    def show_human_status(self) -> None: ...


class SessionAwarePresets(PresetsController):
    """A presets controller that does not apply a preset while recording or playback runs.

    The card's Apply button is disabled meanwhile; this guard also covers any
    other caller, and leaves the status line alone instead of claiming success.
    """

    def __init__(self, library: PresetLibrary, *, is_busy: Callable[[], bool], **options: object) -> None:
        super().__init__(library, **options)
        self._is_busy = is_busy

    def apply_selected(self) -> bool:
        if self._is_busy():
            return False
        return super().apply_selected()


def create_presets_controller(
    variables: UIVariables,
    view: PresetView,
    translate: Translate,
    *,
    is_busy: Callable[[], bool],
    **options: object,
) -> SessionAwarePresets:
    """Build the controller on the saved presets and the window's playback variables.

    The variables are watched by SettingsPersistence, so an applied preset is
    also saved as the user's settings. ``options`` go to ``PresetsController``
    (for example ``save=`` in tests).
    """
    read_values, apply_values = playback_bridge(
        human=variables.human,
        random_offset=variables.random_offset,
        loop=variables.loop,
        on_applied=view.show_human_status,  # the stat card only refreshes on a click otherwise
    )
    return SessionAwarePresets(
        PresetLibrary.from_presets(load_presets()),
        is_busy=is_busy,
        read_playback_values=read_values,
        apply_playback_values=apply_values,
        set_status=lambda text, error: view.set_status(text, error=error),
        translate=translate,
        ask_import_path=lambda: ask_import_preset_path(translate),
        ask_export_path=lambda: ask_export_preset_path(translate),
        **options,
    )
