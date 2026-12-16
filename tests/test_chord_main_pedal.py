"""Chord gates integrated with the cruise-button publication path."""

from types import SimpleNamespace

from core import chord_runtime
from core.input_bindings import make_chord
from core.main_pedal_thread import thread as pedal_mod
from core.settings import Settings


def test_main_pedal_publishes_one_qualified_short_press(monkeypatch):
    binding = make_chord([
        {"source": "keyboard", "code": "Ctrl"},
        {"source": "keyboard", "code": "G"},
    ])
    settings = Settings.instance()
    for name in (
        "cc_start_button", "cc_inc_button", "cc_dec_button",
        "acc_dist_inc_button", "acc_dist_dec_button",
    ):
        monkeypatch.setattr(settings, name, None)
    monkeypatch.setattr(settings, "cc_start_button", binding)
    monkeypatch.setattr(chord_runtime, "binding_state", lambda value: True)
    times = iter((1.0, 1.05, 1.13, 1.20))
    monkeypatch.setattr(pedal_mod.time, "perf_counter", lambda: next(times))

    thread = pedal_mod.MainPedalThread()

    assert thread._read_cc_button_states()[0] is False
    assert thread._read_cc_button_states()[0] is False
    assert thread._read_cc_button_states()[0] is True
    assert thread._button_press_counts["cc_start_button"] == 1
    assert thread._read_cc_button_states()[0] is True
    assert thread._button_press_counts["cc_start_button"] == 1


def test_overlapping_chords_activate_independent_actions_once(monkeypatch):
    start = make_chord([
        {"source": "keyboard", "code": "A"},
        {"source": "keyboard", "code": "B"},
    ])
    accelerate = make_chord([
        {"source": "keyboard", "code": "A"},
        {"source": "keyboard", "code": "C"},
    ])
    settings = Settings.instance()
    for name in (
        "cc_start_button", "cc_inc_button", "cc_dec_button",
        "acc_dist_inc_button", "acc_dist_dec_button",
    ):
        monkeypatch.setattr(settings, name, None)
    monkeypatch.setattr(settings, "cc_start_button", start)
    monkeypatch.setattr(settings, "cc_inc_button", accelerate)
    monkeypatch.setattr(chord_runtime, "binding_state", lambda value: True)
    times = iter((1.0, 1.079, 1.080, 1.200))
    monkeypatch.setattr(pedal_mod.time, "perf_counter", lambda: next(times))

    thread = pedal_mod.MainPedalThread()

    assert thread._read_cc_button_states()[:2] == (False, False)
    assert thread._read_cc_button_states()[:2] == (False, False)
    assert thread._read_cc_button_states()[:2] == (True, True)
    assert thread._button_press_counts["cc_start_button"] == 1
    assert thread._button_press_counts["cc_inc_button"] == 1
    assert thread._read_cc_button_states()[:2] == (True, True)
    assert thread._button_press_counts["cc_start_button"] == 1
    assert thread._button_press_counts["cc_inc_button"] == 1


def test_cross_device_collector_sees_joystick_members_inside_chords(monkeypatch):
    settings = SimpleNamespace(
        cc_start_button=make_chord([
            {"source": "keyboard", "code": "Ctrl"},
            {
                "source": "joystick",
                "device_guid": "wheel-a",
                "code": 4,
            },
        ])
    )
    from core.joystick_chord_capture import collect_joystick_button_guids

    assert collect_joystick_button_guids(settings, ("cc_start_button",)) == {
        "wheel-a"
    }

