"""The recording being edited, and the shared services the UI flows use."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .models import RecordedAction, RecordingMetadata
from .ui_metadata import compose_summary, display_title
from .ui_state import TRANSITIONS
from .ui_text import format_actions_summary
from .ui_view import MainWindowView

Translate = Callable[..., str]


@dataclass
class RecordingSession:
    """The steps on screen, the screen they were recorded on, their details, and what runs now."""

    actions: list[RecordedAction] = field(default_factory=list)
    record_screen_size: tuple[int, int] = (0, 0)
    metadata: RecordingMetadata = field(default_factory=RecordingMetadata)
    recording: bool = False
    playing: bool = False

    @property
    def busy(self) -> bool:
        """True while recording or playback runs."""
        return self.recording or self.playing


@dataclass(frozen=True)
class FlowContext:
    """What every UI flow shares: the session, the view, translations and a few app services."""

    session: RecordingSession
    view: MainWindowView
    translate: Translate
    show_error_dialog: Callable[[str, str], None]
    monitor_summary: Callable[[], str]

    def status(self, text: str, *, error: bool = False) -> None:
        self.view.set_status(text, error=error)

    def error(self, key: str, **kwargs: object) -> None:
        """Show the translated ``key`` as an error in the status line."""
        self.status(self.translate(key, **kwargs), error=True)

    def transition(self, name: str, **status_kwargs: object) -> None:
        """Show a state change from ``TRANSITIONS``; ``status_kwargs`` fill the status text."""
        transition = TRANSITIONS[name]
        self.view.set_mode(transition.mode)
        if transition.record_status_key is not None:
            self.view.show_record_status(self.translate(transition.record_status_key))
        self.status(self.translate(transition.status_key, **status_kwargs), error=transition.error)
        self.update_editing_state()

    def update_editing_state(self) -> None:
        """Editing steps (delay, move, duplicate, delete) and applying presets only while nothing runs."""
        self.view.set_editing_enabled(not self.session.busy)

    def refresh_summary(self) -> None:
        session = self.session
        summary = format_actions_summary(session.actions, session.record_screen_size, self.translate)
        title = display_title(session.metadata, self.translate) if session.actions else None
        self.view.show_summary(self.monitor_summary(), compose_summary(title, summary))
        self.view.set_recording_title(title)

    def refresh_actions(self) -> None:
        """Redraw the step table, then the summary line and window title."""
        self.view.show_actions(self.session.actions)
        self.refresh_summary()
