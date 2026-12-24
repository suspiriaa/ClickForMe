"""Quick tour shown over the main window on first start or from a button.

:class:`OnboardingSteps` holds the step logic without Tk.
:class:`OnboardingDialog` is a non-modal ``Toplevel`` that shows those steps
centered over the main window. It reports the outcome through ``on_finish``:
``True`` when the user reached the end, ``False`` when the user skipped or
closed it.
"""

from __future__ import annotations

import re
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass, replace
from tkinter import font as tkfont
from tkinter import ttk

from .ui_theme import CARD_BG, TEXT, font

ONBOARDING_STEP_KEYS = (
    "onboarding_step_record",
    "onboarding_step_stop",
    "onboarding_step_play",
    "onboarding_step_save",
)

TEXT_WRAP_PIXELS = 380
DIALOG_PADDING = 24


@dataclass(frozen=True)
class OnboardingSteps:
    """Position in the tour. :meth:`next` and :meth:`back` return new objects and stop at the ends."""

    keys: tuple[str, ...] = ONBOARDING_STEP_KEYS
    index: int = 0

    def __post_init__(self) -> None:
        if not self.keys:
            raise ValueError("An onboarding tour needs at least one step.")
        if not 0 <= self.index < len(self.keys):
            raise ValueError(f"Step index {self.index} is outside 0..{len(self.keys) - 1}.")

    @property
    def current_key(self) -> str:
        """Translation key of the current step's text."""
        return self.keys[self.index]

    @property
    def is_first(self) -> bool:
        return self.index == 0

    @property
    def is_last(self) -> bool:
        return self.index == len(self.keys) - 1

    @property
    def progress(self) -> tuple[int, int]:
        """``(current, total)``, counting from 1, for ``onboarding_step_counter``."""
        return self.index + 1, len(self.keys)

    def next(self) -> OnboardingSteps:
        return self if self.is_last else replace(self, index=self.index + 1)

    def back(self) -> OnboardingSteps:
        return self if self.is_first else replace(self, index=self.index - 1)


@dataclass(frozen=True)
class Box:
    """A screen rectangle in pixels; ``x`` and ``y`` may be negative on multi-monitor setups."""

    x: int
    y: int
    width: int
    height: int


# Characters a line may break after or before: kana, CJK ideographs, CJK and fullwidth punctuation.
_BREAK_ANYWHERE = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
# Characters that must not start a line; they stick to the unit before them.
_NO_LINE_START = frozenset("、。，．：；！？）」』】〉》”’…‥ーぁぃぅぇぉっゃゅょァィゥェォッャュョ,.:;!?)")
# Characters that must not end a line; they stick to the unit after them.
_NO_LINE_END = frozenset("「『（【〈《“‘(")
_NO_BREAK_SPACES = frozenset("\u00a0\u2007\u202f\u2060")


def _wrap_units(paragraph: str) -> list[str]:
    """Split text into pieces a line may break between.

    A piece is a breaking space, a single CJK character, or a run of other
    characters (a word in Latin, Cyrillic or Hangul script, or a token such
    as ``F10`` or ``.cfm.json``). Closing punctuation joins the piece before
    it; an opening bracket or a no-break space joins the piece after it.
    """
    units: list[str] = []
    glue_next = False
    for character in paragraph:
        previous = units[-1] if units else ""
        if previous and (glue_next or previous[-1] in _NO_BREAK_SPACES):
            units[-1] = previous + character
        elif character in _NO_LINE_START and previous and not previous[-1].isspace():
            units[-1] = previous + character
        elif _is_breaking_space(character) or _BREAK_ANYWHERE.match(character):
            units.append(character)
        elif previous and not previous[-1].isspace() and not _BREAK_ANYWHERE.match(previous[-1]):
            units[-1] = previous + character
        else:
            units.append(character)
        glue_next = character in _NO_LINE_END
    return units


def _is_breaking_space(character: str) -> bool:
    return character.isspace() and character not in _NO_BREAK_SPACES


