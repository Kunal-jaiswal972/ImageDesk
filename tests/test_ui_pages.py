from __future__ import annotations
from tests.qt_test_case import QtTestCase
import tempfile
from pathlib import Path
from unittest import mock
from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from imagedesk.core.models.settings import AppConfig
from imagedesk import application as application_module
from imagedesk.application import is_automatic_launch, show_initial_window
from imagedesk.services.startup import StartupRegistrationError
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
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch("imagedesk.ui.main_window.window.startup.is_startup_enabled", return_value=False):
            window = MainWindow(AppConfig(window_maximized=True, minimize_to_tray=False), Path(temp_dir) / "settings.json")
            taskbar_controller = mock.Mock()
            window.taskbar_controller = taskbar_controller
            with mock.patch.object(window, "showMaximized") as show_maximized, \
                    mock.patch.object(window, "showNormal") as show_normal:
                window.show_window()
            show_maximized.assert_called_once_with()
            show_normal.assert_not_called()
            taskbar_controller.window_shown.assert_called_once_with(force_restore=True)
            window.deleteLater()
            self.app.processEvents()

    def test_settings_exit_button_uses_the_complete_exit_flow(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(MainWindow, "exit_app") as exit_app:
            window = MainWindow(AppConfig(), Path(temp_dir) / "settings.json")
            QTest.mouseClick(window.exit_button, Qt.MouseButton.LeftButton)
            exit_app.assert_called_once_with()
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
        self.assertTrue(pages[2].launch_startup_checkbox.isEnabled())
        self.assertIn("Checking", pages[2].launch_startup_status.text())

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

    def test_startup_checkbox_manages_registration_and_persists_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch("imagedesk.ui.main_window.window.startup.is_startup_enabled", side_effect=[False, True, False]), \
                mock.patch("imagedesk.ui.main_window.window.startup.startup_entry_path", return_value=Path(temp_dir) / "imagedesk.desktop"), \
                mock.patch("imagedesk.ui.main_window.window.startup.enable_startup") as enable, \
                mock.patch("imagedesk.ui.main_window.window.startup.disable_startup") as disable:
            path = Path(temp_dir) / "settings.json"
            window = MainWindow(AppConfig(), path)
            window.launch_startup_checkbox.setChecked(True)
            enable.assert_called_once_with()
            self.assertTrue(load_config(path).auto_start_on_login)
            self.assertIn("Enabled", window.launch_startup_status.text())
            window.launch_startup_checkbox.setChecked(False)
            disable.assert_called_once_with()
            self.assertFalse(load_config(path).auto_start_on_login)
            window.close()

    def test_startup_registration_failure_reverts_checkbox_and_reports_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch("imagedesk.ui.main_window.window.startup.is_startup_enabled", return_value=False), \
                mock.patch("imagedesk.ui.main_window.window.startup.startup_entry_path", return_value=Path(temp_dir) / "imagedesk.desktop"), \
                mock.patch("imagedesk.ui.main_window.window.startup.enable_startup", side_effect=StartupRegistrationError("access denied")):
            window = MainWindow(AppConfig(), Path(temp_dir) / "settings.json")
            window.launch_startup_checkbox.setChecked(True)
            self.assertFalse(window.launch_startup_checkbox.isChecked())
            self.assertIn("access denied", window.launch_startup_status.text())
            window.close()

    def test_automatic_and_manual_launch_arguments_are_distinguished(self) -> None:
        self.assertFalse(is_automatic_launch(["imagedesk"]))
        self.assertTrue(is_automatic_launch(["imagedesk", "--autostart"]))

    def test_start_minimized_only_applies_to_automatic_launches(self) -> None:
        class WindowStub:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def show(self) -> None:
                self.calls.append("show")

            def showMinimized(self) -> None:
                self.calls.append("showMinimized")

            def showMaximized(self) -> None:
                self.calls.append("showMaximized")

        config = AppConfig(start_minimized=True)
        manual = WindowStub()
        automatic = WindowStub()
        show_initial_window(manual, config, False)
        show_initial_window(automatic, config, True)
        self.assertEqual(manual.calls, ["show"])
        self.assertEqual(automatic.calls, ["showMinimized"])

    def test_startup_minimized_window_hides_to_tray_independent_of_regular_minimize_setting(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            self.app.setProperty("automaticLaunch", True)
            try:
                window = MainWindow(
                    AppConfig(start_minimized=True, minimize_to_tray=False),
                    Path(temp_dir) / "settings.json",
                )
            finally:
                self.app.setProperty("automaticLaunch", False)
            tray = mock.Mock()
            tray.isVisible.return_value = True
            window.tray = tray
            with mock.patch.object(window, "isMinimized", return_value=True), \
                    mock.patch("imagedesk.ui.main_window.window.QTimer.singleShot") as single_shot:
                window.changeEvent(QEvent(QEvent.Type.WindowStateChange))
            single_shot.assert_called_once()
            self.assertFalse(window._startup_minimize_pending)
            window.close()

    def test_regular_minimize_keeps_window_visible_in_taskbar_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            window = MainWindow(AppConfig(), Path(temp_dir) / "settings.json")
            with mock.patch.object(window, "isMinimized", return_value=True), \
                    mock.patch("imagedesk.ui.main_window.window.QTimer.singleShot") as single_shot:
                window.changeEvent(QEvent(QEvent.Type.WindowStateChange))
            single_shot.assert_not_called()
            window.close()

    def test_application_startup_loads_settings_then_window_without_starting_conversion(self) -> None:
        events: list[str] = []

        class AppStub:
            def __init__(self, argv) -> None:
                self.argv = argv

            def setProperty(self, _name, _value) -> None:
                pass

            def setApplicationName(self, _name) -> None:
                pass

            def setOrganizationName(self, _name) -> None:
                pass

            def setQuitOnLastWindowClosed(self, _value) -> None:
                pass

            def setWindowIcon(self, _icon) -> None:
                pass

            def exec(self) -> int:
                events.append("exec")
                return 0

        class WindowStub:
            def show(self) -> None:
                events.append("show")

            def showMinimized(self) -> None:
                events.append("showMinimized")

            def showMaximized(self) -> None:
                events.append("showMaximized")

            def deleteLater(self) -> None:
                events.append("deleteLater")

            def start_conversion(self) -> None:
                events.append("conversion")

        window = WindowStub()
        with tempfile.TemporaryDirectory() as temp_dir, \
                mock.patch.object(application_module, "QApplication", AppStub), \
                mock.patch.object(application_module, "MainWindow", side_effect=lambda *_args: (events.append("window"), window)[1]), \
                mock.patch.object(application_module, "config_file_path", return_value=Path(temp_dir) / "settings.json"), \
                mock.patch.object(application_module, "load_config", side_effect=lambda _path: (events.append("settings"), AppConfig(start_minimized=True))[1]), \
                mock.patch.object(application_module, "apply_theme"), \
                mock.patch.object(application_module, "load_application_icon", return_value=None), \
                mock.patch.object(application_module.QCoreApplication, "sendPostedEvents"):
            self.assertEqual(application_module.main(["ImageDesk.exe", "--autostart"]), 0)
        self.assertEqual(events[:4], ["settings", "window", "showMinimized", "exec"])
        self.assertNotIn("conversion", events)

    def test_rotation_recovery_respects_paused_stopped_preference_and_empty_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            folder = root / "wallpapers"
            folder.mkdir()
            image = folder / "wallpaper.jpg"
            image.write_bytes(b"fake image")
            config = AppConfig(
                wallpaper_dir=str(folder), rotation_enabled=True,
                resume_wallpaper_rotation=True, start_immediately=False,
            )
            window = MainWindow(config, root / "settings.json")
            window._restore_rotation()
            self.assertTrue(window.timer.isActive())
            window.pause_rotation()
            self.assertTrue(load_config(root / "settings.json").rotation_paused)
            window._restore_rotation()
            self.assertFalse(window.timer.isActive())
            self.assertTrue(window.rotation_paused)
            window.resume_rotation()
            self.assertTrue(window.timer.isActive())
            window.stop_rotation()
            self.assertFalse(load_config(root / "settings.json").rotation_enabled)
            window.config.rotation_enabled = True

            window.config.resume_wallpaper_rotation = False
            window._restore_rotation()
            self.assertFalse(window.timer.isActive())
            self.assertFalse(window.rotation_paused)
            self.assertTrue(window.config.rotation_enabled)

            window.config.resume_wallpaper_rotation = True
            image.unlink()
            window._restore_rotation()
            self.assertFalse(window.timer.isActive())
            self.assertTrue(window.config.rotation_enabled)
            self.assertIn("no supported wallpapers", window.rotation_status.label.text())

            window.config.wallpaper_dir = str(root / "missing")
            window._restore_rotation()
            self.assertFalse(window.timer.isActive())
            self.assertIn("folder is unavailable", window.rotation_status.label.text())

            window.config.rotation_enabled = False
            window._restore_rotation()
            self.assertFalse(window.timer.isActive())
            window.close()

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

    def test_wallpaper_history_previous_and_next_dispatch_existing_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first = root / "first.jpg"
            second = root / "second.jpg"
            third = root / "third.jpg"
            for path in (first, second, third):
                path.write_bytes(b"image")
            window = MainWindow(AppConfig(
                wallpaper_dir=str(root),
                minimize_to_tray=False,
                last_wallpaper=str(second),
            ), root / "settings.json")
            window._wallpaper_history = [str(first), str(second), str(third)]
            window._wallpaper_history_index = 1
            with mock.patch.object(window, "_start_wallpaper_change") as start:
                window.previous_wallpaper()
                start.assert_called_once_with(
                    silent=False,
                    requested_path=str(first),
                    history_mode="previous",
                    target_history_index=0,
                )
            with mock.patch.object(window, "_start_wallpaper_change") as start:
                window.next_wallpaper()
                start.assert_called_once_with(
                    silent=False,
                    requested_path=str(third),
                    history_mode="next",
                    target_history_index=2,
                )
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
