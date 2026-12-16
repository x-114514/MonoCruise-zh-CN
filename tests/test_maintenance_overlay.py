"""Local-only QR overlay for supporting translation maintenance."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from core.settings import Settings
from shared.i18n import tr
from ui.main_window import settings_panel as panel_mod
from ui.main_window.maintenance_overlay import (
    SUPPORT_QR_PATH,
    MaintenanceOverlay,
)
from ui.main_window.settings_panel import SettingsPanel


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_embedded_qr_matches_the_supplied_image():
    digest = hashlib.sha256(Path(SUPPORT_QR_PATH).read_bytes()).hexdigest()
    assert digest == "19e48d666fe332ded7c5ae4f7af8a81c820e9764c26f9bf6578cd6548358ae27"


def test_overlay_shows_loaded_qr_and_can_close(qapp):
    host = QWidget()
    host.resize(700, 500)
    overlay = MaintenanceOverlay(host)
    qapp.processEvents()
    try:
        assert overlay._qr_label.pixmap() is not None
        assert not overlay._qr_label.pixmap().isNull()
        assert overlay._card.width() > 0
    finally:
        overlay._close()
        host.deleteLater()
        qapp.processEvents()


def test_support_button_is_the_bottom_control_and_opens_overlay(qapp, monkeypatch):
    opened = []
    monkeypatch.setattr(panel_mod, "show_maintenance", opened.append)
    host = QWidget()
    host.resize(700, 500)
    panel = SettingsPanel(
        host,
        Settings.instance(),
        on_save=lambda: None,
        on_reset=lambda: None,
        show_confirm=lambda *args, **kwargs: None,
        show_consent=lambda **kwargs: None,
    )
    panel._bind_timer.stop()
    button = panel._btn_maintenance
    layout = button.parentWidget().layout()
    assert button.text() == tr("settings.support_maintenance")
    assert layout.indexOf(button) == layout.count() - 1
    button.click()
    assert opened == [panel.window()]
    host.deleteLater()
    qapp.processEvents()

