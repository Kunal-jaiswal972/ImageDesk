from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

from imagedesk.core.wallpaper.selector import enumerate_wallpapers
from imagedesk.core.wallpaper.scheduler import interval_milliseconds
from imagedesk.ui.workers.qt_workers import WallpaperWorker


class WallpaperMixin:
    def _restore_rotation(self) -> None:
        if not self.config.rotation_enabled:
            return
        self.rotation_paused = self.config.rotation_paused
        if self.rotation_paused:
            self.rotation_status.setText("Wallpaper rotation was paused and remains paused.")
            self._update_rotation_controls()
            return
        folder = Path(self.config.effective_wallpaper_dir).expanduser()
        if not folder.is_dir():
            self.rotation_status.setText(
                "Rotation is enabled but the wallpaper folder is unavailable. Choose a valid folder and press Resume."
            )
            self._update_rotation_controls()
            return
        if not enumerate_wallpapers(folder):
            self.rotation_status.setText(
                f"Rotation is enabled but no supported wallpapers were found in {folder}. Add images and press Resume."
            )
            self._update_rotation_controls()
            return
        if not self.config.resume_wallpaper_rotation:
            self.rotation_status.setText(
                "Automatic wallpaper rotation resume is disabled. Press Resume to start it manually."
            )
            self._update_rotation_controls()
            return
        self.timer.start(interval_milliseconds(self.config.interval_minutes))
        self.rotation_due_at = datetime.now().astimezone().timestamp() + self.config.interval_minutes * 60
        if self.config.start_immediately:
            self.change_wallpaper_now(silent=True, automatic=True)
        self.rotation_status.setText(
            f"Rotation restored. Next change in {self.config.interval_minutes} minute(s)."
        )
        self._update_rotation_controls()

    def _resolved_wallpaper_folder(self) -> str:
        return self.output_edit.text().strip() if self.use_output_checkbox.isChecked() else self.wallpaper_edit.text().strip()

    def _save_rotation_settings(self) -> None:
        self.config.interval_minutes = self.interval_spin.value()
        self.config.start_immediately = bool(self.start_mode_combo.currentData())
        self.config.rotation_paused = self.rotation_paused
        self._save_widget_settings()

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
        self.rotation_status.setText(f"Rotation is running · interval: {self.interval_spin.value()} minute(s).")
        self._update_rotation_controls()
        self._save_rotation_settings()
        if self.config.start_immediately:
            self.change_wallpaper_now(silent=True, automatic=True)

    def pause_rotation(self) -> None:
        if not self.config.rotation_enabled or self.rotation_paused:
            return
        self.timer.stop()
        self.rotation_due_at = None
        self.rotation_paused = True
        self.rotation_status.setText("Rotation is paused.")
        self._update_rotation_controls()
        self._save_rotation_settings()

    def resume_rotation(self) -> None:
        if not self.config.rotation_enabled or self.timer.isActive():
            return
        folder = Path(self._resolved_wallpaper_folder()).expanduser()
        if not folder.is_dir() or not enumerate_wallpapers(folder):
            QMessageBox.warning(
                self,
                "Wallpaper folder unavailable",
                f"Choose a folder containing supported wallpaper images:\n{folder}",
            )
            return
        self.rotation_paused = False
        self.timer.start(interval_milliseconds(self.interval_spin.value()))
        self.rotation_due_at = datetime.now().astimezone().timestamp() + self.interval_spin.value() * 60
        self.rotation_status.setText("Rotation resumed; the next change is due after one full interval.")
        self._update_rotation_controls()
        self._save_rotation_settings()

    def stop_rotation(self) -> None:
        self.timer.stop()
        self.rotation_due_at = None
        self.rotation_paused = False
        self.config.rotation_paused = False
        self.config.rotation_enabled = False
        self.rotation_status.setText("Rotation is stopped.")
        self._update_rotation_controls()
        self._save_rotation_settings()

    def apply_interval_change(self) -> None:
        if not self.timer.isActive() or self.rotation_paused:
            return
        minutes = self.interval_spin.value()
        if minutes == self.timer.interval() // 60_000:
            self._update_rotation_controls()
            return
        applied_at = datetime.now().astimezone()
        self.timer.start(interval_milliseconds(minutes))
        self.rotation_due_at = applied_at.timestamp() + minutes * 60
        self.config.interval_minutes = minutes
        self.rotation_status.setText(f"Rotation interval changed to {minutes} minute(s).")
        self.app_status.setText(f"Next wallpaper change in {minutes} minute(s).")
        self._update_rotation_controls()

    def cancel_interval_change(self) -> None:
        if not self.timer.isActive() or self.rotation_paused:
            return
        self.interval_spin.setValue(self.timer.interval() // 60_000)

    def change_wallpaper_now(self, silent: bool = False, automatic: bool = False) -> None:
        self._start_wallpaper_change(silent=silent, automatic=automatic)

    def previous_wallpaper(self, silent: bool = False) -> None:
        if self.wallpaper_worker and self.wallpaper_worker.isRunning():
            if not silent:
                self.app_status.setText("A wallpaper change is already in progress.")
            return
        while self._wallpaper_history_index > 0:
            target_index = self._wallpaper_history_index - 1
            target = self._wallpaper_history[target_index]
            if target and Path(target).expanduser().is_file():
                self._start_wallpaper_change(
                    silent=silent,
                    requested_path=str(Path(target).expanduser()),
                    history_mode="previous",
                    target_history_index=target_index,
                )
                return
            self._wallpaper_history.pop(target_index)
            self._wallpaper_history_index -= 1
        self._update_rotation_controls()

    def next_wallpaper(self, silent: bool = False) -> None:
        if self.wallpaper_worker and self.wallpaper_worker.isRunning():
            if not silent:
                self.app_status.setText("A wallpaper change is already in progress.")
            return
        if self._wallpaper_history_index >= 0 and self._wallpaper_history_index + 1 < len(self._wallpaper_history):
            target_index = self._wallpaper_history_index + 1
            while target_index < len(self._wallpaper_history):
                target = self._wallpaper_history[target_index]
                if target and Path(target).expanduser().is_file():
                    self._start_wallpaper_change(
                        silent=silent,
                        requested_path=str(Path(target).expanduser()),
                        history_mode="next",
                        target_history_index=target_index,
                    )
                    return
                self._wallpaper_history.pop(target_index)
        self._start_wallpaper_change(silent=silent, automatic=False)

    def _start_wallpaper_change(
        self,
        silent: bool = False,
        automatic: bool = False,
        requested_path: str = "",
        history_mode: str = "random",
        target_history_index: int | None = None,
    ) -> None:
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
        self._wallpaper_change_automatic = automatic
        self._wallpaper_change_history_mode = history_mode
        self._wallpaper_change_target_index = target_history_index
        self.wallpaper_worker = WallpaperWorker(
            folder,
            self.config.last_wallpaper,
            requested_path=requested_path,
        )
        self.wallpaper_worker.completed.connect(self._on_wallpaper_completed)
        self.wallpaper_worker.start()
        self.app_status.setText("Selecting and applying a random wallpaper…")

    def _on_wallpaper_completed(self, path: str, error: str) -> None:
        automatic = self._wallpaper_change_automatic
        if error:
            self.rotation_status.setText(f"Wallpaper change failed: {error}")
            self.app_status.setText("Wallpaper change failed.")
            failed_at = datetime.now().astimezone()
            self._record_activity(
                {
                    "kind": "wallpaper_error",
                    "at": failed_at.isoformat(timespec="seconds"),
                    "error": error,
                }
            )
            self.rotation_due_at = (
                failed_at.timestamp() + (self.timer.interval() // 1000)
                if self.config.rotation_enabled and not self.rotation_paused else None
            )
            self._refresh_next_change()
            if automatic and self._wallpaper_failure_notified:
                return
            if automatic:
                self._wallpaper_failure_notified = True
            self._update_rotation_controls()
            if automatic and self.notify_wallpaper_failed_checkbox.isChecked() and self.tray and self.tray.isVisible():
                self.tray.showMessage(
                    "Wallpaper change failed", error[:900],
                    QSystemTrayIcon.MessageIcon.Warning, 6000,
                )
            elif not automatic and self.isVisible():
                QMessageBox.warning(self, "Could not change wallpaper", error)
            return
        self._wallpaper_failure_notified = False
        self.config.last_wallpaper = path
        history_mode = getattr(self, "_wallpaper_change_history_mode", "random")
        target_index = getattr(self, "_wallpaper_change_target_index", None)
        if history_mode in ("previous", "next") and target_index is not None:
            self._wallpaper_history_index = target_index
        else:
            if self._wallpaper_history_index >= 0 and self._wallpaper_history_index + 1 < len(self._wallpaper_history):
                del self._wallpaper_history[self._wallpaper_history_index + 1:]
            if not self._wallpaper_history or self._wallpaper_history[-1] != path:
                self._wallpaper_history.append(path)
            self._wallpaper_history_index = len(self._wallpaper_history) - 1
        self._save_widget_settings()
        changed_at = datetime.now().astimezone()
        if self.config.rotation_enabled and not self.rotation_paused:
            self.timer.start(interval_milliseconds(self.interval_spin.value()))
        self._record_activity({"kind": "wallpaper", "at": changed_at.isoformat(timespec="seconds"), "path": path})
        self.current_wallpaper_label.setText(path)
        self.wallpaper_preview.set_path(path)
        self.rotation_due_at = (
            changed_at.timestamp() + (self.timer.interval() // 1000)
            if self.config.rotation_enabled and not self.rotation_paused else None
        )
        self._refresh_next_change()
        self.rotation_status.setText(f"Current wallpaper: {Path(path).name}")
        self.app_status.setText(f"Wallpaper changed to {Path(path).name}")
        self._update_rotation_controls()

    def _update_rotation_controls(self) -> None:
        self._ensure_wallpaper_history()
        running = self.timer.isActive() and not self.rotation_paused
        enabled = self.config.rotation_enabled
        self.start_button.setEnabled(not enabled)
        self.pause_button.setEnabled(running)
        self.resume_button.setEnabled(enabled and not self.timer.isActive())
        self.stop_button.setEnabled(enabled)
        previous_available = self._previous_wallpaper_available()
        next_available = self._next_wallpaper_available()
        tray_controller = getattr(self, "tray_controller", None)
        if tray_controller:
            if tray_controller.rotation_action:
                tray_controller.rotation_action.setText(
                    "Resume wallpaper rotation" if self.rotation_paused or not enabled else "Pause wallpaper rotation"
                )
                tray_controller.rotation_action.setEnabled(enabled)
            if tray_controller.previous_action:
                tray_controller.previous_action.setEnabled(previous_available)
            if tray_controller.next_action:
                tray_controller.next_action.setEnabled(next_available)
        taskbar_controller = getattr(self, "taskbar_controller", None)
        if taskbar_controller:
            taskbar_controller.update_state(
                paused=self.rotation_paused,
                rotation_enabled=enabled,
                previous_available=previous_available,
                next_available=next_available,
            )
        self._refresh_next_change()
        self._update_interval_controls()

    def _ensure_wallpaper_history(self) -> None:
        if hasattr(self, "_wallpaper_history"):
            return
        self._wallpaper_history = []
        self._wallpaper_history_index = -1
        if self.config.last_wallpaper and Path(self.config.last_wallpaper).expanduser().is_file():
            self._wallpaper_history = [str(Path(self.config.last_wallpaper).expanduser())]
            self._wallpaper_history_index = 0

    def _previous_wallpaper_available(self) -> bool:
        self._ensure_wallpaper_history()
        if self._wallpaper_history_index <= 0:
            return False
        return any(
            Path(path).expanduser().is_file()
            for path in self._wallpaper_history[:self._wallpaper_history_index]
        )

    def _next_wallpaper_available(self) -> bool:
        self._ensure_wallpaper_history()
        if self._wallpaper_history_index >= 0 and self._wallpaper_history_index + 1 < len(self._wallpaper_history):
            return any(
                Path(path).expanduser().is_file()
                for path in self._wallpaper_history[self._wallpaper_history_index + 1:]
            )
        folder = Path(self._resolved_wallpaper_folder()).expanduser()
        return folder.is_dir() and bool(enumerate_wallpapers(folder))

    def _update_interval_controls(self) -> None:
        running = self.timer.isActive() and not self.rotation_paused
        active_minutes = self.timer.interval() // 60_000 if self.timer.isActive() else None
        pending = running and active_minutes != self.interval_spin.value()
        self.apply_interval_button.setEnabled(pending)
        self.cancel_interval_button.setEnabled(pending)

    def _refresh_next_change(self) -> None:
        if not self.config.rotation_enabled:
            text = "Next change: —"
        elif self.rotation_paused:
            text = "Next change: paused"
        elif not self.timer.isActive():
            text = "Next change: rotation is not running"
        elif self.rotation_due_at is None:
            text = f"Next change: in {self.interval_spin.value()} minute(s)"
        else:
            remaining = max(0, int(self.rotation_due_at - datetime.now().astimezone().timestamp()))
            text = f"Next change: in {remaining // 60:02d}:{remaining % 60:02d}"
        self.next_change_label.setText(text)
