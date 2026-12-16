"""In-window QR code for voluntary support of translation maintenance."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from shared.i18n import tr
from ui.main_window.overlay_chrome import (
    OverlayCard,
    attach_overlay,
    begin_centered_outer,
    finish_centered_outer,
    sync_overlay_to_parent,
)

_ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
SUPPORT_QR_PATH = os.path.join(_ASSET_DIR, "support_translation_qr.png")
_CARD_WIDTH = 440
_QR_PX = 260


class MaintenanceOverlay(QWidget):
    """Full-window overlay showing the support QR without opening a browser."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("overlayBg")
        attach_overlay(self, parent)

        outer = begin_centered_outer(self)
        card = OverlayCard(_CARD_WIDTH)
        layout = QVBoxLayout(card)
        layout.setSpacing(10)
        layout.setContentsMargins(24, 18, 24, 18)

        title = QLabel(tr("support.maintenance_title"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            "font-size: 16px; font-weight: bold; background: transparent;"
        )
        layout.addWidget(title)

        message = QLabel(tr("support.maintenance_body"))
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        message.setWordWrap(True)
        message.setStyleSheet(
            "font-size: 12px; color: #b0b0b0; background: transparent;"
        )
        layout.addWidget(message)

        self._qr_label = QLabel()
        self._qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._qr_label.setFixedSize(_QR_PX + 20, _QR_PX + 20)
        self._qr_label.setStyleSheet(
            "background-color: white; border-radius: 8px; padding: 10px;"
        )
        pixmap = QPixmap(SUPPORT_QR_PATH)
        if not pixmap.isNull():
            self._qr_label.setPixmap(
                pixmap.scaled(
                    _QR_PX,
                    _QR_PX,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        layout.addWidget(self._qr_label, 0, Qt.AlignmentFlag.AlignHCenter)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        close_btn = QPushButton(tr("common.close"))
        close_btn.clicked.connect(self._close)
        button_row.addWidget(close_btn)
        button_row.addStretch(1)
        layout.addLayout(button_row)

        finish_centered_outer(outer, card)
        self._card = card
        self.show()
        self.raise_()

    def eventFilter(self, obj, event) -> bool:
        sync_overlay_to_parent(self, obj, event)
        return super().eventFilter(obj, event)

    def resizeEvent(self, event) -> None:
        if self.parent():
            self.setGeometry(self.parent().rect())
        super().resizeEvent(event)

    def _close(self) -> None:
        self.hide()
        self.deleteLater()


def show_maintenance(parent: QWidget) -> MaintenanceOverlay:
    return MaintenanceOverlay(parent)

