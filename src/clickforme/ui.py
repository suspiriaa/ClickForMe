import queue
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import pyautogui
from pynput import keyboard

from .i18n import (
    APP_LOGO_PATH,
    BUY_ME_A_COFFEE_URL,
    HEADER_LOGO_PATH,
    HERO_BADGE_BG,
    HERO_BG,
    LANGUAGE_OPTIONS,
    PATREON_URL,
    REPOSITORY_URL,
    TRANSLATIONS,
)
from .models import MonitorInfo, RecordedAction
from .mouse_buttons import format_action_label, format_mouse_button_label
from .player import Player
from .recorder import Recorder
from .screen_utils import (
    get_monitor_for_point as detect_monitor_for_point,
    get_screen_size as detect_screen_size,
    get_virtual_bounds as detect_virtual_bounds,
    list_monitors as detect_monitors,
)
from .ui_actions import FILE_ACTION_SPECS, HOTKEY_BINDINGS, HOTKEY_HINTS, PRIMARY_ACTION_SPECS, UIActionSpec
from .ui_selection import build_selection_text, delete_action, parse_delay_input, update_action_delay
from .ui_storage import LOAD_EXCEPTIONS, load_actions, save_actions


class ClickForMeApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.language = "tr"
        self.root.title(self.tr("app_title"))
        self.root.geometry("1120x760")
        self.root.minsize(840, 620)
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.02

        self.actions: list[RecordedAction] = []
        self.recording = False
        self.playing = False
        self.record_screen_size = self.get_screen_size()
        self.hotkey_listener: keyboard.GlobalHotKeys | None = None
        self.refresh_queue: queue.Queue[object] = queue.Queue()

        self.tree: ttk.Treeview | None = None
        self.status_label: ttk.Label | None = None
        self.mode_label: ttk.Label | None = None
        self.selection_label: ttk.Label | None = None
        self.monitor_value_label: ttk.Label | None = None
        self.record_status_value_label: ttk.Label | None = None
        self.human_status_value_label: ttk.Label | None = None
        self.input_status_value_label: ttk.Label | None = None
        self.logo_image: tk.PhotoImage | None = None
        self.header_logo_image: tk.PhotoImage | None = None
        self.last_playback_error: str | None = None

        self.player = Player(
            on_status=self.handle_player_status,
            on_error=self.handle_player_error,
            on_finished=self.handle_player_finished,
            primary_suffix=self.tr("monitor_primary"),
        )
        self.recorder = Recorder(
            self.handle_recorded_action,
            on_input=self.handle_raw_mouse_input,
            monitor_unknown_label=self.tr("monitor_unknown"),
            primary_suffix=self.tr("monitor_primary"),
        )

        self.status_var = tk.StringVar(value=self.tr("status_ready"))
        self.summary_var = tk.StringVar(value=self.tr("summary_empty"))
        self.mode_var = tk.StringVar(value=self.tr("mode_ready"))
        self.random_var = tk.DoubleVar(value=2.0)
        self.loop_var = tk.BooleanVar(value=True)
        self.human_var = tk.BooleanVar(value=True)
        self.selected_delay_var = tk.StringVar(value="")
        self.language_var = tk.StringVar(value="TR")
        self.last_input_var = tk.StringVar(value=self.tr("stat_input_idle"))

        self.setup_style()
        self.load_app_logo()
        self.build_ui()
        self.start_hotkeys()
        self.process_refresh_queue()
        self.root.bind_all("<KeyPress>", self.on_window_key_press)
        self.root.bind_all("<KeyRelease>", self.on_window_key_release)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def tr(self, key: str, **kwargs) -> str:
        language_pack = TRANSLATIONS.get(self.language, TRANSLATIONS["en"])
        text = language_pack.get(key, TRANSLATIONS["en"].get(key, key))
        return text.format(**kwargs) if kwargs else text

    def setup_style(self) -> None:
        self.root.configure(bg="#e7eef6")
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("App.TFrame", background="#e7eef6")
        style.configure("Hero.TFrame", background=HERO_BG)
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Soft.TFrame", background="#f3f7fb")
        style.configure("TLabel", font=("Segoe UI", 10), background="#e7eef6")
        style.configure("HeroTitle.TLabel", font=("Segoe UI Semibold", 22), background=HERO_BG, foreground="#ffffff")
        style.configure("HeroSub.TLabel", font=("Segoe UI", 10), background=HERO_BG, foreground="#d8e6f1")
        style.configure("Section.TLabel", font=("Segoe UI Semibold", 14), background="#ffffff", foreground="#19384b")
        style.configure("Muted.TLabel", font=("Segoe UI", 10), background="#ffffff", foreground="#5b6e7e")
        style.configure("StatValue.TLabel", font=("Segoe UI Semibold", 14), background="#f3f7fb", foreground="#19384b")
        style.configure("StatLabel.TLabel", font=("Segoe UI", 9), background="#f3f7fb", foreground="#5b6e7e")
        style.configure("Status.TLabel", font=("Segoe UI Semibold", 10), background="#ffffff", foreground="#115c4f")
        style.configure(
            "Treeview",
            rowheight=30,
            font=("Segoe UI", 10),
            background="#fbfdff",
            fieldbackground="#fbfdff",
            foreground="#19384b",
            bordercolor="#dbe8f4",
            lightcolor="#dbe8f4",
            darkcolor="#dbe8f4",
        )
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 10), background="#dbe8f4", foreground="#19384b")
        style.map("Treeview", background=[("selected", "#d7ebff")], foreground=[("selected", "#19384b")])
        style.configure("Primary.TButton", font=("Segoe UI Semibold", 10), padding=(16, 10), background="#1e6ba8", foreground="#ffffff", borderwidth=0)
        style.map("Primary.TButton", background=[("active", "#175886")])
        style.configure("Secondary.TButton", font=("Segoe UI Semibold", 10), padding=(14, 10), background="#dbe8f4", foreground="#19384b", borderwidth=0)
        style.map("Secondary.TButton", background=[("active", "#cbdff0")])
        style.configure("Danger.TButton", font=("Segoe UI Semibold", 10), padding=(14, 10), background="#f6d9df", foreground="#7d2943", borderwidth=0)
        style.map("Danger.TButton", background=[("active", "#f0c9d1")])
        style.configure("TCheckbutton", background="#ffffff", font=("Segoe UI", 10))
        style.configure("TLabelframe", background="#ffffff")
        style.configure("TLabelframe.Label", background="#ffffff", foreground="#19384b", font=("Segoe UI Semibold", 10))

    def load_app_logo(self) -> None:
        if not APP_LOGO_PATH.exists():
            self.logo_image = None
        else:
            try:
                self.logo_image = tk.PhotoImage(file=str(APP_LOGO_PATH))
                self.root.iconphoto(True, self.logo_image)
            except Exception:
                self.logo_image = None

        if not HEADER_LOGO_PATH.exists():
            self.header_logo_image = None
            return
        try:
            self.header_logo_image = tk.PhotoImage(file=str(HEADER_LOGO_PATH))
        except Exception:
            self.header_logo_image = None

    def build_ui(self) -> None:
        for child in self.root.winfo_children():
            child.destroy()

        self.root.title(self.tr("app_title"))
        shell = ttk.Frame(self.root, style="App.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(0, weight=1)

        canvas = tk.Canvas(shell, background="#e7eef6", highlightthickness=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        shell_scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
        shell_scrollbar.grid(row=0, column=1, sticky="ns")
        canvas.configure(yscrollcommand=shell_scrollbar.set)

        main = ttk.Frame(canvas, style="App.TFrame", padding=18)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(3, weight=1)

        canvas_window = canvas.create_window((0, 0), window=main, anchor="nw")

        def update_scroll_region(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def fit_canvas_width(event) -> None:
            canvas.itemconfigure(canvas_window, width=event.width)

        def on_mousewheel(event) -> None:
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        main.bind("<Configure>", update_scroll_region)
        canvas.bind("<Configure>", fit_canvas_width)
        canvas.bind_all("<MouseWheel>", on_mousewheel)

        hero = ttk.Frame(main, style="Hero.TFrame", padding=22)
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        hero.columnconfigure(0, weight=1)

        hero_left = ttk.Frame(hero, style="Hero.TFrame")
        hero_left.grid(row=0, column=0, sticky="w")
        brand_row = ttk.Frame(hero_left, style="Hero.TFrame")
        brand_row.pack(anchor="w")
        if self.header_logo_image is not None:
            ttk.Label(brand_row, image=self.header_logo_image, background=HERO_BG).pack(side="left", padx=(0, 14))
        title_block = ttk.Frame(brand_row, style="Hero.TFrame")
        title_block.pack(side="left", anchor="center")
        ttk.Label(title_block, text=self.tr("app_title"), style="HeroTitle.TLabel").pack(anchor="w")
        ttk.Label(title_block, text=self.tr("hero_text"), style="HeroSub.TLabel", wraplength=540).pack(anchor="w", pady=(6, 0))

        hero_right = ttk.Frame(hero, style="Hero.TFrame")
        hero_right.grid(row=0, column=1, sticky="e")
        self.mode_label = ttk.Label(hero_right, textvariable=self.mode_var, background=HERO_BADGE_BG, foreground="#ffffff", font=("Segoe UI Semibold", 10), padding=(14, 9))
        self.mode_label.pack(anchor="e")
        lang_wrap = ttk.Frame(hero_right, style="Hero.TFrame")
        lang_wrap.pack(anchor="e", pady=(10, 0))
        ttk.Label(lang_wrap, text=self.tr("language_label"), background=HERO_BG, foreground="#d8e6f1").pack(side="left", padx=(0, 6))
        language_combo = ttk.Combobox(
            lang_wrap,
            state="readonly",
            width=10,
            values=tuple(LANGUAGE_OPTIONS.keys()),
            textvariable=self.language_var,
        )
        language_combo.pack(side="left")
        language_combo.bind("<<ComboboxSelected>>", self.change_language)

        shortcuts = ttk.Frame(main, style="App.TFrame")
        shortcuts.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        for hint in HOTKEY_HINTS:
            item = ttk.Frame(shortcuts, style="Soft.TFrame", padding=12)
            item.pack(side="left", padx=(0, 10))
            ttk.Label(item, text=hint.hotkey, font=("Segoe UI Semibold", 15), background="#f3f7fb", foreground="#19384b").pack(anchor="w")
            ttk.Label(item, text=self.tr(hint.label_key), font=("Segoe UI", 9), background="#f3f7fb", foreground="#5b6e7e").pack(anchor="w", pady=(2, 0))

        control_card = ttk.Frame(main, style="Card.TFrame", padding=16)
        control_card.grid(row=2, column=0, sticky="ew")
        actions_bar = ttk.Frame(control_card, style="Card.TFrame")
        actions_bar.pack(fill="x")
        self.build_action_buttons(actions_bar)

        stats = ttk.Frame(control_card, style="Card.TFrame")
        stats.pack(fill="x", pady=(14, 10))
        self.record_status_value_label = self.build_stat_card(stats, self.tr("stat_record"), self.tr("stat_record_value"), 0)
        self.monitor_value_label = self.build_stat_card(stats, self.tr("stat_monitors"), self.monitor_summary_text(), 1)
        self.human_status_value_label = self.build_stat_card(stats, self.tr("stat_human"), self.tr("stat_human_on") if self.human_var.get() else self.tr("stat_human_off"), 2)
        self.input_status_value_label = self.build_stat_card(stats, self.tr("stat_input"), self.last_input_var.get(), 3)

        options = ttk.Frame(control_card, style="Card.TFrame")
        options.pack(fill="x", pady=(0, 6))
        ttk.Label(options, text=self.tr("random_label"), background="#ffffff", foreground="#19384b").pack(side="left")
        ttk.Spinbox(options, from_=0, to=10, increment=0.5, width=8, textvariable=self.random_var).pack(side="left", padx=(8, 18))
        ttk.Checkbutton(options, text=self.tr("loop_label"), variable=self.loop_var).pack(side="left")
        ttk.Checkbutton(
            options,
            text=self.tr("human_label"),
            variable=self.human_var,
            command=self.on_human_toggle,
        ).pack(side="left", padx=(18, 0))

        self.status_label = ttk.Label(control_card, textvariable=self.status_var, style="Status.TLabel", wraplength=900)
        self.status_label.pack(anchor="w", pady=(8, 0))
        ttk.Label(control_card, textvariable=self.summary_var, background="#ffffff", foreground="#5b6e7e", wraplength=900).pack(anchor="w", pady=(4, 0))

        content = ttk.Frame(main, style="App.TFrame")
        content.grid(row=3, column=0, sticky="nsew", pady=(16, 0))
        content.columnconfigure(0, weight=3)
        content.columnconfigure(1, weight=2)
        content.rowconfigure(0, weight=3)
        content.rowconfigure(1, weight=2)

        table_wrap = ttk.Frame(content, style="Card.TFrame", padding=14)
        table_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        table_wrap.columnconfigure(0, weight=1)
        table_wrap.rowconfigure(2, weight=1)
        ttk.Label(table_wrap, text=self.tr("table_title"), style="Section.TLabel").pack(anchor="w")
        ttk.Label(table_wrap, text=self.tr("table_subtitle"), style="Muted.TLabel").pack(anchor="w", pady=(2, 10))

        columns = ("step", "button", "monitor", "position", "delay")
        tree_frame = ttk.Frame(table_wrap, style="Card.TFrame")
        tree_frame.pack(fill="both", expand=True)
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=10)
        self.tree.heading("step", text=self.tr("col_step"))
        self.tree.heading("button", text=self.tr("col_button"))
        self.tree.heading("monitor", text=self.tr("col_monitor"))
        self.tree.heading("position", text=self.tr("col_position"))
        self.tree.heading("delay", text=self.tr("col_delay"))
        self.tree.column("step", width=70, anchor="center")
        self.tree.column("button", width=110, anchor="center")
        self.tree.column("monitor", width=165, anchor="center")
        self.tree.column("position", width=210, anchor="center")
        self.tree.column("delay", width=100, anchor="center")
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)

        editor = ttk.Frame(content, style="Card.TFrame", padding=14)
        editor.grid(row=0, column=1, sticky="nsew")
        editor.columnconfigure(0, weight=1)
        ttk.Label(editor, text=self.tr("editor_title"), style="Section.TLabel").pack(anchor="w")
        ttk.Label(editor, text=self.tr("editor_subtitle"), style="Muted.TLabel", wraplength=280).pack(anchor="w", pady=(4, 14))
        self.selection_label = ttk.Label(editor, text=self.tr("selection_empty"), background="#ffffff", foreground="#19384b", font=("Segoe UI Semibold", 10))
        self.selection_label.pack(anchor="w")

        form = ttk.Frame(editor, style="Card.TFrame")
        form.pack(fill="x", pady=(16, 0))
        ttk.Label(form, text=self.tr("delay_label"), background="#ffffff").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.selected_delay_var, width=14).grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Button(editor, text=self.tr("btn_update_delay"), command=self.update_selected_delay, style="Secondary.TButton").pack(anchor="w", pady=(12, 8))
        ttk.Button(editor, text=self.tr("btn_delete_action"), command=self.delete_selected_action, style="Danger.TButton").pack(anchor="w")

        info_panel = ttk.Frame(content, style="Card.TFrame", padding=14)
        info_panel.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(14, 0))
        info_panel.columnconfigure(0, weight=1)

        tips = ttk.LabelFrame(info_panel, text=self.tr("tips_title"), padding=10)
        tips.pack(fill="x", pady=(0, 16))
        ttk.Label(tips, text=self.tr("tips_text"), background="#ffffff", justify="left").pack(anchor="w")

        support_card = ttk.LabelFrame(info_panel, text=self.tr("support_title"), padding=10)
        support_card.pack(fill="x")
        ttk.Label(
            support_card,
            text=self.tr("free_note"),
            background="#ffffff",
            justify="left",
            wraplength=420,
        ).pack(anchor="w")
        support_actions = ttk.Frame(support_card, style="Card.TFrame")
        support_actions.pack(anchor="w", pady=(10, 0))
        ttk.Button(
            support_actions,
            text=self.tr("btn_repo"),
            command=lambda: self.open_link(REPOSITORY_URL),
            style="Secondary.TButton",
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            support_actions,
            text=self.tr("btn_patreon"),
            command=lambda: self.open_link(PATREON_URL),
            style="Secondary.TButton",
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            support_actions,
            text=self.tr("btn_support"),
            command=lambda: self.open_link(BUY_ME_A_COFFEE_URL),
            style="Secondary.TButton",
        ).pack(side="left")

        footer = ttk.Frame(main, style="Soft.TFrame", padding=10)
        footer.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(footer, text=self.tr("footer_note"), background="#f3f7fb", foreground="#5b6e7e").pack(anchor="w")

        self.apply_mode_style()
        self.refresh_summary()
        self.refresh_tree()

    def build_stat_card(self, parent: ttk.Frame, title: str, value: str, column: int) -> ttk.Label:
        card = ttk.Frame(parent, style="Soft.TFrame", padding=12)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 10))
        parent.columnconfigure(column, weight=1)
        ttk.Label(card, text=title, style="StatLabel.TLabel").pack(anchor="w")
        value_label = ttk.Label(card, text=value, style="StatValue.TLabel", wraplength=220)
        value_label.pack(anchor="w", pady=(2, 0))
        return value_label

    def set_record_status_card(self, text: str) -> None:
        if self.record_status_value_label is not None:
            self.record_status_value_label.configure(text=text)

    def set_human_status_card(self) -> None:
        if self.human_status_value_label is not None:
            self.human_status_value_label.configure(
                text=self.tr("stat_human_on") if self.human_var.get() else self.tr("stat_human_off")
            )

    def set_input_status_card(self, text: str) -> None:
        self.last_input_var.set(text)
        if self.input_status_value_label is not None:
            self.input_status_value_label.configure(text=text)

    def on_human_toggle(self) -> None:
        self.set_human_status_card()

    def handle_raw_mouse_input(self, raw_button: str) -> None:
        self.safe_ui(
            self.set_input_status_card,
            self.tr(
                "stat_input_detected",
                button=format_mouse_button_label(raw_button, self.tr),
                raw=raw_button,
            ),
        )

    def on_window_key_press(self, event) -> None:
        key_name = (event.keysym or event.char or "").strip()
        if not key_name:
            return
        self.recorder.record_key_event(key_name)

    def on_window_key_release(self, event) -> None:
        key_name = (event.keysym or event.char or "").strip()
        if not key_name:
            return
        self.recorder.release_key_event(key_name)

    def open_link(self, url: str) -> None:
        if not url:
            self.set_status(self.tr("link_missing"), error=True)
            return
        webbrowser.open(url)

    def change_language(self, _event=None) -> None:
        new_language = LANGUAGE_OPTIONS.get(self.language_var.get(), "en")
        if new_language == self.language:
            return
        self.language = new_language
        self.player.primary_suffix = self.tr("monitor_primary")
        self.recorder.primary_suffix = self.tr("monitor_primary")
        self.recorder.monitor_unknown_label = self.tr("monitor_unknown")
        self.status_var.set(self.tr("status_ready"))
        self.last_input_var.set(self.tr("stat_input_idle"))
        self.build_ui()

    def start_hotkeys(self) -> None:
        self.hotkey_listener = keyboard.GlobalHotKeys(
            {
                hotkey: (lambda action_name=action_name: self.safe_ui(self.run_action, action_name))
                for hotkey, action_name in HOTKEY_BINDINGS.items()
            }
        )
        self.hotkey_listener.start()

    def run_action(self, action_name: str) -> None:
        action = getattr(self, action_name, None)
        if action is None:
            self.set_status(self.tr("status_ready"), error=True)
            return
        action()

    def build_action_buttons(self, parent: ttk.Frame) -> None:
        for spec in (*PRIMARY_ACTION_SPECS, *FILE_ACTION_SPECS):
            ttk.Button(
                parent,
                text=self.tr(spec.label_key),
                command=lambda action_name=spec.action_name: self.run_action(action_name),
                style=spec.style,
            ).pack(**self.action_pack_kwargs(spec))

    def action_pack_kwargs(self, spec: UIActionSpec) -> dict[str, object]:
        pack_kwargs: dict[str, object] = {"side": spec.side}
        if spec.padx is not None:
            pack_kwargs["padx"] = spec.padx
        return pack_kwargs

    def safe_ui(self, callback, *args) -> None:
        self.root.after(0, lambda: callback(*args))

    def process_refresh_queue(self) -> None:
        refreshed = self.drain_refresh_queue()
        if refreshed:
            self.refresh_tree()
        self.root.after(120, self.process_refresh_queue)

    def drain_refresh_queue(self) -> bool:
        refreshed = False
        try:
            while True:
                item = self.refresh_queue.get_nowait()
                if isinstance(item, RecordedAction):
                    item.index = len(self.actions) + 1
                    self.actions.append(item)
                    refreshed = True
                else:
                    refreshed = True
        except queue.Empty:
            pass
        return refreshed

    def set_status(self, text: str, error: bool = False) -> None:
        color = "#8b1e3f" if error else "#115c4f"

        def updater() -> None:
            self.status_var.set(text)
            if self.status_label is not None:
                self.status_label.configure(foreground=color)

        self.safe_ui(updater)

    def update_window_title(self, state_key: str) -> None:
        self.root.title(f"{self.tr('app_title')} - {self.tr(state_key)}")

    def set_mode(self, mode_key: str, background: str) -> None:
        def updater() -> None:
            self.mode_var.set(self.tr(mode_key))
            if self.mode_label is not None:
                self.mode_label.configure(background=background)

            state_map = {
                "mode_ready": "window_state_ready",
                "mode_recording": "window_state_recording",
                "mode_playing": "window_state_playing",
                "mode_paused": "window_state_paused",
                "mode_error": "window_state_error",
            }
            self.update_window_title(state_map.get(mode_key, "window_state_ready"))

        self.safe_ui(updater)

    def apply_mode_style(self) -> None:
        if self.player.paused:
            self.set_mode("mode_paused", "#7a5c1b")
        elif self.playing:
            self.set_mode("mode_playing", "#1d6e43")
        elif self.recording:
            self.set_mode("mode_recording", "#8b6b1f")
        else:
            self.set_mode("mode_ready", "#254e68")

    def set_ready_state(
        self,
        *,
        status_text: str | None = None,
        record_status_text: str | None = None,
        error: bool = False,
    ) -> None:
        self.set_mode("mode_ready", "#254e68")
        if record_status_text is not None:
            self.set_record_status_card(record_status_text)
        if status_text is not None:
            self.set_status(status_text, error=error)

    def set_recording_state(self, status_text: str, record_status_text: str) -> None:
        self.set_mode("mode_recording", "#8b6b1f")
        self.set_record_status_card(record_status_text)
        self.set_status(status_text)

    def set_playing_state(self, status_text: str, record_status_text: str) -> None:
        self.set_mode("mode_playing", "#1d6e43")
        self.set_record_status_card(record_status_text)
        self.set_status(status_text)

    def set_paused_state(self, status_text: str, record_status_text: str) -> None:
        self.set_mode("mode_paused", "#7a5c1b")
        self.set_record_status_card(record_status_text)
        self.set_status(status_text)

    def set_error_state(self, status_text: str, error_message: str) -> None:
        self.set_mode("mode_error", "#8b2740")
        self.last_playback_error = error_message
        self.set_status(status_text, error=True)

    def get_screen_size(self) -> tuple[int, int]:
        return detect_screen_size()

    def get_virtual_bounds(self) -> tuple[int, int, int, int]:
        return detect_virtual_bounds()

    def get_monitors(self) -> list[MonitorInfo]:
        return detect_monitors(primary_suffix=self.tr("monitor_primary"))

    def get_monitor_for_point(self, x: int, y: int) -> MonitorInfo | None:
        return detect_monitor_for_point(x, y, primary_suffix=self.tr("monitor_primary"))

    def monitor_summary_text(self) -> str:
        monitors = self.get_monitors()
        return self.tr("monitor_all", count=len(monitors)) if monitors else self.tr("monitor_unknown")

    def refresh_summary(self) -> None:
        if self.monitor_value_label is not None:
            self.monitor_value_label.configure(text=self.monitor_summary_text())

        if not self.actions:
            self.summary_var.set(self.tr("summary_empty"))
            return

        total_delay = sum(action.delay for action in self.actions)
        width, height = self.record_screen_size
        monitors_used = ", ".join(dict.fromkeys(action.monitor_label for action in self.actions))
        self.summary_var.set(
            self.tr(
                "summary_with_actions",
                count=len(self.actions),
                width=width,
                height=height,
                delay=total_delay,
                monitors=monitors_used,
            )
        )

    def refresh_tree(self) -> None:
        if self.tree is None:
            return
        for item in self.tree.get_children():
            self.tree.delete(item)
        for action in self.actions:
            self.tree.insert(
                "",
                "end",
                values=(
                    action.index,
                    format_action_label(action, self.tr),
                    action.monitor_label,
                    self.format_action_position(action),
                    f"{action.delay:.2f}",
                ),
            )
        self.refresh_summary()

    def queue_tree_refresh(self) -> None:
        self.refresh_queue.put("refresh")

    def show_error_dialog(self, title: str, message: str) -> None:
        self.safe_ui(messagebox.showerror, title, message)

    def ask_save_recording_path(self) -> str:
        return filedialog.asksaveasfilename(
            title=self.tr("save_title"),
            defaultextension=".cfm.json",
            filetypes=[(self.tr("file_type_name"), "*.cfm.json"), ("JSON", "*.json")],
        )

    def ask_load_recording_path(self) -> str:
        return filedialog.askopenfilename(
            title=self.tr("load_title"),
            filetypes=[(self.tr("file_type_name"), "*.cfm.json"), ("JSON", "*.json")],
        )

    def clear_selection(self) -> None:
        if self.selection_label is not None:
            self.selection_label.config(text=self.tr("selection_empty"))
        self.selected_delay_var.set("")

    def reindex_actions(self) -> None:
        for action_index, action in enumerate(self.actions, start=1):
            action.index = action_index

    def get_selected_action_index(self) -> int | None:
        if self.tree is None:
            return None
        selected = self.tree.selection()
        if not selected:
            return None
        values = self.tree.item(selected[0], "values")
        return int(values[0]) - 1

    def apply_loaded_actions(
        self,
        loaded_actions: list[RecordedAction],
        *,
        record_screen_size: tuple[int, int] | None = None,
    ) -> None:
        self.actions = list(loaded_actions)
        self.reindex_actions()
        if record_screen_size is not None:
            self.record_screen_size = record_screen_size
        self.refresh_tree()

    def clear_actions(self) -> None:
        if self.recording:
            self.set_status(self.tr("clear_blocked"), error=True)
            return
        if self.playing:
            self.stop_playback()
        self.actions.clear()
        self.refresh_tree()
        self.clear_selection()
        self.set_ready_state(
            status_text=self.tr("cleared"),
            record_status_text=self.tr("stat_record_cleared"),
        )

    def start_recording(self) -> None:
        if self.recording:
            self.set_status(self.tr("recording_already"), error=True)
            return
        if self.playing:
            self.stop_playback()
        self.actions.clear()
        self.refresh_tree()
        self.recording = True
        self.record_screen_size = self.get_screen_size()
        self.clear_selection()
        self.recorder.primary_suffix = self.tr("monitor_primary")
        self.recorder.monitor_unknown_label = self.tr("monitor_unknown")
        self.recorder.start()
        self.set_recording_state(
            self.tr("record_started"),
            self.tr("stat_record_recording"),
        )

    def stop_recording(self) -> None:
        if not self.recording:
            self.set_status(self.tr("record_stop_missing"), error=True)
            return
        self.recording = False
        self.recorder.stop()
        self.drain_refresh_queue()
        self.refresh_tree()
        self.set_ready_state(
            status_text=self.tr("record_done", count=len(self.actions)) if self.actions else self.tr("record_none"),
            record_status_text=self.tr("stat_record_recorded") if self.actions else self.tr("stat_record_value"),
            error=not self.actions,
        )

    def handle_recorded_action(self, action: RecordedAction) -> None:
        predicted_index = len(self.actions) + self.refresh_queue.qsize() + 1
        self.refresh_queue.put(action)
        self.set_status(
            self.tr(
                "recorded_action",
                index=predicted_index,
                button=format_action_label(action, self.tr),
                x=action.recorded_x,
                y=action.recorded_y,
                delay=action.delay,
            )
        )

    def format_action_position(self, action: RecordedAction) -> str:
        if action.action_type == "key_press":
            return self.tr("position_not_applicable")
        return f"{action.recorded_x}, {action.recorded_y}"

    def on_tree_select(self, _event=None) -> None:
        if self.tree is None:
            return
        selected = self.tree.selection()
        if not selected:
            self.clear_selection()
            return
        values = self.tree.item(selected[0], "values")
        index = int(values[0]) - 1
        action = self.actions[index]
        if self.selection_label is not None:
            self.selection_label.config(text=build_selection_text(action, self.tr))
        self.selected_delay_var.set(f"{action.delay:.2f}")

    def update_selected_delay(self) -> None:
        selected_index = self.get_selected_action_index()
        if selected_index is None:
            self.set_status(self.tr("select_first_update"), error=True)
            return
        try:
            delay = parse_delay_input(self.selected_delay_var.get())
        except ValueError:
            self.set_status(self.tr("delay_invalid"), error=True)
            return
        update_action_delay(self.actions, selected_index, delay)
        self.refresh_tree()
        self.set_status(self.tr("delay_updated", index=selected_index + 1))

    def delete_selected_action(self) -> None:
        selected_index = self.get_selected_action_index()
        if selected_index is None:
            self.set_status(self.tr("select_first_delete"), error=True)
            return
        delete_action(self.actions, selected_index)
        self.reindex_actions()
        self.refresh_tree()
        self.clear_selection()
        self.set_status(self.tr("action_deleted"))

    def save_actions_to_file(self) -> None:
        if not self.actions:
            self.set_status(self.tr("no_recording_error"), error=True)
            return
        path = self.ask_save_recording_path()
        if not path:
            return
        try:
            save_actions(
                path,
                self.actions,
                language=self.language,
                record_screen_size=self.record_screen_size,
            )
        except OSError as exc:
            self.set_status(str(exc), error=True)
            self.show_error_dialog(self.tr("save_title"), str(exc))
            return
        self.set_status(self.tr("save_success"))

    def load_actions_from_file(self) -> None:
        path = self.ask_load_recording_path()
        if not path:
            return
        try:
            loaded_actions, parsed_screen_size = load_actions(path)
        except LOAD_EXCEPTIONS as exc:
            self.set_status(self.tr("load_invalid"), error=True)
            self.show_error_dialog(
                self.tr("load_title"),
                f"{self.tr('load_invalid')}\n\n{exc}",
            )
            return
        self.apply_loaded_actions(loaded_actions, record_screen_size=parsed_screen_size)
        self.set_status(self.tr("load_success", count=len(self.actions)))

    def toggle_playback(self) -> None:
        if self.playing:
            self.stop_playback()
            return
        if not self.actions:
            self.set_status(self.tr("no_recording_error"), error=True)
            self.show_error_dialog(self.tr("no_recording_title"), self.tr("no_recording_error"))
            return
        self.player.primary_suffix = self.tr("monitor_primary")
        self.last_playback_error = None
        self.playing = True
        self.player.play(
            self.actions,
            loop=self.loop_var.get(),
            human_like=self.human_var.get(),
            jitter=max(0.0, self.random_var.get()) if self.human_var.get() else 0.0,
        )
        self.set_playing_state(
            self.tr("play_started"),
            self.tr("stat_record_playing"),
        )

    def stop_playback(self) -> None:
        self.player.stop()
        self.playing = False
        self.set_ready_state(
            status_text=self.tr("play_stopped"),
            record_status_text=self.tr("stat_record_stopped"),
        )

    def toggle_pause_playback(self) -> None:
        if not self.playing:
            self.set_status(self.tr("play_pause_missing"), error=True)
            return
        if self.player.paused:
            if not self.player.resume():
                self.set_status(self.tr("play_pause_missing"), error=True)
                return
            self.set_playing_state(
                self.tr("play_resumed"),
                self.tr("stat_record_playing"),
            )
            return
        if not self.player.pause():
            self.set_status(self.tr("play_pause_missing"), error=True)
            return
        self.set_paused_state(
            self.tr("play_paused"),
            self.tr("stat_record_paused"),
        )

    def handle_player_status(self, action: RecordedAction, x: int, y: int) -> None:
        self.set_status(self.tr("play_running", index=action.index, x=x, y=y))

    def handle_player_error(self, exc: Exception) -> None:
        def show_error() -> None:
            self.playing = False
            error_message = f"{type(exc).__name__}: {exc}"
            self.set_error_state(self.tr("play_error", error=error_message), error_message)
            self.show_error_dialog(self.tr("play_error_title"), error_message)

        self.safe_ui(show_error)

    def handle_player_finished(self, completed_normally: bool) -> None:
        def finish() -> None:
            self.playing = False
            if self.last_playback_error is not None:
                return
            self.set_ready_state()
            if completed_normally and self.actions:
                self.set_ready_state(
                    status_text=self.tr("play_done"),
                    record_status_text=self.tr("stat_record_recorded"),
                )

        self.safe_ui(finish)

    def on_close(self) -> None:
        self.recording = False
        self.player.stop()
        self.recorder.stop()
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    app = ClickForMeApp()
    app.run()


if __name__ == "__main__":
    main()
