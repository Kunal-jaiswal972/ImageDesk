from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QComboBox, QVBoxLayout, QWidget

from imagedesk.core.wallpaper.scheduler import MAX_INTERVAL_MINUTES, MIN_INTERVAL_MINUTES
from imagedesk.ui.components.folder_picker import FolderPicker
from imagedesk.ui.components.image_preview import ImagePreview
from imagedesk.ui.components.section_card import SectionCard
from imagedesk.ui.components.status_indicator import StatusIndicator
from imagedesk.ui.styles.theme import SPACING


class IntervalSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class WallpaperPage(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], SPACING["lg"])
        layout.setSpacing(SPACING["section_gap"])

        self.source_card = SectionCard("Wallpaper source")
        self.use_output_checkbox = QCheckBox("Use the Converter output folder")
        self.wallpaper_picker = FolderPicker("Wallpaper folder", "Choose a folder containing wallpaper images")
        self.wallpaper_edit = self.wallpaper_picker.edit
        self.wallpaper_browse_button = self.wallpaper_picker.browse_button
        self.source_card.addWidget(self.use_output_checkbox)
        self.source_card.addWidget(self.wallpaper_picker)
        layout.addWidget(self.source_card)

        self.rotation_card = SectionCard("Rotation settings")
        fields = QGridLayout()
        fields.setHorizontalSpacing(12)
        fields.setVerticalSpacing(8)
        self.interval_spin = IntervalSpinBox()
        self.interval_spin.setRange(MIN_INTERVAL_MINUTES, MAX_INTERVAL_MINUTES)
        self.interval_spin.setAccessibleName("Change interval")
        interval_input = QHBoxLayout()
        interval_input.setSpacing(SPACING["xs"])
        interval_input.addWidget(self.interval_spin)
        interval_input.addWidget(QLabel("minutes"))
        self.apply_interval_button = QPushButton("Apply interval")
        self.apply_interval_button.setAccessibleName("Apply interval to running rotation")
        self.apply_interval_button.setEnabled(False)
        self.cancel_interval_button = QPushButton("Cancel")
        self.cancel_interval_button.setAccessibleName("Cancel pending interval change")
        self.cancel_interval_button.setEnabled(False)
        self.start_mode_combo = QComboBox()
        self.start_mode_combo.setAccessibleName("When starting")
        self.start_mode_combo.addItem("Change immediately, then wait", True)
        self.start_mode_combo.addItem("Wait for the first interval", False)
        fields.addWidget(QLabel("Change interval"), 0, 0)
        fields.addLayout(interval_input, 0, 1)
        interval_actions = QHBoxLayout()
        interval_actions.setSpacing(SPACING["sm"])
        interval_actions.addWidget(self.cancel_interval_button)
        interval_actions.addWidget(self.apply_interval_button)
        fields.addLayout(interval_actions, 0, 2)
        fields.addWidget(QLabel("When starting"), 0, 3)
        fields.addWidget(self.start_mode_combo, 0, 4)
        fields.setColumnStretch(4, 1)
        self.rotation_card.addLayout(fields)

        self.start_button = QPushButton("Start")
        self.start_button.setProperty("variant", "primary")
        self.pause_button = QPushButton("Pause")
        self.resume_button = QPushButton("Resume")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setProperty("variant", "danger")
        self.change_now_button = QPushButton("Change wallpaper now")
        actions = QGridLayout()
        actions.setHorizontalSpacing(8)
        actions.setVerticalSpacing(8)
        for column, button in enumerate((self.start_button, self.pause_button, self.resume_button, self.stop_button)):
            actions.addWidget(button, 0, column)
        self.rotation_card.addLayout(actions)
        layout.addWidget(self.rotation_card)

        self.current_card = SectionCard("Current wallpaper")
        current = QHBoxLayout()
        current.setSpacing(SPACING["lg"])
        self.wallpaper_preview = ImagePreview()
        details = QVBoxLayout()
        self.current_wallpaper_label = QLabel("No wallpaper selected")
        self.current_wallpaper_label.setWordWrap(True)
        self.current_wallpaper_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.rotation_status = StatusIndicator("Rotation is stopped", "stopped")
        self.next_change_label = QLabel("Next change: —")
        for label in (self.current_wallpaper_label, self.rotation_status, self.next_change_label):
            details.addWidget(label)
        details.addWidget(self.change_now_button)
        details.addStretch(1)
        current.addWidget(self.wallpaper_preview)
        current.addLayout(details, 1)
        self.current_card.addLayout(current)
        layout.addWidget(self.current_card)
        layout.addStretch(1)
