from __future__ import annotations

from pathlib import Path
from datetime import datetime
import json
import logging
import importlib.metadata

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QListWidget,
    QStyle,
    QSpinBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from imagedesk.core.conversion.converter import preflight_output
from imagedesk.core.conversion.scanner import enumerate_images
from imagedesk.core.models.conversion import ConversionResult
from imagedesk.core.models.settings import AppConfig
from imagedesk.core.wallpaper.scheduler import (
    MAX_INTERVAL_MINUTES,
    MIN_INTERVAL_MINUTES,
    interval_milliseconds,
)
from imagedesk.services.imagemagick import find_magick, validate_magick
from imagedesk.services.logging import write_conversion_failures
from imagedesk.services.settings import save_config
from imagedesk.ui.tray import SystemTrayController
from imagedesk.ui.workers.qt_workers import (
    ConversionWorker,
    ImageMagickCheckWorker,
    ScanWorker,
    WallpaperWorker,
)

IMAGEMAGICK_DOCUMENTATION_URL = "https://imagemagick.org/script/download.php"


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig, config_path: Path) -> None:
        super().__init__()
        self.config_path = config_path
        self.config = config
        self.scan_worker: ScanWorker | None = None
        self.conversion_worker: ConversionWorker | None = None
        self.wallpaper_worker: WallpaperWorker | None = None
        self.magick_check_worker: ImageMagickCheckWorker | None = None
        self.pending_conversion: dict[str, object] | None = None
        self.rotation_paused = False
        self.rotation_due_at = None
        self.exit_requested = False
        self._shutdown_prepared = False
        self.magick_check_timer = QTimer(self)
        self.magick_check_timer.setSingleShot(True)
        self.magick_check_timer.setInterval(350)
        self.magick_check_timer.timeout.connect(self._start_magick_check)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.change_wallpaper_now)
        self.activity_timer = QTimer(self)
        self.activity_timer.setInterval(1000)
        self.activity_timer.timeout.connect(self._refresh_next_change)
        self._build_ui()
        self._create_tray()
        self._loading_widgets = True
        self._load_widgets_from_config()
        self._loading_widgets = False
        self.magick_edit.textChanged.connect(self._queue_magick_check)
        self.interval_spin.valueChanged.connect(self._on_interval_changed)
        self._update_rotation_controls()
        self._queue_magick_check()
        self.refresh_activity()
        self.activity_timer.start()
        QTimer.singleShot(0, self._restore_rotation)

    def _build_ui(self) -> None:
        self.setWindowTitle("ImageDesk")
        self.setMinimumSize(620, 520)
        self.resize(900, 720)

        root = QWidget(self)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        heading = QLabel("ImageDesk")
        heading.setStyleSheet("font-size: 24px; font-weight: 650;")
        subheading = QLabel("Batch image conversion and automatic wallpaper rotation")
        subheading.setStyleSheet("color: palette(mid); font-size: 12px;")
        heading_row = QHBoxLayout()
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        layout.addLayout(heading_row)
        layout.addWidget(subheading)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        layout.addWidget(self.tabs, 1)

        converter_page = self._make_page()
        conversion_layout = QVBoxLayout(converter_page)
        conversion_layout.setSpacing(16)
        paths_group = QGroupBox("Input and output")
        paths_layout = QVBoxLayout(paths_group)
        folder_grid = QGridLayout()
        folder_grid.setHorizontalSpacing(10)
        folder_grid.setVerticalSpacing(10)
        folder_grid.setColumnStretch(1, 1)

        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("Choose the folder containing source images")
        source_button = QPushButton("Browse…")
        source_button.clicked.connect(lambda: self._browse_folder(self.source_edit, "Select source folder"))
        folder_grid.addWidget(QLabel("Source folder"), 0, 0)
        folder_grid.addWidget(self.source_edit, 0, 1)
        folder_grid.addWidget(source_button, 0, 2)

        self.output_edit = QLineEdit()
        self.output_edit.textChanged.connect(self._sync_output_wallpaper_folder)
        self.output_edit.setPlaceholderText("Choose where numbered JPEG files will be saved")
        output_button = QPushButton("Browse…")
        output_button.clicked.connect(lambda: self._browse_folder(self.output_edit, "Select output folder"))
        folder_grid.addWidget(QLabel("Output folder"), 1, 0)
        folder_grid.addWidget(self.output_edit, 1, 1)
        folder_grid.addWidget(output_button, 1, 2)
        paths_layout.addLayout(folder_grid)
        conversion_layout.addWidget(paths_group)

        options_group = QGroupBox("Conversion options")
        options_layout = QGridLayout(options_group)
        options_layout.setHorizontalSpacing(12)
        options_layout.setVerticalSpacing(10)
        self.background_edit = QLineEdit()
        self.background_edit.setMaximumWidth(130)
        self.background_edit.setPlaceholderText("#000000")
        self.color_button = QPushButton("Choose…")
        self.color_button.clicked.connect(self._choose_background_color)
        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(95, 100)
        self.quality_spin.setSuffix(" / 100")
        self.quality_spin.setToolTip("JPEG quality. 98 is the default; higher values create larger files.")
        options_layout.addWidget(QLabel("Transparency background"), 0, 0)
        options_layout.addWidget(self.background_edit, 0, 1)
        options_layout.addWidget(self.color_button, 0, 2)
        options_layout.addWidget(QLabel("JPEG quality"), 0, 3)
        options_layout.addWidget(self.quality_spin, 0, 4)
        animated_label = QLabel("Animated images use their first frame. Images keep their original size.")
        animated_label.setStyleSheet("color: palette(mid);")
        animated_label.setWordWrap(True)
        options_layout.addWidget(animated_label, 1, 0, 1, 5)
        conversion_layout.addWidget(options_group)

        actions_group = QGroupBox("Actions and progress")
        actions_layout = QVBoxLayout(actions_group)
        conversion_actions = QHBoxLayout()
        self.convert_button = QPushButton("Convert images")
        self.convert_button.setDefault(True)
        self.convert_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.convert_button.clicked.connect(self.start_conversion)
        self.cancel_conversion_button = QPushButton("Cancel")
        self.cancel_conversion_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserStop))
        self.cancel_conversion_button.clicked.connect(self.cancel_conversion)
        self.cancel_conversion_button.setEnabled(False)
        self.auto_start_checkbox = QCheckBox("Start wallpaper rotation after a successful conversion")
        conversion_actions.addWidget(self.convert_button)
        conversion_actions.addWidget(self.cancel_conversion_button)
        conversion_actions.addWidget(self.auto_start_checkbox, 1)
        actions_layout.addLayout(conversion_actions)
        self.discovered_label = QLabel("Discovered: —")
        self.completed_label = QLabel("Completed: 0")
        self.failed_label = QLabel("Failed: 0")
        self.current_file_label = QLabel("Current file: —")
        stats_row = QHBoxLayout()
        for stat in (self.discovered_label, self.completed_label, self.failed_label):
            stats_row.addWidget(stat)
        stats_row.addStretch(1)
        actions_layout.addLayout(stats_row)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label = QLabel("Ready")
        self.progress_label.setWordWrap(True)
        self.current_file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        actions_layout.addWidget(self.progress_bar)
        actions_layout.addWidget(self.current_file_label)
        actions_layout.addWidget(self.progress_label)
        conversion_layout.addWidget(actions_group)
        conversion_layout.addStretch(1)
        self.tabs.addTab(self._scroll_page(converter_page), self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon), "Converter")

        wallpaper_page = self._make_page()
        wallpaper_layout = QVBoxLayout(wallpaper_page)
        wallpaper_layout.setSpacing(16)
        wallpaper_group = QGroupBox("Wallpaper source")
        wallpaper_source_layout = QVBoxLayout(wallpaper_group)
        self.use_output_checkbox = QCheckBox("Use the Converter output folder")
        self.use_output_checkbox.toggled.connect(self._on_use_output_toggled)
        wallpaper_source_layout.addWidget(self.use_output_checkbox)
        wallpaper_folder_grid = QGridLayout()
        wallpaper_folder_grid.setColumnStretch(1, 1)
        self.wallpaper_edit = QLineEdit()
        self.wallpaper_edit.setPlaceholderText("Choose a folder containing wallpaper images")
        self.wallpaper_browse_button = QPushButton("Browse…")
        self.wallpaper_browse_button.clicked.connect(lambda: self._browse_folder(self.wallpaper_edit, "Select wallpaper folder"))
        wallpaper_folder_grid.addWidget(QLabel("Wallpaper folder"), 0, 0)
        wallpaper_folder_grid.addWidget(self.wallpaper_edit, 0, 1)
        wallpaper_folder_grid.addWidget(self.wallpaper_browse_button, 0, 2)
        wallpaper_source_layout.addLayout(wallpaper_folder_grid)
        wallpaper_layout.addWidget(wallpaper_group)

        rotation_group = QGroupBox("Rotation settings")
        rotation_layout = QVBoxLayout(rotation_group)
        interval_row = QHBoxLayout()
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(MIN_INTERVAL_MINUTES, MAX_INTERVAL_MINUTES)
        self.interval_spin.setSuffix(" minutes")
        self.start_mode_combo = QComboBox()
        self.start_mode_combo.addItem("Change immediately, then wait", True)
        self.start_mode_combo.addItem("Wait for the first interval", False)
        interval_row.addWidget(QLabel("Change interval"))
        interval_row.addWidget(self.interval_spin)
        interval_row.addSpacing(16)
        interval_row.addWidget(QLabel("When starting"))
        interval_row.addWidget(self.start_mode_combo, 1)
        rotation_layout.addLayout(interval_row)
        wallpaper_actions = QGridLayout()
        wallpaper_actions.setSpacing(8)
        self.start_button = QPushButton("Start")
        self.pause_button = QPushButton("Pause")
        self.resume_button = QPushButton("Resume")
        self.stop_button = QPushButton("Stop")
        self.change_now_button = QPushButton("Change wallpaper now")
        self.start_button.clicked.connect(self.start_rotation)
        self.pause_button.clicked.connect(self.pause_rotation)
        self.resume_button.clicked.connect(self.resume_rotation)
        self.stop_button.clicked.connect(self.stop_rotation)
        self.change_now_button.clicked.connect(self.change_wallpaper_now)
        wallpaper_actions.addWidget(self.start_button, 0, 0)
        wallpaper_actions.addWidget(self.pause_button, 0, 1)
        wallpaper_actions.addWidget(self.resume_button, 0, 2)
        wallpaper_actions.addWidget(self.stop_button, 0, 3)
        wallpaper_actions.addWidget(self.change_now_button, 1, 0, 1, 4)
        rotation_layout.addLayout(wallpaper_actions)
        wallpaper_layout.addWidget(rotation_group)

        current_group = QGroupBox("Current wallpaper")
        current_layout = QHBoxLayout(current_group)
        self.wallpaper_preview = QLabel("No wallpaper applied this session")
        self.wallpaper_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wallpaper_preview.setMinimumSize(180, 120)
        self.wallpaper_preview.setMaximumSize(260, 180)
        self.wallpaper_preview.setStyleSheet("background: palette(base); border-radius: 8px;")
        current_details = QVBoxLayout()
        self.current_wallpaper_label = QLabel("No wallpaper selected")
        self.current_wallpaper_label.setWordWrap(True)
        self.current_wallpaper_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.rotation_status = QLabel("Rotation is stopped")
        self.rotation_status.setWordWrap(True)
        self.next_change_label = QLabel("Next change: —")
        current_details.addWidget(self.current_wallpaper_label)
        current_details.addWidget(self.rotation_status)
        current_details.addWidget(self.next_change_label)
        current_details.addStretch(1)
        current_layout.addWidget(self.wallpaper_preview)
        current_layout.addLayout(current_details, 1)
        wallpaper_layout.addWidget(current_group)
        wallpaper_layout.addStretch(1)
        self.tabs.addTab(self._scroll_page(wallpaper_page), self.style().standardIcon(QStyle.StandardPixmap.SP_DesktopIcon), "Wallpaper")

        settings_page = self._make_page()
        settings_layout = QVBoxLayout(settings_page)
        settings_layout.setSpacing(16)
        app_settings = QGroupBox("Application behavior")
        app_settings_layout = QFormLayout(app_settings)
        self.tray_checkbox = QCheckBox("Minimize or close to the system tray")
        app_settings_layout.addRow(self.tray_checkbox)
        tray_note = QLabel("When enabled, closing the window keeps ImageDesk and wallpaper rotation running in the tray.")
        tray_note.setWordWrap(True)
        tray_note.setStyleSheet("color: palette(mid);")
        app_settings_layout.addRow(tray_note)
        settings_layout.addWidget(app_settings)

        magick_group = QGroupBox("ImageMagick")
        magick_layout = QVBoxLayout(magick_group)
        magick_row = QGridLayout()
        self.magick_edit = QLineEdit()
        self.magick_edit.setPlaceholderText("Automatic detection from PATH")
        magick_button = QPushButton("Browse…")
        magick_button.clicked.connect(self._browse_magick)
        magick_row.addWidget(QLabel("ImageMagick executable"), 0, 0)
        magick_row.addWidget(self.magick_edit, 0, 1)
        magick_row.addWidget(magick_button, 0, 2)
        magick_layout.addLayout(magick_row)

        magick_status_row = QHBoxLayout()
        self.magick_status_icon = QLabel()
        self.magick_status_icon.setFixedWidth(20)
        self.magick_status_label = QLabel("Checking ImageMagick…")
        self.magick_status_label.setWordWrap(True)
        self.magick_loader = QProgressBar()
        self.magick_loader.setRange(0, 0)
        self.magick_loader.setTextVisible(False)
        self.magick_loader.setFixedSize(72, 8)
        self.magick_docs_button = QPushButton("Installation guide")
        self.magick_docs_button.setFlat(True)
        self.magick_docs_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogHelpButton))
        self.magick_docs_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.magick_docs_button.clicked.connect(self._open_magick_documentation)
        self.magick_docs_button.hide()
        magick_status_row.addWidget(self.magick_status_icon)
        magick_status_row.addWidget(self.magick_status_label, 1)
        magick_status_row.addWidget(self.magick_loader)
        magick_status_row.addWidget(self.magick_docs_button)
        magick_layout.addLayout(magick_status_row)
        settings_layout.addWidget(magick_group)
        settings_layout.addStretch(1)
        self.tabs.addTab(self._scroll_page(settings_page), self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView), "Settings")

        activity_page = self._make_page()
        activity_layout = QVBoxLayout(activity_page)
        activity_layout.setSpacing(14)
        activity_top = QHBoxLayout()
        activity_top.addWidget(QLabel("Recent sessions, wallpaper changes, and diagnostics"), 1)
        refresh_activity = QPushButton("Refresh")
        refresh_activity.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
        refresh_activity.clicked.connect(self.refresh_activity)
        activity_top.addWidget(refresh_activity)
        activity_layout.addLayout(activity_top)
        self.conversion_history = QListWidget()
        self.conversion_history.setMinimumHeight(110)
        self.wallpaper_history = QListWidget()
        self.wallpaper_history.setMinimumHeight(90)
        self.error_history = QListWidget()
        self.error_history.setMinimumHeight(90)
        for title, widget in (("Conversion history", self.conversion_history), ("Wallpaper activity", self.wallpaper_history), ("Recent errors", self.error_history)):
            activity_layout.addWidget(QLabel(title))
            activity_layout.addWidget(widget)
        diagnostics_group = QGroupBox("Diagnostics")
        diagnostics_layout = QVBoxLayout(diagnostics_group)
        self.activity_magick_label = QLabel("ImageMagick status: Checking…")
        self.version_label = QLabel("ImageDesk version: 1.0.0")
        self.log_path_label = QLabel("")
        self.log_path_label.setWordWrap(True)
        self.log_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        diagnostics_layout.addWidget(self.activity_magick_label)
        diagnostics_layout.addWidget(self.version_label)
        diagnostics_layout.addWidget(self.log_path_label)
        activity_layout.addWidget(diagnostics_group)
        self.tabs.addTab(self._scroll_page(activity_page), self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogInfoView), "Activity")
        self.tabs.currentChanged.connect(lambda _index: self.refresh_activity())

        footer = QHBoxLayout()
        self.app_status = QLabel("Ready")
        self.app_status.setWordWrap(True)
        self.open_output_button = QPushButton("Open output folder")
        self.open_output_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon))
        self.open_output_button.clicked.connect(self.open_output_folder)
        footer.addWidget(self.app_status, 1)
        footer.addWidget(self.open_output_button)
        layout.addLayout(footer)

        self.setCentralWidget(root)
        self.setStyleSheet("""
            QMainWindow, QWidget { background-color: #171a20; color: #e6e9ef; }
            QTabWidget::pane { border: 0; }
            QTabBar::tab { background: #20242c; color: #aeb6c4; padding: 10px 18px; margin-right: 4px; border-radius: 6px; }
            QTabBar::tab:selected { background: #303846; color: #ffffff; font-weight: 600; }
            QGroupBox { background: #1e222a; border: 1px solid #303641; border-radius: 9px; margin-top: 12px; padding: 14px 12px 12px; font-weight: 600; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; color: #dce2eb; }
            QPushButton { background: #2a303a; border: 1px solid #3b4350; border-radius: 6px; padding: 7px 12px; }
            QPushButton:hover { background: #353d49; }
            QPushButton:pressed { background: #414b5a; }
            QPushButton:disabled { color: #737b88; background: #22262d; }
            QLineEdit, QSpinBox, QComboBox, QListWidget { background: #14171c; border: 1px solid #363d48; border-radius: 5px; padding: 6px; selection-background-color: #42618d; }
            QProgressBar { border: 0; border-radius: 4px; background: #2b3038; height: 8px; text-align: center; }
            QProgressBar::chunk { background: #6b9fe8; border-radius: 4px; }
            QScrollArea { border: 0; background: transparent; }
            QScrollArea > QWidget > QWidget { background: #171a20; }
        """)

    def _make_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("tabPage")
        return page

    def _scroll_page(self, page: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        page.layout().setContentsMargins(4, 6, 4, 10)
        scroll.setWidget(page)
        return scroll

    def _create_tray(self) -> None:
        self.tray_controller = SystemTrayController(self)
        self.tray = self.tray_controller.icon
        if self.tray is None:
            self.app_status.setText("System tray is unavailable; the app will stay open in the taskbar.")
            return
        self.tray_controller.show_requested.connect(self.show_window)
        self.tray_controller.change_wallpaper_requested.connect(self.change_wallpaper_now)
        self.tray_controller.toggle_rotation_requested.connect(self._tray_toggle_rotation)
        self.tray_controller.exit_requested.connect(self.exit_app)

    def _load_widgets_from_config(self) -> None:
        self.source_edit.setText(self.config.source_dir)
        self.output_edit.setText(self.config.output_dir)
        self.background_edit.setText(self.config.background_color)
        self.quality_spin.setValue(self.config.jpeg_quality)
        self.magick_edit.setText(self.config.imagemagick_path)
        self.auto_start_checkbox.setChecked(self.config.start_rotation_after_conversion)
        self.use_output_checkbox.setChecked(not bool(self.config.wallpaper_dir.strip()))
        self.wallpaper_edit.setText(self.config.wallpaper_dir or self.config.output_dir)
        self.interval_spin.setValue(self.config.interval_minutes)
        index = self.start_mode_combo.findData(self.config.start_immediately)
        self.start_mode_combo.setCurrentIndex(max(index, 0))
        self.tray_checkbox.setChecked(self.config.minimize_to_tray)
        self._on_use_output_toggled(self.use_output_checkbox.isChecked())
        if self.config.last_wallpaper and Path(self.config.last_wallpaper).is_file():
            self.current_wallpaper_label.setText(self.config.last_wallpaper)
            pixmap = QPixmap(self.config.last_wallpaper)
            if not pixmap.isNull():
                self.wallpaper_preview.setPixmap(pixmap.scaled(
                    self.wallpaper_preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ))

    def _save_widget_settings(self) -> None:
        self.config.source_dir = self.source_edit.text().strip()
        self.config.output_dir = self.output_edit.text().strip()
        self.config.background_color = self.background_edit.text().strip() or "#000000"
        self.config.jpeg_quality = self.quality_spin.value()
        self.config.imagemagick_path = self.magick_edit.text().strip()
        self.config.start_rotation_after_conversion = self.auto_start_checkbox.isChecked()
        self.config.wallpaper_dir = "" if self.use_output_checkbox.isChecked() else self.wallpaper_edit.text().strip()
        self.config.interval_minutes = self.interval_spin.value()
        self.config.start_immediately = bool(self.start_mode_combo.currentData())
        self.config.minimize_to_tray = self.tray_checkbox.isChecked()
        try:
            save_config(self.config, self.config_path)
        except OSError as exc:
            self.app_status.setText(f"Could not save settings: {exc}")

    def _browse_folder(self, target: QLineEdit, title: str) -> None:
        current = target.text().strip()
        start = current if current and Path(current).is_dir() else str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, title, start, QFileDialog.Option.ShowDirsOnly)
        if folder:
            target.setText(folder)
            self._save_widget_settings()

    def _browse_magick(self) -> None:
        current = self.magick_edit.text().strip()
        start = str(Path(current).parent) if current else str(Path.home())
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Select ImageMagick executable",
            start,
            "ImageMagick executable (magick.exe magick);;All files (*)",
        )
        if file_name:
            self.magick_edit.setText(file_name)
            self._save_widget_settings()

    def _queue_magick_check(self, _value: str = "") -> None:
        self.magick_status_icon.setText("")
        self.magick_status_label.setText("Checking ImageMagick…")
        self.magick_status_label.setToolTip("")
        self.magick_loader.show()
        self.magick_docs_button.hide()
        self.magick_check_timer.start()

    def _start_magick_check(self) -> None:
        if self.magick_check_worker and self.magick_check_worker.isRunning():
            return
        hint = self.magick_edit.text().strip()
        worker = ImageMagickCheckWorker(hint)
        worker.completed.connect(self._on_magick_check_completed)
        worker.finished.connect(lambda: self._on_magick_check_finished(worker))
        self.magick_check_worker = worker
        worker.start()

    def _on_magick_check_completed(
        self, hint: str, available: bool, version: str, error: str
    ) -> None:
        if hint != self.magick_edit.text().strip():
            return
        self.magick_loader.hide()
        self.magick_docs_button.setVisible(not available)
        if available:
            version_text = version.strip()
            if "ImageMagick" in version_text:
                version_text = version_text.split("ImageMagick", 1)[1].strip()
            elif version_text.startswith("Version:"):
                version_text = version_text.removeprefix("Version:").strip()
            version_text = version_text.split()[0] if version_text else "available"
            self.magick_status_icon.setText("✓")
            self.magick_status_icon.setStyleSheet("color: #218739; font-weight: 700;")
            self.magick_status_label.setText(f"ImageMagick ready · version {version_text}")
            self.magick_status_label.setToolTip(version)
        else:
            missing = not find_magick(hint)
            self.magick_status_icon.setText("!")
            self.magick_status_icon.setStyleSheet("color: #b26a00; font-weight: 700;")
            self.magick_status_label.setText(
                "ImageMagick not found" if missing else "ImageMagick could not be verified"
            )
            self.magick_status_label.setToolTip(error or "Select a valid ImageMagick executable.")
        self.refresh_activity()

    def _on_magick_check_finished(self, worker: ImageMagickCheckWorker) -> None:
        if self.magick_check_worker is worker:
            self.magick_check_worker = None
        worker.deleteLater()
        if worker.executable_hint != self.magick_edit.text().strip():
            self._queue_magick_check()

    def _open_magick_documentation(self) -> None:
        if not QDesktopServices.openUrl(QUrl(IMAGEMAGICK_DOCUMENTATION_URL)):
            self.app_status.setText("Could not open the ImageMagick installation guide.")

    def _choose_background_color(self) -> None:
        current = QColor(self.background_edit.text().strip() or "#000000")
        chosen = QColorDialog.getColor(current, self, "Transparency background")
        if chosen.isValid():
            self.background_edit.setText(chosen.name())
            self._save_widget_settings()

    def _on_interval_changed(self, minutes: int) -> None:
        self.config.interval_minutes = minutes
        if self.config.rotation_enabled and not self.rotation_paused:
            self.timer.start(interval_milliseconds(minutes))
            self.rotation_due_at = datetime.now().astimezone().timestamp() + minutes * 60
            self._refresh_next_change()
        self._save_widget_settings()

    def _sync_output_wallpaper_folder(self, value: str) -> None:
        if hasattr(self, "use_output_checkbox") and self.use_output_checkbox.isChecked():
            self.wallpaper_edit.setText(value)

    def _on_use_output_toggled(self, checked: bool) -> None:
        self.wallpaper_edit.setEnabled(not checked)
        self.wallpaper_browse_button.setEnabled(not checked)
        if checked:
            self.wallpaper_edit.setText(self.output_edit.text().strip())
        if not getattr(self, "_loading_widgets", False):
            self._save_widget_settings()

    def _restore_rotation(self) -> None:
        if not self.config.rotation_enabled:
            return
        if not Path(self.config.effective_wallpaper_dir).is_dir():
            self.rotation_status.setText(
                "Rotation is enabled but the wallpaper folder is unavailable. Choose a valid folder and press Start."
            )
            self.config.rotation_enabled = False
            self.config.rotation_paused = False
            self._save_widget_settings()
            return
        self.rotation_paused = self.config.rotation_paused
        if not self.rotation_paused:
            self.timer.start(interval_milliseconds(self.config.interval_minutes))
            self.rotation_due_at = datetime.now().astimezone().timestamp() + self.config.interval_minutes * 60
            if self.config.start_immediately:
                self.change_wallpaper_now(silent=True)
            self.rotation_status.setText(
                f"Rotation restored. Next change in {self.config.interval_minutes} minute(s)."
            )
        else:
            self.rotation_status.setText("Wallpaper rotation was paused and remains paused.")
        self._update_rotation_controls()

    def _resolved_wallpaper_folder(self) -> str:
        return self.output_edit.text().strip() if self.use_output_checkbox.isChecked() else self.wallpaper_edit.text().strip()

    def start_conversion(self) -> None:
        if (self.scan_worker and self.scan_worker.isRunning()) or (
            self.conversion_worker and self.conversion_worker.isRunning()
        ):
            return
        self._save_widget_settings()
        source_text = self.source_edit.text().strip()
        output_text = self.output_edit.text().strip()
        if not source_text or not output_text:
            QMessageBox.warning(self, "Folder required", "Select both a source folder and an output folder.")
            return
        source = Path(source_text).expanduser().resolve()
        output = Path(output_text).expanduser().resolve()
        if source == output:
            QMessageBox.warning(self, "Invalid folders", "The source and output folders must be different.")
            return
        if not source.is_dir():
            QMessageBox.warning(self, "Source folder unavailable", f"The source folder does not exist:\n{source}")
            return
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Could not create output folder", str(exc))
            return

        background_color = QColor(self.background_edit.text().strip() or "#000000")
        if not background_color.isValid():
            QMessageBox.warning(self, "Invalid background color", "Enter a valid color such as #000000, #ffffff or black.")
            return

        executable = find_magick(self.magick_edit.text())
        if not executable:
            QMessageBox.critical(
                self,
                "ImageMagick not found",
                "ImageDesk needs ImageMagick to convert files.\n\n"
                "Install ImageMagick from https://imagemagick.org/script/download.php#windows, "
                "ensure the magick executable is on PATH, or browse to magick.exe below.",
            )
            return
        valid, version = validate_magick(executable)
        if not valid:
            QMessageBox.critical(self, "ImageMagick could not start", version)
            return

        self.pending_conversion = {
            "source": source,
            "output": output,
            "executable": executable,
            "background_color": background_color.name(),
            "quality": self.quality_spin.value(),
        }
        self.progress_bar.setRange(0, 0)
        self.progress_label.setText(f"Scanning images in {source}…")
        self.app_status.setText("Scanning source images and checking output conflicts…")
        self.convert_button.setEnabled(False)
        self.cancel_conversion_button.setEnabled(True)
        self.discovered_label.setText("Discovered: scanning…")
        self.completed_label.setText("Completed: 0")
        self.failed_label.setText("Failed: 0")
        self.current_file_label.setText("Current file: Preparing…")
        self.scan_worker = ScanWorker(str(source), str(output))
        self.scan_worker.completed.connect(self._on_scan_completed)
        self.scan_worker.start()

    def _on_scan_completed(
        self,
        images: list[Path],
        previous: list[str],
        collisions: list[str],
        error: str,
        cancelled: bool,
    ) -> None:
        if cancelled:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText("Source scan cancelled")
            self.app_status.setText("Conversion scan cancelled.")
            return
        if error:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText("Could not scan source folder")
            QMessageBox.critical(self, "Could not scan source folder", error)
            return
        if not images:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText("No supported images found")
            self.app_status.setText("No supported images found.")
            QMessageBox.information(self, "No images found", "No supported image files were found in the source folder.")
            return
        if collisions:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText(f"Found {len(collisions)} output name conflict(s)")
            QMessageBox.warning(
                self,
                "Output files already exist",
                "ImageDesk will not overwrite files it did not create. Rename or move these conflicting files, then retry:\n\n"
                + "\n".join(collisions[:12]),
            )
            return

        allow_replace = False
        if previous:
            answer = QMessageBox.question(
                self,
                "Replace previous conversion batch?",
                f"The output folder contains {len(previous)} file(s) from the previous ImageDesk batch.\n\n"
                "Replace that generated batch with the new conversion? Unrelated files will be kept.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.convert_button.setEnabled(True)
                self.cancel_conversion_button.setEnabled(False)
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(0)
                self.progress_label.setText("Conversion cancelled")
                self.app_status.setText("Conversion cancelled before processing.")
                return
            allow_replace = True

        pending = self.pending_conversion or {}
        source = pending.get("source")
        output = pending.get("output")
        executable = pending.get("executable")
        if not isinstance(source, Path) or not isinstance(output, Path) or not isinstance(executable, str):
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            QMessageBox.critical(self, "Conversion state lost", "The conversion settings could not be restored. Try again.")
            return
        self.progress_bar.setRange(0, len(images))
        self.progress_bar.setValue(0)
        self.discovered_label.setText(f"Discovered: {len(images)}")
        self.completed_label.setText("Completed: 0")
        self.failed_label.setText("Failed: 0")
        self.current_file_label.setText("Current file: Preparing…")
        self.progress_label.setText(f"Found {len(images)} image(s). Starting conversion…")
        self.conversion_worker = ConversionWorker(
            images=images,
            source_dir=str(source),
            output_dir=str(output),
            executable=executable,
            background_color=str(pending.get("background_color", "#000000")),
            quality=int(pending.get("quality", 98)),
            allow_replace_previous=allow_replace,
        )
        self.conversion_worker.progress.connect(self._on_conversion_progress)
        self.conversion_worker.completed.connect(self._on_conversion_completed)
        self.conversion_worker.start()

    def cancel_conversion(self) -> None:
        if self.scan_worker and self.scan_worker.isRunning():
            self.scan_worker.cancel()
            self.progress_label.setText("Cancelling source scan…")
        elif self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.progress_label.setText("Cancelling conversion…")
        else:
            return
        self.cancel_conversion_button.setEnabled(False)

    def _on_conversion_progress(
        self, current: int, total: int, filename: str, converted: int, failed: int
    ) -> None:
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(current)
        self.discovered_label.setText(f"Discovered: {total}")
        self.completed_label.setText(f"Completed: {converted}")
        self.failed_label.setText(f"Failed: {failed}")
        self.current_file_label.setText(f"Current file: {filename}")
        self.progress_label.setText(
            f"Processed {current}/{total} · Converted {converted} · Failed {failed}\n{filename}"
        )

    def _on_conversion_completed(self, result: ConversionResult) -> None:
        self.convert_button.setEnabled(True)
        self.cancel_conversion_button.setEnabled(False)
        self.discovered_label.setText(f"Discovered: {result.discovered}")
        self.completed_label.setText(f"Completed: {result.converted}")
        self.failed_label.setText(f"Failed: {result.failed}")
        self.current_file_label.setText("Current file: —")
        self._record_activity({
            "kind": "conversion", "at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "discovered": result.discovered, "converted": result.converted,
            "failed": result.failed, "output_dir": result.output_dir,
            "cancelled": result.cancelled, "error": result.error,
        })
        if result.cancelled:
            self.progress_label.setText(
                f"Conversion cancelled · Converted {result.converted} · Failed {result.failed}"
            )
            self.app_status.setText("Conversion cancelled; the previous output batch was left unchanged.")
            return

        self.progress_bar.setRange(0, max(result.discovered, 1))
        self.progress_bar.setValue(result.discovered if not result.error else min(result.converted + result.failed, result.discovered))
        summary = (
            f"Finished · Discovered {result.discovered} · Converted {result.converted} · Failed {result.failed}"
        )
        if result.error:
            summary += f"\nOutput was not fully committed: {result.error}"
        self.progress_label.setText(summary)
        self.app_status.setText(summary.replace("\n", " "))

        if result.failures:
            log_path = write_conversion_failures(result, self.config_path.parent)
            sample = "\n".join(f"• {Path(name).name}: {error[:180]}" for name, error in result.failures[:4])
            message = (
                f"Converted {result.converted} of {result.discovered} images. "
                f"{result.failed} image(s) failed.\n\n{sample}\n\nFull error details: {log_path}"
            )
            if self.isVisible():
                QMessageBox.warning(self, "Conversion finished with errors", message)
            elif self.tray:
                self.tray.showMessage("Conversion finished with errors", message[:900], QSystemTrayIcon.MessageIcon.Warning, 6000)
        elif result.error:
            if self.isVisible():
                QMessageBox.critical(self, "Conversion could not be completed", result.error)
            elif self.tray:
                self.tray.showMessage("Conversion could not be completed", result.error[:900], QSystemTrayIcon.MessageIcon.Warning, 6000)
        else:
            message = (
                f"Discovered: {result.discovered}\nConverted: {result.converted}\nFailed: {result.failed}\n\n"
                f"Output folder:\n{result.output_dir}"
            )
            if self.isVisible():
                QMessageBox.information(self, "Conversion complete", message)
            elif self.tray:
                self.tray.showMessage("Conversion complete", f"Converted {result.converted} image(s).", QSystemTrayIcon.MessageIcon.Information, 4000)

        if result.converted > 0 and self.auto_start_checkbox.isChecked():
            self.use_output_checkbox.setChecked(True)
            self.start_rotation()

    def _save_rotation_settings(self) -> None:
        self._save_widget_settings()
        self.config.interval_minutes = self.interval_spin.value()
        self.config.start_immediately = bool(self.start_mode_combo.currentData())
        self.config.rotation_enabled = self.timer.isActive() or self.rotation_paused
        self.config.rotation_paused = self.rotation_paused
        save_config(self.config, self.config_path)

    def start_rotation(self) -> None:
        self._save_widget_settings()
        folder = Path(self._resolved_wallpaper_folder()).expanduser()
        if not folder.is_dir():
            QMessageBox.warning(self, "Wallpaper folder unavailable", f"Select an existing folder:\n{folder}")
            return
        self.config.rotation_enabled = True
        self.rotation_paused = False
        self.config.rotation_paused = False
        self.timer.start(interval_milliseconds(self.interval_spin.value()))
        self.rotation_due_at = datetime.now().astimezone().timestamp() + self.interval_spin.value() * 60
        self._save_rotation_settings()
        if self.config.start_immediately:
            self.change_wallpaper_now(silent=True)
        self.rotation_status.setText(f"Rotation is running · interval: {self.interval_spin.value()} minute(s).")
        self._update_rotation_controls()

    def pause_rotation(self) -> None:
        if not self.config.rotation_enabled or self.rotation_paused:
            return
        self.timer.stop()
        self.rotation_due_at = None
        self.rotation_paused = True
        self._refresh_next_change()
        self._save_rotation_settings()
        self.rotation_status.setText("Rotation is paused.")
        self._update_rotation_controls()

    def resume_rotation(self) -> None:
        if not self.config.rotation_enabled or not self.rotation_paused:
            return
        self.rotation_paused = False
        self.timer.start(interval_milliseconds(self.interval_spin.value()))
        self.rotation_due_at = datetime.now().astimezone().timestamp() + self.interval_spin.value() * 60
        self._refresh_next_change()
        self._save_rotation_settings()
        self.rotation_status.setText("Rotation resumed; the next change is due after one full interval.")
        self._update_rotation_controls()

    def stop_rotation(self) -> None:
        self.timer.stop()
        self.rotation_due_at = None
        self.rotation_paused = False
        self.config.rotation_paused = False
        self.config.rotation_enabled = False
        self._save_rotation_settings()
        self.rotation_status.setText("Rotation is stopped.")
        self._refresh_next_change()
        self._update_rotation_controls()

    def change_wallpaper_now(self, silent: bool = False) -> None:
        if self.wallpaper_worker and self.wallpaper_worker.isRunning():
            if not silent:
                self.app_status.setText("A wallpaper change is already in progress.")
            return
        self._save_widget_settings()
        folder = self._resolved_wallpaper_folder()
        if not folder:
            if not silent:
                QMessageBox.warning(self, "Wallpaper folder required", "Choose a wallpaper folder first.")
            return
        self.wallpaper_worker = WallpaperWorker(folder, self.config.last_wallpaper)
        self.wallpaper_worker.completed.connect(self._on_wallpaper_completed)
        self.wallpaper_worker.start()
        self.app_status.setText("Selecting and applying a random wallpaper…")

    def _on_wallpaper_completed(self, path: str, error: str) -> None:
        if error:
            self.rotation_status.setText(f"Wallpaper change failed: {error}")
            self.app_status.setText("Wallpaper change failed.")
            if not self.config.rotation_enabled and self.isVisible():
                QMessageBox.warning(self, "Could not change wallpaper", error)
            elif self.tray and self.tray.isVisible():
                self.tray.showMessage("Wallpaper change failed", error[:900], QSystemTrayIcon.MessageIcon.Warning, 6000)
            return
        self.config.last_wallpaper = path
        self._save_widget_settings()
        changed_at = datetime.now().astimezone()
        self._record_activity({"kind": "wallpaper", "at": changed_at.isoformat(timespec="seconds"), "path": path})
        self.current_wallpaper_label.setText(path)
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            self.wallpaper_preview.setPixmap(pixmap.scaled(
                self.wallpaper_preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
        self.rotation_due_at = (
            changed_at.timestamp() + self.interval_spin.value() * 60
            if self.config.rotation_enabled and not self.rotation_paused else None
        )
        self._refresh_next_change()
        self.rotation_status.setText(f"Current wallpaper: {Path(path).name}")
        self.app_status.setText(f"Wallpaper changed to {Path(path).name}")

    def _update_rotation_controls(self) -> None:
        running = self.config.rotation_enabled and not self.rotation_paused
        enabled = self.config.rotation_enabled
        self.start_button.setEnabled(not enabled)
        self.pause_button.setEnabled(running)
        self.resume_button.setEnabled(enabled and self.rotation_paused)
        self.stop_button.setEnabled(enabled)
        if self.tray_controller.rotation_action:
            self.tray_controller.rotation_action.setText(
                "Resume rotation" if self.rotation_paused else "Pause rotation"
            )
            self.tray_controller.rotation_action.setEnabled(enabled)
        self._refresh_next_change()

    def _refresh_next_change(self) -> None:
        if not self.config.rotation_enabled:
            text = "Next change: —"
        elif self.rotation_paused:
            text = "Next change: paused"
        elif self.rotation_due_at is None:
            text = f"Next change: in {self.interval_spin.value()} minute(s)"
        else:
            remaining = max(0, int(self.rotation_due_at - datetime.now().astimezone().timestamp()))
            text = f"Next change: in {remaining // 60:02d}:{remaining % 60:02d}"
        self.next_change_label.setText(text)

    @property
    def activity_file(self) -> Path:
        return self.config_path.parent / "activity.jsonl"

    def _record_activity(self, entry: dict[str, object]) -> None:
        try:
            self.activity_file.parent.mkdir(parents=True, exist_ok=True)
            with self.activity_file.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as exc:
            logging.getLogger(__name__).warning("Could not write ImageDesk activity: %s", exc)
        self.refresh_activity()

    def refresh_activity(self) -> None:
        self.conversion_history.clear()
        self.wallpaper_history.clear()
        self.error_history.clear()
        records = []
        try:
            for line in self.activity_file.read_text(encoding="utf-8").splitlines():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        except OSError:
            pass
        for item in reversed(records[-200:]):
            at = item.get("at", "Unknown time")
            if item.get("kind") == "conversion":
                self.conversion_history.addItem(
                    f"{at}  ·  {item.get('converted', 0)}/{item.get('discovered', 0)} converted  ·  "
                    f"{item.get('failed', 0)} failed  ·  {item.get('output_dir', '')}"
                )
                if item.get("error"):
                    self.error_history.addItem(f"{at}  ·  Conversion: {item['error']}")
            elif item.get("kind") == "wallpaper":
                self.wallpaper_history.addItem(f"{at}  ·  {item.get('path', '')}")
        error_log = self.config_path.parent / "conversion-errors.log"
        if error_log.is_file():
            try:
                lines = [line.strip() for line in error_log.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
                for line in lines[-12:]:
                    self.error_history.addItem(line[:500])
            except OSError:
                pass
        self.log_path_label.setText(f"Activity: {self.activity_file}\nConversion error log: {error_log}")
        self.activity_magick_label.setText(f"ImageMagick status: {self.magick_status_label.text()}")
        try:
            version = importlib.metadata.version("imagedesk")
        except importlib.metadata.PackageNotFoundError:
            version = "1.0.0"
        self.version_label.setText(f"ImageDesk version: {version}")

    def _tray_toggle_rotation(self) -> None:
        if self.rotation_paused:
            self.resume_rotation()
        elif self.config.rotation_enabled:
            self.pause_rotation()
        else:
            self.start_rotation()

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def open_output_folder(self) -> None:
        folder = Path(self.output_edit.text().strip()).expanduser()
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))
        else:
            QMessageBox.information(self, "Folder not found", f"The output folder does not exist:\n{folder}")

    def exit_app(self) -> None:
        self.exit_requested = True
        if not self._prepare_for_shutdown("exit"):
            self.exit_requested = False
            return
        if self.tray:
            self.tray.hide()
        self.close()
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        if not self.exit_requested and self.tray and self.tray.isVisible() and self.tray_checkbox.isChecked():
            self._save_widget_settings()
            self.hide()
            self.tray.showMessage(
                "ImageDesk is still running",
                "Wallpaper rotation continues in the system tray.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
            event.ignore()
            return

        if self.exit_requested and self._shutdown_prepared:
            event.accept()
            return
        if not self._prepare_for_shutdown("close"):
            event.ignore()
            return
        event.accept()
        QTimer.singleShot(0, QApplication.quit)

    def _prepare_for_shutdown(self, action: str) -> bool:
        if self._shutdown_prepared:
            return True
        subject = "exit ImageDesk" if action == "exit" else "close ImageDesk"
        if self.magick_check_worker and self.magick_check_worker.isRunning():
            if not self.magick_check_worker.wait(16_000):
                QMessageBox.warning(
                    self,
                    "ImageMagick check still running",
                    "The ImageMagick status check has not finished yet. Try closing again shortly.",
                )
                return False
        if self.scan_worker and self.scan_worker.isRunning():
            answer = QMessageBox.question(
                self,
                "Scanning in progress",
                f"Cancel the source scan and {subject}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
            self.scan_worker.cancel()
            if not self.scan_worker.wait(5000):
                QMessageBox.warning(self, "Still scanning", "The source scan has not stopped yet.")
                return False
        if self.conversion_worker and self.conversion_worker.isRunning():
            answer = QMessageBox.question(
                self,
                "Conversion in progress",
                f"Cancel the current conversion and {subject}? The current ImageMagick process will be stopped.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
            self.conversion_worker.cancel()
            if not self.conversion_worker.wait(7000):
                QMessageBox.warning(self, "Still stopping", "ImageMagick has not stopped yet.")
                return False
        if self.wallpaper_worker and self.wallpaper_worker.isRunning():
            if not self.wallpaper_worker.wait(17000):
                QMessageBox.warning(self, "Wallpaper operation still running", "The wallpaper operation has not stopped yet.")
                return False
        self.timer.stop()
        self.config.rotation_enabled = False
        self.config.rotation_paused = False
        self.rotation_paused = False
        self._save_widget_settings()
        self._shutdown_prepared = True
        return True
