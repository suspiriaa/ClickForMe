import ctypes
import json
import os
import queue
import random
import threading
import time
import tkinter as tk
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import pyautogui
from pynput import keyboard, mouse


try:
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass


MONITORINFOF_PRIMARY = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
LANGUAGE_OPTIONS = {
    "TR": "tr",
    "EN": "en",
    "DE": "de",
    "ES": "es",
    "RU": "ru",
    "FR": "fr",
    "IT": "it",
    "PT": "pt",
}
REPOSITORY_URL = "https://github.com/suspiriaa/ClickForMe"
PATREON_URL = ""
BUY_ME_A_COFFEE_URL = ""
PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_LOGO_PATH = PROJECT_ROOT / "logos" / "app-logo.png"
HEADER_LOGO_PATH = PROJECT_ROOT / "logos" / "app-logo-header.png"
HERO_BG = "#242934"
HERO_BADGE_BG = "#313847"


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", ctypes.c_ulong),
        ("szDevice", ctypes.c_wchar * 32),
    ]


@dataclass
class MonitorInfo:
    device: str
    label: str
    left: int
    top: int
    width: int
    height: int
    is_primary: bool


@dataclass
class RecordedAction:
    index: int
    recorded_x: int
    recorded_y: int
    delay: float
    monitor_device: str
    monitor_label: str
    monitor_x_ratio: float
    monitor_y_ratio: float
    virtual_x_ratio: float
    virtual_y_ratio: float


