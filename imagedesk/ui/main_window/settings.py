from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import QApplication, QColorDialog, QFileDialog, QLineEdit, QMessageBox

from imagedesk.services import startup
from imagedesk.services.imagemagick import find_magick
from imagedesk.services.logging import log_error, log_exception
from imagedesk.services.settings import reset_config, save_config
from imagedesk.services.uninstall import installed_uninstaller_path, remove_stale_conversion_staging
from imagedesk.ui.workers.qt_workers import ImageMagickCheckWorker

IMAGEMAGICK_DOCUMENTATION_URL = "https://imagemagick.org/script/download.php"


class SettingsMixin:
    def _uninstall_application(self) -> None:
        uninstaller = installed_uninstaller_path()
        if uninstaller is None:
            self.app_status.setText("The ImageDesk installer uninstaller was not found.")
            return
        answer = QMessageBox.question(
            self,
            "Uninstall ImageDesk",
            "Uninstall ImageDesk and remove its settings, activity history, and logs?\n\n"
            "Converted images and wallpaper files will be kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if not self._prepare_for_shutdown("uninstall"):
            return

        _removed, failures = remove_stale_conversion_staging(self.config.output_dir)
        for path, error in failures:
            log_exception(f"Could not remove stale conversion staging directory {path}", error)
        if failures:
            log_error(
                "Some temporary conversion folders could not be removed before uninstall",
                ", ".join(str(path) for path, _error in failures),
            )

        try:
            subprocess.Popen([str(uninstaller)], close_fds=True)
        except OSError as exc:
            log_exception("Could not launch the ImageDesk uninstaller", exc)
            self._shutdown_prepared = False
            self.exit_requested = False
            self._restore_rotation()
            self.app_status.setText(f"Could not start the uninstaller: {exc}")
            return

        self.exit_requested = True
        if self.tray:
            self.tray.hide()
        self.close()
        QTimer.singleShot(0, QApplication.quit)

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
        self.minimize_to_tray_checkbox.setChecked(self.config.minimize_to_tray)
        self.close_to_tray_checkbox.setChecked(self.config.close_to_tray)
        self.show_tray_icon_checkbox.setChecked(self.config.show_tray_icon)
        self.start_minimized_checkbox.setChecked(self.config.start_minimized)
        self.launch_startup_checkbox.setChecked(self.config.auto_start_on_login)
        self.remember_geometry_checkbox.setChecked(self.config.remember_window_geometry)
        self.resume_rotation_checkbox.setChecked(self.config.resume_wallpaper_rotation)
        self.notify_conversion_finished_checkbox.setChecked(self.config.notify_conversion_finished)
        self.notify_conversion_failed_checkbox.setChecked(self.config.notify_conversion_failed)
        self.notify_wallpaper_failed_checkbox.setChecked(self.config.notify_wallpaper_failed)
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
        self.config.minimize_to_tray = self.minimize_to_tray_checkbox.isChecked()
        self.config.close_to_tray = self.close_to_tray_checkbox.isChecked()
        self.config.show_tray_icon = self.show_tray_icon_checkbox.isChecked()
        self.config.start_minimized = self.start_minimized_checkbox.isChecked()
        self.config.auto_start_on_login = self.launch_startup_checkbox.isChecked()
        self.config.remember_window_geometry = self.remember_geometry_checkbox.isChecked()
        self.config.resume_wallpaper_rotation = self.resume_rotation_checkbox.isChecked()
        self.config.notify_conversion_finished = self.notify_conversion_finished_checkbox.isChecked()
        self.config.notify_conversion_failed = self.notify_conversion_failed_checkbox.isChecked()
        self.config.notify_wallpaper_failed = self.notify_wallpaper_failed_checkbox.isChecked()
        try:
            if self.config.remember_window_geometry:
                self._save_window_geometry()
            save_config(self.config, self.config_path)
        except OSError as exc:
            log_exception("Could not save application settings", exc)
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

    def _set_magick_checking(self, checking: bool) -> None:
        self.recheck_magick_button.setEnabled(not checking)
        self.recheck_magick_button.setText("Checking…" if checking else "Recheck availability")
        self.magick_loader.setVisible(checking)
        if checking:
            self.magick_status_indicator.set_state("running", "Checking ImageMagick…")
            self.magick_status_label.setToolTip("")
            self.magick_docs_button.hide()

    def _queue_magick_check(self, _value: str = "") -> None:
        self._set_magick_checking(True)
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
        executable = find_magick(hint)
        self.magick_edit.setToolTip(f"Resolved executable: {executable}" if executable else "No executable detected")
        self.magick_resolved_path_label.setText(f"Detected executable path: {executable or 'Unavailable'}")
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
            self.magick_version_label.setText(f"Detected version: {version_text}")
        else:
            missing = not find_magick(hint)
            status = (
                "ImageMagick not found" if missing else "ImageMagick could not be verified"
            )
            self.magick_status_indicator.set_state("warning", status)
            self.magick_status_label.setToolTip(error or "Select a valid ImageMagick executable.")
            self.magick_version_label.setText("Detected version: unavailable")
        self.refresh_activity()

    def _recheck_magick(self) -> None:
        self.magick_check_timer.stop()
        self._set_magick_checking(True)
        self._start_magick_check()

    def _open_settings_folder(self) -> None:
        self._open_folder(self.config_path.parent)

    def _open_logs_folder(self) -> None:
        self._open_folder(self.config_path.parent)

    def _open_folder(self, folder: Path) -> None:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))
        except OSError as exc:
            log_exception(f"Could not open settings or logs folder {folder}", exc)
            self.app_status.setText(f"Could not open folder: {exc}")
            return
        if not opened:
            log_error(f"Could not open settings or logs folder {folder}", "The desktop service did not open the folder.")
            self.app_status.setText(f"Could not open folder: {folder}")

    def _reset_preferences(self) -> None:
        answer = QMessageBox.question(
            self, "Reset application preferences",
            "Reset all application preferences to their defaults? This cannot be undone.",
            QMessageBox.StandardButton.Reset | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Reset:
            return
        if self.launch_startup_checkbox.isChecked():
            try:
                startup.disable_startup()
            except startup.StartupRegistrationError as exc:
                log_exception("Could not disable startup before resetting settings", exc)
                self.app_status.setText(f"Could not disable automatic startup before reset: {exc}")
                return
        try:
            self.config = reset_config(self.config_path)
        except OSError as exc:
            log_exception("Could not reset application settings", exc)
            self.app_status.setText(f"Could not reset preferences: {exc}")
            return
        self.timer.stop()
        self.rotation_paused = False
        self._wallpaper_history = []
        self._wallpaper_history_index = -1
        self._loading_widgets = True
        self._load_widgets_from_config()
        self._loading_widgets = False
        self._refresh_startup_registration()
        self._restore_window_geometry()
        if self.tray:
            self.tray.setVisible(self.config.show_tray_icon)
        self._queue_magick_check()
        self._update_rotation_controls()
        self.app_status.setText("Application preferences reset to defaults.")

    def _on_magick_check_finished(self, worker: ImageMagickCheckWorker) -> None:
        if self.magick_check_worker is worker:
            self.magick_check_worker = None
        worker.deleteLater()
        if worker.executable_hint != self.magick_edit.text().strip():
            self._queue_magick_check()
        else:
            self._set_magick_checking(False)

    def _open_magick_documentation(self) -> None:
        if not QDesktopServices.openUrl(QUrl(IMAGEMAGICK_DOCUMENTATION_URL)):
            log_error("Could not open the ImageMagick installation guide", IMAGEMAGICK_DOCUMENTATION_URL)
            self.app_status.setText("Could not open the ImageMagick installation guide.")

    def _choose_background_color(self) -> None:
        current = QColor(self.background_edit.text().strip() or "#000000")
        chosen = QColorDialog.getColor(current, self, "Transparency background")
        if chosen.isValid():
            self.background_edit.setText(chosen.name())
            self._save_widget_settings()

    def _on_interval_changed(self, minutes: int) -> None:
        self.config.interval_minutes = minutes
        self._update_rotation_controls()
        try:
            save_config(self.config, self.config_path)
        except OSError as exc:
            log_exception("Could not save wallpaper interval settings", exc)
            self.app_status.setText(f"Could not save interval: {exc}")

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
