"""The localized build must expose only the static updater notice."""

from __future__ import annotations

import pytest

from shared.build_flavor import AUTO_UPDATES_LOCKED, LOCALIZED_BASE_VERSION
from shared.i18n import set_language, tr
from tests._updater_loader import load_updater


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_localized_build_is_locked_to_base_version():
    assert AUTO_UPDATES_LOCKED
    assert LOCALIZED_BASE_VERSION == "1.1.3"


def test_locked_updater_window_contains_version_and_localized_notice(qapp):
    mc = load_updater()
    set_language("zh_CN")
    window = mc.LockedUpdateWindow()
    texts = [
        label.text()
        for label in window.findChildren(mc.QLabel)
        if label.text().strip()
    ]
    assert any("1.1.3" in text for text in texts)
    assert tr("updater.locked_title") in texts
    assert not hasattr(window, "api")
    assert not hasattr(window, "selector_panel")
    window.close()
    window.deleteLater()

