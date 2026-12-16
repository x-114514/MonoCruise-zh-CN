"""Offscreen smoke coverage for both shipped interface languages."""

from __future__ import annotations

import pytest

from core.settings import Settings
from shared.i18n import set_language, tr


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("language", ["zh_CN", "en"])
def test_main_window_builds_in_each_language(qapp, language):
    from ui.main_window.window import MonoCruiseWindow

    set_language(language)
    window = MonoCruiseWindow(Settings.instance(), version="v1.1.3")
    try:
        panel = window._settings_panel
        assert panel._seg_cc.text() == tr("settings.cruise_mode")
        assert panel._seg_sl.text() == tr("settings.speed_limiter")
        assert panel.opt_language.currentText() == tr(f"language.{language}")
        assert window._banner._label.text().startswith(
            tr("status.waiting", game="ETS2")
        )
    finally:
        window._poll_timer.stop()
        window._overlay_keep_timer.stop()
        window._settings_panel._bind_timer.stop()
        if window._cc_panel is not None:
            window._cc_panel.stop()
            window._cc_panel = None
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_tooltip_uses_explicit_high_contrast_colours():
    from ui.main_window.constants import STYLESHEET

    tooltip_rule = STYLESHEET.split("QToolTip {", 1)[1].split("}", 1)[0]
    assert "background-color: #242424" in tooltip_rule
    assert "color: #f2f2f2" in tooltip_rule
    assert "border: 1px solid #777777" in tooltip_rule


def test_combo_button_and_binding_hint_have_dedicated_styles():
    from ui.main_window.constants import STYLESHEET

    combo_rule = STYLESHEET.split("QPushButton#comboButton {", 1)[1].split("}", 1)[0]
    assert "background-color: #2B2B2B" in combo_rule
    assert "border: 2px solid #454545" in combo_rule
    assert 'QLabel#subtext[bindingHint="true"]' in STYLESHEET
    assert "font-weight: bold" in STYLESHEET

