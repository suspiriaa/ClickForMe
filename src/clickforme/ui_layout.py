"""Tk widget builders for the ClickForMe main window.

The builders only create and arrange widgets. Behaviour lives in the app and
reaches the widgets through ``UICallbacks``; shared state goes through ``UIVariables``.
"""

from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import ttk
from typing import NamedTuple

from .i18n import LANGUAGE_OPTIONS
from .resources import BUY_ME_A_COFFEE_URL, HERO_BADGE_BG, HERO_BG, KREOSUS_URL, PATREON_URL, REPOSITORY_URL
from .settings import RANDOM_OFFSET_MAX, RANDOM_OFFSET_MIN
from .ui_actions import FILE_ACTION_SPECS, HOTKEY_HINTS, PRIMARY_ACTION_SPECS, pack_options
from .ui_details_panel import build_details_card
from .ui_editor_panel import EditorCommands, bind_step_shortcuts, build_editor_card
from .ui_platform import extra_wheel_events, wheel_scroll_units
from .ui_presets_panel import PresetsController, build_presets_panel
from .ui_settings import DEFAULT_LANGUAGE_OPTION, format_random_offset
from .ui_state import human_status_key
from .ui_theme import APP_BG, CARD_BG, HERO_SUBTEXT, HERO_TEXT, MUTED, SOFT_BG, TEXT, font
from .ui_tree import TREE_COLUMNS, fit_column_widths, required_widths, sample_rows

Translate = Callable[..., str]

DEFAULT_RANDOM_OFFSET = 2.0
STATUS_WRAP = 900
SUPPORT_BUTTON_GAP = (0, 8)


@dataclass(frozen=True)
class UIVariables:
    status: tk.StringVar
    summary: tk.StringVar
    mode: tk.StringVar
    random_offset: tk.StringVar
    loop: tk.BooleanVar
    human: tk.BooleanVar
    selected_delay: tk.StringVar
    language: tk.StringVar
    last_input: tk.StringVar
    meta_title: tk.StringVar
    meta_tags: tk.StringVar
    minimize_to_tray: tk.BooleanVar


def create_ui_variables(root: tk.Misc, translate: Translate) -> UIVariables:
    return UIVariables(
        status=tk.StringVar(master=root, value=translate("status_ready")),
        summary=tk.StringVar(master=root, value=translate("summary_empty")),
        mode=tk.StringVar(master=root, value=translate("mode_ready")),
        random_offset=tk.StringVar(master=root, value=format_random_offset(DEFAULT_RANDOM_OFFSET)),
        loop=tk.BooleanVar(master=root, value=True),
        human=tk.BooleanVar(master=root, value=True),
        selected_delay=tk.StringVar(master=root, value=""),
        language=tk.StringVar(master=root, value=DEFAULT_LANGUAGE_OPTION),
        last_input=tk.StringVar(master=root, value=translate("stat_input_idle")),
        meta_title=tk.StringVar(master=root, value=""),
        meta_tags=tk.StringVar(master=root, value=""),
        minimize_to_tray=tk.BooleanVar(master=root, value=False),
    )


@dataclass(frozen=True)
class UICallbacks:
    run_action: Callable[[str], None]
    change_language: Callable[..., None]
    select_tree_row: Callable[..., None]
    update_delay: Callable[[], None]
    delete_action: Callable[[], None]
    open_link: Callable[[str], None]
    apply_metadata: Callable[[], None]
    open_tour: Callable[[], None]
    move_up: Callable[[], None]
    move_down: Callable[[], None]
    duplicate_action: Callable[[], None]
    editing_blocked: Callable[[], bool] = lambda: False

    def editor_commands(self) -> EditorCommands:
        return EditorCommands(
            update_delay=self.update_delay,
            delete=self.delete_action,
            move_up=self.move_up,
            move_down=self.move_down,
            duplicate=self.duplicate_action,
            is_blocked=self.editing_blocked,
        )


