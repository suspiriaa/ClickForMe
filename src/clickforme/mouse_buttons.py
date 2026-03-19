from __future__ import annotations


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
