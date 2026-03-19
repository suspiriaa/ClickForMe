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