@dataclass(frozen=True)
class UIWidgets:
    """Widgets the app updates after the window is built. All None before the first build."""

    tree: ttk.Treeview | None = None
    status_label: ttk.Label | None = None
    mode_label: ttk.Label | None = None
    selection_label: ttk.Label | None = None
    record_status_value: ttk.Label | None = None
    monitor_value: ttk.Label | None = None
    human_status_value: ttk.Label | None = None
    input_status_value: ttk.Label | None = None
    meta_notes: tk.Text | None = None
    meta_timestamps: ttk.Label | None = None
    tray_checkbox: ttk.Checkbutton | None = None
    step_buttons: tuple[ttk.Button, ...] = ()
    preset_apply_button: ttk.Button | None = None


@dataclass(frozen=True)
class LayoutContext:
    translate: Translate
    variables: UIVariables
    callbacks: UICallbacks
    on_human_toggle: Callable[[], None]
    header_logo: tk.PhotoImage | None
    monitor_text: str
    portable: bool = False
    tray_supported: bool = False
    drop_available: bool = False
    presets: PresetsController | None = None


def configure_widget(widget: tk.Misc | None, **options: object) -> None:
    """Configure ``widget`` if it has been built."""
    if widget is not None:
        widget.configure(**options)


def build_main_window(root: tk.Tk, ctx: LayoutContext) -> UIWidgets:
    main = _build_scroll_shell(root)
    mode_label = _build_hero(main, ctx)
    _build_shortcuts(main, ctx.translate)
    stat_labels, status_label, tray_checkbox = _build_control_card(main, ctx)
    content = _build_content_frame(main)
    tree = _build_action_table(content, ctx)
    editor = build_editor_card(content, ctx.translate, ctx.variables.selected_delay, ctx.callbacks.editor_commands())
    details = build_details_card(
        content,
        ctx.translate,
        title_var=ctx.variables.meta_title,
        tags_var=ctx.variables.meta_tags,
        on_apply=ctx.callbacks.apply_metadata,
    )
    preset_apply_button = None
    if ctx.presets is not None:
        presets_panel = build_presets_panel(content, translate=ctx.translate, controller=ctx.presets)
        presets_panel.card.grid(row=2, column=1, sticky="nsew", pady=(14, 0))
        preset_apply_button = presets_panel.buttons["apply"]
    _build_info_panel(content, ctx)
    record_label, monitor_label, human_label, input_label = stat_labels
    return UIWidgets(
        tree=tree,
        status_label=status_label,
        mode_label=mode_label,
        selection_label=editor.selection_label,
        record_status_value=record_label,
        monitor_value=monitor_label,
        human_status_value=human_label,
        input_status_value=input_label,
        meta_notes=details.notes,
        meta_timestamps=details.timestamps,
        tray_checkbox=tray_checkbox,
        step_buttons=editor.step_buttons,
        preset_apply_button=preset_apply_button,
    )


def _build_scroll_shell(root: tk.Tk) -> ttk.Frame:
    shell = ttk.Frame(root, style="App.TFrame")
    shell.pack(fill="both", expand=True)
    shell.columnconfigure(0, weight=1)
    shell.rowconfigure(0, weight=1)

    canvas = tk.Canvas(shell, background=APP_BG, highlightthickness=0)
    canvas.grid(row=0, column=0, sticky="nsew")
    shell_scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
    shell_scrollbar.grid(row=0, column=1, sticky="ns")
    canvas.configure(yscrollcommand=shell_scrollbar.set)

    main = ttk.Frame(canvas, style="App.TFrame", padding=18)
    main.columnconfigure(0, weight=1)
    main.rowconfigure(3, weight=1)
    canvas_window = canvas.create_window((0, 0), window=main, anchor="nw")

    main.bind("<Configure>", lambda _event=None: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(canvas_window, width=event.width))

    def on_wheel(event: tk.Event) -> None:
        units = wheel_scroll_units(sys.platform, delta=getattr(event, "delta", 0), button=getattr(event, "num", None))
        canvas.yview_scroll(units, "units")

    canvas.bind_all("<MouseWheel>", on_wheel)
    for sequence in extra_wheel_events(sys.platform):
        canvas.bind_all(sequence, on_wheel)
    return main


def _build_hero(parent: ttk.Frame, ctx: LayoutContext) -> ttk.Label:
    hero = ttk.Frame(parent, style="Hero.TFrame", padding=22)
    hero.grid(row=0, column=0, sticky="ew", pady=(0, 14))
    hero.columnconfigure(0, weight=1)
    _build_brand(hero, ctx)
    return _build_hero_controls(hero, ctx)


