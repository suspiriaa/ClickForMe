"""System tray icon for ClickForMe, built on pystray (Windows only).

Threading: pystray runs its own Win32 message loop on a background thread, and
menu callbacks fire on that thread. Tkinter must only be used from its own
thread. Pass ``dispatch=callbacks.put`` with a :class:`CallbackQueue` and call
``callbacks.run_pending()`` from the Tk thread (e.g. every 100 ms via
``root.after``). Calling ``root.after`` directly from the tray thread also works,
but it blocks the tray thread until Tk's main loop answers. Without
``dispatch``, callbacks run directly on the tray thread.

Nothing here raises to the caller: if pystray is missing, the platform is not
Windows, or the icon cannot be shown, :meth:`TrayController.start` returns
False, :attr:`TrayController.is_available` becomes False, and the reason is
logged. Check it before hiding the main window.
"""

from __future__ import annotations

import ctypes
import logging
import queue
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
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


class CallbackQueue:
    """Thread-safe hand-off of tray callbacks to the UI thread.

    Pass :meth:`put` as the controller's ``dispatch`` and call
    :meth:`run_pending` from the UI thread. Putting never blocks the tray thread.
    """

    def __init__(self) -> None:
        self._pending: queue.SimpleQueue[Callback] = queue.SimpleQueue()

    def put(self, callback: Callback) -> None:
        self._pending.put(callback)

    def run_pending(self) -> int:
        """Run every queued callback on the calling thread; return how many ran."""
        count = 0
        while True:
            try:
                callback = self._pending.get_nowait()
            except queue.Empty:
                return count
            count += 1
            try:
                callback()
            except Exception:
                logger.exception("Tray callback failed")


@dataclass
class _Session:
    """One start() attempt: its icon, its thread, and how far it got."""

    icon: Any
    items: Mapping[str, Any]
    thread: threading.Thread | None = None
    ready: threading.Event = field(default_factory=threading.Event)
    abandoned: threading.Event = field(default_factory=threading.Event)
    show_lock: threading.Lock = field(default_factory=threading.Lock)
    failed: bool = False

    @property
    def thread_alive(self) -> bool:
        return self.thread is not None and self.thread.is_alive()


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


