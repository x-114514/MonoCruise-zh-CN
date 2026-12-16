"""Chord binding schema, shared inputs, and cross-source state."""

from __future__ import annotations

from types import SimpleNamespace

import core.input_bindings as ib


KB_CTRL = {"source": "keyboard", "code": "Ctrl"}
KB_G = {"source": "keyboard", "code": "G"}
JOY_1 = {"source": "joystick", "device_guid": "pad", "code": 1}
HID_1 = {"source": "button_device", "vid_pid": "1234:abcd", "button_id": 1}


def chord(*members):
    return ib.make_chord(list(members))


def test_valid_2_and_3_member_chords_round_trip():
    two = chord(KB_CTRL, KB_G)
    three = chord(JOY_1, KB_G, HID_1)
    assert ib.chord_members(two) == (KB_CTRL, KB_G)
    assert ib.chord_members(three) == (JOY_1, KB_G, HID_1)
    assert ib.binding_members(three) == (JOY_1, KB_G, HID_1)


def test_invalid_nested_short_long_and_duplicate_chords_are_unbound():
    one = chord(KB_G)
    duplicate = {"source": "chord", "members": [KB_G, KB_G]}
    too_many = {"source": "chord", "members": [KB_CTRL, KB_G, JOY_1, HID_1]}
    nested = {"source": "chord", "members": [KB_CTRL, chord(KB_G, JOY_1)]}
    for binding in (one, duplicate, too_many, nested):
        assert ib.chord_members(binding) is None
        assert ib.binding_signature(binding) is None
        assert ib.binding_members(binding) == ()


def test_windows_key_cannot_participate_in_a_chord():
    assert chord({"source": "keyboard", "code": "Win"}, KB_G) is None


def test_chord_signature_is_order_independent():
    assert ib.binding_signature(chord(JOY_1, KB_G)) == ib.binding_signature(
        chord(KB_G, JOY_1)
    )


def test_actions_can_share_any_input_without_changing_their_own_chord():
    first = chord(KB_CTRL, KB_G)
    second = chord(KB_G, JOY_1)
    assert ib.binding_signature(first) != ib.binding_signature(second)
    assert ib.binding_members(first) == (KB_CTRL, KB_G)
    assert ib.binding_members(second) == (KB_G, JOY_1)
    assert ib.binding_members(first)[1] == ib.binding_members(second)[0]
    assert ib.binding_signature(KB_G) != ib.binding_signature(first)


def test_cross_source_chord_requires_every_device_and_handles_unknown(monkeypatch):
    class Keyboard:
        pressed = {"Ctrl"}

        def is_pressed(self, key):
            return key in self.pressed

    class Locked:
        def __init__(self):
            self._lock = __import__("threading").Lock()

    pedals = SimpleNamespace(data=Locked())
    pedals.data._lock = __import__("threading").Lock()
    pedals.data.joystick_button_states = {"pad": {1: False}}
    buttons = SimpleNamespace(data=Locked())
    buttons.data._lock = __import__("threading").Lock()
    buttons.data.button_states = {"1234:abcd": {1: True}}

    monkeypatch.setattr(ib, "_keyboard_available", True)
    monkeypatch.setattr(ib, "_kb", Keyboard())
    monkeypatch.setattr(
        ib.registry,
        "get_thread",
        lambda name: pedals if name == "main_pedal_thread" else buttons,
    )

    binding = chord(KB_CTRL, JOY_1, HID_1)
    assert ib.binding_state(binding) is False
    assert ib.resolve_held(binding) is False
    pedals.data.joystick_button_states = {"pad": {1: True}}
    assert ib.binding_state(binding) is True
    assert ib.resolve_held(binding) is True
    pedals.data.joystick_button_states = {}
    assert ib.binding_state(binding) is None
    assert ib.resolve_press_count(binding) is None

