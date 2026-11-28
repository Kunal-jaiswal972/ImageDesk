from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from imagedesk.services.logging import log_error
from imagedesk.ui.workers.qt_workers import ConversionWorker


class ConversionScanMixin:
    def _on_scan_completed(self, images: list[Path], previous: list[str], collisions: list[str], error: str, cancelled: bool) -> None:
        if cancelled:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText('Source scan cancelled')
            self.app_status.setText('Conversion scan cancelled.')
            return
        if error:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText('Could not scan source folder')
            QMessageBox.critical(self, 'Could not scan source folder', error)
            return
        if not images:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText('No supported images found')
            self.app_status.setText('No supported images found.')
            QMessageBox.information(self, 'No images found', 'No supported image files were found in the source folder.')
            return
        if collisions:
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText(f'Found {len(collisions)} output name conflict(s)')
            QMessageBox.warning(self, 'Output files already exist', 'ImageDesk will not overwrite files it did not create. Rename or move these conflicting files, then retry:\n\n' + '\n'.join(collisions[:12]))
            return
        allow_replace = False
        if previous:
            answer = QMessageBox.question(self, 'Replace previous conversion batch?', f'The output folder contains {len(previous)} file(s) from the previous ImageDesk batch.\n\nReplace that generated batch with the new conversion? Unrelated files will be kept.', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                self.convert_button.setEnabled(True)
                self.cancel_conversion_button.setEnabled(False)
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(0)
                self.progress_label.setText('Conversion cancelled')
                self.app_status.setText('Conversion cancelled before processing.')
                return
            allow_replace = True
        pending = self.pending_conversion or {}
        source = pending.get('source')
        output = pending.get('output')
        executable = pending.get('executable')
        if not isinstance(source, Path) or not isinstance(output, Path) or (not isinstance(executable, str)):
            log_error("Could not start conversion", "The pending conversion state was incomplete.")
            self.convert_button.setEnabled(True)
            self.cancel_conversion_button.setEnabled(False)
            QMessageBox.critical(self, 'Conversion state lost', 'The conversion settings could not be restored. Try again.')
            return
        self.progress_bar.setRange(0, len(images))
        self.progress_bar.setValue(0)
        self.discovered_label.setText(f'Discovered: {len(images)}')
        self.completed_label.setText('Completed: 0')
        self.failed_label.setText('Failed: 0')
        self.current_file_label.setText('Current file: Preparing…')
        self.progress_label.setText(f'Found {len(images)} image(s). Starting conversion…')
        self.conversion_worker = ConversionWorker(images=images, source_dir=str(source), output_dir=str(output), executable=executable, background_color=str(pending.get('background_color', '#000000')), quality=int(pending.get('quality', 98)), allow_replace_previous=allow_replace)
        self.conversion_worker.progress.connect(self._on_conversion_progress)
        self.conversion_worker.completed.connect(self._on_conversion_completed)
        self.conversion_worker.start()