def _release_setup_thread(icon: Any) -> None:
    """Wake pystray's setup thread after run() failed before the loop was ready.

    pystray 0.19.5 starts a non-daemon thread that waits on a private queue for
    the loop to come up. If run() raises first, nothing wakes it and the
    process can never exit.
    """
    pending = getattr(icon, "_Icon__queue", None)
    if pending is not None:
        pending.put(True)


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
        self._session: _Session | None = None

    @property
    def is_available(self) -> bool:
        """False when pystray is missing or the last start() failed."""
        return self._pystray is not None and not self._failed

    @property
    def is_running(self) -> bool:
        """True while the tray thread is alive, including while it shuts down."""
        session = self._session
        return session is not None and session.thread_alive

    def start(self) -> bool:
        """Show the icon. Returns True once it is visible, False if it cannot be.

        A failed start can be retried; ``is_available`` reflects the last attempt.
        """
        with self._lock:
            session = self._session
            if session is not None and session.thread_alive and session.abandoned.is_set():
                logger.warning("The previous tray icon is still shutting down")
                return False
            if session is None or not session.thread_alive:
                session = self._begin_session()
                if session is None:
                    return False

        if not session.ready.wait(START_TIMEOUT_SECONDS):
            logger.warning("Tray icon did not appear within %.1f s", START_TIMEOUT_SECONDS)
            session.failed = True
        if session.failed or session.abandoned.is_set():
            self._failed = True
            self._end_session(session, wait=False)
            return False
        logger.info("Tray icon is visible")
        return True

    def stop(self) -> bool:
        """Remove the icon and end its thread. Safe from any thread, and twice.

        Returns True when the tray thread has ended (or will, right after the
        current tray callback returns), False if it is still alive after
        ``STOP_TIMEOUT_SECONDS``.
        """
        with self._lock:
            session = self._session
        if session is None:
            return True
        return self._end_session(session, wait=True)

    def update_labels(self, labels: Mapping[str, str]) -> None:
        """Change menu text, e.g. after a language switch.

        The menu is rebuilt from the calling thread. Call it while the tray menu
        is closed, which is the case whenever the user is clicking in the main
        window.
        """
        with self._lock:
            self._labels = MappingProxyType({**self._labels, **labels})
            session = self._live_session()
        if session is None:
            return
        try:
            session.icon.update_menu()
        except Exception:
            logger.exception("Could not refresh the tray menu")

    def notify(self, message: str, title: str | None = None) -> None:
        """Show a tray balloon, e.g. "still running in the tray". No-op when stopped."""
        session = self._live_session()
        if session is None:
            return
        try:
            session.icon.notify(message, title or self._title)
        except Exception:
            logger.exception("Could not show a tray notification")

    def activate(self, key: str) -> bool:
        """Run a menu item as if clicked, on the calling thread (used by the self-test)."""
        session = self._live_session()
        item = session.items.get(key) if session is not None else None
        if item is None:
            return False
        item(session.icon)
        return True

    def is_registered_with_shell(self) -> bool | None:
        """Ask Windows whether the icon is in the notification area (diagnostics only).

        Returns None when it cannot tell. Relies on pystray's Win32 backend
        internals: the icon's window handle, and the icon id it registers with.
        pystray 0.19.5 passes ``hID`` instead of ``uID``, so the id is 0; the
        second candidate covers a later pystray that passes ``uID=id(icon)``.
        """
        session = self._live_session()
        hwnd = getattr(session.icon, "_hwnd", None) if session is not None else None
        if not hwnd:
            return None
        try:
            from pystray._util import win32
        except Exception:
            return None
        for icon_id in (0, id(session.icon) & 0xFFFFFFFF):
            data = win32.NOTIFYICONDATAW(cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW), hWnd=hwnd, uID=icon_id, uFlags=0)
            if win32.Shell_NotifyIcon(win32.NIM_MODIFY, data):  # changes nothing; fails if absent
                return True
        return False

    # --- internals ---------------------------------------------------------------

    def _live_session(self) -> _Session | None:
        session = self._session
        if session is None or session.abandoned.is_set():
            return None
        return session

    def _begin_session(self) -> _Session | None:
        """Create the icon and start its thread. Caller holds ``self._lock``."""
        if self._pystray is None:
            return None
        self._failed = False
        try:
            icon, items = self._create_icon()
        except Exception:
            logger.exception("Could not create the tray icon")
            self._failed = True
            return None
        session = _Session(icon=icon, items=items)
        session.thread = threading.Thread(target=self._run, args=(session,), name="clickforme-tray", daemon=True)
        self._session = session
        session.thread.start()
        return session

    def _end_session(self, session: _Session, *, wait: bool) -> bool:
        with session.show_lock:
            session.abandoned.set()
        try:
            session.icon.stop()  # no-op until the loop is ready; the setup check covers that
        except Exception:
            logger.exception("Could not stop the tray icon")

        thread = session.thread
        if thread is threading.current_thread():
            return True  # called from a tray callback: the loop ends when it returns
        if wait and thread is not None:
            thread.join(STOP_TIMEOUT_SECONDS)
        ended = not session.thread_alive
        if ended:
            with self._lock:
                if self._session is session:
                    self._session = None
        elif wait:
            logger.warning("Tray thread did not finish within %.1f s", STOP_TIMEOUT_SECONDS)
        return ended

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

    def _run(self, session: _Session) -> None:
        def setup(running_icon: Any) -> None:
            try:
                with session.show_lock:
                    if session.abandoned.is_set():
                        running_icon.stop()  # came up after start() gave up: end without showing
                        return
                    running_icon.visible = True
            except Exception:
                logger.exception("Could not show the tray icon")
                session.failed = True
            finally:
                session.ready.set()

        try:
            session.icon.run(setup=setup)
        except Exception:
            logger.exception("The tray icon stopped unexpectedly")
            session.failed = True
            with session.show_lock:
                session.abandoned.set()
            _release_setup_thread(session.icon)
        finally:
            session.ready.set()
