from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import QColorDialog, QFileDialog, QLineEdit, QMessageBox

from imagedesk.core.wallpaper.scheduler import interval_milliseconds
from imagedesk.services.imagemagick import find_magick
from imagedesk.services.settings import save_config
from imagedesk.ui.workers.qt_workers import ImageMagickCheckWorker

IMAGEMAGICK_DOCUMENTATION_URL = "https://imagemagick.org/script/download.php"


class SettingsMixin:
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
            self.wallpaper_preview.set_path(self.config.last_wallpaper)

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
        self.magick_status_indicator.set_state("running", "Checking ImageMagick…")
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
            self.magick_status_indicator.set_state("success", f"ImageMagick ready · version {version_text}")
            self.magick_status_label.setToolTip(version)
        else:
            missing = not find_magick(hint)
            status = (
                "ImageMagick not found" if missing else "ImageMagick could not be verified"
            )
            self.magick_status_indicator.set_state("warning", status)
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
