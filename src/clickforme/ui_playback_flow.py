"""Playback: play, stop, pause and resume, the player's callbacks, and playback options."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .models import RecordedAction
from .player import Player
from .ui_layout import UIVariables
from .ui_session import FlowContext
from .ui_settings import format_random_offset, parse_random_offset
from .ui_state import MODE_READY, playback_jitter


@dataclass(frozen=True)
class PlaybackOptions:
    """The playback settings shown in the window (what a preset stores)."""

    loop: bool = True
    human_like: bool = True
    random_offset: float = 2.0


class PlaybackFlow:
    """Plays the session's steps and keeps the window in step with the player.

    The player reports from its own thread; those reports are moved to the Tk
    thread with ``view.schedule`` before anything on screen changes.
    """

    def __init__(
        self,
        ctx: FlowContext,
        variables: UIVariables,
        *,
        primary_suffix: str,
        sync_labels: Callable[[], None],
    ) -> None:
        self.ctx = ctx
        self.variables = variables
        self.sync_labels = sync_labels
        self.last_error: str | None = None
        self.player = Player(
            on_status=self.handle_status,
            on_error=self.handle_error,
            on_finished=self.handle_finished,
            primary_suffix=primary_suffix,
        )

    def read_options(self) -> PlaybackOptions:
        """Return the options in the window. Raises ``ValueError`` if the offset box is not valid."""
        variables = self.variables
        return PlaybackOptions(
            loop=variables.loop.get(),
            human_like=variables.human.get(),
            random_offset=parse_random_offset(variables.random_offset.get()),
        )

    def apply_options(self, options: PlaybackOptions) -> None:
        """Show ``options`` in the window, e.g. from a preset.

        The variables are watched by ``SettingsPersistence``, so the new values
        are saved to the settings file as well.
        """
        variables = self.variables
        variables.loop.set(options.loop)
        variables.human.set(options.human_like)
        variables.random_offset.set(format_random_offset(options.random_offset))
        self.ctx.view.show_human_status()

    def toggle(self) -> None:
        session = self.ctx.session
        if session.playing:
            self.stop()
            return
        if not session.actions:
            translate = self.ctx.translate
            self.ctx.error("no_recording_error")
            self.ctx.show_error_dialog(translate("no_recording_title"), translate("no_recording_error"))
            return
        human_like = self.variables.human.get()
        random_offset = 0.0
        if human_like:  # The offset only matters for human-like playback.
            try:
                random_offset = parse_random_offset(self.variables.random_offset.get())
            except ValueError:
                self.ctx.error("random_offset_invalid")
                return
        self.sync_labels()
        self.last_error = None
        session.playing = True
        self.player.play(
            session.actions,
            loop=self.variables.loop.get(),
            human_like=human_like,
            jitter=playback_jitter(random_offset, human_like),
        )
        self.ctx.transition("playback_started")

    def stop(self) -> None:
        self.player.stop()
        self.ctx.session.playing = False
        self.ctx.transition("playback_stopped")

    def toggle_pause(self) -> None:
        if not self.ctx.session.playing:
            self.ctx.error("play_pause_missing")
            return
        if self.player.paused:
            changed, transition = self.player.resume(), "playback_resumed"
        else:
            changed, transition = self.player.pause(), "playback_paused"
        if not changed:
            self.ctx.error("play_pause_missing")
            return
        self.ctx.transition(transition)

    def handle_status(self, action: RecordedAction, x: int, y: int) -> None:
        self.ctx.status(self.ctx.translate("play_running", index=action.index, x=x, y=y))

    def handle_error(self, exc: Exception) -> None:
        def show_playback_error() -> None:
            self.ctx.session.playing = False
            error_message = f"{type(exc).__name__}: {exc}"
            self.last_error = error_message
            self.ctx.transition("playback_failed", error=error_message)
            self.ctx.show_error_dialog(self.ctx.translate("play_error_title"), error_message)

        self.ctx.view.schedule(show_playback_error)

    def handle_finished(self, completed_normally: bool) -> None:
        def finish() -> None:
            self.ctx.session.playing = False
            if self.last_error is not None:
                self.ctx.update_editing_state()
                return
            self.ctx.view.set_mode(MODE_READY)
            self.ctx.update_editing_state()
            if completed_normally and self.ctx.session.actions:
                self.ctx.transition("playback_done")

        self.ctx.view.schedule(finish)