def wrap_for_width(text: str, max_width: int, measure: Callable[[str], int]) -> str:
    """Insert line breaks so each line of ``text`` is at most ``max_width`` wide.

    Tk's own wrapping breaks only at spaces. In Japanese or Chinese that
    leaves a short first line whenever a space comes before a long run of
    CJK text ("F6" alone, then the sentence). Here CJK text may break
    between any two characters, while words, hotkeys and file names stay
    whole. A single piece wider than ``max_width`` gets a line of its own.
    ``measure`` returns a string's width, for example ``tkinter.font.Font.measure``.
    """
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for unit in _wrap_units(paragraph):
            candidate = line + unit
            if not line.strip() or measure(candidate.rstrip()) <= max_width:
                line = candidate
                continue
            lines.append(line.rstrip())
            line = "" if unit.isspace() else unit
        lines.append(line.rstrip())
    return "\n".join(lines)


def centered_position(parent: Box, size: tuple[int, int]) -> tuple[int, int]:
    """Top-left corner that centers a window of ``size`` over ``parent``.

    A window larger than ``parent`` is aligned to the parent's top-left
    corner instead, so its title bar stays reachable. The result is not
    clamped to the primary screen, so it stays on the parent's monitor.
    """
    width, height = size
    x = parent.x + (parent.width - width) // 2
    y = parent.y + (parent.height - height) // 2
    return max(x, parent.x), max(y, parent.y)