TRANSLATIONS = {
    "tr": {
        "app_title": "Click For Me",
        "window_state_ready": "Hazir",
        "window_state_recording": "Kayit",
        "window_state_playing": "Oynatma",
        "window_state_error": "Hata",
        "hero_text": "Tiklama rotani kaydet, sureleri duzenle ve tek tusla tekrar oynat. Birden fazla monitoru da ayirt eder.",
        "mode_ready": "MOD: HAZIR",
        "mode_recording": "MOD: KAYIT",
        "mode_playing": "MOD: OYNATMA",
        "mode_error": "MOD: HATA",
        "hotkey_record": "Kayit Baslat",
        "hotkey_stop": "Kaydi Bitir",
        "hotkey_play": "Oynat / Durdur",
        "hotkey_clear": "Kaydi Temizle",
        "btn_record": "Kaydi Baslat",
        "btn_stop": "Kaydi Bitir",
        "btn_play": "Oynat / Durdur",
        "btn_clear": "Kaydi Temizle",
        "btn_save": "Dosyaya Kaydet",
        "btn_load": "Dosya Yukle",
        "support_title": "Proje ve Destek",
        "status_ready": "Hazir. F6 ile kayit baslat, F7 ile kaydi bitir, F8 ile oynat veya durdur.",
        "summary_empty": "Kayitli hareket yok.",
        "stat_record": "Kayit Durumu",
        "stat_record_value": "Kisayollar aktif, sistem hazir.",
        "stat_monitors": "Monitorler",
        "stat_human": "Insansi Tik",
        "stat_human_value": "Insansi tik ayarlanabilir",
        "stat_record_recording": "Kayit acik, tiklamalar bekleniyor",
        "stat_record_recorded": "Kayit tamamlandi, hareketler hazir",
        "stat_record_playing": "Oynatma calisiyor",
        "stat_record_stopped": "Oynatma durduruldu",
        "stat_record_cleared": "Kayitli hareketler temizlendi",
        "stat_human_on": "Insansi tik aktif",
        "stat_human_off": "Insansi tik kapali",
        "random_label": "Rastgele sapma (piksel):",
        "loop_label": "Dongude surekli tekrar et",
        "human_label": "Insansi tik aktif",
        "language_label": "Dil:",
        "table_title": "Kayitli Hareketler",
        "table_subtitle": "Sirali tiklama noktalarin, monitor bilgisi ve bekleme sureleri.",
        "col_step": "Adim",
        "col_monitor": "Monitor",
        "col_position": "Kayit Konumu",
        "col_delay": "Bekleme",
        "editor_title": "Hareket Duzenleyici",
        "editor_subtitle": "Listeden bir hareket secip gecikmesini duzenleyebilirsin. Bu sure, ilgili tiklamaya gecmeden once beklenir.",
        "selection_empty": "Secili hareket: yok",
        "delay_label": "Bekleme (sn)",
        "btn_update_delay": "Sureyi Guncelle",
        "btn_delete_action": "Secili Hareketi Sil",
        "tips_title": "Kullanim Notlari",
        "tips_text": "- Kayit acikken yaptigin her sol tik kaydedilir.\n- F8 ikinci kez basildiginda oynatma aninda durur.\n- F9 kayitli hareketleri temizler.\n- Her tik hangi monitorde alindiysa o bilgi de saklanir.",
        "footer_note": "Not: Oyun yonetici olarak calisiyorsa bu araci da yonetici olarak acman gerekebilir. Click For Me'i GitHub'da ucretsiz paylasmak icin hazir hale getiriyoruz.",
        "free_note": "Click For Me ucretsiz sunulan bir projedir. Istersen gelistirmeyi desteklemek icin bagis baglantisi ekleyebilirsin.",
        "btn_repo": "GitHub Sayfasi",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "Baglanti henuz ayarlanmadi. app.py icindeki URL alanlarini doldurabilirsin.",
        "monitor_primary": "Birincil",
        "monitor_unknown": "Bilinmeyen",
        "monitor_all": "{count} monitor algilandi",
        "summary_with_actions": "{count} hareket kayitli. Kayit ekrani: {width}x{height}. Toplam bekleme: {delay:.2f} sn. Kullanilan monitorler: {monitors}.",
        "recording_already": "Kayit zaten acik. Ekranda tiklamaya devam edebilirsin.",
        "clear_blocked": "Kayit devam ederken temizleme yapilamaz.",
        "cleared": "Kayitli hareketler temizlendi.",
        "record_started": "Kayit basladi. Sol tiklarini kaydediyorum; bitirmek icin F7'ye bas.",
        "record_stop_missing": "Aktif bir kayit yok.",
        "record_done": "Kayit tamamlandi. {count} hareket hazir.",
        "record_none": "Kayit tamamlandi ama hic hareket algilanmadi.",
        "recorded_action": "Hareket {index} kaydedildi: ({x}, {y}) - {delay:.2f} sn",
        "selection_format": "Secili hareket: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Duzenlemek icin once bir hareket sec.",
        "delay_invalid": "Bekleme suresi 0 veya daha buyuk bir sayi olmali.",
        "delay_updated": "Hareket #{index} bekleme suresi guncellendi.",
        "select_first_delete": "Silmek icin once bir hareket sec.",
        "action_deleted": "Secili hareket silindi.",
        "no_recording_error": "Henuz bir hareket kaydetmediniz.",
        "no_recording_title": "Kayit Yok",
        "play_started": "Oynatma basladi. Durdurmak icin F8'e tekrar bas.",
        "play_stopped": "Oynatma durduruldu.",
        "play_running": "Oynatiliyor: hareket #{index} -> ({x}, {y})",
        "play_done": "Oynatma tamamlandi. Tekrar baslatmak icin F8 kullanabilirsin.",
        "play_error_title": "Oynatma Hatasi",
        "play_error": "Oynatma sirasinda hata olustu: {error}",
        "save_title": "Kaydi Kaydet",
        "load_title": "Kaydi Yukle",
        "save_success": "Kayit dosyaya kaydedildi.",
        "load_success": "{count} hareket dosyadan yuklendi.",
        "load_invalid": "Dosya okunamadi veya gecersiz formatta.",
        "file_type_name": "Click For Me Kayit Dosyasi",
    },
    "en": {
        "app_title": "Click For Me",
        "window_state_ready": "Ready",
        "window_state_recording": "Recording",
        "window_state_playing": "Playback",
        "window_state_error": "Error",
        "hero_text": "Record your click route, edit delays, and replay with one key. Multiple monitors are detected separately.",
        "mode_ready": "MODE: READY",
        "mode_recording": "MODE: RECORDING",
        "mode_playing": "MODE: PLAYBACK",
        "mode_error": "MODE: ERROR",
        "hotkey_record": "Start Recording",
        "hotkey_stop": "Stop Recording",
        "hotkey_play": "Play / Stop",
        "hotkey_clear": "Clear Recording",
        "btn_record": "Start Recording",
        "btn_stop": "Stop Recording",
        "btn_play": "Play / Stop",
        "btn_clear": "Clear Recording",
        "btn_save": "Save to File",
        "btn_load": "Load File",
        "support_title": "Project and Support",
        "status_ready": "Ready. Press F6 to record, F7 to stop recording, and F8 to play or stop.",
        "summary_empty": "No recorded actions yet.",
        "stat_record": "Recording Status",
        "stat_record_value": "Hotkeys are active and ready.",
        "stat_monitors": "Monitors",
        "stat_human": "Human-like Clicks",
        "stat_human_value": "Human-like clicks configurable",
        "stat_record_recording": "Recording is active, waiting for clicks",
        "stat_record_recorded": "Recording completed, actions are ready",
        "stat_record_playing": "Playback is running",
        "stat_record_stopped": "Playback stopped",
        "stat_record_cleared": "Recorded actions were cleared",
        "stat_human_on": "Human-like clicks enabled",
        "stat_human_off": "Human-like clicks disabled",
        "random_label": "Random offset (pixels):",
        "loop_label": "Repeat in a loop",
        "human_label": "Human-like clicks enabled",
        "language_label": "Language:",
        "table_title": "Recorded Actions",
        "table_subtitle": "Your ordered click points, monitor info, and wait times.",
        "col_step": "Step",
        "col_monitor": "Monitor",
        "col_position": "Recorded Position",
        "col_delay": "Delay",
        "editor_title": "Action Editor",
        "editor_subtitle": "Select an action from the list and edit its delay. This delay is applied before the selected click.",
        "selection_empty": "Selected action: none",
        "delay_label": "Delay (sec)",
        "btn_update_delay": "Update Delay",
        "btn_delete_action": "Delete Selected Action",
        "tips_title": "Usage Notes",
        "tips_text": "- Every left click is recorded while recording is active.\n- Pressing F8 again stops playback immediately.\n- F9 clears recorded actions.\n- The app also remembers which monitor each click belongs to.",
        "footer_note": "Note: If the game runs as administrator, you may need to run this tool as administrator too. We are also preparing Click For Me for a free GitHub release.",
        "free_note": "Click For Me is a free project. You can optionally add a donation link to support development.",
        "btn_repo": "GitHub Page",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "The link is not set yet. You can fill the URL constants in app.py.",
        "monitor_primary": "Primary",
        "monitor_unknown": "Unknown",
        "monitor_all": "{count} monitors detected",
        "summary_with_actions": "{count} actions recorded. Recording screen: {width}x{height}. Total wait: {delay:.2f} sec. Monitors used: {monitors}.",
        "recording_already": "Recording is already active. You can keep clicking on the screen.",
        "clear_blocked": "You cannot clear the list while recording is active.",
        "cleared": "Recorded actions were cleared.",
        "record_started": "Recording started. I am capturing your left clicks; press F7 to stop.",
        "record_stop_missing": "There is no active recording.",
        "record_done": "Recording completed. {count} actions are ready.",
        "record_none": "Recording completed but no actions were detected.",
        "recorded_action": "Action {index} recorded: ({x}, {y}) - {delay:.2f} sec",
        "selection_format": "Selected action: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Select an action before editing it.",
        "delay_invalid": "Delay must be a number greater than or equal to 0.",
        "delay_updated": "Delay updated for action #{index}.",
        "select_first_delete": "Select an action before deleting it.",
        "action_deleted": "Selected action deleted.",
        "no_recording_error": "You have not recorded any action yet.",
        "no_recording_title": "No Recording",
        "play_started": "Playback started. Press F8 again to stop.",
        "play_stopped": "Playback stopped.",
        "play_running": "Playing: action #{index} -> ({x}, {y})",
        "play_done": "Playback completed. Press F8 to start again.",
        "play_error_title": "Playback Error",
        "play_error": "An error occurred during playback: {error}",
        "save_title": "Save Recording",
        "load_title": "Load Recording",
        "save_success": "Recording saved to file.",
        "load_success": "{count} actions loaded from file.",
        "load_invalid": "The file could not be read or has an invalid format.",
        "file_type_name": "Click For Me Recording File",
    },
    "de": {},
    "es": {},
    "ru": {},
    "fr": {},
    "it": {},
    "pt": {},
}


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
        self.last_action_time = 0.0
        self.record_screen_size = self.get_screen_size()
        self.mouse_listener: mouse.Listener | None = None
        self.hotkey_listener: keyboard.GlobalHotKeys | None = None
        self.play_thread: threading.Thread | None = None
        self.play_stop_event = threading.Event()
        self.refresh_queue: queue.Queue[object] = queue.Queue()

        self.tree: ttk.Treeview | None = None
        self.status_label: ttk.Label | None = None
        self.mode_label: ttk.Label | None = None
        self.selection_label: ttk.Label | None = None
        self.monitor_value_label: ttk.Label | None = None
        self.record_status_value_label: ttk.Label | None = None
        self.human_status_value_label: ttk.Label | None = None
        self.logo_image: tk.PhotoImage | None = None
        self.header_logo_image: tk.PhotoImage | None = None

        self.playback_randomness = 2.0
        self.playback_loop = True

        self.status_var = tk.StringVar(value=self.tr("status_ready"))
        self.summary_var = tk.StringVar(value=self.tr("summary_empty"))
        self.mode_var = tk.StringVar(value=self.tr("mode_ready"))
        self.random_var = tk.DoubleVar(value=2.0)
        self.loop_var = tk.BooleanVar(value=True)
        self.human_var = tk.BooleanVar(value=True)
        self.selected_delay_var = tk.StringVar(value="")
        self.language_var = tk.StringVar(value="TR")

        self.setup_style()
        self.load_app_logo()
        self.build_ui()
        self.start_hotkeys()
        self.process_refresh_queue()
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
        for hotkey, title in (
            ("F6", self.tr("hotkey_record")),
            ("F7", self.tr("hotkey_stop")),
            ("F8", self.tr("hotkey_play")),
            ("F9", self.tr("hotkey_clear")),
        ):
            item = ttk.Frame(shortcuts, style="Soft.TFrame", padding=12)
            item.pack(side="left", padx=(0, 10))
            ttk.Label(item, text=hotkey, font=("Segoe UI Semibold", 15), background="#f3f7fb", foreground="#19384b").pack(anchor="w")
            ttk.Label(item, text=title, font=("Segoe UI", 9), background="#f3f7fb", foreground="#5b6e7e").pack(anchor="w", pady=(2, 0))

        control_card = ttk.Frame(main, style="Card.TFrame", padding=16)
        control_card.grid(row=2, column=0, sticky="ew")
        actions_bar = ttk.Frame(control_card, style="Card.TFrame")
        actions_bar.pack(fill="x")
        ttk.Button(actions_bar, text=self.tr("btn_record"), command=self.start_recording, style="Primary.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(actions_bar, text=self.tr("btn_stop"), command=self.stop_recording, style="Secondary.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(actions_bar, text=self.tr("btn_play"), command=self.toggle_playback, style="Primary.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(actions_bar, text=self.tr("btn_clear"), command=self.clear_actions, style="Danger.TButton").pack(side="left")
        ttk.Button(actions_bar, text=self.tr("btn_save"), command=self.save_actions_to_file, style="Secondary.TButton").pack(side="right", padx=(8, 0))
        ttk.Button(actions_bar, text=self.tr("btn_load"), command=self.load_actions_from_file, style="Secondary.TButton").pack(side="right")

        stats = ttk.Frame(control_card, style="Card.TFrame")
        stats.pack(fill="x", pady=(14, 10))
        self.record_status_value_label = self.build_stat_card(stats, self.tr("stat_record"), self.tr("stat_record_value"), 0)
        self.monitor_value_label = self.build_stat_card(stats, self.tr("stat_monitors"), self.monitor_summary_text(), 1)
        self.human_status_value_label = self.build_stat_card(stats, self.tr("stat_human"), self.tr("stat_human_on") if self.human_var.get() else self.tr("stat_human_off"), 2)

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

        columns = ("step", "monitor", "position", "delay")
        tree_frame = ttk.Frame(table_wrap, style="Card.TFrame")
        tree_frame.pack(fill="both", expand=True)
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=10)
        self.tree.heading("step", text=self.tr("col_step"))
        self.tree.heading("monitor", text=self.tr("col_monitor"))
        self.tree.heading("position", text=self.tr("col_position"))
        self.tree.heading("delay", text=self.tr("col_delay"))
        self.tree.column("step", width=70, anchor="center")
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

    def on_human_toggle(self) -> None:
        self.set_human_status_card()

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
        self.status_var.set(self.tr("status_ready"))
        self.build_ui()

    def start_hotkeys(self) -> None:
        self.hotkey_listener = keyboard.GlobalHotKeys(
            {
                "<f6>": lambda: self.safe_ui(self.start_recording),
                "<f7>": lambda: self.safe_ui(self.stop_recording),
                "<f8>": lambda: self.safe_ui(self.toggle_playback),
                "<f9>": lambda: self.safe_ui(self.clear_actions),
            }
        )
        self.hotkey_listener.start()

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
                "mode_error": "window_state_error",
            }
            self.update_window_title(state_map.get(mode_key, "window_state_ready"))

        self.safe_ui(updater)

    def apply_mode_style(self) -> None:
        if self.playing:
            self.set_mode("mode_playing", "#1d6e43")
        elif self.recording:
            self.set_mode("mode_recording", "#8b6b1f")
        else:
            self.set_mode("mode_ready", "#254e68")

    def get_screen_size(self) -> tuple[int, int]:
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    def get_virtual_bounds(self) -> tuple[int, int, int, int]:
        user32 = ctypes.windll.user32
        return (
            user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
        )

    def get_monitors(self) -> list[MonitorInfo]:
        monitors: list[MonitorInfo] = []
        user32 = ctypes.windll.user32
        proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_int,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.POINTER(RECT),
            ctypes.c_double,
        )

        def callback(handle, _hdc, _rect, _lparam):
            info = MONITORINFOEXW()
            info.cbSize = ctypes.sizeof(MONITORINFOEXW)
            user32.GetMonitorInfoW(handle, ctypes.byref(info))
            width = info.rcMonitor.right - info.rcMonitor.left
            height = info.rcMonitor.bottom - info.rcMonitor.top
            label = info.szDevice
            if info.dwFlags & MONITORINFOF_PRIMARY:
                label = f"{label} / {self.tr('monitor_primary')}"
            monitors.append(
                MonitorInfo(
                    info.szDevice,
                    label,
                    info.rcMonitor.left,
                    info.rcMonitor.top,
                    width,
                    height,
                    bool(info.dwFlags & MONITORINFOF_PRIMARY),
                )
            )
            return 1

        user32.EnumDisplayMonitors(0, 0, proc_type(callback), 0)
        monitors.sort(key=lambda monitor: (monitor.left, monitor.top))
        return monitors

    def get_monitor_for_point(self, x: int, y: int) -> MonitorInfo | None:
        for monitor in self.get_monitors():
            if monitor.left <= x < monitor.left + monitor.width and monitor.top <= y < monitor.top + monitor.height:
                return monitor
        return None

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
                    action.monitor_label,
                    f"{action.recorded_x}, {action.recorded_y}",
                    f"{action.delay:.2f}",
                ),
            )
        self.refresh_summary()

    def queue_tree_refresh(self) -> None:
        self.refresh_queue.put("refresh")

    def clear_actions(self) -> None:
        if self.recording:
            self.set_status(self.tr("clear_blocked"), error=True)
            return
        if self.playing:
            self.stop_playback()
        self.actions.clear()
        self.refresh_tree()
        if self.selection_label is not None:
            self.selection_label.config(text=self.tr("selection_empty"))
        self.selected_delay_var.set("")
        self.set_mode("mode_ready", "#254e68")
        self.set_record_status_card(self.tr("stat_record_cleared"))
        self.set_status(self.tr("cleared"))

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
        self.last_action_time = time.perf_counter()
        if self.selection_label is not None:
            self.selection_label.config(text=self.tr("selection_empty"))
        self.selected_delay_var.set("")
        self.mouse_listener = mouse.Listener(on_click=self.on_mouse_click)
        self.mouse_listener.start()
        self.set_mode("mode_recording", "#8b6b1f")
        self.set_record_status_card(self.tr("stat_record_recording"))
        self.set_status(self.tr("record_started"))

    def stop_recording(self) -> None:
        if not self.recording:
            self.set_status(self.tr("record_stop_missing"), error=True)
            return
        self.recording = False
        if self.mouse_listener is not None:
            self.mouse_listener.stop()
            self.mouse_listener = None
        self.drain_refresh_queue()
        self.refresh_tree()
        self.set_mode("mode_ready", "#254e68")
        self.set_record_status_card(self.tr("stat_record_recorded") if self.actions else self.tr("stat_record_value"))
        self.set_status(
            self.tr("record_done", count=len(self.actions)) if self.actions else self.tr("record_none"),
            error=not self.actions,
        )

    def on_mouse_click(self, x: int, y: int, button, pressed: bool) -> None:
        if not self.recording or not pressed or button != mouse.Button.left:
            return
        now = time.perf_counter()
        delay = max(0.05, now - self.last_action_time)
        self.last_action_time = now
        monitor = self.get_monitor_for_point(x, y)
        virtual_left, virtual_top, virtual_width, virtual_height = self.get_virtual_bounds()
        if monitor is None:
            monitor = MonitorInfo("unknown", self.tr("monitor_unknown"), virtual_left, virtual_top, max(virtual_width, 1), max(virtual_height, 1), True)
        action = RecordedAction(
            index=0,
            recorded_x=x,
            recorded_y=y,
            delay=delay,
            monitor_device=monitor.device,
            monitor_label=monitor.label,
            monitor_x_ratio=(x - monitor.left) / max(monitor.width, 1),
            monitor_y_ratio=(y - monitor.top) / max(monitor.height, 1),
            virtual_x_ratio=(x - virtual_left) / max(virtual_width, 1),
            virtual_y_ratio=(y - virtual_top) / max(virtual_height, 1),
        )
        predicted_index = len(self.actions) + 1
        self.refresh_queue.put(action)
        self.set_status(self.tr("recorded_action", index=predicted_index, x=x, y=y, delay=delay))

    def on_tree_select(self, _event=None) -> None:
        if self.tree is None:
            return
        selected = self.tree.selection()
        if not selected:
            if self.selection_label is not None:
                self.selection_label.config(text=self.tr("selection_empty"))
            self.selected_delay_var.set("")
            return
        values = self.tree.item(selected[0], "values")
        index = int(values[0]) - 1
        action = self.actions[index]
        if self.selection_label is not None:
            self.selection_label.config(
                text=self.tr(
                    "selection_format",
                    index=action.index,
                    x=action.recorded_x,
                    y=action.recorded_y,
                    monitor=action.monitor_label,
                )
            )
        self.selected_delay_var.set(f"{action.delay:.2f}")

    def update_selected_delay(self) -> None:
        if self.tree is None:
            return
        selected = self.tree.selection()
        if not selected:
            self.set_status(self.tr("select_first_update"), error=True)
            return
        try:
            delay = float(self.selected_delay_var.get().replace(",", "."))
            if delay < 0:
                raise ValueError
        except ValueError:
            self.set_status(self.tr("delay_invalid"), error=True)
            return
        values = self.tree.item(selected[0], "values")
        index = int(values[0]) - 1
        self.actions[index].delay = delay
        self.refresh_tree()
        self.set_status(self.tr("delay_updated", index=index + 1))

    def delete_selected_action(self) -> None:
        if self.tree is None:
            return
        selected = self.tree.selection()
        if not selected:
            self.set_status(self.tr("select_first_delete"), error=True)
            return
        values = self.tree.item(selected[0], "values")
        index = int(values[0]) - 1
        del self.actions[index]
        for action_index, action in enumerate(self.actions, start=1):
            action.index = action_index
        self.refresh_tree()
        if self.selection_label is not None:
            self.selection_label.config(text=self.tr("selection_empty"))
        self.selected_delay_var.set("")
        self.set_status(self.tr("action_deleted"))

    def action_to_dict(self, action: RecordedAction) -> dict:
        return {
            "index": action.index,
            "recorded_x": action.recorded_x,
            "recorded_y": action.recorded_y,
            "delay": action.delay,
            "monitor_device": action.monitor_device,
            "monitor_label": action.monitor_label,
            "monitor_x_ratio": action.monitor_x_ratio,
            "monitor_y_ratio": action.monitor_y_ratio,
            "virtual_x_ratio": action.virtual_x_ratio,
            "virtual_y_ratio": action.virtual_y_ratio,
        }

    def save_actions_to_file(self) -> None:
        if not self.actions:
            self.set_status(self.tr("no_recording_error"), error=True)
            return
        path = filedialog.asksaveasfilename(
            title=self.tr("save_title"),
            defaultextension=".cfm.json",
            filetypes=[(self.tr("file_type_name"), "*.cfm.json"), ("JSON", "*.json")],
        )
        if not path:
            return
        payload = {
            "app": "Click For Me",
            "version": 1,
            "language": self.language,
            "record_screen_size": list(self.record_screen_size),
            "actions": [self.action_to_dict(action) for action in self.actions],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        self.set_status(self.tr("save_success"))

    def load_actions_from_file(self) -> None:
        path = filedialog.askopenfilename(
            title=self.tr("load_title"),
            filetypes=[(self.tr("file_type_name"), "*.cfm.json"), ("JSON", "*.json")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            loaded_actions = []
            for item in payload["actions"]:
                loaded_actions.append(
                    RecordedAction(
                        index=0,
                        recorded_x=int(item["recorded_x"]),
                        recorded_y=int(item["recorded_y"]),
                        delay=float(item["delay"]),
                        monitor_device=str(item["monitor_device"]),
                        monitor_label=str(item["monitor_label"]),
                        monitor_x_ratio=float(item["monitor_x_ratio"]),
                        monitor_y_ratio=float(item["monitor_y_ratio"]),
                        virtual_x_ratio=float(item["virtual_x_ratio"]),
                        virtual_y_ratio=float(item["virtual_y_ratio"]),
                    )
                )
        except Exception:
            self.set_status(self.tr("load_invalid"), error=True)
            self.safe_ui(messagebox.showerror, self.tr("load_title"), self.tr("load_invalid"))
            return

        self.actions = []
        for action_index, action in enumerate(loaded_actions, start=1):
            action.index = action_index
            self.actions.append(action)
        screen_size = payload.get("record_screen_size")
        if isinstance(screen_size, list) and len(screen_size) == 2:
            self.record_screen_size = (int(screen_size[0]), int(screen_size[1]))
        self.refresh_tree()
        self.set_status(self.tr("load_success", count=len(self.actions)))

    def resolve_playback_target(self, action: RecordedAction) -> tuple[int, int]:
        for monitor in self.get_monitors():
            if monitor.device == action.monitor_device:
                return (
                    monitor.left + int(action.monitor_x_ratio * monitor.width),
                    monitor.top + int(action.monitor_y_ratio * monitor.height),
                )
        virtual_left, virtual_top, virtual_width, virtual_height = self.get_virtual_bounds()
        return (
            virtual_left + int(action.virtual_x_ratio * virtual_width),
            virtual_top + int(action.virtual_y_ratio * virtual_height),
        )

    def toggle_playback(self) -> None:
        if self.playing:
            self.stop_playback()
            return
        if not self.actions:
            self.set_status(self.tr("no_recording_error"), error=True)
            self.safe_ui(
                messagebox.showerror,
                self.tr("no_recording_title"),
                self.tr("no_recording_error"),
            )
            return
        self.playback_randomness = max(0.0, self.random_var.get()) if self.human_var.get() else 0.0
        self.playback_loop = self.loop_var.get()
        self.playing = True
        self.play_stop_event.clear()
        self.play_thread = threading.Thread(target=self.play_actions, daemon=True)
        self.play_thread.start()
        self.set_mode("mode_playing", "#1d6e43")
        self.set_record_status_card(self.tr("stat_record_playing"))
        self.set_status(self.tr("play_started"))

    def stop_playback(self) -> None:
        self.play_stop_event.set()
        self.playing = False
        self.set_mode("mode_ready", "#254e68")
        self.set_record_status_card(self.tr("stat_record_stopped"))
        self.set_status(self.tr("play_stopped"))

    def play_actions(self) -> None:
        completed_normally = False
        try:
            while not self.play_stop_event.is_set():
                for action in self.actions:
                    if self.play_stop_event.is_set():
                        break
                    self.sleep_with_cancel(action.delay)
                    if self.play_stop_event.is_set():
                        break
                    target_x, target_y = self.resolve_playback_target(action)
                    virtual_left, virtual_top, virtual_width, virtual_height = self.get_virtual_bounds()
                    human_x = self.apply_jitter(
                        target_x,
                        virtual_left,
                        virtual_left + virtual_width - 1,
                        self.playback_randomness,
                    )
                    human_y = self.apply_jitter(
                        target_y,
                        virtual_top,
                        virtual_top + virtual_height - 1,
                        self.playback_randomness,
                    )
                    move_duration = random.uniform(0.08, 0.22) if self.human_var.get() else 0
                    pyautogui.moveTo(
                        human_x,
                        human_y,
                        duration=move_duration,
                        tween=pyautogui.easeInOutQuad,
                    )
                    if self.human_var.get():
                        time.sleep(random.uniform(0.03, 0.08))
                    pyautogui.click()
                    self.set_status(self.tr("play_running", index=action.index, x=human_x, y=human_y))
                if not self.playback_loop:
                    completed_normally = not self.play_stop_event.is_set()
                    break
        except Exception as exc:
            self.set_mode("mode_error", "#8b2740")
            self.set_status(self.tr("play_error", error=exc), error=True)
            self.safe_ui(messagebox.showerror, self.tr("play_error_title"), str(exc))
        finally:
            self.playing = False
            self.play_stop_event.set()
            self.set_mode("mode_ready", "#254e68")
            if completed_normally and self.actions:
                self.set_record_status_card(self.tr("stat_record_recorded"))
                self.set_status(self.tr("play_done"))

    def sleep_with_cancel(self, seconds: float) -> None:
        end_time = time.perf_counter() + seconds
        while time.perf_counter() < end_time:
            if self.play_stop_event.is_set():
                return
            time.sleep(0.02)

    def apply_jitter(self, value: int, minimum: int, maximum: int, jitter: float) -> int:
        if jitter > 0:
            value += random.uniform(-jitter, jitter)
        return int(min(max(value, minimum), maximum))

    def on_close(self) -> None:
        self.recording = False
        self.play_stop_event.set()
        if self.mouse_listener is not None:
            self.mouse_listener.stop()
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
