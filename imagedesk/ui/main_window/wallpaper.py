from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

from imagedesk.core.wallpaper.scheduler import interval_milliseconds
from imagedesk.ui.workers.qt_workers import WallpaperWorker


class WallpaperMixin:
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
        self.wallpaper_preview.set_path(path)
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
