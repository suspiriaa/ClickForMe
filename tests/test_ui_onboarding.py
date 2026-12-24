from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import pytest

from clickforme.locales import LOCALE_CATALOGS
from clickforme.ui_onboarding import (
    ONBOARDING_STEP_KEYS,
    TEXT_WRAP_PIXELS,
    Box,
    OnboardingDialog,
    OnboardingSteps,
    centered_position,
    wrap_for_width,
)
from clickforme.ui_theme import apply_theme

# --- OnboardingSteps (no Tk) ----------------------------------------------------


def test_default_steps_follow_record_stop_play_save() -> None:
    steps = OnboardingSteps()
    assert steps.keys == (
        "onboarding_step_record",
        "onboarding_step_stop",
        "onboarding_step_play",
        "onboarding_step_save",
    )
    assert steps.current_key == "onboarding_step_record"
    assert steps.progress == (1, 4)
    assert steps.is_first
    assert not steps.is_last


def test_next_and_back_return_new_steps_and_stop_at_the_ends() -> None:
    first = OnboardingSteps()
    second = first.next()
    assert second.progress == (2, 4)
    assert first.progress == (1, 4)

    last = second.next().next()
    assert last.is_last
    assert last.current_key == "onboarding_step_save"
    assert last.next() == last
    assert first.back() == first
    assert last.back().current_key == "onboarding_step_play"


def test_single_step_tour_is_first_and_last() -> None:
    steps = OnboardingSteps(keys=("only",))
    assert steps.is_first and steps.is_last
    assert steps.progress == (1, 1)


@pytest.mark.parametrize(("keys", "index"), [((), 0), (ONBOARDING_STEP_KEYS, 4), (ONBOARDING_STEP_KEYS, -1)])
def test_invalid_steps_are_rejected(keys: tuple[str, ...], index: int) -> None:
    with pytest.raises(ValueError):
        OnboardingSteps(keys=keys, index=index)


def test_every_onboarding_string_exists_in_every_locale() -> None:
    needed = set(ONBOARDING_STEP_KEYS) | {
        "onboarding_title",
        "onboarding_step_counter",
        "onboarding_back",
        "onboarding_next",
        "onboarding_skip",
        "onboarding_done",
    }
    for language, catalog in LOCALE_CATALOGS.items():
        assert needed <= set(catalog), language


# --- centered_position (no Tk) --------------------------------------------------


def test_dialog_is_centered_over_the_parent() -> None:
    assert centered_position(Box(100, 50, 800, 600), (400, 200)) == (300, 250)


def test_dialog_larger_than_parent_aligns_to_its_top_left() -> None:
    assert centered_position(Box(100, 50, 300, 200), (400, 300)) == (100, 50)


def test_parent_on_a_monitor_left_of_the_primary_keeps_negative_coordinates() -> None:
    assert centered_position(Box(-1920, 0, 1920, 1080), (400, 200)) == (-1160, 440)


# --- wrap_for_width (no Tk; one unit of width per character) ----------------------


def wrap(text: str, width: int) -> list[str]:
    return wrap_for_width(text, width, len).split("\n")


def test_latin_text_wraps_at_spaces() -> None:
    assert wrap("aaa bbb ccc", 7) == ["aaa bbb", "ccc"]


def test_cjk_text_breaks_between_any_characters() -> None:
    assert wrap("あいうえおかき", 3) == ["あいう", "えおか", "き"]


def test_a_hotkey_before_cjk_text_is_not_left_alone_on_a_line() -> None:
    lines = wrap("F6 を押して記録を開始", 6)
    assert lines[0] != "F6"
    assert lines == ["F6 を押し", "て記録を開始"]


@pytest.mark.parametrize("text", ["记录保存为 .cfm.json 文件以便稍后加载", "按 F10 暂停或继续，按 F9 清空列表"])
def test_latin_tokens_inside_cjk_text_are_never_split(text: str) -> None:
    for width in range(6, 20):
        lines = wrap(text, width)
        for token in (".cfm.json", "F10", "F9"):
            if token in text:
                assert any(token in line for line in lines), (width, lines)


