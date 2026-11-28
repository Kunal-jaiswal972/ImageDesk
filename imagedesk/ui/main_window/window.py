from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QRect, QSize, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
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
from imagedesk.services import startup
from imagedesk.services.uninstall import installed_uninstaller_path
from imagedesk.services.logging import log_exception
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
from imagedesk.ui.taskbar import ThumbnailToolbarController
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
    INITIAL_WIDTH = 1100
    INITIAL_HEIGHT = 760
    MINIMUM_WIDTH = 900
    MINIMUM_HEIGHT = 520
    INITIAL_SCREEN_FRACTION = 0.8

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
        app = QApplication.instance()
        self._startup_minimize_pending = bool(
            app and app.property("automaticLaunch") and config.start_minimized
        )
        self._wallpaper_failure_notified = False
        self._wallpaper_change_automatic = False
        self._wallpaper_history = []
        self._wallpaper_history_index = -1
        if config.last_wallpaper and Path(config.last_wallpaper).expanduser().is_file():
            self._wallpaper_history = [str(Path(config.last_wallpaper).expanduser())]
            self._wallpaper_history_index = 0
        self.exit_requested = False
        self._shutdown_prepared = False
        self.magick_check_timer = QTimer(self)
        self.magick_check_timer.setSingleShot(True)
        self.magick_check_timer.setInterval(350)
        self.magick_check_timer.timeout.connect(self._start_magick_check)
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.change_wallpaper_now(automatic=True))
        self.activity_timer = QTimer(self)
        self.activity_timer.setInterval(1000)
        self.activity_timer.timeout.connect(self._refresh_next_change)
        self._build_ui()
        self._restore_window_geometry()
        self._create_tray()
        self._loading_widgets = True
        self._load_widgets_from_config()
        self._loading_widgets = False
        self._refresh_startup_registration()
        self.magick_edit.textChanged.connect(self._queue_magick_check)
        self.interval_spin.valueChanged.connect(self._on_interval_changed)
        self._update_rotation_controls()
        self._queue_magick_check()
        self.refresh_activity()
        self.activity_timer.start()
        QTimer.singleShot(0, self._restore_rotation)

    def _build_ui(self) -> None:
        self.setWindowTitle("ImageDesk")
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
            "apply_interval_button": (self.wallpaper_page, "apply_interval_button"),
            "cancel_interval_button": (self.wallpaper_page, "cancel_interval_button"),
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
            "minimize_to_tray_checkbox": (self.settings_page, "minimize_to_tray_checkbox"),
            "close_to_tray_checkbox": (self.settings_page, "close_to_tray_checkbox"),
            "show_tray_icon_checkbox": (self.settings_page, "show_tray_icon_checkbox"),
            "start_minimized_checkbox": (self.settings_page, "start_minimized_checkbox"),
            "launch_startup_checkbox": (self.settings_page, "launch_startup_checkbox"),
            "launch_startup_status": (self.settings_page, "launch_startup_status"),
            "remember_geometry_checkbox": (self.settings_page, "remember_geometry_checkbox"),
            "resume_rotation_checkbox": (self.settings_page, "resume_rotation_checkbox"),
            "notify_conversion_finished_checkbox": (self.settings_page, "notify_conversion_finished_checkbox"),
            "notify_conversion_failed_checkbox": (self.settings_page, "notify_conversion_failed_checkbox"),
            "notify_wallpaper_failed_checkbox": (self.settings_page, "notify_wallpaper_failed_checkbox"),
            "magick_edit": (self.settings_page, "magick_edit"),
            "magick_resolved_path_label": (self.settings_page, "magick_resolved_path_label"),
            "magick_version_label": (self.settings_page, "magick_version_label"),
            "recheck_magick_button": (self.settings_page, "recheck_magick_button"),
            "settings_folder_button": (self.settings_page, "settings_folder_button"),
            "logs_folder_button": (self.settings_page, "logs_folder_button"),
            "reset_preferences_button": (self.settings_page, "reset_preferences_button"),
            "exit_button": (self.settings_page, "exit_button"),
            "uninstall_button": (self.settings_page, "uninstall_button"),
            "settings_version_label": (self.settings_page, "version_label"),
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
        self.apply_interval_button.clicked.connect(self.apply_interval_change)
        self.cancel_interval_button.clicked.connect(self.cancel_interval_change)
        self.settings_page.magick_button.clicked.connect(self._browse_magick)
        self.magick_docs_button.clicked.connect(self._open_magick_documentation)
        self.recheck_magick_button.clicked.connect(self._recheck_magick)
        self.settings_folder_button.clicked.connect(self._open_settings_folder)
        self.logs_folder_button.clicked.connect(self._open_logs_folder)
        self.reset_preferences_button.clicked.connect(self._reset_preferences)
        self.exit_button.clicked.connect(self.exit_app)
        self.uninstall_button.clicked.connect(self._uninstall_application)
        self.uninstall_button.setVisible(installed_uninstaller_path() is not None)
        self.launch_startup_checkbox.toggled.connect(self._on_startup_setting_changed)
        for checkbox in (
            self.minimize_to_tray_checkbox, self.close_to_tray_checkbox,
            self.show_tray_icon_checkbox, self.start_minimized_checkbox,
            self.remember_geometry_checkbox, self.resume_rotation_checkbox,
            self.notify_conversion_finished_checkbox, self.notify_conversion_failed_checkbox,
            self.notify_wallpaper_failed_checkbox,
        ):
            checkbox.toggled.connect(self._on_application_setting_changed)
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

    def _restore_window_geometry(self) -> None:
        if not self.config.remember_window_geometry:
            self.setMinimumSize(self.MINIMUM_WIDTH, self.MINIMUM_HEIGHT)
            self.resize(self.INITIAL_WIDTH, self.INITIAL_HEIGHT)
            return
        screens = QApplication.screens()
        primary = QApplication.primaryScreen() or (screens[0] if screens else None)
        if primary is None:
            self.setMinimumSize(self.MINIMUM_WIDTH, self.MINIMUM_HEIGHT)
            self.resize(self.INITIAL_WIDTH, self.INITIAL_HEIGHT)
            return

        saved = self._saved_window_rect()
        target_screen = next(
            (screen for screen in screens if saved is not None and screen.availableGeometry().contains(saved)),
            None,
        )
        if target_screen is None:
            target_screen = primary
            available = target_screen.availableGeometry()
            self._set_screen_minimum(available)
            if saved is None:
                width, height = self._initial_dimensions(available)
            else:
                width = min(max(saved.width(), self.minimumWidth()), available.width())
                height = min(max(saved.height(), self.minimumHeight()), available.height())
            self.setGeometry(self._centered_rect(available, width, height))
            return

        available = target_screen.availableGeometry()
        self._set_screen_minimum(available)
        if not self.config.window_maximized and saved.height() >= available.height():
            width, height = self._initial_dimensions(available)
            self.setGeometry(self._centered_rect(available, width, height))
            return
        width = min(max(saved.width(), self.minimumWidth()), available.width())
        height = min(max(saved.height(), self.minimumHeight()), available.height())
        self.setGeometry(QRect(saved.topLeft(), self._bounded_size(width, height, available)))

    def _saved_window_rect(self) -> QRect | None:
        values = (self.config.window_x, self.config.window_y, self.config.window_width, self.config.window_height)
        if any(value is None for value in values):
            return None
        x, y, width, height = values
        if width <= 0 or height <= 0:
            return None
        return QRect(x, y, width, height)

    def _initial_dimensions(self, available: QRect) -> tuple[int, int]:
        width = round(available.width() * self.INITIAL_SCREEN_FRACTION)
        height = round(available.height() * self.INITIAL_SCREEN_FRACTION)
        return (
            min(available.width(), self.INITIAL_WIDTH, max(self.minimumWidth(), width)),
            min(available.height(), self.INITIAL_HEIGHT, max(self.minimumHeight(), height)),
        )

    def _set_screen_minimum(self, available: QRect) -> None:
        self.setMinimumSize(min(self.MINIMUM_WIDTH, available.width()), min(self.MINIMUM_HEIGHT, available.height()))

    @staticmethod
    def _centered_rect(available: QRect, width: int, height: int) -> QRect:
        return QRect(
            available.x() + (available.width() - width) // 2,
            available.y() + (available.height() - height) // 2,
            width,
            height,
        )

    @staticmethod
    def _bounded_size(width: int, height: int, available: QRect) -> QSize:
        return QSize(min(width, available.width()), min(height, available.height()))

    def _save_window_geometry(self) -> None:
        rect = self.normalGeometry() if self.isMaximized() else self.geometry()
        self.config.window_x = rect.x()
        self.config.window_y = rect.y()
        self.config.window_width = rect.width()
        self.config.window_height = rect.height()
        self.config.window_maximized = self.isMaximized()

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
        self.taskbar_controller = ThumbnailToolbarController(self)
        if self.tray is None:
            self.app_status.setText("System tray is unavailable; the app will stay open in the taskbar.")
        else:
            self.tray_controller.show_requested.connect(self.show_window)
            self.tray_controller.previous_wallpaper_requested.connect(self.previous_wallpaper)
            self.tray_controller.change_wallpaper_requested.connect(self.next_wallpaper)
            self.tray_controller.toggle_rotation_requested.connect(self._tray_toggle_rotation)
            self.tray_controller.exit_requested.connect(self.exit_app)
            self.tray_controller.message_clicked.connect(self.show_window)
        self.taskbar_controller.previous_requested.connect(self.previous_wallpaper)
        self.taskbar_controller.toggle_rotation_requested.connect(self._tray_toggle_rotation)
        self.taskbar_controller.next_requested.connect(self.next_wallpaper)
        self.taskbar_controller.prepare()
        if self.tray:
            self.tray.setVisible(self.config.show_tray_icon)

    def _on_application_setting_changed(self, _checked: bool) -> None:
        if getattr(self, "_loading_widgets", False):
            return
        if self.tray:
            self.tray.setVisible(self.show_tray_icon_checkbox.isChecked())
        self._save_widget_settings()

    def _refresh_startup_registration(self, reconcile: bool = True) -> None:
        try:
            enabled = startup.is_startup_enabled()
            if enabled and reconcile:
                startup.enable_startup()
            entry = startup.startup_entry_path()
            location = (
                f"HKCU\\{startup.WINDOWS_RUN_KEY}\\{startup.WINDOWS_VALUE_NAME}"
                if entry is None else str(entry)
            )
            old_value = self.config.auto_start_on_login
            self.launch_startup_checkbox.setChecked(enabled)
            self.config.auto_start_on_login = enabled
            self.launch_startup_status.setText(f"{'Enabled' if enabled else 'Disabled'} - {location}")
            if old_value != enabled:
                self._save_widget_settings()
        except startup.StartupRegistrationError as exc:
            log_exception("Could not inspect or reconcile startup registration", exc)
            self.launch_startup_checkbox.setEnabled(startup.is_startup_supported())
            self.launch_startup_status.setText(str(exc))

    def _on_startup_setting_changed(self, enabled: bool) -> None:
        if getattr(self, "_loading_widgets", False):
            return
        previous = self.config.auto_start_on_login
        try:
            if enabled:
                startup.enable_startup()
            else:
                startup.disable_startup()
            self.config.auto_start_on_login = enabled
            self._save_widget_settings()
            self._refresh_startup_registration(reconcile=False)
        except startup.StartupRegistrationError as exc:
            log_exception("Could not update startup registration", exc)
            try:
                actual = startup.is_startup_enabled()
                self.launch_startup_checkbox.blockSignals(True)
                self.launch_startup_checkbox.setChecked(actual)
                self.launch_startup_checkbox.blockSignals(False)
            except startup.StartupRegistrationError as restore_exc:
                log_exception("Could not restore startup registration state", restore_exc)
                self.launch_startup_checkbox.blockSignals(True)
                self.launch_startup_checkbox.setChecked(previous)
                self.launch_startup_checkbox.blockSignals(False)
                self.launch_startup_checkbox.setEnabled(startup.is_startup_supported())
            self.launch_startup_status.setText(f"Could not update startup registration: {exc}")
            self.app_status.setText(f"Could not update startup registration: {exc}")

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            should_hide_to_tray = self._startup_minimize_pending or self.minimize_to_tray_checkbox.isChecked()
            self._startup_minimize_pending = False
            if should_hide_to_tray and self.tray and self.tray.isVisible():
                QTimer.singleShot(0, self.hide)
