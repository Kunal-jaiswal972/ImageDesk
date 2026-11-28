from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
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
        self.exit_requested = False
        self._shutdown_prepared = False
        self.magick_check_timer = QTimer(self)
        self.magick_check_timer.setSingleShot(True)
        self.magick_check_timer.setInterval(350)
        self.magick_check_timer.timeout.connect(self._start_magick_check)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.change_wallpaper_now)
        self._build_ui()
        self._create_tray()
        self._loading_widgets = True
        self._load_widgets_from_config()
        self._loading_widgets = False
        self.magick_edit.textChanged.connect(self._queue_magick_check)
        self.interval_spin.valueChanged.connect(self._on_interval_changed)
        self._update_rotation_controls()
        self._queue_magick_check()
        QTimer.singleShot(0, self._restore_rotation)

    def _build_ui(self) -> None:
        self.setWindowTitle("ImageDesk")
        self.setMinimumSize(720, 650)
        self.resize(820, 760)

        root = QWidget(self)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        heading = QLabel("ImageDesk")
        heading.setStyleSheet("font-size: 23px; font-weight: 650;")
        subheading = QLabel("Batch image conversion and automatic wallpaper rotation")
        subheading.setStyleSheet("color: palette(mid); font-size: 12px;")
        layout.addWidget(heading)
        layout.addWidget(subheading)

        conversion_group = QGroupBox("1. Batch image conversion")
        conversion_layout = QVBoxLayout(conversion_group)
        folder_grid = QGridLayout()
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
        conversion_layout.addLayout(folder_grid)

        settings_grid = QGridLayout()
        self.background_edit = QLineEdit()
        self.background_edit.setMaximumWidth(130)
        self.background_edit.setPlaceholderText("#000000")
        self.color_button = QPushButton("Choose…")
        self.color_button.clicked.connect(self._choose_background_color)
        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(95, 100)
        self.quality_spin.setSuffix(" / 100")
        self.quality_spin.setToolTip("JPEG quality. 98 is the default; higher values create larger files.")
        settings_grid.addWidget(QLabel("Transparency background"), 0, 0)
        settings_grid.addWidget(self.background_edit, 0, 1)
        settings_grid.addWidget(self.color_button, 0, 2)
        settings_grid.addWidget(QLabel("JPEG quality"), 0, 3)
        settings_grid.addWidget(self.quality_spin, 0, 4)
        conversion_layout.addLayout(settings_grid)

        magick_row = QGridLayout()
        self.magick_edit = QLineEdit()
        self.magick_edit.setPlaceholderText("Automatic detection from PATH")
        magick_button = QPushButton("Browse…")
        magick_button.clicked.connect(self._browse_magick)
        magick_row.addWidget(QLabel("ImageMagick executable"), 0, 0)
        magick_row.addWidget(self.magick_edit, 0, 1)
        magick_row.addWidget(magick_button, 0, 2)
        conversion_layout.addLayout(magick_row)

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
        conversion_layout.addLayout(magick_status_row)

        conversion_actions = QHBoxLayout()
        self.convert_button = QPushButton("Convert images")
        self.convert_button.setDefault(True)
        self.convert_button.clicked.connect(self.start_conversion)
        self.auto_start_checkbox = QCheckBox("Start wallpaper rotation after a successful conversion")
        conversion_actions.addWidget(self.convert_button)
        conversion_actions.addWidget(self.auto_start_checkbox, 1)
        conversion_layout.addLayout(conversion_actions)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label = QLabel("Ready")
        self.progress_label.setWordWrap(True)
        conversion_layout.addWidget(self.progress_bar)
        conversion_layout.addWidget(self.progress_label)
        layout.addWidget(conversion_group)

        wallpaper_group = QGroupBox("2. Automatic wallpaper changer")
        wallpaper_layout = QVBoxLayout(wallpaper_group)
        self.use_output_checkbox = QCheckBox("Use the conversion output folder")
        self.use_output_checkbox.toggled.connect(self._on_use_output_toggled)
        wallpaper_layout.addWidget(self.use_output_checkbox)

        wallpaper_folder_grid = QGridLayout()
        wallpaper_folder_grid.setColumnStretch(1, 1)
        self.wallpaper_edit = QLineEdit()
        self.wallpaper_edit.setPlaceholderText("Choose a folder containing wallpaper images")
        self.wallpaper_browse_button = QPushButton("Browse…")
        self.wallpaper_browse_button.clicked.connect(
            lambda: self._browse_folder(self.wallpaper_edit, "Select wallpaper folder")
        )
        wallpaper_folder_grid.addWidget(QLabel("Wallpaper folder"), 0, 0)
        wallpaper_folder_grid.addWidget(self.wallpaper_edit, 0, 1)
        wallpaper_folder_grid.addWidget(self.wallpaper_browse_button, 0, 2)
        wallpaper_layout.addLayout(wallpaper_folder_grid)

        interval_row = QHBoxLayout()
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(MIN_INTERVAL_MINUTES, MAX_INTERVAL_MINUTES)
        self.interval_spin.setSuffix(" minutes")
        self.start_mode_combo = QComboBox()
        self.start_mode_combo.addItem("Change immediately, then wait", True)
        self.start_mode_combo.addItem("Wait for the first interval", False)
        interval_row.addWidget(QLabel("Change interval"))
        interval_row.addWidget(self.interval_spin)
        interval_row.addSpacing(18)
        interval_row.addWidget(QLabel("When starting"))
        interval_row.addWidget(self.start_mode_combo, 1)
        wallpaper_layout.addLayout(interval_row)

        wallpaper_actions = QGridLayout()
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
        wallpaper_layout.addLayout(wallpaper_actions)

        self.rotation_status = QLabel("Rotation is stopped")
        self.rotation_status.setWordWrap(True)
        wallpaper_layout.addWidget(self.rotation_status)
        layout.addWidget(wallpaper_group)

        app_settings = QGroupBox("Application")
        app_settings_layout = QFormLayout(app_settings)
        self.tray_checkbox = QCheckBox("Minimize or close to the system tray")
        app_settings_layout.addRow(self.tray_checkbox)
        info_label = QLabel(
            "Animated files use their first frame. Images are not resized or cropped. "
            "Conversion errors are logged and do not stop the remaining batch."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: palette(mid); font-size: 11px;")
        app_settings_layout.addRow(info_label)
        layout.addWidget(app_settings)

        footer = QHBoxLayout()
        self.app_status = QLabel("Ready")
        self.app_status.setWordWrap(True)
        self.open_output_button = QPushButton("Open output folder")
        self.open_output_button.clicked.connect(self.open_output_folder)
        footer.addWidget(self.app_status, 1)
        footer.addWidget(self.open_output_button)
        layout.addLayout(footer)

        self.setCentralWidget(root)
        self.setStyleSheet(
            "QGroupBox { font-weight: 600; margin-top: 8px; }"
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }"
            "QPushButton { padding: 6px 12px; }"
            "QLineEdit { padding: 5px; }"
        )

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
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText("Source scan cancelled")
            self.app_status.setText("Conversion scan cancelled.")
            return
        if error:
            self.convert_button.setEnabled(True)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText("Could not scan source folder")
            QMessageBox.critical(self, "Could not scan source folder", error)
            return
        if not images:
            self.convert_button.setEnabled(True)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText("No supported images found")
            self.app_status.setText("No supported images found.")
            QMessageBox.information(self, "No images found", "No supported image files were found in the source folder.")
            return
        if collisions:
            self.convert_button.setEnabled(True)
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
            QMessageBox.critical(self, "Conversion state lost", "The conversion settings could not be restored. Try again.")
            return
        self.progress_bar.setRange(0, len(images))
        self.progress_bar.setValue(0)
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

    def _on_conversion_progress(
        self, current: int, total: int, filename: str, converted: int, failed: int
    ) -> None:
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(current)
        self.progress_label.setText(
            f"Processed {current}/{total} · Converted {converted} · Failed {failed}\n{filename}"
        )

    def _on_conversion_completed(self, result: ConversionResult) -> None:
        self.convert_button.setEnabled(True)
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
        self._save_rotation_settings()
        if self.config.start_immediately:
            self.change_wallpaper_now(silent=True)
        self.rotation_status.setText(f"Rotation is running · interval: {self.interval_spin.value()} minute(s).")
        self._update_rotation_controls()

    def pause_rotation(self) -> None:
        if not self.config.rotation_enabled or self.rotation_paused:
            return
        self.timer.stop()
        self.rotation_paused = True
        self._save_rotation_settings()
        self.rotation_status.setText("Rotation is paused.")
        self._update_rotation_controls()

    def resume_rotation(self) -> None:
        if not self.config.rotation_enabled or not self.rotation_paused:
            return
        self.rotation_paused = False
        self.timer.start(interval_milliseconds(self.interval_spin.value()))
        self._save_rotation_settings()
        self.rotation_status.setText("Rotation resumed; the next change is due after one full interval.")
        self._update_rotation_controls()

    def stop_rotation(self) -> None:
        self.timer.stop()
        self.rotation_paused = False
        self.config.rotation_paused = False
        self.config.rotation_enabled = False
        self._save_rotation_settings()
        self.rotation_status.setText("Rotation is stopped.")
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
