from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from imagedesk.ui.components.status_indicator import StatusIndicator
from imagedesk.ui.styles.theme import SPACING


class ProgressPanel(QWidget):
    def update_progress(self, current: int, total: int, filename: str, converted: int, failed: int) -> None:
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(current)
        self.discovered_label.setText(f"Discovered: {total}")
        self.completed_label.setText(f"Completed: {converted}")
        self.failed_label.setText(f"Failed: {failed}")
        self.current_file_label.setText(f"Current file: {filename}")
        self.set_status(
            f"Processed {current}/{total} · Converted {converted} · Failed {failed}\n{filename}",
            "error" if failed else "running",
        )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.discovered_label = QLabel("Discovered: —")
        self.completed_label = QLabel("Completed: 0")
        self.failed_label = QLabel("Failed: 0")
        self.current_file_label = QLabel("Current file: —")
        self.current_file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.current_file_label.setWordWrap(True)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status = StatusIndicator("Ready", "stopped")
        stats = QGridLayout()
        stats.setContentsMargins(0, 0, 0, 0)
        stats.addWidget(self.discovered_label, 0, 0)
        stats.addWidget(self.completed_label, 0, 1)
        stats.addWidget(self.failed_label, 0, 2)
        stats.setColumnStretch(3, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING["sm"])
        layout.addLayout(stats)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.current_file_label)
        layout.addWidget(self.status)

    @property
    def status_label(self) -> QLabel:
        return self.status.label

    def set_status(self, text: str, state: str = "running") -> None:
        self.status.set_state(state, text)
