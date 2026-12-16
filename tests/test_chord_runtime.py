"""The 80 ms chord gate."""

from core.chord_runtime import ChordGate
from core.input_bindings import make_chord


def binding(code="G"):
    return make_chord([
        {"source": "keyboard", "code": "Ctrl"},
        {"source": "keyboard", "code": code},
    ])


def test_79ms_does_not_fire_and_80ms_fires_once():
    gate = ChordGate()
    target = binding()
    assert gate.update(1.0, target, True).presses == 0
    assert gate.update(1.079, target, True) == gate.update(1.079, target, True)
    first = gate.update(1.08, target, True)
    assert first.held and first.presses == 1
    later = gate.update(2.0, target, True)
    assert later.held and later.presses == 0


def test_release_or_unknown_resets_and_next_hold_fires_again():
    gate = ChordGate()
    target = binding()
    gate.update(0.0, target, True)
    assert gate.update(0.1, target, None).held is False
    gate.update(0.2, target, True)
    assert gate.update(0.27, target, True).presses == 0
    assert gate.update(0.28, target, True).presses == 1
    gate.update(0.3, target, False)
    gate.update(0.4, target, True)
    assert gate.update(0.48, target, True).presses == 1


def test_changing_chord_members_resets_the_timer():
    gate = ChordGate()
    gate.update(0.0, binding("G"), True)
    gate.update(0.05, binding("H"), True)
    assert gate.update(0.08, binding("H"), True).presses == 0
    assert gate.update(0.13, binding("H"), True).presses == 1

