from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

from imagedesk.core.models.conversion import ConversionResult
from imagedesk.services.logging import write_conversion_failures


class ConversionResultsMixin:
    def _on_conversion_progress(self, current: int, total: int, filename: str, converted: int, failed: int) -> None:
        self.progress_panel.update_progress(current, total, filename, converted, failed)

    def _on_conversion_completed(self, result: ConversionResult) -> None:
        self.convert_button.setEnabled(True)
        self.cancel_conversion_button.setEnabled(False)
        self.discovered_label.setText(f'Discovered: {result.discovered}')
        self.completed_label.setText(f'Completed: {result.converted}')
        self.failed_label.setText(f'Failed: {result.failed}')
        self.current_file_label.setText('Current file: —')
        self._record_activity({'kind': 'conversion', 'at': datetime.now().astimezone().isoformat(timespec='seconds'), 'discovered': result.discovered, 'converted': result.converted, 'failed': result.failed, 'output_dir': result.output_dir, 'cancelled': result.cancelled, 'error': result.error})
        if result.cancelled:
            self.progress_label.setText(f'Conversion cancelled · Converted {result.converted} · Failed {result.failed}')
            self.app_status.setText('Conversion cancelled; the previous output batch was left unchanged.')
            return
        self.progress_bar.setRange(0, max(result.discovered, 1))
        self.progress_bar.setValue(result.discovered if not result.error else min(result.converted + result.failed, result.discovered))
        summary = f'Finished · Discovered {result.discovered} · Converted {result.converted} · Failed {result.failed}'
        if result.error:
            summary += f'\nOutput was not fully committed: {result.error}'
        self.progress_label.setText(summary)
        self.app_status.setText(summary.replace('\n', ' '))
        if result.failures:
            log_path = write_conversion_failures(result, self.config_path.parent)
            sample = '\n'.join((f'• {Path(name).name}: {error[:180]}' for name, error in result.failures[:4]))
            message = f'Converted {result.converted} of {result.discovered} images. {result.failed} image(s) failed.\n\n{sample}\n\nFull error details: {log_path}'
            if self.isVisible():
                QMessageBox.warning(self, 'Conversion finished with errors', message)
            elif self.tray:
                self.tray.showMessage('Conversion finished with errors', message[:900], QSystemTrayIcon.MessageIcon.Warning, 6000)
        elif result.error:
            if self.isVisible():
                QMessageBox.critical(self, 'Conversion could not be completed', result.error)
            elif self.tray:
                self.tray.showMessage('Conversion could not be completed', result.error[:900], QSystemTrayIcon.MessageIcon.Warning, 6000)
        else:
            message = f'Discovered: {result.discovered}\nConverted: {result.converted}\nFailed: {result.failed}\n\nOutput folder:\n{result.output_dir}'
            if self.isVisible():
                QMessageBox.information(self, 'Conversion complete', message)
            elif self.tray:
                self.tray.showMessage('Conversion complete', f'Converted {result.converted} image(s).', QSystemTrayIcon.MessageIcon.Information, 4000)
        if result.converted > 0 and self.auto_start_checkbox.isChecked():
            self.use_output_checkbox.setChecked(True)
            self.start_rotation()
