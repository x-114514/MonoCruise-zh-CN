"""Chord recording requires a stable held set and saving on full release."""

from core.chord_capture import ChordCaptureSession
from core.input_bindings import make_chord

CTRL = {"source": "keyboard", "code": "Ctrl"}
G = {"source": "keyboard", "code": "G"}
H = {"source": "keyboard", "code": "H"}
JOY = {"source": "joystick", "device_guid": "pad", "code": 3}


def inputs(*bindings):
    return ChordCaptureSession.input_map(bindings)


def expected(*bindings):
    return make_chord(list(bindings))


def test_stable_hold_then_release_saves_without_automatic_commit():
    session = ChordCaptureSession(preview_hold_s=0.08)
    session.update(0.0, {})
    session.update(1.0, inputs(CTRL))
    session.update(1.01, inputs(CTRL, G))
    assert session.update(1.05, inputs(CTRL, G)).ready is False
    ready = session.update(1.09, inputs(CTRL, G))
    assert ready.ready and ready.chord is None
    assert session.update(1.10, inputs(CTRL)).ready is True
    saved = session.update(1.11, inputs())
    assert saved.chord == expected(CTRL, G)


def test_simultaneous_release_after_stable_hold_commits():
    session = ChordCaptureSession(preview_hold_s=0.08)
    session.update(0.0, {})
    session.update(0.1, inputs(CTRL, G))
    assert session.update(0.18, inputs(CTRL, G)).ready is True
    assert session.update(0.19, inputs()).chord == expected(CTRL, G)


def test_early_release_is_not_committed():
    session = ChordCaptureSession(preview_hold_s=0.08)
    session.update(0.0, {})
    session.update(1.0, inputs(CTRL, G))
    assert session.update(1.05, inputs(CTRL)).chord is None
    assert session.update(1.06, inputs()).chord is None


def test_three_cross_device_inputs_can_be_recorded():
    session = ChordCaptureSession(preview_hold_s=0.08)
    session.update(0.0, {})
    members = inputs(CTRL, G, JOY)
    session.update(1.0, members)
    assert session.update(1.09, members).ready
    assert session.update(1.10, inputs()).chord == expected(CTRL, G, JOY)


def test_fourth_input_invalidates_until_everything_is_released():
    session = ChordCaptureSession(preview_hold_s=0.08)
    session.update(0.0, {})
    bad = inputs(CTRL, G, H, JOY)
    assert session.update(1.0, bad).error == "too_many"
    assert session.update(1.1, inputs(CTRL)).error == "too_many"
    recovered = session.update(1.2, inputs())
    assert recovered.error is None and recovered.chord is None


def test_inputs_held_before_start_must_be_released_before_participating():
    session = ChordCaptureSession(preview_hold_s=0.08)
    session.update(0.0, inputs(CTRL))
    session.update(1.0, inputs(CTRL, G))
    assert session.update(1.09, inputs(CTRL, G)).ready is False
    session.update(1.1, inputs(G))
    session.update(1.2, inputs())
    session.update(1.3, inputs(CTRL, G))
    assert session.update(1.39, inputs(CTRL, G)).ready
    assert session.update(1.4, inputs()).chord == expected(CTRL, G)

