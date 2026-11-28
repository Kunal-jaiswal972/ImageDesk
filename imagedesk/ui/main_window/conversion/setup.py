from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QMessageBox

from imagedesk.services.imagemagick import find_magick, validate_magick
from imagedesk.services.logging import log_exception, log_error
from imagedesk.ui.workers.qt_workers import ScanWorker


class ConversionSetupMixin:
    def start_conversion(self) -> None:
        if self.scan_worker and self.scan_worker.isRunning() or (self.conversion_worker and self.conversion_worker.isRunning()):
            return
        self._save_widget_settings()
        source_text = self.source_edit.text().strip()
        output_text = self.output_edit.text().strip()
        if not source_text or not output_text:
            QMessageBox.warning(self, 'Folder required', 'Select both a source folder and an output folder.')
            return
        source = Path(source_text).expanduser().resolve()
        output = Path(output_text).expanduser().resolve()
        if source == output:
            QMessageBox.warning(self, 'Invalid folders', 'The source and output folders must be different.')
            return
        if not source.is_dir():
            QMessageBox.warning(self, 'Source folder unavailable', f'The source folder does not exist:\n{source}')
            return
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log_exception(f"Could not create output folder {output}", exc)
            QMessageBox.critical(self, 'Could not create output folder', str(exc))
            return
        background_color = QColor(self.background_edit.text().strip() or '#000000')
        if not background_color.isValid():
            QMessageBox.warning(self, 'Invalid background color', 'Enter a valid color such as #000000, #ffffff or black.')
            return
        executable = find_magick(self.magick_edit.text())
        if not executable:
            log_error("ImageMagick is unavailable", "No magick executable was found on PATH or at the configured path.")
            QMessageBox.critical(self, 'ImageMagick not found', 'ImageDesk needs ImageMagick to convert files.\n\nInstall ImageMagick from https://imagemagick.org/script/download.php#windows, ensure the magick executable is on PATH, or browse to magick.exe below.')
            return
        valid, version = validate_magick(executable)
        if not valid:
            log_error(f"Could not verify ImageMagick at {executable}", version)
            QMessageBox.critical(self, 'ImageMagick could not start', version)
            return
        self.pending_conversion = {'source': source, 'output': output, 'executable': executable, 'background_color': background_color.name(), 'quality': self.quality_spin.value()}
        self.progress_bar.setRange(0, 0)
        self.progress_label.setText(f'Scanning images in {source}…')
        self.app_status.setText('Scanning source images and checking output conflicts…')
        self.convert_button.setEnabled(False)
        self.cancel_conversion_button.setEnabled(True)
        self.discovered_label.setText('Discovered: scanning…')
        self.completed_label.setText('Completed: 0')
        self.failed_label.setText('Failed: 0')
        self.current_file_label.setText('Current file: Preparing…')
        self.scan_worker = ScanWorker(str(source), str(output))
        self.scan_worker.completed.connect(self._on_scan_completed)
        self.scan_worker.start()

    def cancel_conversion(self) -> None:
        if self.scan_worker and self.scan_worker.isRunning():
            self.scan_worker.cancel()
            self.progress_label.setText('Cancelling source scan…')
        elif self.conversion_worker and self.conversion_worker.isRunning():
            self.conversion_worker.cancel()
            self.progress_label.setText('Cancelling conversion…')
        else:
            return
        self.cancel_conversion_button.setEnabled(False)