def _build_brand(hero: ttk.Frame, ctx: LayoutContext) -> None:
    hero_left = ttk.Frame(hero, style="Hero.TFrame")
    hero_left.grid(row=0, column=0, sticky="w")
    brand_row = ttk.Frame(hero_left, style="Hero.TFrame")
    brand_row.pack(anchor="w")
    if ctx.header_logo is not None:
        ttk.Label(brand_row, image=ctx.header_logo, background=HERO_BG).pack(side="left", padx=(0, 14))
    title_block = ttk.Frame(brand_row, style="Hero.TFrame")
    title_block.pack(side="left", anchor="center")
    ttk.Label(title_block, text=ctx.translate("app_title"), style="HeroTitle.TLabel").pack(anchor="w")
    ttk.Label(title_block, text=ctx.translate("hero_text"), style="HeroSub.TLabel", wraplength=540).pack(
        anchor="w", pady=(6, 0)
    )


def _build_hero_controls(hero: ttk.Frame, ctx: LayoutContext) -> ttk.Label:
    hero_right = ttk.Frame(hero, style="Hero.TFrame")
    hero_right.grid(row=0, column=1, sticky="e")
    mode_label = ttk.Label(
        hero_right,
        textvariable=ctx.variables.mode,
        background=HERO_BADGE_BG,
        foreground=HERO_TEXT,
        font=font(10, bold=True),
        padding=(14, 9),
    )
    mode_label.pack(anchor="e")
    lang_wrap = ttk.Frame(hero_right, style="Hero.TFrame")
    lang_wrap.pack(anchor="e", pady=(10, 0))
    ttk.Label(lang_wrap, text=ctx.translate("language_label"), background=HERO_BG, foreground=HERO_SUBTEXT).pack(
        side="left", padx=(0, 6)
    )
    language_combo = ttk.Combobox(
        lang_wrap,
        state="readonly",
        width=10,
        height=len(LANGUAGE_OPTIONS),
        values=tuple(LANGUAGE_OPTIONS.keys()),
        textvariable=ctx.variables.language,
    )
    language_combo.pack(side="left")
    language_combo.bind("<<ComboboxSelected>>", ctx.callbacks.change_language)
    ttk.Button(lang_wrap, text=ctx.translate("btn_tour"), command=ctx.callbacks.open_tour, style="Secondary.TButton").pack(
        side="left", padx=(10, 0)
    )
    if ctx.portable:
        ttk.Label(
            hero_right,
            text=ctx.translate("portable_mode_badge"),
            background=HERO_BADGE_BG,
            foreground=HERO_SUBTEXT,
            font=font(9, bold=True),
            padding=(10, 4),
        ).pack(anchor="e", pady=(8, 0))
    return mode_label


def _build_shortcuts(parent: ttk.Frame, translate: Translate) -> None:
    shortcuts = ttk.Frame(parent, style="App.TFrame")
    shortcuts.grid(row=1, column=0, sticky="ew", pady=(0, 14))
    for hint in HOTKEY_HINTS:
        item = ttk.Frame(shortcuts, style="Soft.TFrame", padding=12)
        item.pack(side="left", padx=(0, 10))
        ttk.Label(item, text=hint.hotkey, font=font(15, bold=True), background=SOFT_BG, foreground=TEXT).pack(anchor="w")
        ttk.Label(item, text=translate(hint.label_key), font=font(9), background=SOFT_BG, foreground=MUTED).pack(
            anchor="w", pady=(2, 0)
        )


