from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QVBoxLayout, QWidget,
)

from imagedesk import __version__
from imagedesk.ui.components.section_card import SectionCard
from imagedesk.ui.components.status_indicator import StatusIndicator
from imagedesk.ui.styles.theme import SPACING


class SettingsPage(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], SPACING["lg"])
        layout.setSpacing(SPACING["section_gap"])

        heading = QLabel("Settings")
        heading.setObjectName("settingsTitle")
        intro = QLabel("Control how ImageDesk behaves and review its system setup.")
        intro.setProperty("secondary", True)
        intro.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(intro)

        columns = QGridLayout()
        columns.setHorizontalSpacing(SPACING["section_gap"])
        columns.setVerticalSpacing(SPACING["section_gap"])
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 1)

        self.app_settings = SectionCard("Application behaviour")
        self.minimize_to_tray_checkbox = self._check("Minimize to system tray", "Keep ImageDesk available from the tray when minimized.")
        self.close_to_tray_checkbox = self._check("Close to system tray", "Keep ImageDesk running after its window closes.")
        self.show_tray_icon_checkbox = self._check("Show system tray icon", "Show the tray icon and its menu when supported.")
        self.remember_geometry_checkbox = self._check("Remember window size and position", "Restore the last window geometry on the next launch.")
        for checkbox in (
            self.minimize_to_tray_checkbox, self.close_to_tray_checkbox,
            self.show_tray_icon_checkbox,
            self.remember_geometry_checkbox,
        ):
            self.app_settings.addWidget(self._preference_row(checkbox))
        columns.addWidget(self.app_settings, 0, 0, Qt.AlignmentFlag.AlignTop)

        self.startup_group = SectionCard("Startup behaviour")
        self.launch_startup_checkbox = self._check(
            "Launch ImageDesk when the operating system starts",
            "Register ImageDesk to launch for this user when they sign in. Enable Start minimized to the system tray for a one-time background-start notification.",
        )
        self.launch_startup_status = QLabel("Checking startup registration…")
        self.launch_startup_status.setProperty("secondary", True)
        self.start_minimized_checkbox = self._check(
            "Start minimized to the system tray",
            "Hide the window for OS startup launches. The tray icon must be enabled; manual launches open normally.",
        )
        self.resume_rotation_checkbox = self._check("Automatically resume wallpaper rotation", "Resume rotation after ImageDesk is launched again.")
        self.startup_group.addWidget(self._preference_row(self.launch_startup_checkbox))
        self.startup_group.addWidget(self.launch_startup_status)
        self.startup_group.addWidget(self._preference_row(self.start_minimized_checkbox))
        self.startup_group.addWidget(self._preference_row(self.resume_rotation_checkbox))
        columns.addWidget(self.startup_group, 1, 0, Qt.AlignmentFlag.AlignTop)

        self.notifications_group = SectionCard("Notifications")
        self.notify_conversion_finished_checkbox = self._check("Conversion finishes", "Show one brief tray notification after a successful batch.")
        self.notify_conversion_failed_checkbox = self._check("Conversion fails", "Show a tray notification when conversion has errors.")
        self.notify_wallpaper_failed_checkbox = self._check("Wallpaper cannot be applied", "Show at most one tray notification during a run of failures.")
        for checkbox in (
            self.notify_conversion_finished_checkbox,
            self.notify_conversion_failed_checkbox,
            self.notify_wallpaper_failed_checkbox,
        ):
            self.notifications_group.addWidget(self._preference_row(checkbox))
        columns.addWidget(self.notifications_group, 0, 1, Qt.AlignmentFlag.AlignTop)

        self.magick_group = SectionCard("Dependencies")
        self.magick_edit = QLineEdit()
        self.magick_edit.setPlaceholderText("Leave blank to detect automatically")
        self.magick_edit.setAccessibleName("ImageMagick executable path")
        self.magick_button = QPushButton("Browse…")
        executable_row = QHBoxLayout()
        executable_row.setSpacing(SPACING["sm"])
        executable_row.addWidget(self.magick_edit, 1)
        executable_row.addWidget(self.magick_button)
        self.magick_group.addWidget(self._field_row("Custom executable path", executable_row))

        status_row = QHBoxLayout()
        self.magick_status_indicator = StatusIndicator("Checking ImageMagick…", "running")
        self.magick_status_label = self.magick_status_indicator.label
        self.magick_loader = QProgressBar()
        self.magick_loader.setRange(0, 0)
        self.magick_loader.setTextVisible(False)
        self.magick_loader.setFixedSize(64, 8)
        self.magick_docs_button = QPushButton("Installation guide")
        self.magick_docs_button.setFlat(True)
        self.magick_docs_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.magick_docs_button.hide()
        status_row.addWidget(self.magick_status_indicator, 1)
        status_row.addWidget(self.magick_loader)
        status_row.addWidget(self.magick_docs_button)
        self.magick_group.addLayout(status_row)

        self.magick_version_label = QLabel("Detected version: Checking…")
        self.magick_resolved_path_label = QLabel("Detected executable path: Checking…")
        self.magick_resolved_path_label.setWordWrap(True)
        self.magick_resolved_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.magick_group.addWidget(self.magick_version_label)
        self.magick_group.addWidget(self.magick_resolved_path_label)
        self.recheck_magick_button = QPushButton("Recheck availability")
        recheck_row = QHBoxLayout()
        recheck_row.addStretch(1)
        recheck_row.addWidget(self.recheck_magick_button)
        self.magick_group.addLayout(recheck_row)
        columns.addWidget(self.magick_group, 1, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(columns)

        self.data_group = SectionCard("Data and diagnostics")
        self.settings_folder_button = QPushButton("Open settings folder")
        self.logs_folder_button = QPushButton("Open logs folder")
        self.reset_preferences_button = QPushButton("Reset preferences")
        self.exit_button = QPushButton("Exit ImageDesk")
        self.exit_button.setProperty("variant", "danger")
        self.reset_preferences_button.setProperty("variant", "danger")
        self.uninstall_button = QPushButton("Uninstall ImageDesk…")
        self.uninstall_button.setProperty("variant", "danger")
        self.uninstall_button.setToolTip(
            "Remove the installed app, ImageDesk settings, history, and logs. "
            "Converted images and wallpaper files are kept."
        )
        self.version_label = QLabel(f"ImageDesk version: {__version__}")
        self.version_label.setProperty("secondary", True)
        action_row = QHBoxLayout()
        action_row.setSpacing(SPACING["sm"])
        action_row.addWidget(self.settings_folder_button)
        action_row.addWidget(self.logs_folder_button)
        action_row.addStretch(1)
        action_row.addWidget(self.version_label)
        action_row.addWidget(self.reset_preferences_button)
        action_row.addWidget(self.exit_button)
        self.data_group.addLayout(action_row)
        uninstall_row = QHBoxLayout()
        uninstall_row.addWidget(self.uninstall_button)
        uninstall_row.addStretch(1)
        self.data_group.addLayout(uninstall_row)
        layout.addWidget(self.data_group)
        layout.addStretch(1)

    @staticmethod
    def _check(text: str, description: str) -> QCheckBox:
        checkbox = QCheckBox(text)
        checkbox.setAccessibleName(text)
        checkbox.setToolTip(description)
        checkbox.setProperty("description", description)
        return checkbox

    @staticmethod
    def _preference_row(checkbox: QCheckBox) -> QWidget:
        row = QWidget()
        layout = QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING["xs"])
        description = QLabel(checkbox.property("description"))
        description.setProperty("secondary", True)
        description.setWordWrap(True)
        description.setContentsMargins(24, 0, 0, 0)
        layout.addWidget(checkbox)
        layout.addWidget(description)
        return row

    @staticmethod
    def _info_row(title: str, value: QWidget) -> QWidget:
        row = QWidget()
        layout = QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING["xs"])
        title_label = QLabel(title)
        title_label.setProperty("rowTitle", True)
        layout.addWidget(title_label)
        layout.addWidget(value)
        return row

    @staticmethod
    def _field_row(title: str, control_layout: QHBoxLayout) -> QWidget:
        row = QWidget()
        layout = QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING["xs"])
        title_label = QLabel(title)
        title_label.setProperty("rowTitle", True)
        layout.addWidget(title_label)
        layout.addLayout(control_layout)
        return row
