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
        "window_state_ready": "Hazır",
        "window_state_recording": "Kayıt",
        "window_state_playing": "Oynatma",
        "window_state_error": "Hata",
        "hero_text": "Tıklama rotanı kaydet, süreleri düzenle ve tek tuşla tekrar oynat. Birden fazla monitörü de ayrı ayrı algılar.",
        "mode_ready": "MOD: HAZIR",
        "mode_recording": "MOD: KAYIT",
        "mode_playing": "MOD: OYNATMA",
        "mode_error": "MOD: HATA",
        "hotkey_record": "Kaydı Başlat",
        "hotkey_stop": "Kaydı Bitir",
        "hotkey_play": "Oynat / Durdur",
        "hotkey_clear": "Kaydı Temizle",
        "btn_record": "Kaydı Başlat",
        "btn_stop": "Kaydı Bitir",
        "btn_play": "Oynat / Durdur",
        "btn_clear": "Kaydı Temizle",
        "btn_save": "Dosyaya Kaydet",
        "btn_load": "Dosya Yükle",
        "support_title": "Proje ve Destek",
        "status_ready": "Hazır. F6 ile kayıt başlat, F7 ile kaydı bitir, F8 ile oynat veya durdur.",
        "summary_empty": "Kayıtlı hareket yok.",
        "stat_record": "Kayıt Durumu",
        "stat_record_value": "Kısayollar aktif, sistem hazır.",
        "stat_monitors": "Monitörler",
        "stat_human": "İnsansı Tık",
        "stat_human_value": "İnsansı tık ayarlanabilir",
        "stat_record_recording": "Kayıt açık, tıklamalar bekleniyor",
        "stat_record_recorded": "Kayıt tamamlandı, hareketler hazır",
        "stat_record_playing": "Oynatma çalışıyor",
        "stat_record_stopped": "Oynatma durduruldu",
        "stat_record_cleared": "Kayıtlı hareketler temizlendi",
        "stat_human_on": "İnsansı tık aktif",
        "stat_human_off": "İnsansı tık kapalı",
        "random_label": "Rastgele sapma (piksel):",
        "loop_label": "Döngüde sürekli tekrar et",
        "human_label": "İnsansı tık aktif",
        "language_label": "Dil:",
        "table_title": "Kayıtlı Hareketler",
        "table_subtitle": "Sıralı tıklama noktaların, monitör bilgisi ve bekleme süreleri.",
        "col_step": "Adım",
        "col_monitor": "Monitör",
        "col_position": "Kayıt Konumu",
        "col_delay": "Bekleme",
        "editor_title": "Hareket Düzenleyici",
        "editor_subtitle": "Listeden bir hareket seçip gecikmesini düzenleyebilirsin. Bu süre, ilgili tıklamaya geçmeden önce beklenir.",
        "selection_empty": "Seçili hareket: yok",
        "delay_label": "Bekleme (sn)",
        "btn_update_delay": "Süreyi Güncelle",
        "btn_delete_action": "Seçili Hareketi Sil",
        "tips_title": "Kullanım Notları",
        "tips_text": "- Kayıt açıkken yaptığın her sol tık kaydedilir.\n- F8 ikinci kez basıldığında oynatma anında durur.\n- F9 kayıtlı hareketleri temizler.\n- Her tık hangi monitörde alındıysa o bilgi de saklanır.",
        "footer_note": "Not: Oyun yönetici olarak çalışıyorsa bu aracı da yönetici olarak açman gerekebilir. Click For Me'i GitHub'da ücretsiz paylaşmak için hazır hale getiriyoruz.",
        "free_note": "Click For Me ücretsiz sunulan bir projedir. İstersen geliştirmeyi desteklemek için bağış bağlantısı ekleyebilirsin.",
        "btn_repo": "GitHub Sayfası",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "Bağlantı henüz ayarlanmadı. URL alanlarını doldurabilirsin.",
        "monitor_primary": "Birincil",
        "monitor_unknown": "Bilinmeyen",
        "monitor_all": "{count} monitör algılandı",
        "summary_with_actions": "{count} hareket kayıtlı. Kayıt ekranı: {width}x{height}. Toplam bekleme: {delay:.2f} sn. Kullanılan monitörler: {monitors}.",
        "recording_already": "Kayıt zaten açık. Ekranda tıklamaya devam edebilirsin.",
        "clear_blocked": "Kayıt devam ederken temizleme yapılamaz.",
        "cleared": "Kayıtlı hareketler temizlendi.",
        "record_started": "Kayıt başladı. Sol tıklarını kaydediyorum; bitirmek için F7'ye bas.",
        "record_stop_missing": "Aktif bir kayıt yok.",
        "record_done": "Kayıt tamamlandı. {count} hareket hazır.",
        "record_none": "Kayıt tamamlandı ama hiç hareket algılanmadı.",
        "recorded_action": "Hareket {index} kaydedildi: ({x}, {y}) - {delay:.2f} sn",
        "selection_format": "Seçili hareket: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Düzenlemek için önce bir hareket seç.",
        "delay_invalid": "Bekleme süresi 0 veya daha büyük bir sayı olmalı.",
        "delay_updated": "Hareket #{index} bekleme süresi güncellendi.",
        "select_first_delete": "Silmek için önce bir hareket seç.",
        "action_deleted": "Seçili hareket silindi.",
        "no_recording_error": "Henüz bir hareket kaydetmediniz.",
        "no_recording_title": "Kayıt Yok",
        "play_started": "Oynatma başladı. Durdurmak için F8'e tekrar bas.",
        "play_stopped": "Oynatma durduruldu.",
        "play_running": "Oynatılıyor: hareket #{index} -> ({x}, {y})",
        "play_done": "Oynatma tamamlandı. Tekrar başlatmak için F8 kullanabilirsin.",
        "play_error_title": "Oynatma Hatası",
        "play_error": "Oynatma sırasında hata oluştu: {error}",
        "save_title": "Kaydı Kaydet",
        "load_title": "Kaydı Yükle",
        "save_success": "Kayıt dosyaya kaydedildi.",
        "load_success": "{count} hareket dosyadan yüklendi.",
        "load_invalid": "Dosya okunamadı veya geçersiz formatta.",
        "file_type_name": "Click For Me Kayıt Dosyası",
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


