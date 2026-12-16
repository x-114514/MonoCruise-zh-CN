"""Static update notice used by the locked Simplified Chinese build."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from shared.build_flavor import LOCALIZED_BASE_VERSION
from shared.i18n import tr
from styles import RELEASE_TITLE_STYLE, TEXT_SECONDARY


class LockedUpdateWindow(QMainWindow):
    """No network or file replacement, only upgrade guidance."""

    def __init__(self, installed_version: str = ""):
        super().__init__()
        self.setWindowTitle(tr("updater.title"))
        self.setMinimumSize(580, 290)
        self.setMaximumWidth(760)
        self.resize(650, 310)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(28, 26, 28, 24)
        layout.setSpacing(16)

        title = QLabel(tr("updater.locked_title"))
        title.setObjectName("releaseTitle")
        title.setStyleSheet(RELEASE_TITLE_STYLE)
        layout.addWidget(title)

        body = QLabel(tr("updater.locked_body", version=LOCALIZED_BASE_VERSION))
        body.setWordWrap(True)
        body.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 14px;")
        layout.addWidget(body)

        installed = QLabel(tr("updater.installed", version=installed_version))
        installed.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 13px;")
        layout.addWidget(installed)
        layout.addStretch(1)

        close_row = QHBoxLayout()
        close_row.addStretch(1)
        close_btn = QPushButton(tr("updater.close"))
        close_btn.setObjectName("blueButton")
        close_btn.clicked.connect(self.close)
        close_row.addWidget(close_btn)
        layout.addLayout(close_row)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        frame = self.frameGeometry()
        frame.moveCenter(area.center())
        self.move(frame.topLeft())