def test_closing_punctuation_never_starts_a_line() -> None:
    for width in range(2, 8):
        for line in wrap("あいう、えお。かきく，けこ", width):
            assert line[:1] not in {"、", "。", "，"}, (width, line)


def test_words_without_spaces_between_scripts_stay_whole() -> None:
    assert wrap("Kaydı başlatmak için F6'ya bas", 12) == ["Kaydı", "başlatmak", "için F6'ya", "bas"]
    assert wrap("기록을 시작한 다음", 7) == ["기록을 시작한", "다음"]


def test_existing_line_breaks_are_kept_and_a_too_long_word_overflows() -> None:
    assert wrap("ab\ncd", 10) == ["ab", "cd"]
    assert wrap("abcdefgh ij", 4) == ["abcdefgh", "ij"]


def test_empty_and_blank_text() -> None:
    assert wrap("", 5) == [""]
    assert wrap("   ", 5) == [""]
    assert wrap("a  b", 10) == ["a  b"]
    assert wrap("a  b", 1) == ["a", "b"]


def test_no_break_space_keeps_its_neighbours_together() -> None:
    lines = wrap("あいう F6\u00a0を押す", 5)
    assert all(not line.startswith("を") for line in lines), lines
    assert any("F6\u00a0を" in line for line in lines), lines


def test_opening_brackets_never_end_a_line_and_ellipsis_never_starts_one() -> None:
    for width in range(2, 9):
        for line in wrap("あいう「えお」かき…くけ（こ）", width):
            assert line[-1:] not in {"「", "（"} or len(line) == 1, (width, line)
            assert line[:1] not in {"…", "」", "）"}, (width, line)


@pytest.mark.parametrize("width", [4, 9, 16, 30])
def test_wrapping_keeps_every_catalog_string_intact(width: int) -> None:
    for language, catalog in LOCALE_CATALOGS.items():
        for key, text in catalog.items():
            wrapped = wrap_for_width(text, width, len)
            assert "".join(wrapped.split()) == "".join(text.split()), (language, key)


# --- OnboardingDialog (Tk) ------------------------------------------------------


def fake_translate(key: str, **kwargs: object) -> str:
    if not kwargs:
        return key
    return key + "|" + ",".join(f"{name}={value}" for name, value in sorted(kwargs.items()))


@pytest.fixture
def tk_root(capsys):
    # pytest's fd-level capture intermittently breaks Tcl interpreter start-up on Windows.
    try:
        with capsys.disabled():
            root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    apply_theme(root)
    root.geometry("800x600+100+100")
    root.update()
    yield root
    root.destroy()


@pytest.fixture
def tour(tk_root: tk.Tk):
    finished: list[bool] = []
    dialog = OnboardingDialog(tk_root, fake_translate, finished.append)
    tk_root.update()
    return dialog, finished


def texts(dialog: OnboardingDialog) -> dict[str, str]:
    return {
        "window": dialog.window.title(),
        "title": str(dialog.title_label.cget("text")),
        "counter": str(dialog.counter_label.cget("text")),
        "body": str(dialog.body_label.cget("text")),
        "back": str(dialog.back_button.cget("text")),
        "next": str(dialog.next_button.cget("text")),
        "skip": str(dialog.skip_button.cget("text")),
    }


def test_dialog_opens_on_the_first_step_without_grabbing_input(tk_root: tk.Tk, tour) -> None:
    dialog, finished = tour
    assert texts(dialog) == {
        "window": "onboarding_title",
        "title": "onboarding_title",
        "counter": "onboarding_step_counter|current=1,total=4",
        "body": "onboarding_step_record",
        "back": "onboarding_back",
        "next": "onboarding_next",
        "skip": "onboarding_skip",
    }
    assert dialog.back_button.instate(["disabled"])
    assert dialog.is_open
    assert dialog.window.grab_current() is None
    assert str(dialog.window.transient()) == str(tk_root)
    assert finished == []


