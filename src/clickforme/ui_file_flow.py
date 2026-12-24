"""Recording files and details: save, load, drop, and the Recording Details form."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .dragdrop import DropOutcome, classify_dropped_paths
from .models import RecordedAction, RecordingMetadata
from .serializer import RecordingValidationError
from .ui_dialogs import ask_load_recording_path, ask_save_recording_path
from .ui_metadata import format_timestamps, metadata_from_form
from .ui_selection import reindex_actions
from .ui_session import FlowContext
from .ui_storage import LOAD_EXCEPTIONS, SAVE_EXCEPTIONS, describe_error, load_actions, save_actions


class RecordingFiles:
    """Reads and writes recordings and keeps their details (title, notes, tags) in step."""

    def __init__(self, ctx: FlowContext, *, language: Callable[[], str]) -> None:
        self.ctx = ctx
        self.language = language

    # --- details ----------------------------------------------------------------------------

    def set_metadata(self, metadata: RecordingMetadata) -> None:
        """Make ``metadata`` the recording's details and show them in the form, title and summary."""
        self.ctx.session.metadata = metadata
        self.ctx.view.show_metadata(metadata, format_timestamps(metadata, self.ctx.translate))
        self.ctx.refresh_summary()

    def reset_details(self) -> None:
        self.set_metadata(RecordingMetadata())

    def read_form(self) -> RecordingMetadata | None:
        """Return the details form as metadata, or None after reporting why it is invalid."""
        try:
            return metadata_from_form(*self.ctx.view.read_metadata_form(), self.ctx.session.metadata)
        except RecordingValidationError as exc:
            self.ctx.error("meta_invalid", error=exc)
            return None

    def apply_details(self) -> None:
        metadata = self.read_form()
        if metadata is None:
            return
        self.set_metadata(metadata)
        self.ctx.status(self.ctx.translate("meta_applied"))

    # --- files ------------------------------------------------------------------------------

    def replace_actions(
        self,
        loaded_actions: list[RecordedAction],
        *,
        record_screen_size: tuple[int, int] | None = None,
    ) -> None:
        session = self.ctx.session
        session.actions = list(loaded_actions)
        reindex_actions(session.actions)
        if record_screen_size is not None:
            session.record_screen_size = record_screen_size
        self.ctx.refresh_actions()

    def save(self) -> None:
        session = self.ctx.session
        if not session.actions:
            self.ctx.error("no_recording_error")
            return
        # What the details form shows is what gets saved, applied or not.
        metadata = self.read_form()
        if metadata is None:
            return
        # The native dialog keeps Tk events running, so hotkeys (F9 clear, F6 record) can change
        # the state while it is open: save what was on screen when Save was pressed.
        actions, screen_size, metadata_before = list(session.actions), session.record_screen_size, session.metadata
        path = ask_save_recording_path(self.ctx.translate)
        if not path:
            return
        try:
            written = save_actions(path, actions, language=self.language(), record_screen_size=screen_size, metadata=metadata)
        except SAVE_EXCEPTIONS as exc:
            message = describe_error(exc)
            self.ctx.status(message, error=True)
            self.ctx.show_error_dialog(self.ctx.translate("save_title"), message)
            return
        if session.metadata is metadata_before:  # Not cleared, reloaded or re-recorded meanwhile.
            self.set_metadata(written)
        self.ctx.status(self.ctx.translate("save_success"))

    def load_from_dialog(self) -> None:
        path = ask_load_recording_path(self.ctx.translate)
        if path:
            self.load_path(path)

    def on_files_dropped(self, paths: list[Path]) -> None:
        decision = classify_dropped_paths(paths, busy=self.ctx.session.busy)
        if decision.outcome is DropOutcome.LOAD and decision.path is not None:
            self.load_path(str(decision.path))
        elif decision.message_key is not None:
            self.ctx.error(decision.message_key)

    def load_path(self, path: str) -> None:
        translate = self.ctx.translate
        try:
            loaded = load_actions(path)
        except LOAD_EXCEPTIONS as exc:
            self.ctx.error("load_invalid")
            self.ctx.show_error_dialog(translate("load_title"), f"{translate('load_invalid')}\n\n{describe_error(exc)}")
            return
        self.replace_actions(loaded.actions, record_screen_size=loaded.record_screen_size)
        self.set_metadata(loaded.metadata)
        self.ctx.status(translate("load_success", count=len(self.ctx.session.actions)))
