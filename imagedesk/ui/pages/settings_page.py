from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget

from imagedesk.ui.components.section_card import SectionCard
from imagedesk.ui.components.status_indicator import StatusIndicator
from imagedesk.ui.styles.theme import SPACING


class SettingsPage(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], SPACING["lg"])
        layout.setSpacing(SPACING["section_gap"])

        self.app_settings = SectionCard("Application behavior")
        self.tray_checkbox = QCheckBox("Minimize or close to the system tray")
        self.tray_checkbox.setAccessibleName("Minimize or close to the system tray")
        self.tray_note = QLabel("When enabled, closing the window keeps ImageDesk and wallpaper rotation running in the tray.")
        self.tray_note.setWordWrap(True)
        self.tray_note.setProperty("secondary", True)
        self.app_settings.addWidget(self.tray_checkbox)
        self.app_settings.addWidget(self.tray_note)
        layout.addWidget(self.app_settings)

        self.magick_group = SectionCard("ImageMagick")
        self.magick_edit = QLineEdit()
        self.magick_edit.setPlaceholderText("Automatic detection from PATH")
        self.magick_edit.setAccessibleName("ImageMagick executable")
        self.magick_button = QPushButton("Browse…")
        executable_row = QGridLayout()
        executable_row.setColumnStretch(1, 1)
        executable_row.addWidget(QLabel("ImageMagick executable"), 0, 0)
        executable_row.addWidget(self.magick_edit, 0, 1)
        executable_row.addWidget(self.magick_button, 0, 2)
        self.magick_group.addLayout(executable_row)

        status_row = QHBoxLayout()
        self.magick_status_indicator = StatusIndicator("Checking ImageMagick…", "running")
        self.magick_status_label = self.magick_status_indicator.label
        self.magick_loader = QProgressBar()
        self.magick_loader.setRange(0, 0)
        self.magick_loader.setTextVisible(False)
        self.magick_loader.setFixedSize(72, 8)
        self.magick_docs_button = QPushButton("Installation guide")
        self.magick_docs_button.setFlat(True)
        self.magick_docs_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.magick_docs_button.hide()
        status_row.addWidget(self.magick_status_indicator, 1)
        status_row.addWidget(self.magick_loader)
        status_row.addWidget(self.magick_docs_button)
        self.magick_group.addLayout(status_row)
        layout.addWidget(self.magick_group)
        layout.addStretch(1)