def test_dialog_is_placed_over_the_main_window(tk_root: tk.Tk, tour) -> None:
    dialog, _finished = tour
    root_center = tk_root.winfo_rootx() + tk_root.winfo_width() // 2
    dialog_center = dialog.window.winfo_rootx() + dialog.window.winfo_width() // 2
    assert abs(root_center - dialog_center) <= 40
    assert dialog.window.winfo_rooty() >= tk_root.winfo_rooty()


def test_next_walks_to_the_last_step_and_finishing_completes(tk_root: tk.Tk, tour) -> None:
    dialog, finished = tour
    for _ in range(3):
        dialog.next_button.invoke()
    assert texts(dialog)["counter"] == "onboarding_step_counter|current=4,total=4"
    assert texts(dialog)["body"] == "onboarding_step_save"
    assert texts(dialog)["next"] == "onboarding_done"
    assert not dialog.back_button.instate(["disabled"])

    dialog.next_button.invoke()
    tk_root.update()
    assert finished == [True]
    assert not dialog.is_open
    assert not dialog.window.winfo_exists()


def test_back_returns_to_the_previous_step(tour) -> None:
    dialog, _finished = tour
    dialog.next_button.invoke()
    dialog.next_button.invoke()
    dialog.back_button.invoke()
    assert dialog.steps.progress == (2, 4)
    assert texts(dialog)["body"] == "onboarding_step_stop"


def test_skip_button_finishes_without_completing(tk_root: tk.Tk, tour) -> None:
    dialog, finished = tour
    dialog.next_button.invoke()
    dialog.skip_button.invoke()
    tk_root.update()
    assert finished == [False]
    assert not dialog.window.winfo_exists()


def test_escape_key_skips(tk_root: tk.Tk, tour) -> None:
    dialog, finished = tour
    dialog.window.focus_force()
    tk_root.update()
    dialog.window.focus_get().event_generate("<Escape>")
    tk_root.update()
    assert finished == [False]


@pytest.mark.parametrize(("key", "expected_step"), [("<Return>", 2), ("<Right>", 2), ("<Left>", 1)])
def test_keyboard_navigation(tk_root: tk.Tk, tour, key: str, expected_step: int) -> None:
    dialog, _finished = tour
    dialog.window.focus_force()
    tk_root.update()
    dialog.window.focus_get().event_generate(key)
    tk_root.update()
    assert dialog.steps.progress == (expected_step, 4)


@pytest.mark.parametrize(("button", "expected"), [("skip_button", "skipped"), ("back_button", "back"), ("next_button", "next")])
def test_return_activates_the_focused_button(tk_root: tk.Tk, tour, button: str, expected: str) -> None:
    dialog, finished = tour
    dialog.next()  # step 2, so Back is enabled
    dialog.window.focus_force()
    getattr(dialog, button).focus_set()
    tk_root.update()
    dialog.window.focus_get().event_generate("<Return>")
    tk_root.update()
    outcome = {"skipped": finished == [False], "back": dialog.steps.progress == (1, 4), "next": dialog.steps.progress == (3, 4)}
    assert outcome[expected], (finished, dialog.steps)


def test_focus_leaves_back_when_it_becomes_disabled(tk_root: tk.Tk, tour) -> None:
    dialog, _finished = tour
    dialog.next()
    dialog.window.focus_force()
    dialog.back_button.focus_set()
    tk_root.update()
    dialog.back_button.invoke()
    tk_root.update()
    assert dialog.back_button.instate(["disabled"])
    assert dialog.window.focus_get() is dialog.next_button


def test_dialog_is_visible_when_the_main_window_is_hidden(tk_root: tk.Tk) -> None:
    tk_root.withdraw()
    tk_root.update()
    dialog = OnboardingDialog(tk_root, fake_translate, lambda _completed: None)
    tk_root.update()
    assert dialog.window.winfo_viewable()
    assert dialog.window.winfo_width() > 100
    dialog.skip()


def test_destroying_the_parent_closes_the_tour_without_reporting(capsys) -> None:
    try:
        with capsys.disabled():
            root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    finished: list[bool] = []
    dialog = OnboardingDialog(root, fake_translate, finished.append)
    root.update()
    root.destroy()
    assert not dialog.is_open
    dialog.skip()
    dialog.next()
    assert finished == []


