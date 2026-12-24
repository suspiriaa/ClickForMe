from dataclasses import dataclass


@dataclass(frozen=True)
class UIActionSpec:
    label_key: str
    action_name: str
    style: str
    side: str
    padx: tuple[int, int] | None = None


@dataclass(frozen=True)
class HotkeyHint:
    hotkey: str
    label_key: str


HOTKEY_BINDINGS: dict[str, str] = {
    "<f6>": "start_recording",
    "<f7>": "stop_recording",
    "<f8>": "toggle_playback",
    "<f9>": "clear_actions",
    "<f10>": "toggle_pause_playback",
}


PRIMARY_ACTION_SPECS: tuple[UIActionSpec, ...] = (
    UIActionSpec("btn_record", "start_recording", "Primary.TButton", "left", (0, 8)),
    UIActionSpec("btn_stop", "stop_recording", "Secondary.TButton", "left", (0, 8)),
    UIActionSpec("btn_play", "toggle_playback", "Primary.TButton", "left", (0, 8)),
    UIActionSpec("btn_pause", "toggle_pause_playback", "Secondary.TButton", "left", (0, 8)),
    UIActionSpec("btn_clear", "clear_actions", "Danger.TButton", "left"),
)


FILE_ACTION_SPECS: tuple[UIActionSpec, ...] = (
    UIActionSpec("btn_save", "save_actions_to_file", "Secondary.TButton", "right", (8, 0)),
    UIActionSpec("btn_load", "load_actions_from_file", "Secondary.TButton", "right"),
)


HOTKEY_HINTS: tuple[HotkeyHint, ...] = (
    HotkeyHint("F6", "hotkey_record"),
    HotkeyHint("F7", "hotkey_stop"),
    HotkeyHint("F8", "hotkey_play"),
    HotkeyHint("F9", "hotkey_clear"),
    HotkeyHint("F10", "hotkey_pause"),
)


def pack_options(spec: UIActionSpec) -> dict[str, object]:
    """Return the ``pack`` keyword arguments for a button built from ``spec``."""
    options: dict[str, object] = {"side": spec.side}
    if spec.padx is not None:
        options["padx"] = spec.padx
    return options


def event_key_name(event: object) -> str:
    """Return the pressed key's name from a Tk key event, or an empty string."""
    return (getattr(event, "keysym", None) or getattr(event, "char", None) or "").strip()
