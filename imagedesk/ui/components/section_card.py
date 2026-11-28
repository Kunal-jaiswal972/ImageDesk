from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget
from imagedesk.ui.styles.theme import SPACING


class SectionCard(QFrame):
    def __init__(self, title: str, description: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("sectionCard")
        self.title_label = QLabel(title)
        self.title_label.setObjectName("sectionTitle")
        self.title_label.setAccessibleName(title)
        self.description_label = QLabel(description)
        self.description_label.setWordWrap(True)
        self.description_label.setProperty("secondary", True)
        self.description_label.setVisible(bool(description))
        self.content = QVBoxLayout()
        self.content.setContentsMargins(0, 0, 0, 0)
        self.content.setSpacing(SPACING["md"])
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], SPACING["lg"])
        self.layout_box.setSpacing(SPACING["sm"])
        self.layout_box.addWidget(self.title_label)
        self.layout_box.addWidget(self.description_label)
        self.layout_box.addLayout(self.content)

    def addWidget(self, widget: QWidget, stretch: int = 0) -> None:  # noqa: N802 - convenient Qt-like API
        self.content.addWidget(widget, stretch)

    def addLayout(self, layout, stretch: int = 0) -> None:  # noqa: N802 - convenient Qt-like API
        self.content.addLayout(layout, stretch)
