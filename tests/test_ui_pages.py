from __future__ import annotations
from tests.qt_test_case import QtTestCase
import tempfile
from pathlib import Path
from unittest import mock
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from imagedesk.core.models.settings import AppConfig
from imagedesk.ui.main_window import MainWindow
from imagedesk.ui.pages.activity_page import ActivityPage
from imagedesk.ui.pages.converter_page import ConverterPage
from imagedesk.ui.pages.settings_page import SettingsPage
from imagedesk.ui.pages.wallpaper_page import WallpaperPage
from imagedesk.ui.workers.qt_workers import ConversionWorker, WallpaperWorker

class PageAndMainWindowTests(QtTestCase):
    def test_all_four_pages_can_be_created_independently(self) -> None:
        pages = (ConverterPage(), WallpaperPage(), SettingsPage(), ActivityPage())
        self.assertEqual(len(pages), 4)
        self.assertTrue(all(page.layout() is not None for page in pages))
        self.assertIsNotNone(pages[0].progress_panel)
        self.assertIsNotNone(pages[1].wallpaper_preview)
        self.assertIsNotNone(pages[2].magick_status_indicator)
        self.assertIsNotNone(pages[3].conversion_history)
        self.assertTrue(pages[3].conversion_history.wordWrap())
        self.assertEqual(
            pages[3].conversion_history.horizontalScrollBarPolicy(),
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )

    def test_main_window_connects_worker_progress_to_extracted_panel(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            window = MainWindow(AppConfig(minimize_to_tray=False), Path(temp_dir) / "settings.json")
            worker = ConversionWorker([], "", "", "", "#000000", 98, False)
            worker.progress.connect(window._on_conversion_progress)
            worker.progress.emit(1, 4, "one.png", 1, 0)
            wallpaper_worker = WallpaperWorker("")
            wallpaper_worker.completed.connect(window._on_wallpaper_completed)
            wallpaper_worker.completed.emit("", "Wallpaper service unavailable")
            self.assertEqual(window.tabs.count(), 4)
            self.assertEqual(window.progress_bar.value(), 1)
            self.assertEqual(window.progress_label.text().splitlines()[0], "Processed 1/4 · Converted 1 · Failed 0")
            self.assertEqual(window.rotation_status.property("state"), "error")
            self.assertIs(window.source_edit, window.converter_page.source_picker.edit)
            window.close()

    def test_page_action_button_invokes_existing_coordinator_slot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, mock.patch.object(MainWindow, "start_rotation") as start_rotation:
            window = MainWindow(AppConfig(minimize_to_tray=False), Path(temp_dir) / "settings.json")
            QTest.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
            start_rotation.assert_called_once_with()
            window.close()

    def test_activity_empty_state_changes_when_records_arrive(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            window = MainWindow(AppConfig(minimize_to_tray=False), Path(temp_dir) / "settings.json")
            self.assertFalse(window.empty_state.isHidden())
            self.assertTrue(window.activity_page.conversion_section.isHidden())
            window._record_activity({
                "kind": "conversion", "at": "2026-11-28T12:00:00+05:30",
                "discovered": 1, "converted": 1, "failed": 0, "output_dir": temp_dir,
            })
            self.assertTrue(window.empty_state.isHidden())
            self.assertFalse(window.activity_page.conversion_section.isHidden())
            self.assertEqual(window.conversion_history.count(), 1)
            window.close()

    def test_shutdown_confirmation_can_be_cancelled_or_accepted(self) -> None:
        class ScanStub:
            def __init__(self) -> None:
                self.cancelled = False

            def isRunning(self) -> bool:
                return True

            def cancel(self) -> None:
                self.cancelled = True

            def wait(self, _timeout: int) -> bool:
                return True

        with tempfile.TemporaryDirectory() as temp_dir:
            window = MainWindow(AppConfig(minimize_to_tray=False), Path(temp_dir) / "settings.json")
            scan = ScanStub()
            window.scan_worker = scan
            with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                self.assertFalse(window._prepare_for_shutdown("close"))
            self.assertFalse(scan.cancelled)
            with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                self.assertTrue(window._prepare_for_shutdown("close"))
            self.assertTrue(scan.cancelled)
            window.deleteLater()
            self.app.processEvents()
