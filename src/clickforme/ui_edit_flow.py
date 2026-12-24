"""Action Editor: select a step, change its delay, delete, move or duplicate it."""

from __future__ import annotations

from .ui_layout import UIVariables
from .ui_selection import delete_action, duplicate_action, move_action, parse_delay_input, reindex_actions, update_action_delay
from .ui_session import FlowContext

MOVE_UP = -1
MOVE_DOWN = 1


class ActionEditor:
    """Edits the selected step of the session."""

    def __init__(self, ctx: FlowContext, variables: UIVariables) -> None:
        self.ctx = ctx
        self.variables = variables

    def on_select(self, _event: object = None) -> None:
        index = self.ctx.view.selected_index()
        if index is None:
            self.ctx.view.clear_selection()
            return
        self.ctx.view.show_selection(self.ctx.session.actions[index])

    def update_delay(self) -> None:
        if self.ctx.session.busy:  # The button is disabled meanwhile; this covers other callers.
            return
        selected_index = self.ctx.view.selected_index()
        if selected_index is None:
            self.ctx.error("select_first_update")
            return
        try:
            delay = parse_delay_input(self.variables.selected_delay.get())
        except ValueError:
            self.ctx.error("delay_invalid")
            return
        update_action_delay(self.ctx.session.actions, selected_index, delay)
        self.ctx.refresh_actions()
        self.ctx.status(self.ctx.translate("delay_updated", index=selected_index + 1))

    def delete(self) -> None:
        if self.ctx.session.busy:
            return
        selected_index = self.ctx.view.selected_index()
        if selected_index is None:
            self.ctx.error("select_first_delete")
            return
        delete_action(self.ctx.session.actions, selected_index)
        reindex_actions(self.ctx.session.actions)
        self.ctx.refresh_actions()
        self.ctx.view.clear_selection()
        self.ctx.status(self.ctx.translate("action_deleted"))

    def move_up(self) -> None:
        self._move(MOVE_UP)

    def move_down(self) -> None:
        self._move(MOVE_DOWN)

    def duplicate(self) -> None:
        index = self._editable_selection()
        if index is None:
            return
        self.ctx.session.actions, new_index = duplicate_action(self.ctx.session.actions, index)
        self._show_edited(new_index, "action_duplicated", index + 1)

    def _move(self, offset: int) -> None:
        index = self._editable_selection()
        if index is None:
            return
        reordered, new_index = move_action(self.ctx.session.actions, index, offset)
        if new_index == index:  # Already first or last.
            return
        self.ctx.session.actions = reordered
        self._show_edited(new_index, "action_moved", new_index + 1)

    def _editable_selection(self) -> int | None:
        """The selected step's index, or None (after saying why) when steps cannot be edited now."""
        if self.ctx.session.busy:
            return None
        index = self.ctx.view.selected_index()
        if index is None:
            self.ctx.error("select_first_update")
        return index

    def _show_edited(self, new_index: int, status_key: str, status_index: int) -> None:
        self.ctx.refresh_actions()
        self.ctx.view.select_index(new_index)
        self.ctx.view.show_selection(self.ctx.session.actions[new_index])
        self.ctx.status(self.ctx.translate(status_key, index=status_index))
