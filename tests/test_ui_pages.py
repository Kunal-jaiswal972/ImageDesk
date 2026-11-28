from __future__ import annotations
from tests.qt_test_case import QtTestCase
import tempfile
from pathlib import Path
from unittest import mock
from PySide6.QtCore import QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from imagedesk.core.models.settings import AppConfig
from imagedesk.services.settings import load_config
from imagedesk.ui.main_window import MainWindow
from imagedesk.ui.pages.activity_page import ActivityPage
from imagedesk.ui.pages.converter_page import ConverterPage
from imagedesk.ui.pages.settings_page import SettingsPage
from imagedesk.ui.pages.wallpaper_page import WallpaperPage
from imagedesk.ui.workers.qt_workers import ConversionWorker, WallpaperWorker

class PageAndMainWindowTests(QtTestCase):
    def setUp(self) -> None:
        self.magick_check_patcher = mock.patch.object(MainWindow, "_start_magick_check")
        self.magick_check_patcher.start()

    def tearDown(self) -> None:
        self.magick_check_patcher.stop()

    def test_first_launch_uses_default_size_and_centers_in_available_geometry(self) -> None:
        class Screen:
            def availableGeometry(self) -> QRect:
                return QRect(0, 0, 1280, 672)

        screen = Screen()
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(QApplication, "screens", return_value=[screen]), \
                mock.patch.object(QApplication, "primaryScreen", return_value=screen):
            window = MainWindow(AppConfig(minimize_to_tray=False), Path(temp_dir) / "settings.json")
            self.assertEqual(window.size().width(), 1024)
            self.assertEqual(window.size().height(), 538)
            self.assertEqual(window.minimumWidth(), 900)
            self.assertEqual(window.minimumHeight(), 520)
            self.assertEqual(window.geometry().topLeft().x(), 128)
            self.assertEqual(window.geometry().topLeft().y(), 67)
            window.deleteLater()
            self.app.processEvents()

        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(QApplication, "screens", return_value=[screen]), \
                mock.patch.object(QApplication, "primaryScreen", return_value=screen):
            legacy_config = AppConfig(
                window_x=90, window_y=0, window_width=1100, window_height=672,
                minimize_to_tray=False,
            )
            window = MainWindow(legacy_config, Path(temp_dir) / "settings.json")
            self.assertEqual(window.geometry(), QRect(128, 67, 1024, 538))
            window.deleteLater()
            self.app.processEvents()

    def test_all_pages_remain_scrollable_at_minimum_window_size(self) -> None:
        class Screen:
            def availableGeometry(self) -> QRect:
                return QRect(0, 0, 1920, 1080)

        screen = Screen()
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(QApplication, "screens", return_value=[screen]), \
                mock.patch.object(QApplication, "primaryScreen", return_value=screen):
            window = MainWindow(AppConfig(minimize_to_tray=False), Path(temp_dir) / "settings.json")
            window.resize(900, 520)
            window.show()
            self.app.processEvents()
            self.assertEqual(window.size(), window.minimumSize())
            self.assertEqual(window.tabs.count(), 4)
            for index in range(window.tabs.count()):
                scroll_area = window.tabs.widget(index)
                self.assertTrue(scroll_area.widgetResizable())
                self.assertIsNotNone(scroll_area.widget().layout())
                self.assertGreater(scroll_area.viewport().width(), 0)
                self.assertGreater(scroll_area.viewport().height(), 0)
            window.deleteLater()
            self.app.processEvents()

    def test_saved_geometry_restores_on_secondary_display(self) -> None:
        class Screen:
            def __init__(self, rect: QRect) -> None:
                self.rect = rect

            def availableGeometry(self) -> QRect:
                return self.rect

        primary = Screen(QRect(0, 0, 1600, 900))
        secondary = Screen(QRect(1600, 0, 1920, 1040))
        config = AppConfig(
            window_x=1800, window_y=100, window_width=1000, window_height=700,
            minimize_to_tray=False,
        )
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(QApplication, "screens", return_value=[primary, secondary]), \
                mock.patch.object(QApplication, "primaryScreen", return_value=primary):
            window = MainWindow(config, Path(temp_dir) / "settings.json")
            self.assertEqual(window.geometry(), QRect(1800, 100, 1000, 700))
            window.deleteLater()
            self.app.processEvents()

    def test_off_screen_geometry_recenters_and_small_display_caps_dimensions(self) -> None:
        class Screen:
            def __init__(self, rect: QRect) -> None:
                self.rect = rect

            def availableGeometry(self) -> QRect:
                return self.rect

        primary = Screen(QRect(0, 0, 1600, 860))
        config = AppConfig(
            window_x=5000, window_y=5000, window_width=1100, window_height=760,
            minimize_to_tray=False,
        )
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(QApplication, "screens", return_value=[primary]), \
                mock.patch.object(QApplication, "primaryScreen", return_value=primary):
            window = MainWindow(config, Path(temp_dir) / "settings.json")
            self.assertEqual(window.geometry(), QRect(250, 50, 1100, 760))
            window.deleteLater()
            self.app.processEvents()

        resized = Screen(QRect(0, 0, 1600, 672))
        resized_config = AppConfig(
            window_x=100, window_y=100, window_width=1000, window_height=700,
            minimize_to_tray=False,
        )
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(QApplication, "screens", return_value=[resized]), \
                mock.patch.object(QApplication, "primaryScreen", return_value=resized):
            window = MainWindow(resized_config, Path(temp_dir) / "settings.json")
            self.assertEqual(window.geometry(), QRect(300, 0, 1000, 672))
            window.deleteLater()
            self.app.processEvents()

        small = Screen(QRect(0, 0, 800, 600))
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(QApplication, "screens", return_value=[small]), \
                mock.patch.object(QApplication, "primaryScreen", return_value=small):
            window = MainWindow(AppConfig(minimize_to_tray=False), Path(temp_dir) / "settings.json")
            self.assertEqual(window.minimumSize().width(), 800)
            self.assertEqual(window.minimumSize().height(), 520)
            self.assertEqual(window.size(), window.minimumSize())
            window.deleteLater()
            self.app.processEvents()

    def test_window_size_and_maximized_state_are_saved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = AppConfig(minimize_to_tray=False)
            window = MainWindow(config, Path(temp_dir) / "settings.json")
            window.setGeometry(100, 80, 1000, 700)
            window._save_window_geometry()
            self.assertEqual((config.window_x, config.window_y, config.window_width, config.window_height), (100, 80, 1000, 700))
            self.assertFalse(config.window_maximized)
            window.showMaximized()
            self.app.processEvents()
            window._save_window_geometry()
            self.assertTrue(config.window_maximized)
            self.assertGreater(config.window_width, 0)
            self.assertGreater(config.window_height, 0)
            window.showNormal()
            self.app.processEvents()
            window._save_window_geometry()
            self.assertFalse(config.window_maximized)
            window.deleteLater()
            self.app.processEvents()

    def test_tray_show_restores_the_saved_window_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            window = MainWindow(AppConfig(window_maximized=True, minimize_to_tray=False), Path(temp_dir) / "settings.json")
            with mock.patch.object(window, "showMaximized") as show_maximized, \
                    mock.patch.object(window, "showNormal") as show_normal:
                window.show_window()
            show_maximized.assert_called_once_with()
            show_normal.assert_not_called()
            window.deleteLater()
            self.app.processEvents()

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
        self.assertFalse(pages[2].startup_group.isHidden())
        self.assertFalse(pages[2].notifications_group.isHidden())
        self.assertFalse(pages[2].launch_startup_status.isEnabled())

    def test_application_preferences_save_immediately_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "settings.json"
            window = MainWindow(AppConfig(minimize_to_tray=False), path)
            window.close_to_tray_checkbox.setChecked(False)
            saved = load_config(path)
            self.assertFalse(saved.close_to_tray)
            window.notify_conversion_finished_checkbox.setChecked(True)
            self.assertTrue(load_config(path).notify_conversion_finished)
            with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Reset):
                window._reset_preferences()
            reset = load_config(path)
            self.assertTrue(reset.close_to_tray)
            self.assertFalse(reset.notify_conversion_finished)
            window.deleteLater()
            self.app.processEvents()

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
