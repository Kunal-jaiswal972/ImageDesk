from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QListWidget, QPushButton, QHBoxLayout, QVBoxLayout, QWidget

from imagedesk import __version__
from imagedesk.ui.components.section_card import SectionCard
from imagedesk.ui.styles.theme import SPACING


class ActivityPage(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], SPACING["lg"])
        layout.setSpacing(SPACING["md"])
        top = QHBoxLayout()
        intro = QLabel("Recent sessions, wallpaper changes, and diagnostics")
        intro.setProperty("secondary", True)
        top.addWidget(intro, 1)
        self.refresh_button = QPushButton("Refresh")
        top.addWidget(self.refresh_button)
        layout.addLayout(top)

        self.empty_state = QLabel("No recent activity yet. Convert images or change a wallpaper to see it here.")
        self.empty_state.setWordWrap(True)
        self.empty_state.setProperty("secondary", True)
        layout.addWidget(self.empty_state)

        self.conversion_history = QListWidget()
        self.conversion_history.setMinimumHeight(90)
        self.wallpaper_history = QListWidget()
        self.wallpaper_history.setMinimumHeight(80)
        self.error_history = QListWidget()
        self.error_history.setMinimumHeight(80)
        for history in (self.conversion_history, self.wallpaper_history, self.error_history):
            history.setWordWrap(True)
            history.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.conversion_section = self._add_history(layout, "Conversion history", self.conversion_history)
        self.wallpaper_section = self._add_history(layout, "Wallpaper activity", self.wallpaper_history)
        self.error_section = self._add_history(layout, "Recent errors", self.error_history)

        self.diagnostics = SectionCard("Diagnostics")
        self.activity_magick_label = QLabel("ImageMagick status: Checking…")
        self.version_label = QLabel(f"ImageDesk version: {__version__}")
        self.log_path_label = QLabel()
        self.log_path_label.setWordWrap(True)
        self.log_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        for label in (self.activity_magick_label, self.version_label, self.log_path_label):
            self.diagnostics.addWidget(label)
        layout.addWidget(self.diagnostics)
        layout.addStretch(1)

    @staticmethod
    def _add_history(layout: QVBoxLayout, title: str, widget: QListWidget) -> SectionCard:
        section = SectionCard(title)
        section.addWidget(widget)
        layout.addWidget(section)
        return section
