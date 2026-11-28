from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon


class LifecycleMixin:
    def show_startup_notification(self) -> None:
        if getattr(self, "_startup_notification_shown", False):
            return
        self._startup_notification_shown = True
        if not self.tray or not self.tray.isVisible():
            return
        self.tray.showMessage(
            "ImageDesk is running in the background",
            "Click this notification to open ImageDesk.",
            QSystemTrayIcon.MessageIcon.Information,
            6000,
        )

    def _tray_toggle_rotation(self) -> None:
        if self.rotation_paused or (self.config.rotation_enabled and not self.timer.isActive()):
            self.resume_rotation()
        elif self.config.rotation_enabled:
            self.pause_rotation()
        else:
            self.start_rotation()

    def show_window(self) -> None:
        if self.config.window_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        if getattr(self, "taskbar_controller", None):
            self.taskbar_controller.initialize()
            self.taskbar_controller.window_shown(force_restore=True)
        self.raise_()
        self.activateWindow()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt API name
        if getattr(self, "taskbar_controller", None):
            if not self.isMinimized():
                self.taskbar_controller.window_hidden()
        super().hideEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().showEvent(event)
        if getattr(self, "_shutdown_prepared", False):
            return
        if getattr(self, "taskbar_controller", None):
            self.taskbar_controller.initialize()
            self.taskbar_controller.window_shown()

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
        if not self.exit_requested and self.tray and self.tray.isVisible() and self.close_to_tray_checkbox.isChecked():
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
        if getattr(self, "taskbar_controller", None):
            self.taskbar_controller.cleanup()
        self._save_widget_settings()
        self._shutdown_prepared = True
        return True
