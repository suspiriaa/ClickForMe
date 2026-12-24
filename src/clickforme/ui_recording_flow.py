"""Recording: start, stop and clear, and moving recorded steps from the recorder thread."""

from __future__ import annotations

import queue
from collections.abc import Callable

from .models import RecordedAction
from .mouse_buttons import format_action_label, format_mouse_button_label
from .recorder import Recorder
from .ui_actions import event_key_name
from .ui_playback_flow import PlaybackFlow
from .ui_selection import drain_action_queue
from .ui_session import FlowContext


class RecordingFlow:
    """Records new steps into the session.

    The recorder calls :meth:`handle_recorded_action` from its own thread; the
    steps wait in a queue until :meth:`drain` runs on the Tk thread.
    """

    def __init__(
        self,
        ctx: FlowContext,
        *,
        playback: PlaybackFlow,
        reset_details: Callable[[], None],
        sync_labels: Callable[[], None],
        screen_size: Callable[[], tuple[int, int]],
        primary_suffix: str,
        unknown_monitor_label: str,
    ) -> None:
        self.ctx = ctx
        self.playback = playback
        self.reset_details = reset_details
        self.sync_labels = sync_labels
        self.screen_size = screen_size
        self.pending: queue.Queue[object] = queue.Queue()
        self.recorder = Recorder(
            self.handle_recorded_action,
            on_input=self.handle_raw_input,
            monitor_unknown_label=unknown_monitor_label,
            primary_suffix=primary_suffix,
        )

    def on_key_press(self, event: object) -> None:
        """Window key events are recorded too (the recorder ignores them unless recording)."""
        key_name = event_key_name(event)
        if key_name:
            self.recorder.record_key_event(key_name)

    def on_key_release(self, event: object) -> None:
        key_name = event_key_name(event)
        if key_name:
            self.recorder.release_key_event(key_name)

    def handle_raw_input(self, raw_button: str) -> None:
        """Show the last mouse button seen in the input card; called from the recorder thread."""
        translate = self.ctx.translate
        button = format_mouse_button_label(raw_button, translate)
        text = translate("stat_input_detected", button=button, raw=raw_button)
        self.ctx.view.schedule(self.ctx.view.show_input_status, text)

    def drain(self) -> bool:
        """Move waiting steps into the session; True if the table needs a redraw."""
        return drain_action_queue(self.pending, self.ctx.session.actions)

    def start(self) -> None:
        session = self.ctx.session
        if session.recording:
            self.ctx.error("recording_already")
            return
        if session.playing:
            self.playback.stop()
        session.actions.clear()
        self.reset_details()
        self.ctx.refresh_actions()
        session.recording = True
        session.record_screen_size = self.screen_size()
        self.ctx.view.clear_selection()
        self.sync_labels()
        self.recorder.start()
        self.ctx.transition("recording_started")

    def stop(self) -> None:
        session = self.ctx.session
        if not session.recording:
            self.ctx.error("record_stop_missing")
            return
        session.recording = False
        self.recorder.stop()
        self.drain()
        self.ctx.refresh_actions()
        if session.actions:
            self.ctx.transition("recording_done", count=len(session.actions))
        else:
            self.ctx.transition("recording_empty")

    def clear(self) -> None:
        session = self.ctx.session
        if session.recording:
            self.ctx.error("clear_blocked")
            return
        if session.playing:
            self.playback.stop()
        session.actions.clear()
        self.reset_details()
        self.ctx.refresh_actions()
        self.ctx.view.clear_selection()
        self.ctx.transition("cleared")

    def handle_recorded_action(self, action: RecordedAction) -> None:
        translate = self.ctx.translate
        predicted_index = len(self.ctx.session.actions) + self.pending.qsize() + 1
        self.pending.put(action)
        button = format_action_label(action, translate)
        x, y = action.recorded_x, action.recorded_y
        self.ctx.status(translate("recorded_action", index=predicted_index, button=button, x=x, y=y, delay=action.delay))
