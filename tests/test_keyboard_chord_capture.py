"""Keyboard chord capture observes modifiers without suppressing the game."""

from types import SimpleNamespace
from pathlib import Path

from core.keyboard_thread import thread as keyboard_mod


class FakeKeyboard:
    def __init__(self):
        self.callback = None
        self.suppress = None

    def hook(self, callback, *, suppress):
        self.callback = callback
        self.suppress = suppress
        return object()

    def unhook(self, hook):
        pass


def test_modifier_chord_is_observed_passively_and_escape_cancels(monkeypatch):
    fake = FakeKeyboard()
    monkeypatch.setattr(keyboard_mod, "_keyboard_available", True)
    monkeypatch.setattr(keyboard_mod, "_kb", fake)
    thread = keyboard_mod.KeyboardThread()

    thread.start_chord_capture()
    assert fake.suppress is False
    fake.callback(SimpleNamespace(name="ctrl", event_type="down"))
    fake.callback(SimpleNamespace(name="g", event_type="down"))
    assert thread.data.capture_held_bindings == (
        {"source": "keyboard", "code": "Ctrl"},
        {"source": "keyboard", "code": "G"},
    )
    fake.callback(SimpleNamespace(name="g", event_type="up"))
    assert thread.data.capture_held_bindings == (
        {"source": "keyboard", "code": "Ctrl"},
    )
    fake.callback(SimpleNamespace(name="esc", event_type="down"))
    assert thread.data.capture_active is False
    assert thread.data.capture_held_bindings == ()


def test_chord_input_path_has_no_suppression_or_injection():
    root = Path(__file__).resolve().parents[1]
    paths = (
        root / "core/keyboard_thread/thread.py",
        root / "core/button_device_thread/thread.py",
        root / "core/main_pedal_thread/thread.py",
        root / "core/joystick_chord_capture.py",
    )
    text = "\n".join(path.read_text(encoding="utf-8-sig") for path in paths)
    assert "suppress=True" not in text
    assert "block_key(" not in text
    assert ".write(" not in text

