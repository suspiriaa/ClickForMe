from __future__ import annotations

from types import SimpleNamespace

import pytest

from clickforme.ui_actions import (
    FILE_ACTION_SPECS,
    HOTKEY_BINDINGS,
    HOTKEY_HINTS,
    PRIMARY_ACTION_SPECS,
    UIActionSpec,
    event_key_name,
    pack_options,
)


def test_hotkey_bindings_map_function_keys_to_app_actions() -> None:
    assert HOTKEY_BINDINGS == {
        "<f6>": "start_recording",
        "<f7>": "stop_recording",
        "<f8>": "toggle_playback",
        "<f9>": "clear_actions",
        "<f10>": "toggle_pause_playback",
    }


def test_hotkey_hints_cover_every_binding_in_order() -> None:
    hint_keys = [f"<{hint.hotkey.lower()}>" for hint in HOTKEY_HINTS]

    assert hint_keys == list(HOTKEY_BINDINGS)


def test_primary_buttons_are_packed_left_and_file_buttons_right() -> None:
    assert {spec.side for spec in PRIMARY_ACTION_SPECS} == {"left"}
    assert {spec.side for spec in FILE_ACTION_SPECS} == {"right"}


def test_action_specs_have_unique_actions_and_labels() -> None:
    specs = (*PRIMARY_ACTION_SPECS, *FILE_ACTION_SPECS)

    assert len({spec.action_name for spec in specs}) == len(specs)
    assert len({spec.label_key for spec in specs}) == len(specs)


def test_every_hotkey_action_also_has_a_button() -> None:
    button_actions = {spec.action_name for spec in PRIMARY_ACTION_SPECS}

    assert set(HOTKEY_BINDINGS.values()) <= button_actions


def test_pack_options_adds_padx_only_when_spec_has_it() -> None:
    padded = UIActionSpec("btn_record", "start_recording", "Primary.TButton", "left", (0, 8))
    plain = UIActionSpec("btn_clear", "clear_actions", "Danger.TButton", "left")

    assert pack_options(padded) == {"side": "left", "padx": (0, 8)}
    assert pack_options(plain) == {"side": "left"}


@pytest.mark.parametrize(
    ("keysym", "char", "expected"),
    [
        ("Return", "\r", "Return"),
        ("", "a", "a"),
        (None, " b ", "b"),
        ("", "", ""),
        (None, None, ""),
        ("  ", "", ""),
    ],
)
def test_event_key_name_prefers_keysym_then_char(keysym, char, expected: str) -> None:
    assert event_key_name(SimpleNamespace(keysym=keysym, char=char)) == expected
