from __future__ import annotations

from .models import RecordedAction


def normalize_mouse_button(button: object) -> str:
    button_name = getattr(button, "name", None)
    if isinstance(button_name, str) and button_name:
        return button_name.lower()
    return str(button).replace("Button.", "").lower()


def button_translation_key(button_name: str) -> str:
    normalized = button_name.strip().lower()
    if not normalized:
        return "mouse_button_unknown"
    return f"mouse_button_{normalized}"


def format_mouse_button_label(button_name: str, translate) -> str:
    translation_key = button_translation_key(button_name)
    translated = translate(translation_key)
    if translated == translation_key:
        normalized = button_name.strip().lower()
        return normalized if normalized else translate("mouse_button_unknown")
    return translated


def format_mouse_action_label(button_name: str, click_count: int, translate) -> str:
    button_label = format_mouse_button_label(button_name, translate)
    if click_count <= 1:
        return button_label
    return translate("mouse_action_repeat_format", button=button_label, count=click_count)


def format_action_label(action: RecordedAction, translate) -> str:
    if action.action_type == "mouse_scroll":
        direction_key = "scroll_direction_up" if action.scroll_dy > 0 else "scroll_direction_down"
        return translate(direction_key)
    if action.action_type == "key_hotkey":
        return translate("keyboard_hotkey_format", key_label=_format_hotkey_label(action.key_name))
    if action.action_type == "key_press":
        return translate("keyboard_action_format", key_label=_format_key_label(action.key_name))
    return format_mouse_action_label(action.click_button, action.click_count, translate)


def _format_key_label(key_name: str) -> str:
    cleaned = key_name.strip()
    if not cleaned:
        return "?"
    if len(cleaned) == 1:
        return cleaned.upper()
    return cleaned.replace("_", " ").title()


def _format_hotkey_label(hotkey: str) -> str:
    return "+".join(_format_key_label(part) for part in hotkey.split("+") if part.strip())