class OnboardingDialog:
    """Non-modal quick tour window.

    ``translate(key, **kwargs)`` gives UI text. ``on_finish(completed)`` is
    called once, after the window is closed: ``True`` from the last step's
    button, ``False`` from Skip, Escape or the window's close button. It is
    not called if the parent is destroyed first; :attr:`is_open` turns False
    either way.

    The dialog stays above the main window while that window is visible. If
    the main window is hidden (for example in the tray), it opens as a
    normal window centered on the screen.
    """

    def __init__(
        self,
        parent: tk.Misc,
        translate: Callable[..., str],
        on_finish: Callable[[bool], None],
        *,
        steps: OnboardingSteps | None = None,
    ) -> None:
        self._translate = translate
        self._on_finish = on_finish
        self._steps = steps or OnboardingSteps()
        self._finished = False

        owner = parent.winfo_toplevel()
        self.window = tk.Toplevel(owner)
        try:
            self._open(owner)
        except BaseException:
            self._finished = True
            self.window.destroy()
            raise

    def _open(self, owner: tk.Misc) -> None:
        self.window.withdraw()
        self.window.configure(background=CARD_BG)
        self.window.resizable(False, False)
        if owner.winfo_viewable():
            # A transient window is hidden together with a hidden owner.
            self.window.transient(owner)
        self._build()
        self._bind_keys()
        self.window.protocol("WM_DELETE_WINDOW", self.skip)
        self.window.bind("<Destroy>", self._on_destroy, add="+")
        self.refresh_texts()
        self._place_over(owner)
        self.window.deiconify()
        self.next_button.focus_set()

    @property
    def steps(self) -> OnboardingSteps:
        return self._steps

    @property
    def is_open(self) -> bool:
        return not self._finished

    def next(self) -> None:
        """Go to the next step, or finish as completed on the last one."""
        if self._finished:
            return
        if self._steps.is_last:
            self._finish(completed=True)
            return
        self._steps = self._steps.next()
        self._render()

    def back(self) -> None:
        if self._finished:
            return
        self._steps = self._steps.back()
        self._render()

    def skip(self) -> None:
        """Close the tour without completing it."""
        self._finish(completed=False)

    def refresh_texts(self) -> None:
        """Redraw every text through ``translate``, for example after a language change.

        The space reserved for the step text is measured again, so the window
        keeps a steady size in the new language too.
        """
        if self._finished:
            return
        self._reserve_body_space()
        self._render()

    def _render(self) -> None:
        current, total = self._steps.progress
        title = self._translate("onboarding_title")
        self.window.title(title)
        self.title_label.configure(text=title)
        self.counter_label.configure(text=self._translate("onboarding_step_counter", current=current, total=total))
        self.body_label.configure(text=self._wrapped_step_text(self._steps.current_key))
        self.back_button.configure(text=self._translate("onboarding_back"))
        if self._steps.is_first:
            if self.window.focus_get() is self.back_button:
                self.next_button.focus_set()
            self.back_button.state(["disabled"])
        else:
            self.back_button.state(["!disabled"])
        self.skip_button.configure(text=self._translate("onboarding_skip"))
        next_text = self._translate("onboarding_done" if self._steps.is_last else "onboarding_next")
        # A negative width is a minimum, so the label is never clipped; sizing it for the
        # longer of the two texts keeps the button from resizing on the last step.
        minimum = self._width_in_characters(self._translate("onboarding_next"), self._translate("onboarding_done"))
        self.next_button.configure(text=next_text, width=-minimum)

    def _build(self) -> None:
        frame = ttk.Frame(self.window, style="Card.TFrame", padding=DIALOG_PADDING)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        self._body_font = tkfont.Font(root=self.window, font=font(11))

        self.title_label = ttk.Label(frame, style="Section.TLabel")
        self.title_label.grid(row=0, column=0, sticky="w")
        self.counter_label = ttk.Label(frame, style="Muted.TLabel")
        self.counter_label.grid(row=1, column=0, sticky="w", pady=(2, 12))
        self.body_label = ttk.Label(
            frame,
            justify="left",
            background=CARD_BG,
            foreground=TEXT,
            font=self._body_font,
        )
        self.body_label.grid(row=2, column=0, sticky="nw")
        self._body_frame = frame

        buttons = ttk.Frame(frame, style="Card.TFrame")
        buttons.grid(row=3, column=0, sticky="ew", pady=(20, 0))
        self.skip_button = ttk.Button(buttons, style="Secondary.TButton", command=self.skip)
        self.skip_button.pack(side="left")
        self.next_button = ttk.Button(buttons, style="Primary.TButton", command=self.next)
        self.next_button.pack(side="right")
        self.back_button = ttk.Button(buttons, style="Secondary.TButton", command=self.back)
        self.back_button.pack(side="right", padx=(0, 8))

    def _bind_keys(self) -> None:
        self.window.bind("<Escape>", lambda _event: self.skip())
        self.window.bind("<Return>", self._on_return)
        self.window.bind("<Right>", lambda _event: self.next())
        self.window.bind("<Left>", lambda _event: self.back())

    def _on_return(self, _event: tk.Event) -> str:
        """Enter presses the focused button, as on a dialog; anywhere else it means Next."""
        focused = self.window.focus_get()
        if focused in (self.skip_button, self.back_button, self.next_button):
            focused.invoke()
        else:
            self.next()
        return "break"

    def _on_destroy(self, event: tk.Event) -> None:
        # Child widgets share the toplevel's bindings; only the window itself counts.
        if str(event.widget) == str(self.window):
            self._finished = True

    def _width_in_characters(self, *texts: str) -> int:
        """Width of the widest text in average-character units ("0"), as ttk's width option counts.

        Measured in pixels, because CJK characters are about twice as wide as "0".
        """
        style_font = ttk.Style(self.window).lookup("Primary.TButton", "font") or "TkDefaultFont"
        measure = tkfont.Font(root=self.window, font=style_font)
        average = max(measure.measure("0"), 1)
        widest = max(measure.measure(text) for text in texts)
        return -(-widest // average) + 1

    def _reserve_body_space(self) -> None:
        """Keep the window and its buttons still: reserve room for the widest and tallest step text."""
        widest = TEXT_WRAP_PIXELS
        tallest = 0
        for key in self._steps.keys:
            self.body_label.configure(text=self._wrapped_step_text(key))
            self.body_label.update_idletasks()
            widest = max(widest, self.body_label.winfo_reqwidth())
            tallest = max(tallest, self.body_label.winfo_reqheight())
        self._body_frame.columnconfigure(0, minsize=widest)
        self._body_frame.rowconfigure(2, minsize=tallest)

    def _wrapped_step_text(self, key: str) -> str:
        return wrap_for_width(self._translate(key), TEXT_WRAP_PIXELS, self._body_font.measure)

    def _place_over(self, owner: tk.Misc) -> None:
        self.window.update_idletasks()
        size = (self.window.winfo_reqwidth(), self.window.winfo_reqheight())
        if owner.winfo_viewable():
            parent = Box(owner.winfo_rootx(), owner.winfo_rooty(), owner.winfo_width(), owner.winfo_height())
        else:
            parent = Box(0, 0, owner.winfo_screenwidth(), owner.winfo_screenheight())
        x, y = centered_position(parent, size)
        self.window.geometry(f"+{x}+{y}")

    def _finish(self, *, completed: bool) -> None:
        if self._finished:
            return
        self._finished = True
        self.window.destroy()
        self._on_finish(completed)
