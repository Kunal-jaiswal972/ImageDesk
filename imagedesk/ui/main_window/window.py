from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QStyle,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
)

from imagedesk.core.models.settings import AppConfig
from imagedesk.ui.main_window.activity import ActivityMixin
from imagedesk.ui.main_window.conversion import (
    ConversionResultsMixin,
    ConversionScanMixin,
    ConversionSetupMixin,
)
from imagedesk.ui.main_window.lifecycle import LifecycleMixin
from imagedesk.ui.main_window.settings import SettingsMixin
from imagedesk.ui.main_window.wallpaper import WallpaperMixin
from imagedesk.ui.pages.activity_page import ActivityPage
from imagedesk.ui.pages.converter_page import ConverterPage
from imagedesk.ui.pages.settings_page import SettingsPage
from imagedesk.ui.pages.wallpaper_page import WallpaperPage
from imagedesk.ui.styles.theme import SPACING, TYPOGRAPHY
from imagedesk.ui.tray import SystemTrayController
from imagedesk.ui.workers.qt_workers import (
    ConversionWorker,
    ImageMagickCheckWorker,
    ScanWorker,
    WallpaperWorker,
)


class MainWindow(
    SettingsMixin,
    ConversionSetupMixin,
    ConversionScanMixin,
    ConversionResultsMixin,
    WallpaperMixin,
    ActivityMixin,
    LifecycleMixin,
    QMainWindow,
):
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
        self.setFont(QFont("Segoe UI", TYPOGRAPHY["body"]))
        root = QWidget(self)
        root.setObjectName("appRoot")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(SPACING["window_x"], SPACING["window_y"], SPACING["window_x"], SPACING["lg"])
        layout.setSpacing(SPACING["md"] - 2)
        heading = QLabel("ImageDesk")
        heading.setObjectName("appTitle")
        subheading = QLabel("Batch image conversion and automatic wallpaper rotation")
        subheading.setObjectName("appSubtitle")
        heading_row = QHBoxLayout()
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        layout.addLayout(heading_row)
        layout.addWidget(subheading)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        layout.addWidget(self.tabs, 1)
        self.converter_page = ConverterPage()
        self.wallpaper_page = WallpaperPage()
        self.settings_page = SettingsPage()
        self.activity_page = ActivityPage()
        self.tabs.addTab(self._scroll_page(self.converter_page), self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon), "Converter")
        self.tabs.addTab(self._scroll_page(self.wallpaper_page), self.style().standardIcon(QStyle.StandardPixmap.SP_DesktopIcon), "Wallpaper")
        self.tabs.addTab(self._scroll_page(self.settings_page), self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView), "Settings")
        self.tabs.addTab(self._scroll_page(self.activity_page), self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogInfoView), "Activity")

        # Preserve coordinator-facing widget names while each page owns its layout.
        aliases = {
            "source_edit": (self.converter_page, "source_picker", "edit"),
            "output_edit": (self.converter_page, "output_picker", "edit"),
            "background_edit": (self.converter_page, "background_edit"),
            "color_button": (self.converter_page, "color_button"),
            "quality_spin": (self.converter_page, "quality_spin"),
            "convert_button": (self.converter_page, "convert_button"),
            "cancel_conversion_button": (self.converter_page, "cancel_conversion_button"),
            "auto_start_checkbox": (self.converter_page, "auto_start_checkbox"),
            "discovered_label": (self.converter_page, "discovered_label"),
            "completed_label": (self.converter_page, "completed_label"),
            "failed_label": (self.converter_page, "failed_label"),
            "current_file_label": (self.converter_page, "current_file_label"),
            "progress_bar": (self.converter_page, "progress_bar"),
            "progress_label": (self.converter_page, "progress_label"),
            "progress_panel": (self.converter_page, "progress_panel"),
            "use_output_checkbox": (self.wallpaper_page, "use_output_checkbox"),
            "wallpaper_edit": (self.wallpaper_page, "wallpaper_edit"),
            "wallpaper_browse_button": (self.wallpaper_page, "wallpaper_browse_button"),
            "interval_spin": (self.wallpaper_page, "interval_spin"),
            "start_mode_combo": (self.wallpaper_page, "start_mode_combo"),
            "start_button": (self.wallpaper_page, "start_button"),
            "pause_button": (self.wallpaper_page, "pause_button"),
            "resume_button": (self.wallpaper_page, "resume_button"),
            "stop_button": (self.wallpaper_page, "stop_button"),
            "change_now_button": (self.wallpaper_page, "change_now_button"),
            "wallpaper_preview": (self.wallpaper_page, "wallpaper_preview"),
            "current_wallpaper_label": (self.wallpaper_page, "current_wallpaper_label"),
            "rotation_status": (self.wallpaper_page, "rotation_status"),
            "next_change_label": (self.wallpaper_page, "next_change_label"),
            "tray_checkbox": (self.settings_page, "tray_checkbox"),
            "magick_edit": (self.settings_page, "magick_edit"),
            "magick_status_label": (self.settings_page, "magick_status_label"),
            "magick_status_indicator": (self.settings_page, "magick_status_indicator"),
            "magick_loader": (self.settings_page, "magick_loader"),
            "magick_docs_button": (self.settings_page, "magick_docs_button"),
            "conversion_history": (self.activity_page, "conversion_history"),
            "wallpaper_history": (self.activity_page, "wallpaper_history"),
            "error_history": (self.activity_page, "error_history"),
            "activity_magick_label": (self.activity_page, "activity_magick_label"),
            "version_label": (self.activity_page, "version_label"),
            "log_path_label": (self.activity_page, "log_path_label"),
            "empty_state": (self.activity_page, "empty_state"),
        }
        for alias, reference in aliases.items():
            page, *attributes = reference
            value = page
            for attribute in attributes:
                value = getattr(value, attribute)
            setattr(self, alias, value)

        self.converter_page.source_picker.browseRequested.connect(
            lambda _picker: self._browse_folder(self.source_edit, "Select source folder")
        )
        self.converter_page.output_picker.browseRequested.connect(
            lambda _picker: self._browse_folder(self.output_edit, "Select output folder")
        )
        self.wallpaper_page.wallpaper_picker.browseRequested.connect(
            lambda _picker: self._browse_folder(self.wallpaper_edit, "Select wallpaper folder")
        )
        self.output_edit.textChanged.connect(self._sync_output_wallpaper_folder)
        self.color_button.clicked.connect(self._choose_background_color)
        self.convert_button.clicked.connect(self.start_conversion)
        self.cancel_conversion_button.clicked.connect(self.cancel_conversion)
        self.use_output_checkbox.toggled.connect(self._on_use_output_toggled)
        self.start_button.clicked.connect(self.start_rotation)
        self.pause_button.clicked.connect(self.pause_rotation)
        self.resume_button.clicked.connect(self.resume_rotation)
        self.stop_button.clicked.connect(self.stop_rotation)
        self.change_now_button.clicked.connect(self.change_wallpaper_now)
        self.settings_page.magick_button.clicked.connect(self._browse_magick)
        self.magick_docs_button.clicked.connect(self._open_magick_documentation)
        self.activity_page.refresh_button.clicked.connect(self.refresh_activity)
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

    def _scroll_page(self, page: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        page.setObjectName("tabPage")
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
