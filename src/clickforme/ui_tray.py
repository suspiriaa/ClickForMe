"""Tray integration for the main window: hide to the tray, show again, menu actions."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path

from .resources import APP_LOGO_PATH
from .tray import MENU_PLAY, MENU_QUIT, MENU_SHOW, CallbackQueue, TrayController

Translate = Callable[..., str]


class TrayManager:
    """Owns the tray icon for the main window.

    Tray menu clicks arrive on the tray's own thread. They are queued and run on
    the Tk thread by :meth:`run_pending`, which the app calls from its polling
    loop, so no Tk call ever happens on the tray thread.
    """

    def __init__(
        self,
        root: tk.Tk,
        translate: Translate,
        *,
        on_toggle_playback: Callable[[], None],
        on_quit: Callable[[], None],
        controller_factory: Callable[..., TrayController] | None = None,
        icon_path: Path = APP_LOGO_PATH,
    ) -> None:
        self.root = root
        self.translate = translate
        self.callbacks = CallbackQueue()
        self._notice_shown = False
        self.hidden = False
        factory = controller_factory if controller_factory is not None else TrayController
        self.controller = factory(
            icon_path,
            self.labels(),
            self.show_window,
            on_toggle_playback,
            on_quit,
            dispatch=self.callbacks.put,
            title=translate("app_title"),
        )

    @property
    def available(self) -> bool:
        """False when this system has no tray support or the icon failed to start."""
        return self.controller.is_available

    def labels(self) -> dict[str, str]:
        return {
            MENU_SHOW: self.translate("tray_show"),
            MENU_PLAY: self.translate("tray_play"),
            MENU_QUIT: self.translate("tray_quit"),
        }

    def hide_window(self) -> bool:
        """Show the tray icon, then hide the window. Returns False, leaving the window, if the icon fails."""
        if not self.controller.start():
            return False
        self.root.withdraw()
        self.hidden = True
        if not self._notice_shown:
            self._notice_shown = True
            self.controller.notify(self.translate("tray_running_notice"))
        return True

    def show_window(self) -> None:
        self.hidden = False
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def run_pending(self) -> int:
        """Run tray menu clicks that are waiting; call from the Tk thread."""
        return self.callbacks.run_pending()

    def refresh_labels(self) -> None:
        self.controller.update_labels(self.labels())

    def stop(self) -> None:
        self.controller.stop()