def _with_english(overrides: dict[str, str]) -> dict[str, str]:
    return TRANSLATIONS["en"] | overrides


TRANSLATIONS["de"] = _with_english(
    {
        "window_state_ready": "Bereit",
        "window_state_recording": "Aufzeichnung",
        "window_state_playing": "Wiedergabe",
        "window_state_error": "Fehler",
        "hero_text": "Zeichne deine Klickroute auf, passe die Verzögerungen an und spiele sie mit nur einer Taste erneut ab. Mehrere Monitore werden getrennt erkannt.",
        "mode_ready": "MODUS: BEREIT",
        "mode_recording": "MODUS: AUFZEICHNUNG",
        "mode_playing": "MODUS: WIEDERGABE",
        "mode_error": "MODUS: FEHLER",
        "hotkey_record": "Aufzeichnung Starten",
        "hotkey_stop": "Aufzeichnung Stoppen",
        "hotkey_play": "Abspielen / Stoppen",
        "hotkey_clear": "Aufzeichnung Löschen",
        "btn_record": "Aufzeichnung Starten",
        "btn_stop": "Aufzeichnung Stoppen",
        "btn_play": "Abspielen / Stoppen",
        "btn_clear": "Aufzeichnung Löschen",
        "btn_save": "In Datei Speichern",
        "btn_load": "Datei Laden",
        "support_title": "Projekt und Support",
        "status_ready": "Bereit. Drücke F6 zum Aufzeichnen, F7 zum Stoppen und F8 zum Abspielen oder Stoppen.",
        "summary_empty": "Noch keine aufgezeichneten Aktionen.",
        "stat_record": "Aufzeichnungsstatus",
        "stat_record_value": "Hotkeys sind aktiv und das System ist bereit.",
        "stat_monitors": "Monitore",
        "stat_human": "Menschliche Klicks",
        "stat_human_value": "Menschliche Klicks konfigurierbar",
        "stat_record_recording": "Aufzeichnung ist aktiv, Klicks werden erwartet",
        "stat_record_recorded": "Aufzeichnung abgeschlossen, Aktionen sind bereit",
        "stat_record_playing": "Wiedergabe läuft",
        "stat_record_stopped": "Wiedergabe gestoppt",
        "stat_record_cleared": "Aufgezeichnete Aktionen wurden gelöscht",
        "stat_human_on": "Menschliche Klicks aktiviert",
        "stat_human_off": "Menschliche Klicks deaktiviert",
        "random_label": "Zufälliger Versatz (Pixel):",
        "loop_label": "In Schleife wiederholen",
        "human_label": "Menschliche Klicks aktiviert",
        "language_label": "Sprache:",
        "table_title": "Aufgezeichnete Aktionen",
        "table_subtitle": "Deine geordneten Klickpunkte, Monitorinformationen und Wartezeiten.",
        "col_step": "Schritt",
        "col_monitor": "Monitor",
        "col_position": "Aufgezeichnete Position",
        "col_delay": "Verzögerung",
        "editor_title": "Aktionseditor",
        "editor_subtitle": "Wähle eine Aktion aus der Liste und bearbeite ihre Verzögerung. Diese Verzögerung wird vor dem ausgewählten Klick angewendet.",
        "selection_empty": "Ausgewählte Aktion: keine",
        "delay_label": "Verzögerung (Sek)",
        "btn_update_delay": "Verzögerung Aktualisieren",
        "btn_delete_action": "Ausgewählte Aktion Löschen",
        "tips_title": "Nutzungshinweise",
        "tips_text": "- Jeder Linksklick wird aufgezeichnet, solange die Aufzeichnung aktiv ist.\n- Wenn du F8 erneut drückst, stoppt die Wiedergabe sofort.\n- F9 löscht die aufgezeichneten Aktionen.\n- Die App merkt sich außerdem, zu welchem Monitor jeder Klick gehört.",
        "footer_note": "Hinweis: Wenn das Spiel als Administrator läuft, musst du dieses Tool möglicherweise ebenfalls als Administrator starten. Wir bereiten Click For Me außerdem für eine kostenlose GitHub-Veröffentlichung vor.",
        "free_note": "Click For Me ist ein kostenloses Projekt. Du kannst optional einen Spendenlink hinzufügen, um die Entwicklung zu unterstützen.",
        "btn_repo": "GitHub-Seite",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "Der Link ist noch nicht gesetzt. Du kannst die URL-Konstanten ausfüllen.",
        "monitor_primary": "Primär",
        "monitor_unknown": "Unbekannt",
        "monitor_all": "{count} Monitore erkannt",
        "summary_with_actions": "{count} Aktionen aufgezeichnet. Aufnahmebildschirm: {width}x{height}. Gesamte Wartezeit: {delay:.2f} Sek. Verwendete Monitore: {monitors}.",
        "recording_already": "Die Aufzeichnung ist bereits aktiv. Du kannst weiter auf den Bildschirm klicken.",
        "clear_blocked": "Du kannst die Liste nicht leeren, während die Aufzeichnung aktiv ist.",
        "cleared": "Aufgezeichnete Aktionen wurden gelöscht.",
        "record_started": "Aufzeichnung gestartet. Ich erfasse deine Linksklicks; drücke F7 zum Stoppen.",
        "record_stop_missing": "Es gibt keine aktive Aufzeichnung.",
        "record_done": "Aufzeichnung abgeschlossen. {count} Aktionen sind bereit.",
        "record_none": "Aufzeichnung abgeschlossen, aber es wurden keine Aktionen erkannt.",
        "recorded_action": "Aktion {index} aufgezeichnet: ({x}, {y}) - {delay:.2f} Sek",
        "selection_format": "Ausgewählte Aktion: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Wähle zuerst eine Aktion zum Bearbeiten aus.",
        "delay_invalid": "Die Verzögerung muss eine Zahl größer oder gleich 0 sein.",
        "delay_updated": "Verzögerung für Aktion #{index} aktualisiert.",
        "select_first_delete": "Wähle zuerst eine Aktion zum Löschen aus.",
        "action_deleted": "Ausgewählte Aktion gelöscht.",
        "no_recording_error": "Du hast noch keine Aktion aufgezeichnet.",
        "no_recording_title": "Keine Aufzeichnung",
        "play_started": "Wiedergabe gestartet. Drücke F8 erneut zum Stoppen.",
        "play_stopped": "Wiedergabe gestoppt.",
        "play_running": "Wiedergabe: Aktion #{index} -> ({x}, {y})",
        "play_done": "Wiedergabe abgeschlossen. Drücke F8, um erneut zu starten.",
        "play_error_title": "Wiedergabefehler",
        "play_error": "Während der Wiedergabe ist ein Fehler aufgetreten: {error}",
        "save_title": "Aufzeichnung Speichern",
        "load_title": "Aufzeichnung Laden",
        "save_success": "Aufzeichnung in Datei gespeichert.",
        "load_success": "{count} Aktionen aus Datei geladen.",
        "load_invalid": "Die Datei konnte nicht gelesen werden oder hat ein ungültiges Format.",
        "file_type_name": "Click For Me Aufzeichnungsdatei",
    }
)
TRANSLATIONS["es"] = _with_english(
    {
        "window_state_ready": "Listo",
        "window_state_recording": "Grabación",
        "window_state_playing": "Reproducción",
        "window_state_error": "Error",
        "hero_text": "Graba tu ruta de clics, ajusta los retrasos y vuelve a reproducirla con una sola tecla. Los monitores múltiples se detectan por separado.",
        "mode_ready": "MODO: LISTO",
        "mode_recording": "MODO: GRABACIÓN",
        "mode_playing": "MODO: REPRODUCCIÓN",
        "mode_error": "MODO: ERROR",
        "hotkey_record": "Iniciar Grabación",
        "hotkey_stop": "Detener Grabación",
        "hotkey_play": "Reproducir / Detener",
        "hotkey_clear": "Limpiar Grabación",
        "btn_record": "Iniciar Grabación",
        "btn_stop": "Detener Grabación",
        "btn_play": "Reproducir / Detener",
        "btn_clear": "Limpiar Grabación",
        "btn_save": "Guardar en Archivo",
        "btn_load": "Cargar Archivo",
        "support_title": "Proyecto y Soporte",
        "status_ready": "Listo. Pulsa F6 para grabar, F7 para detener y F8 para reproducir o detener.",
        "summary_empty": "Todavía no hay acciones grabadas.",
        "stat_record": "Estado de Grabación",
        "stat_record_value": "Los atajos están activos y listos.",
        "stat_monitors": "Monitores",
        "stat_human": "Clics Humanos",
        "stat_human_value": "Clics humanos configurables",
        "stat_record_recording": "La grabación está activa, esperando clics",
        "stat_record_recorded": "Grabación completada, las acciones están listas",
        "stat_record_playing": "La reproducción está en curso",
        "stat_record_stopped": "Reproducción detenida",
        "stat_record_cleared": "Las acciones grabadas se borraron",
        "stat_human_on": "Clics humanos activados",
        "stat_human_off": "Clics humanos desactivados",
        "random_label": "Desviación aleatoria (píxeles):",
        "loop_label": "Repetir en bucle",
        "human_label": "Clics humanos activados",
        "language_label": "Idioma:",
        "table_title": "Acciones Grabadas",
        "table_subtitle": "Tus puntos de clic ordenados, información del monitor y tiempos de espera.",
        "col_step": "Paso",
        "col_monitor": "Monitor",
        "col_position": "Posición Grabada",
        "col_delay": "Retraso",
        "editor_title": "Editor de Acciones",
        "editor_subtitle": "Selecciona una acción de la lista y edita su retraso. Este retraso se aplica antes del clic seleccionado.",
        "selection_empty": "Acción seleccionada: ninguna",
        "delay_label": "Retraso (seg)",
        "btn_update_delay": "Actualizar Retraso",
        "btn_delete_action": "Eliminar Acción Seleccionada",
        "tips_title": "Notas de Uso",
        "tips_text": "- Cada clic izquierdo se registra mientras la grabación está activa.\n- Al pulsar F8 de nuevo, la reproducción se detiene de inmediato.\n- F9 limpia las acciones grabadas.\n- La app también recuerda a qué monitor pertenece cada clic.",
        "footer_note": "Nota: Si el juego se ejecuta como administrador, puede que necesites ejecutar esta herramienta también como administrador. También estamos preparando Click For Me para una publicación gratuita en GitHub.",
        "free_note": "Click For Me es un proyecto gratuito. Puedes agregar opcionalmente un enlace de donación para apoyar el desarrollo.",
        "btn_repo": "Página de GitHub",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "El enlace aún no está configurado. Puedes completar las constantes de URL.",
        "monitor_primary": "Principal",
        "monitor_unknown": "Desconocido",
        "monitor_all": "{count} monitores detectados",
        "summary_with_actions": "{count} acciones grabadas. Pantalla de grabación: {width}x{height}. Espera total: {delay:.2f} seg. Monitores usados: {monitors}.",
        "recording_already": "La grabación ya está activa. Puedes seguir haciendo clic en la pantalla.",
        "clear_blocked": "No puedes limpiar la lista mientras la grabación está activa.",
        "cleared": "Las acciones grabadas se borraron.",
        "record_started": "Grabación iniciada. Estoy capturando tus clics izquierdos; pulsa F7 para detener.",
        "record_stop_missing": "No hay una grabación activa.",
        "record_done": "Grabación completada. {count} acciones listas.",
        "record_none": "La grabación terminó, pero no se detectaron acciones.",
        "recorded_action": "Acción {index} grabada: ({x}, {y}) - {delay:.2f} seg",
        "selection_format": "Acción seleccionada: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Selecciona primero una acción para editarla.",
        "delay_invalid": "El retraso debe ser un número mayor o igual a 0.",
        "delay_updated": "Retraso actualizado para la acción #{index}.",
        "select_first_delete": "Selecciona primero una acción para eliminarla.",
        "action_deleted": "La acción seleccionada fue eliminada.",
        "no_recording_error": "Todavía no has grabado ninguna acción.",
        "no_recording_title": "Sin Grabación",
        "play_started": "Reproducción iniciada. Pulsa F8 otra vez para detener.",
        "play_stopped": "Reproducción detenida.",
        "play_running": "Reproduciendo: acción #{index} -> ({x}, {y})",
        "play_done": "Reproducción completada. Pulsa F8 para iniciar de nuevo.",
        "play_error_title": "Error de Reproducción",
        "play_error": "Se produjo un error durante la reproducción: {error}",
        "save_title": "Guardar Grabación",
        "load_title": "Cargar Grabación",
        "save_success": "Grabación guardada en el archivo.",
        "load_success": "{count} acciones cargadas desde el archivo.",
        "load_invalid": "No se pudo leer el archivo o tiene un formato no válido.",
        "file_type_name": "Archivo de Grabación de Click For Me",
    }
)
TRANSLATIONS["ru"] = _with_english(
    {
        "window_state_ready": "Готово",
        "window_state_recording": "Запись",
        "window_state_playing": "Воспроизведение",
        "window_state_error": "Ошибка",
        "hero_text": "Записывайте маршрут кликов, редактируйте задержки и воспроизводите его одной клавишей. Несколько мониторов определяются отдельно.",
        "mode_ready": "РЕЖИМ: ГОТОВО",
        "mode_recording": "РЕЖИМ: ЗАПИСЬ",
        "mode_playing": "РЕЖИМ: ВОСПРОИЗВЕДЕНИЕ",
        "mode_error": "РЕЖИМ: ОШИБКА",
        "hotkey_record": "Начать Запись",
        "hotkey_stop": "Остановить Запись",
        "hotkey_play": "Воспроизв. / Стоп",
        "hotkey_clear": "Очистить Запись",
        "btn_record": "Начать Запись",
        "btn_stop": "Остановить Запись",
        "btn_play": "Воспроизв. / Стоп",
        "btn_clear": "Очистить Запись",
        "btn_save": "Сохранить в Файл",
        "btn_load": "Загрузить Файл",
        "support_title": "Проект и Поддержка",
        "status_ready": "Готово. Нажмите F6 для записи, F7 для остановки, а F8 для воспроизведения или остановки.",
        "summary_empty": "Записанных действий пока нет.",
        "stat_record": "Статус Записи",
        "stat_record_value": "Горячие клавиши активны, система готова.",
        "stat_monitors": "Мониторы",
        "stat_human": "Человеческие Клики",
        "stat_human_value": "Человеческие клики можно настроить",
        "stat_record_recording": "Запись активна, ожидаются клики",
        "stat_record_recorded": "Запись завершена, действия готовы",
        "stat_record_playing": "Воспроизведение выполняется",
        "stat_record_stopped": "Воспроизведение остановлено",
        "stat_record_cleared": "Записанные действия очищены",
        "stat_human_on": "Человеческие клики включены",
        "stat_human_off": "Человеческие клики выключены",
        "random_label": "Случайное смещение (пиксели):",
        "loop_label": "Повторять по кругу",
        "human_label": "Человеческие клики включены",
        "language_label": "Язык:",
        "table_title": "Записанные Действия",
        "table_subtitle": "Ваши упорядоченные точки кликов, информация о мониторе и задержки.",
        "col_step": "Шаг",
        "col_monitor": "Монитор",
        "col_position": "Записанная Позиция",
        "col_delay": "Задержка",
        "editor_title": "Редактор Действий",
        "editor_subtitle": "Выберите действие из списка и измените его задержку. Эта задержка применяется перед выбранным кликом.",
        "selection_empty": "Выбранное действие: нет",
        "delay_label": "Задержка (сек)",
        "btn_update_delay": "Обновить Задержку",
        "btn_delete_action": "Удалить Выбранное Действие",
        "tips_title": "Примечания",
        "tips_text": "- Каждый щелчок левой кнопкой записывается, пока запись активна.\n- Повторное нажатие F8 немедленно останавливает воспроизведение.\n- F9 очищает записанные действия.\n- Приложение также запоминает, к какому монитору относится каждый клик.",
        "footer_note": "Примечание: если игра запущена от имени администратора, возможно, вам тоже придется запустить этот инструмент от имени администратора. Мы также готовим Click For Me к бесплатному релизу на GitHub.",
        "free_note": "Click For Me — бесплатный проект. При желании вы можете добавить ссылку на пожертвование для поддержки разработки.",
        "btn_repo": "Страница GitHub",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "Ссылка еще не настроена. Вы можете заполнить URL-константы.",
        "monitor_primary": "Основной",
        "monitor_unknown": "Неизвестно",
        "monitor_all": "Обнаружено мониторов: {count}",
        "summary_with_actions": "Записано действий: {count}. Экран записи: {width}x{height}. Общее ожидание: {delay:.2f} сек. Использованные мониторы: {monitors}.",
        "recording_already": "Запись уже активна. Вы можете продолжать кликать по экрану.",
        "clear_blocked": "Нельзя очистить список, пока запись активна.",
        "cleared": "Записанные действия очищены.",
        "record_started": "Запись начата. Я сохраняю ваши левые клики; нажмите F7 для остановки.",
        "record_stop_missing": "Активной записи нет.",
        "record_done": "Запись завершена. Готово действий: {count}.",
        "record_none": "Запись завершена, но действия не обнаружены.",
        "recorded_action": "Действие {index} записано: ({x}, {y}) - {delay:.2f} сек",
        "selection_format": "Выбранное действие: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Сначала выберите действие для редактирования.",
        "delay_invalid": "Задержка должна быть числом больше или равным 0.",
        "delay_updated": "Задержка для действия #{index} обновлена.",
        "select_first_delete": "Сначала выберите действие для удаления.",
        "action_deleted": "Выбранное действие удалено.",
        "no_recording_error": "Вы еще не записали ни одного действия.",
        "no_recording_title": "Нет Записи",
        "play_started": "Воспроизведение начато. Нажмите F8 еще раз, чтобы остановить.",
        "play_stopped": "Воспроизведение остановлено.",
        "play_running": "Воспроизведение: действие #{index} -> ({x}, {y})",
        "play_done": "Воспроизведение завершено. Нажмите F8, чтобы начать снова.",
        "play_error_title": "Ошибка Воспроизведения",
        "play_error": "Во время воспроизведения произошла ошибка: {error}",
        "save_title": "Сохранить Запись",
        "load_title": "Загрузить Запись",
        "save_success": "Запись сохранена в файл.",
        "load_success": "Из файла загружено действий: {count}.",
        "load_invalid": "Файл не удалось прочитать или его формат неверен.",
        "file_type_name": "Файл Записи Click For Me",
    }
)
TRANSLATIONS["fr"] = _with_english(
    {
        "window_state_ready": "Prêt",
        "window_state_recording": "Enregistrement",
        "window_state_playing": "Lecture",
        "window_state_error": "Erreur",
        "hero_text": "Enregistrez votre parcours de clics, modifiez les délais et relancez-le avec une seule touche. Les moniteurs multiples sont détectés séparément.",
        "mode_ready": "MODE : PRÊT",
        "mode_recording": "MODE : ENREGISTREMENT",
        "mode_playing": "MODE : LECTURE",
        "mode_error": "MODE : ERREUR",
        "hotkey_record": "Démarrer l'Enregistrement",
        "hotkey_stop": "Arrêter l'Enregistrement",
        "hotkey_play": "Lire / Arrêter",
        "hotkey_clear": "Effacer l'Enregistrement",
        "btn_record": "Démarrer l'Enregistrement",
        "btn_stop": "Arrêter l'Enregistrement",
        "btn_play": "Lire / Arrêter",
        "btn_clear": "Effacer l'Enregistrement",
        "btn_save": "Enregistrer le Fichier",
        "btn_load": "Charger un Fichier",
        "support_title": "Projet et Support",
        "status_ready": "Prêt. Appuyez sur F6 pour enregistrer, F7 pour arrêter et F8 pour lire ou arrêter.",
        "summary_empty": "Aucune action enregistrée pour le moment.",
        "stat_record": "État de l'Enregistrement",
        "stat_record_value": "Les raccourcis sont actifs et le système est prêt.",
        "stat_monitors": "Moniteurs",
        "stat_human": "Clics Humains",
        "stat_human_value": "Clics humains configurables",
        "stat_record_recording": "L'enregistrement est actif, en attente de clics",
        "stat_record_recorded": "Enregistrement terminé, les actions sont prêtes",
        "stat_record_playing": "La lecture est en cours",
        "stat_record_stopped": "Lecture arrêtée",
        "stat_record_cleared": "Les actions enregistrées ont été effacées",
        "stat_human_on": "Clics humains activés",
        "stat_human_off": "Clics humains désactivés",
        "random_label": "Décalage aléatoire (pixels) :",
        "loop_label": "Répéter en boucle",
        "human_label": "Clics humains activés",
        "language_label": "Langue :",
        "table_title": "Actions Enregistrées",
        "table_subtitle": "Vos points de clic triés, les informations du moniteur et les temps d'attente.",
        "col_step": "Étape",
        "col_monitor": "Moniteur",
        "col_position": "Position Enregistrée",
        "col_delay": "Délai",
        "editor_title": "Éditeur d'Actions",
        "editor_subtitle": "Sélectionnez une action dans la liste et modifiez son délai. Ce délai s'applique avant le clic sélectionné.",
        "selection_empty": "Action sélectionnée : aucune",
        "delay_label": "Délai (sec)",
        "btn_update_delay": "Mettre à Jour le Délai",
        "btn_delete_action": "Supprimer l'Action Sélectionnée",
        "tips_title": "Notes d'Utilisation",
        "tips_text": "- Chaque clic gauche est enregistré pendant l'enregistrement.\n- Appuyer à nouveau sur F8 arrête immédiatement la lecture.\n- F9 efface les actions enregistrées.\n- L'application mémorise aussi à quel moniteur appartient chaque clic.",
        "footer_note": "Remarque : si le jeu s'exécute en tant qu'administrateur, vous devrez peut-être lancer cet outil également en tant qu'administrateur. Nous préparons aussi Click For Me pour une publication gratuite sur GitHub.",
        "free_note": "Click For Me est un projet gratuit. Vous pouvez ajouter en option un lien de don pour soutenir le développement.",
        "btn_repo": "Page GitHub",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "Le lien n'est pas encore configuré. Vous pouvez renseigner les constantes d'URL.",
        "monitor_primary": "Principal",
        "monitor_unknown": "Inconnu",
        "monitor_all": "{count} moniteurs détectés",
        "summary_with_actions": "{count} actions enregistrées. Écran d'enregistrement : {width}x{height}. Attente totale : {delay:.2f} sec. Moniteurs utilisés : {monitors}.",
        "recording_already": "L'enregistrement est déjà actif. Vous pouvez continuer à cliquer sur l'écran.",
        "clear_blocked": "Vous ne pouvez pas vider la liste pendant l'enregistrement.",
        "cleared": "Les actions enregistrées ont été effacées.",
        "record_started": "Enregistrement démarré. Je capture vos clics gauches ; appuyez sur F7 pour arrêter.",
        "record_stop_missing": "Aucun enregistrement actif.",
        "record_done": "Enregistrement terminé. {count} actions sont prêtes.",
        "record_none": "Enregistrement terminé mais aucune action n'a été détectée.",
        "recorded_action": "Action {index} enregistrée : ({x}, {y}) - {delay:.2f} sec",
        "selection_format": "Action sélectionnée : #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Sélectionnez d'abord une action à modifier.",
        "delay_invalid": "Le délai doit être un nombre supérieur ou égal à 0.",
        "delay_updated": "Délai mis à jour pour l'action #{index}.",
        "select_first_delete": "Sélectionnez d'abord une action à supprimer.",
        "action_deleted": "Action sélectionnée supprimée.",
        "no_recording_error": "Vous n'avez encore enregistré aucune action.",
        "no_recording_title": "Aucun Enregistrement",
        "play_started": "Lecture démarrée. Appuyez encore sur F8 pour arrêter.",
        "play_stopped": "Lecture arrêtée.",
        "play_running": "Lecture : action #{index} -> ({x}, {y})",
        "play_done": "Lecture terminée. Appuyez sur F8 pour recommencer.",
        "play_error_title": "Erreur de Lecture",
        "play_error": "Une erreur est survenue pendant la lecture : {error}",
        "save_title": "Enregistrer l'Enregistrement",
        "load_title": "Charger l'Enregistrement",
        "save_success": "Enregistrement sauvegardé dans le fichier.",
        "load_success": "{count} actions chargées depuis le fichier.",
        "load_invalid": "Le fichier n'a pas pu être lu ou son format est invalide.",
        "file_type_name": "Fichier d'Enregistrement Click For Me",
    }
)
TRANSLATIONS["it"] = _with_english(
    {
        "window_state_ready": "Pronto",
        "window_state_recording": "Registrazione",
        "window_state_playing": "Riproduzione",
        "window_state_error": "Errore",
        "hero_text": "Registra il tuo percorso di clic, modifica i ritardi e riproducilo con un solo tasto. I monitor multipli vengono rilevati separatamente.",
        "mode_ready": "MODALITÀ: PRONTO",
        "mode_recording": "MODALITÀ: REGISTRAZIONE",
        "mode_playing": "MODALITÀ: RIPRODUZIONE",
        "mode_error": "MODALITÀ: ERRORE",
        "hotkey_record": "Avvia Registrazione",
        "hotkey_stop": "Ferma Registrazione",
        "hotkey_play": "Riproduci / Ferma",
        "hotkey_clear": "Pulisci Registrazione",
        "btn_record": "Avvia Registrazione",
        "btn_stop": "Ferma Registrazione",
        "btn_play": "Riproduci / Ferma",
        "btn_clear": "Pulisci Registrazione",
        "btn_save": "Salva su File",
        "btn_load": "Carica File",
        "support_title": "Progetto e Supporto",
        "status_ready": "Pronto. Premi F6 per registrare, F7 per fermare e F8 per riprodurre o fermare.",
        "summary_empty": "Nessuna azione registrata.",
        "stat_record": "Stato Registrazione",
        "stat_record_value": "Le scorciatoie sono attive e il sistema è pronto.",
        "stat_monitors": "Monitor",
        "stat_human": "Clic Umani",
        "stat_human_value": "Clic umani configurabili",
        "stat_record_recording": "La registrazione è attiva, in attesa di clic",
        "stat_record_recorded": "Registrazione completata, azioni pronte",
        "stat_record_playing": "Riproduzione in corso",
        "stat_record_stopped": "Riproduzione fermata",
        "stat_record_cleared": "Le azioni registrate sono state cancellate",
        "stat_human_on": "Clic umani attivati",
        "stat_human_off": "Clic umani disattivati",
        "random_label": "Scostamento casuale (pixel):",
        "loop_label": "Ripeti in ciclo",
        "human_label": "Clic umani attivati",
        "language_label": "Lingua:",
        "table_title": "Azioni Registrate",
        "table_subtitle": "I tuoi punti di clic ordinati, info monitor e tempi di attesa.",
        "col_step": "Passo",
        "col_monitor": "Monitor",
        "col_position": "Posizione Registrata",
        "col_delay": "Ritardo",
        "editor_title": "Editor Azioni",
        "editor_subtitle": "Seleziona un'azione dalla lista e modifica il suo ritardo. Questo ritardo viene applicato prima del clic selezionato.",
        "selection_empty": "Azione selezionata: nessuna",
        "delay_label": "Ritardo (sec)",
        "btn_update_delay": "Aggiorna Ritardo",
        "btn_delete_action": "Elimina Azione Selezionata",
        "tips_title": "Note d'Uso",
        "tips_text": "- Ogni clic sinistro viene registrato mentre la registrazione è attiva.\n- Premendo di nuovo F8, la riproduzione si interrompe subito.\n- F9 cancella le azioni registrate.\n- L'app ricorda anche a quale monitor appartiene ogni clic.",
        "footer_note": "Nota: se il gioco viene eseguito come amministratore, potresti dover avviare anche questo strumento come amministratore. Stiamo anche preparando Click For Me per un rilascio gratuito su GitHub.",
        "free_note": "Click For Me è un progetto gratuito. Puoi aggiungere facoltativamente un link per le donazioni a supporto dello sviluppo.",
        "btn_repo": "Pagina GitHub",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "Il link non è ancora impostato. Puoi compilare le costanti URL.",
        "monitor_primary": "Primario",
        "monitor_unknown": "Sconosciuto",
        "monitor_all": "{count} monitor rilevati",
        "summary_with_actions": "{count} azioni registrate. Schermo di registrazione: {width}x{height}. Attesa totale: {delay:.2f} sec. Monitor usati: {monitors}.",
        "recording_already": "La registrazione è già attiva. Puoi continuare a fare clic sullo schermo.",
        "clear_blocked": "Non puoi svuotare l'elenco mentre la registrazione è attiva.",
        "cleared": "Le azioni registrate sono state cancellate.",
        "record_started": "Registrazione avviata. Sto catturando i tuoi clic sinistri; premi F7 per fermare.",
        "record_stop_missing": "Non c'è una registrazione attiva.",
        "record_done": "Registrazione completata. {count} azioni pronte.",
        "record_none": "Registrazione completata, ma nessuna azione rilevata.",
        "recorded_action": "Azione {index} registrata: ({x}, {y}) - {delay:.2f} sec",
        "selection_format": "Azione selezionata: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Seleziona prima un'azione da modificare.",
        "delay_invalid": "Il ritardo deve essere un numero maggiore o uguale a 0.",
        "delay_updated": "Ritardo aggiornato per l'azione #{index}.",
        "select_first_delete": "Seleziona prima un'azione da eliminare.",
        "action_deleted": "Azione selezionata eliminata.",
        "no_recording_error": "Non hai ancora registrato alcuna azione.",
        "no_recording_title": "Nessuna Registrazione",
        "play_started": "Riproduzione avviata. Premi di nuovo F8 per fermare.",
        "play_stopped": "Riproduzione fermata.",
        "play_running": "Riproduzione: azione #{index} -> ({x}, {y})",
        "play_done": "Riproduzione completata. Premi F8 per avviare di nuovo.",
        "play_error_title": "Errore di Riproduzione",
        "play_error": "Si è verificato un errore durante la riproduzione: {error}",
        "save_title": "Salva Registrazione",
        "load_title": "Carica Registrazione",
        "save_success": "Registrazione salvata nel file.",
        "load_success": "{count} azioni caricate dal file.",
        "load_invalid": "Il file non può essere letto o ha un formato non valido.",
        "file_type_name": "File di Registrazione Click For Me",
    }
)
TRANSLATIONS["pt"] = _with_english(
    {
        "window_state_ready": "Pronto",
        "window_state_recording": "Gravação",
        "window_state_playing": "Reprodução",
        "window_state_error": "Erro",
        "hero_text": "Grave sua rota de cliques, edite os atrasos e reproduza tudo com uma única tecla. Monitores múltiplos são detectados separadamente.",
        "mode_ready": "MODO: PRONTO",
        "mode_recording": "MODO: GRAVAÇÃO",
        "mode_playing": "MODO: REPRODUÇÃO",
        "mode_error": "MODO: ERRO",
        "hotkey_record": "Iniciar Gravação",
        "hotkey_stop": "Parar Gravação",
        "hotkey_play": "Reproduzir / Parar",
        "hotkey_clear": "Limpar Gravação",
        "btn_record": "Iniciar Gravação",
        "btn_stop": "Parar Gravação",
        "btn_play": "Reproduzir / Parar",
        "btn_clear": "Limpar Gravação",
        "btn_save": "Salvar Arquivo",
        "btn_load": "Carregar Arquivo",
        "support_title": "Projeto e Suporte",
        "status_ready": "Pronto. Pressione F6 para gravar, F7 para parar e F8 para reproduzir ou parar.",
        "summary_empty": "Nenhuma ação gravada ainda.",
        "stat_record": "Status da Gravação",
        "stat_record_value": "Os atalhos estão ativos e prontos.",
        "stat_monitors": "Monitores",
        "stat_human": "Cliques Humanos",
        "stat_human_value": "Cliques humanos configuráveis",
        "stat_record_recording": "A gravação está ativa, aguardando cliques",
        "stat_record_recorded": "Gravação concluída, as ações estão prontas",
        "stat_record_playing": "A reprodução está em andamento",
        "stat_record_stopped": "Reprodução parada",
        "stat_record_cleared": "As ações gravadas foram limpas",
        "stat_human_on": "Cliques humanos ativados",
        "stat_human_off": "Cliques humanos desativados",
        "random_label": "Desvio aleatório (pixels):",
        "loop_label": "Repetir em loop",
        "human_label": "Cliques humanos ativados",
        "language_label": "Idioma:",
        "table_title": "Ações Gravadas",
        "table_subtitle": "Seus pontos de clique ordenados, informações do monitor e tempos de espera.",
        "col_step": "Passo",
        "col_monitor": "Monitor",
        "col_position": "Posição Gravada",
        "col_delay": "Atraso",
        "editor_title": "Editor de Ações",
        "editor_subtitle": "Selecione uma ação da lista e edite seu atraso. Esse atraso é aplicado antes do clique selecionado.",
        "selection_empty": "Ação selecionada: nenhuma",
        "delay_label": "Atraso (seg)",
        "btn_update_delay": "Atualizar Atraso",
        "btn_delete_action": "Excluir Ação Selecionada",
        "tips_title": "Notas de Uso",
        "tips_text": "- Cada clique esquerdo é gravado enquanto a gravação está ativa.\n- Pressionar F8 novamente interrompe a reprodução imediatamente.\n- F9 limpa as ações gravadas.\n- O aplicativo também lembra a qual monitor cada clique pertence.",
        "footer_note": "Nota: se o jogo estiver sendo executado como administrador, talvez seja necessário iniciar esta ferramenta também como administrador. Também estamos preparando o Click For Me para um lançamento gratuito no GitHub.",
        "free_note": "Click For Me é um projeto gratuito. Você pode adicionar opcionalmente um link de doação para apoiar o desenvolvimento.",
        "btn_repo": "Página do GitHub",
        "btn_patreon": "Patreon",
        "btn_support": "Buy Me a Coffee",
        "link_missing": "O link ainda não foi configurado. Você pode preencher as constantes de URL.",
        "monitor_primary": "Principal",
        "monitor_unknown": "Desconhecido",
        "monitor_all": "{count} monitores detectados",
        "summary_with_actions": "{count} ações gravadas. Tela de gravação: {width}x{height}. Espera total: {delay:.2f} seg. Monitores usados: {monitors}.",
        "recording_already": "A gravação já está ativa. Você pode continuar clicando na tela.",
        "clear_blocked": "Não é possível limpar a lista enquanto a gravação estiver ativa.",
        "cleared": "As ações gravadas foram limpas.",
        "record_started": "Gravação iniciada. Estou capturando seus cliques esquerdos; pressione F7 para parar.",
        "record_stop_missing": "Não há uma gravação ativa.",
        "record_done": "Gravação concluída. {count} ações prontas.",
        "record_none": "A gravação foi concluída, mas nenhuma ação foi detectada.",
        "recorded_action": "Ação {index} gravada: ({x}, {y}) - {delay:.2f} seg",
        "selection_format": "Ação selecionada: #{index} @ {x}, {y} | {monitor}",
        "select_first_update": "Selecione uma ação antes de editá-la.",
        "delay_invalid": "O atraso deve ser um número maior ou igual a 0.",
        "delay_updated": "Atraso atualizado para a ação #{index}.",
        "select_first_delete": "Selecione uma ação antes de excluí-la.",
        "action_deleted": "Ação selecionada excluída.",
        "no_recording_error": "Você ainda não gravou nenhuma ação.",
        "no_recording_title": "Sem Gravação",
        "play_started": "Reprodução iniciada. Pressione F8 novamente para parar.",
        "play_stopped": "Reprodução parada.",
        "play_running": "Reproduzindo: ação #{index} -> ({x}, {y})",
        "play_done": "Reprodução concluída. Pressione F8 para iniciar novamente.",
        "play_error_title": "Erro de Reprodução",
        "play_error": "Ocorreu um erro durante a reprodução: {error}",
        "save_title": "Salvar Gravação",
        "load_title": "Carregar Gravação",
        "save_success": "Gravação salva no arquivo.",
        "load_success": "{count} ações carregadas do arquivo.",
        "load_invalid": "Não foi possível ler o arquivo ou o formato é inválido.",
        "file_type_name": "Arquivo de Gravação Click For Me",
    }
)


def get_missing_translation_keys() -> dict[str, set[str]]:
    baseline = set(TRANSLATIONS["en"])
    return {
        language: baseline.difference(strings)
        for language, strings in TRANSLATIONS.items()
        if baseline.difference(strings)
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
