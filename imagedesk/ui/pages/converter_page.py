from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from imagedesk.ui.components.folder_picker import FolderPicker
from imagedesk.ui.components.progress_panel import ProgressPanel
from imagedesk.ui.components.section_card import SectionCard
from imagedesk.ui.components.setting_row import SettingRow
from imagedesk.ui.styles.theme import SPACING


class ConverterPage(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], SPACING["lg"])
        layout.setSpacing(SPACING["section_gap"])

        self.paths_card = SectionCard("Input and output")
        self.source_picker = FolderPicker("Source folder", "Choose the folder containing source images")
        self.output_picker = FolderPicker(
            "Output folder", "Choose where numbered JPEG files will be saved", must_exist=False
        )
        self.paths_card.addWidget(self.source_picker)
        self.paths_card.addWidget(self.output_picker)
        layout.addWidget(self.paths_card)

        self.options_card = SectionCard("Conversion options")
        self.background_edit = QLineEdit()
        self.background_edit.setMaximumWidth(150)
        self.background_edit.setPlaceholderText("#000000")
        self.background_edit.setAccessibleName("Transparency background")
        self.color_button = QPushButton("Choose…")
        self.color_row = QWidget()
        color_layout = QHBoxLayout(self.color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.setSpacing(SPACING["sm"])
        color_layout.addWidget(self.background_edit)
        color_layout.addWidget(self.color_button)
        color_layout.addStretch(1)
        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(95, 100)
        self.quality_spin.setAccessibleName("JPEG quality")
        self.quality_spin.setSuffix(" / 100")
        self.quality_spin.setToolTip("JPEG quality. 98 is the default; higher values create larger files.")
        self.options_card.addWidget(SettingRow("Transparency background", control=self.color_row))
        self.options_card.addWidget(SettingRow(
            "JPEG quality", "Higher values create larger files.", self.quality_spin
        ))
        self.animated_label = QLabel("Animated images use their first frame. Images keep their original size.")
        self.animated_label.setWordWrap(True)
        self.animated_label.setProperty("secondary", True)
        self.options_card.addWidget(self.animated_label)
        layout.addWidget(self.options_card)

        self.actions_card = SectionCard("Progress")
        actions = QHBoxLayout()
        actions.setSpacing(SPACING["sm"])
        self.convert_button = QPushButton("Convert images")
        self.convert_button.setProperty("variant", "primary")
        self.convert_button.setDefault(True)
        self.cancel_conversion_button = QPushButton("Cancel")
        self.cancel_conversion_button.setEnabled(False)
        self.auto_start_checkbox = QCheckBox("Start wallpaper rotation after a successful conversion")
        actions.addWidget(self.convert_button)
        actions.addWidget(self.cancel_conversion_button)
        actions.addSpacing(8)
        actions.addWidget(self.auto_start_checkbox, 1)
        self.progress_panel = ProgressPanel()
        self.discovered_label = self.progress_panel.discovered_label
        self.completed_label = self.progress_panel.completed_label
        self.failed_label = self.progress_panel.failed_label
        self.progress_bar = self.progress_panel.progress_bar
        self.current_file_label = self.progress_panel.current_file_label
        self.progress_label = self.progress_panel.status_label
        self.actions_card.addLayout(actions)
        self.actions_card.addWidget(self.progress_panel)
        layout.addWidget(self.actions_card)
        layout.addStretch(1)
