from dataclasses import dataclass


@dataclass(frozen=True)
class UIActionSpec:
    label_key: str
    action_name: str
    style: str
    side: str
    padx: tuple[int, int] | None = None


HOTKEY_BINDINGS: dict[str, str] = {
    "<f6>": "start_recording",
    "<f7>": "stop_recording",
    "<f8>": "toggle_playback",
    "<f9>": "clear_actions",
}


PRIMARY_ACTION_SPECS: tuple[UIActionSpec, ...] = (
    UIActionSpec("btn_record", "start_recording", "Primary.TButton", "left", (0, 8)),
    UIActionSpec("btn_stop", "stop_recording", "Secondary.TButton", "left", (0, 8)),
    UIActionSpec("btn_play", "toggle_playback", "Primary.TButton", "left", (0, 8)),
    UIActionSpec("btn_clear", "clear_actions", "Danger.TButton", "left"),
)


FILE_ACTION_SPECS: tuple[UIActionSpec, ...] = (
    UIActionSpec("btn_save", "save_actions_to_file", "Secondary.TButton", "right", (8, 0)),
    UIActionSpec("btn_load", "load_actions_from_file", "Secondary.TButton", "right"),
)