def _build_control_card(
    parent: ttk.Frame, ctx: LayoutContext
) -> tuple[tuple[ttk.Label, ...], ttk.Label, ttk.Checkbutton]:
    translate = ctx.translate
    control_card = ttk.Frame(parent, style="Card.TFrame", padding=16)
    control_card.grid(row=2, column=0, sticky="ew")
    actions_bar = ttk.Frame(control_card, style="Card.TFrame")
    actions_bar.pack(fill="x")
    _build_action_buttons(actions_bar, ctx)

    stats = ttk.Frame(control_card, style="Card.TFrame")
    stats.pack(fill="x", pady=(14, 10))
    stat_cards = (
        ("stat_record", translate("stat_record_value")),
        ("stat_monitors", ctx.monitor_text),
        ("stat_human", translate(human_status_key(ctx.variables.human.get()))),
        ("stat_input", ctx.variables.last_input.get()),
    )
    stat_labels = tuple(
        build_stat_card(stats, translate(title_key), value, column)
        for column, (title_key, value) in enumerate(stat_cards)
    )

    tray_checkbox = _build_playback_options(control_card, ctx)
    status_label = ttk.Label(control_card, textvariable=ctx.variables.status, style="Status.TLabel", wraplength=STATUS_WRAP)
    status_label.pack(anchor="w", pady=(8, 0))
    ttk.Label(
        control_card, textvariable=ctx.variables.summary, background=CARD_BG, foreground=MUTED, wraplength=STATUS_WRAP
    ).pack(anchor="w", pady=(4, 0))
    return stat_labels, status_label, tray_checkbox


def _build_action_buttons(parent: ttk.Frame, ctx: LayoutContext) -> None:
    for spec in (*PRIMARY_ACTION_SPECS, *FILE_ACTION_SPECS):
        ttk.Button(
            parent,
            text=ctx.translate(spec.label_key),
            command=lambda action_name=spec.action_name: ctx.callbacks.run_action(action_name),
            style=spec.style,
        ).pack(**pack_options(spec))


def build_stat_card(parent: ttk.Frame, title: str, value: str, column: int) -> ttk.Label:
    card = ttk.Frame(parent, style="Soft.TFrame", padding=12)
    card.grid(row=0, column=column, sticky="nsew", padx=(0, 10))
    parent.columnconfigure(column, weight=1)
    ttk.Label(card, text=title, style="StatLabel.TLabel").pack(anchor="w")
    value_label = ttk.Label(card, text=value, style="StatValue.TLabel", wraplength=220)
    value_label.pack(anchor="w", pady=(2, 0))
    return value_label


def _build_playback_options(parent: ttk.Frame, ctx: LayoutContext) -> ttk.Checkbutton:
    variables = ctx.variables
    options = ttk.Frame(parent, style="Card.TFrame")
    options.pack(fill="x", pady=(0, 6))
    ttk.Label(options, text=ctx.translate("random_label"), background=CARD_BG, foreground=TEXT).pack(side="left")
    ttk.Spinbox(
        options,
        from_=RANDOM_OFFSET_MIN,
        to=RANDOM_OFFSET_MAX,
        increment=0.5,
        width=8,
        textvariable=variables.random_offset,
    ).pack(side="left", padx=(8, 18))
    ttk.Checkbutton(options, text=ctx.translate("loop_label"), variable=variables.loop).pack(side="left")
    ttk.Checkbutton(
        options,
        text=ctx.translate("human_label"),
        variable=variables.human,
        command=ctx.on_human_toggle,
    ).pack(side="left", padx=(18, 0))
    tray_checkbox = ttk.Checkbutton(
        options,
        text=ctx.translate("tray_minimize_label"),
        variable=variables.minimize_to_tray,
        state="normal" if ctx.tray_supported else "disabled",
    )
    tray_checkbox.pack(side="left", padx=(18, 0))
    return tray_checkbox


def _build_content_frame(parent: ttk.Frame) -> ttk.Frame:
    content = ttk.Frame(parent, style="App.TFrame")
    content.grid(row=3, column=0, sticky="nsew", pady=(16, 0))
    content.columnconfigure(0, weight=3)
    content.columnconfigure(1, weight=2)
    content.rowconfigure(1, weight=1)
    return content


