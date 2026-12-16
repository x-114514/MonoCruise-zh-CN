"""The first-run combination-button guidance is shown exactly once."""

from ui.main_window import combo_hint


def test_combo_hint_marks_seen_before_emitting_and_does_not_repeat(monkeypatch):
    saved = []
    emitted = []

    class Settings:
        combo_binding_hint_seen = False

        def save(self, *, values):
            self.combo_binding_hint_seen = True
            saved.append(values)

    monkeypatch.setattr(
        combo_hint.PopupWindow,
        "emit",
        lambda *args, **kwargs: emitted.append((args, kwargs)),
    )
    settings = Settings()

    assert combo_hint.show_combo_hint_once(settings) is True
    assert settings.combo_binding_hint_seen is True
    assert saved == [{"combo_binding_hint_seen": True}]
    assert len(emitted) == 1
    assert emitted[0][0][2] == "n"
    assert emitted[0][1]["duration_ms"] == 10000

    assert combo_hint.show_combo_hint_once(settings) is False
    assert len(saved) == 1
    assert len(emitted) == 1


def test_translation_update_notice_is_emitted_once(monkeypatch):
    saved = []
    emitted = []

    class Settings:
        translation_update_hint_seen = False

        def save(self, *, values):
            self.translation_update_hint_seen = True
            saved.append(values)

    monkeypatch.setattr(
        combo_hint.PopupWindow,
        "emit",
        lambda *args, **kwargs: emitted.append((args, kwargs)),
    )
    settings = Settings()

    assert combo_hint.show_translation_update_hint_once(settings) is True
    assert saved == [{"translation_update_hint_seen": True}]
    assert len(emitted) == 1
    assert emitted[0][1]["priority"] == 4
    assert combo_hint.show_translation_update_hint_once(settings) is False
    assert len(emitted) == 1


def test_installer_always_shows_destination_selection():
    from pathlib import Path

    installer = (
        Path(__file__).resolve().parents[1] / "installer" / "MonoCruise.iss"
    ).read_text(encoding="utf-8-sig")
    assert "\nDisableDirPage=no\n" in installer

