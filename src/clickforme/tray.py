"""System tray icon for ClickForMe, built on pystray (Windows only).

Threading: pystray runs its own Win32 message loop on a background thread, and
menu callbacks fire on that thread. Tkinter must only be used from its own
thread, so a Tk UI must pass ``dispatch=lambda fn: root.after(0, fn)`` (or put
the callback on a queue it polls). Without ``dispatch``, callbacks run directly
on the tray thread.

Nothing here raises to the caller: if pystray is missing, the platform is not
Windows, or the icon cannot be shown, :attr:`TrayController.is_available`
becomes False and the reason is logged. Check it before hiding the main window.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any

logger = logging.getLogger(__name__)

TRAY_NAME = "ClickForMe"
DEFAULT_TITLE = "Click For Me"
MENU_SHOW = "tray_show"
MENU_PLAY = "tray_play"
MENU_QUIT = "tray_quit"
DEFAULT_LABELS: Mapping[str, str] = MappingProxyType(
    {MENU_SHOW: "Show Click For Me", MENU_PLAY: "Play / Stop", MENU_QUIT: "Quit"}
)
START_TIMEOUT_SECONDS = 3.0
STOP_TIMEOUT_SECONDS = 2.0
FALLBACK_ICON_SIZE = 64
FALLBACK_ICON_COLOR = "#2f6fdb"

Callback = Callable[[], None]
Dispatch = Callable[[Callback], None]


def _run_now(callback: Callback) -> None:
    callback()


def _import_pystray() -> ModuleType | None:
    if sys.platform != "win32":
        logger.info("System tray is only supported on Windows")
        return None
    try:
        import pystray
    except Exception as exc:  # ImportError, or a backend failing to load
        logger.warning("System tray unavailable: could not import pystray (%s)", exc)
        return None
    return pystray


def _load_image(path: Path) -> Any:
    from PIL import Image

    try:
        with Image.open(path) as image:
            return image.convert("RGBA")
    except (OSError, ValueError) as exc:
        logger.warning("Tray icon image %s is unusable (%s); using a plain icon", path, exc)
        return Image.new("RGBA", (FALLBACK_ICON_SIZE, FALLBACK_ICON_SIZE), FALLBACK_ICON_COLOR)


class TrayController:
    """Owns the tray icon: show, play/stop, a separator, and quit.

    ``labels`` maps ``tray_show``, ``tray_play`` and ``tray_quit`` to menu text;
    missing keys fall back to English. A left click on the icon runs "show".
    """

    def __init__(
        self,
        icon_path: Path,
        labels: Mapping[str, str],
        on_show: Callback,
        on_toggle_playback: Callback,
        on_quit: Callback,
        *,
        dispatch: Dispatch | None = None,
        title: str = DEFAULT_TITLE,
    ) -> None:
        self._icon_path = Path(icon_path)
        self._labels: Mapping[str, str] = MappingProxyType({**DEFAULT_LABELS, **labels})
        self._actions: Mapping[str, Callback] = MappingProxyType(
            {MENU_SHOW: on_show, MENU_PLAY: on_toggle_playback, MENU_QUIT: on_quit}
        )
        self._dispatch = dispatch if dispatch is not None else _run_now
        self._title = title
        self._pystray = _import_pystray()
        self._failed = False
        self._lock = threading.Lock()
        self._icon: Any = None
        self._menu_items: Mapping[str, Any] = MappingProxyType({})
        self._thread: threading.Thread | None = None

    @property
    def is_available(self) -> bool:
        return self._pystray is not None and not self._failed

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        """Show the icon. Returns True once it is visible, False if it cannot be."""
        with self._lock:
            if self.is_running:
                return True
            if not self.is_available:
                return False
            try:
                icon, items = self._create_icon()
            except Exception:
                logger.exception("Could not create the tray icon")
                self._failed = True
                return False
            ready = threading.Event()
            thread = threading.Thread(target=self._run, args=(icon, ready), name="clickforme-tray", daemon=True)
            self._icon, self._menu_items, self._thread = icon, items, thread
            thread.start()

        if not ready.wait(START_TIMEOUT_SECONDS):
            logger.warning("Tray icon did not appear within %.1f s", START_TIMEOUT_SECONDS)
            self._failed = True
        if self._failed:
            self.stop()
            return False
        logger.info("Tray icon is visible")
        return True

    def stop(self) -> None:
        """Remove the icon and end its thread. Safe to call from any thread, twice."""
        with self._lock:
            icon, thread = self._icon, self._thread
            self._icon, self._thread = None, None
            self._menu_items = MappingProxyType({})
        if icon is None:
            return
        try:
            # Ends the message loop; pystray removes the icon (NIM_DELETE) on its way out.
            icon.stop()
        except Exception:
            logger.exception("Could not stop the tray icon")
        if thread is not None and thread is not threading.current_thread():
            thread.join(STOP_TIMEOUT_SECONDS)
            if thread.is_alive():
                logger.warning("Tray thread did not finish within %.1f s", STOP_TIMEOUT_SECONDS)

    def update_labels(self, labels: Mapping[str, str]) -> None:
        """Change menu text, e.g. after a language switch."""
        self._labels = MappingProxyType({**self._labels, **labels})
        icon = self._icon
        if icon is None:
            return
        try:
            icon.update_menu()
        except Exception:
            logger.exception("Could not refresh the tray menu")

    def notify(self, message: str, title: str | None = None) -> None:
        """Show a tray balloon, e.g. "still running in the tray". No-op when stopped."""
        icon = self._icon
        if icon is None:
            return
        try:
            icon.notify(message, title or self._title)
        except Exception:
            logger.exception("Could not show a tray notification")

    def activate(self, key: str) -> bool:
        """Run a menu item as if clicked, on the calling thread (used by the self-test)."""
        with self._lock:
            icon, item = self._icon, self._menu_items.get(key)
        if icon is None or item is None:
            return False
        item(icon)
        return True

    def is_registered_with_shell(self) -> bool | None:
        """Ask Windows whether the icon is in the notification area (diagnostics only).

        Returns None when it cannot tell. Relies on pystray's Win32 backend
        internals: the icon's window handle, and the icon id it registers with
        (0 in pystray 0.19.5, which passes ``hID`` instead of ``uID``).
        """
        icon = self._icon
        hwnd = getattr(icon, "_hwnd", None)
        if not hwnd:
            return None
        try:
            from pystray._util import win32
        except Exception:
            return None
        for icon_id in (0, id(icon) & 0xFFFFFFFF):
            data = win32.NOTIFYICONDATAW(cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW), hWnd=hwnd, uID=icon_id, uFlags=0)
            if win32.Shell_NotifyIcon(win32.NIM_MODIFY, data):  # changes nothing; fails if absent
                return True
        return False

    def _create_icon(self) -> tuple[Any, Mapping[str, Any]]:
        pystray = self._pystray
        items = {
            key: pystray.MenuItem(self._text_for(key), self._handler_for(key), default=key == MENU_SHOW)
            for key in (MENU_SHOW, MENU_PLAY, MENU_QUIT)
        }
        menu = pystray.Menu(items[MENU_SHOW], items[MENU_PLAY], pystray.Menu.SEPARATOR, items[MENU_QUIT])
        icon = pystray.Icon(TRAY_NAME, _load_image(self._icon_path), self._title, menu)
        return icon, MappingProxyType(items)

    def _text_for(self, key: str) -> Callable[[Any], str]:
        return lambda _item: self._labels.get(key) or DEFAULT_LABELS[key]

    def _handler_for(self, key: str) -> Callable[[Any, Any], None]:
        def handle(_icon: Any, _item: Any) -> None:
            try:
                self._dispatch(self._actions[key])
            except Exception:
                logger.exception("Tray action %s failed", key)

        return handle

    def _run(self, icon: Any, ready: threading.Event) -> None:
        def setup(running_icon: Any) -> None:
            try:
                running_icon.visible = True
            except Exception:
                logger.exception("Could not show the tray icon")
                self._failed = True
            finally:
                ready.set()

        try:
            icon.run(setup=setup)
        except Exception:
            logger.exception("The tray icon stopped unexpectedly")
            self._failed = True
        finally:
            ready.set()