def _build_action_table(parent: ttk.Frame, ctx: LayoutContext) -> ttk.Treeview:
    table_wrap = ttk.Frame(parent, style="Card.TFrame", padding=14)
    # The table runs down beside the editor, details and presets cards.
    table_wrap.grid(row=0, column=0, rowspan=3, sticky="nsew", padx=(0, 12))
    table_wrap.columnconfigure(0, weight=1)
    table_wrap.rowconfigure(2, weight=1)
    ttk.Label(table_wrap, text=ctx.translate("table_title"), style="Section.TLabel").pack(anchor="w")
    ttk.Label(table_wrap, text=ctx.translate("table_subtitle"), style="Muted.TLabel").pack(
        anchor="w", pady=(2, 2 if ctx.drop_available else 10)
    )
    if ctx.drop_available:
        ttk.Label(table_wrap, text=ctx.translate("drop_hint"), style="Muted.TLabel").pack(anchor="w", pady=(0, 10))

    tree_frame = ttk.Frame(table_wrap, style="Card.TFrame")
    tree_frame.pack(fill="both", expand=True)
    tree_frame.columnconfigure(0, weight=1)
    tree_frame.rowconfigure(0, weight=1)

    columns = tuple(column.column_id for column in TREE_COLUMNS)
    tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=10)
    for column in TREE_COLUMNS:
        tree.heading(column.column_id, text=ctx.translate(column.heading_key))
        tree.column(column.column_id, anchor="center")
    apply_column_widths(tree, fitted_column_widths(tree, ctx.translate))
    scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.grid(row=0, column=0, sticky="nsew")
    scrollbar.grid(row=0, column=1, sticky="ns")
    tree.bind("<<TreeviewSelect>>", ctx.callbacks.select_tree_row)
    bind_step_shortcuts(tree, ctx.callbacks.editor_commands())
    return tree


def fitted_column_widths(
    tree: ttk.Treeview, translate: Translate, rows: Sequence[Sequence[object]] = ()
) -> tuple[int, ...]:
    """Column widths that fit the current language's longest labels and ``rows``, in the table's fonts."""
    style = ttk.Style(tree)
    heading_font = tkfont.Font(root=tree, font=style.lookup("Treeview.Heading", "font") or "TkHeadingFont")
    cell_font = tkfont.Font(root=tree, font=style.lookup("Treeview", "font") or "TkDefaultFont")
    headings = [translate(column.heading_key) for column in TREE_COLUMNS]
    required = required_widths(headings, [*sample_rows(translate), *rows], heading_font.measure, cell_font.measure)
    return fit_column_widths([column.width for column in TREE_COLUMNS], required)


def apply_column_widths(tree: ttk.Treeview, widths: Sequence[int]) -> None:
    """Set the table's column widths.

    The minimum widths stay at ttk's default on purpose: in a window too narrow for
    every label, all columns shrink a little rather than the last ones sliding out of view.
    """
    for column, width in zip(TREE_COLUMNS, widths):
        tree.column(column.column_id, width=width)


class SupportLink(NamedTuple):
    label: str
    url: str
    padx: tuple[int, int] | None


def support_links(translate: Translate) -> list[SupportLink]:
    """Return the project/support buttons to show: only links that have a URL, in a fixed order."""
    configured = [
        (translate("btn_repo"), REPOSITORY_URL),
        (translate("btn_patreon"), PATREON_URL),
        (translate("btn_kreosus"), KREOSUS_URL),
        (translate("btn_support"), BUY_ME_A_COFFEE_URL),
    ]
    shown = [(label, url) for label, url in configured if url]
    last = len(shown) - 1
    return [
        SupportLink(label, url, None if position == last else SUPPORT_BUTTON_GAP)
        for position, (label, url) in enumerate(shown)
    ]


def _build_info_panel(parent: ttk.Frame, ctx: LayoutContext) -> None:
    info_panel = ttk.Frame(parent, style="Card.TFrame", padding=14)
    info_panel.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(14, 0))
    info_panel.columnconfigure(0, weight=1)

    tips = ttk.LabelFrame(info_panel, text=ctx.translate("tips_title"), padding=10)
    tips.pack(fill="x", pady=(0, 16))
    ttk.Label(tips, text=ctx.translate("tips_text"), background=CARD_BG, justify="left").pack(anchor="w")

    support_card = ttk.LabelFrame(info_panel, text=ctx.translate("support_title"), padding=10)
    support_card.pack(fill="x")
    support_actions = ttk.Frame(support_card, style="Card.TFrame")
    support_actions.pack(anchor="w")
    for link in support_links(ctx.translate):
        button = ttk.Button(
            support_actions,
            text=link.label,
            command=lambda url=link.url: ctx.callbacks.open_link(url),
            style="Secondary.TButton",
        )
        button.pack(side="left", **({"padx": link.padx} if link.padx else {}))