def test_window_is_gone_when_on_finish_runs(tk_root: tk.Tk) -> None:
    seen: list[bool] = []
    dialog: OnboardingDialog | None = None

    def on_finish(_completed: bool) -> None:
        seen.append(bool(dialog.window.winfo_exists()))

    dialog = OnboardingDialog(tk_root, fake_translate, on_finish)
    dialog.skip()
    assert seen == [False]


def test_a_failing_translation_leaves_no_window_behind(tk_root: tk.Tk) -> None:
    def broken_translate(key: str, **_kwargs: object) -> str:
        raise KeyError(key)

    with pytest.raises(KeyError):
        OnboardingDialog(tk_root, broken_translate, lambda _completed: None)
    tk_root.update()
    assert [child for child in tk_root.winfo_children() if isinstance(child, tk.Toplevel)] == []


def test_language_change_keeps_the_window_steady(tk_root: tk.Tk) -> None:
    language = ["en"]

    def translate(key: str, **kwargs: object) -> str:
        return LOCALE_CATALOGS[language[0]][key].format(**kwargs)

    dialog = OnboardingDialog(tk_root, translate, lambda _completed: None)
    language[0] = "de"
    dialog.refresh_texts()
    widths = set()
    for _ in ONBOARDING_STEP_KEYS:
        tk_root.update()
        widths.add(dialog.window.winfo_width())
        dialog.next()
    assert len(widths) == 1, widths
    dialog.skip()


def test_closing_the_window_counts_as_skip(tk_root: tk.Tk, tour) -> None:
    dialog, finished = tour
    tk_root.tk.call(dialog.window.protocol("WM_DELETE_WINDOW"))
    tk_root.update()
    assert finished == [False]


def test_on_finish_runs_only_once(tk_root: tk.Tk, tour) -> None:
    dialog, finished = tour
    dialog.skip()
    dialog.skip()
    dialog.next()
    dialog.back()
    dialog.refresh_texts()
    assert finished == [False]


def test_refresh_texts_picks_up_a_new_language(tk_root: tk.Tk) -> None:
    language = ["en"]

    def translate(key: str, **kwargs: object) -> str:
        return f"{language[0]}:{fake_translate(key, **kwargs)}"

    dialog = OnboardingDialog(tk_root, translate, lambda _completed: None)
    dialog.next()
    language[0] = "tr"
    dialog.refresh_texts()
    assert texts(dialog)["body"] == "tr:onboarding_step_stop"
    assert texts(dialog)["window"] == "tr:onboarding_title"
    dialog.skip()


def without_whitespace(text: str) -> str:
    return "".join(text.split())


@pytest.mark.parametrize("language", sorted(LOCALE_CATALOGS))
def test_every_step_fits_cleanly_in_every_language(tk_root: tk.Tk, language: str) -> None:
    catalog = LOCALE_CATALOGS[language]

    def translate(key: str, **kwargs: object) -> str:
        return catalog[key].format(**kwargs)

    dialog = OnboardingDialog(tk_root, translate, lambda _completed: None)
    body_font = tkfont.Font(root=tk_root, font=dialog.body_label.cget("font"))
    button_font = tkfont.Font(root=tk_root, font=ttk.Style(tk_root).lookup("Primary.TButton", "font"))
    widths = set()
    for _ in ONBOARDING_STEP_KEYS:
        tk_root.update()
        widths.add(dialog.window.winfo_width())
        body = texts(dialog)["body"]
        # Read the step from the dialog: these windows take focus, so a stray real key press
        # while the suite runs could move the tour on by itself.
        assert without_whitespace(body) == without_whitespace(catalog[dialog.steps.current_key])
        for line in body.split("\n"):
            assert body_font.measure(line) <= TEXT_WRAP_PIXELS, line
            assert line[:1] not in {"、", "。", "，"}, line
        next_text = texts(dialog)["next"]
        assert dialog.next_button.winfo_width() >= button_font.measure(next_text), next_text
        dialog.next()
    assert len(widths) == 1, widths  # the window does not jump between steps
    dialog.skip()
