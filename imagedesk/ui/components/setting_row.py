from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget
from imagedesk.ui.styles.theme import SPACING


class SettingRow(QWidget):
    def __init__(self, title: str, description: str = "", control: QWidget | None = None, parent=None) -> None:
        super().__init__(parent)
        self.title_label = QLabel(title)
        self.description_label = QLabel(description)
        self.description_label.setWordWrap(True)
        self.description_label.setProperty("secondary", True)
        self.description_label.setVisible(bool(description))
        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(SPACING["xs"] - 1)
        text_layout.addWidget(self.title_label)
        text_layout.addWidget(self.description_label)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SPACING["lg"])
        row.addLayout(text_layout, 1)
        self.control = control
        if control is not None:
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
