from __future__ import annotations
from tests.qt_test_case import QtTestCase
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QSignalSpy, QTest
from imagedesk.ui.components.folder_picker import FolderPicker
from imagedesk.ui.components.image_preview import ImagePreview
from imagedesk.ui.components.progress_panel import ProgressPanel
from imagedesk.ui.components.status_indicator import StatusIndicator

class FolderPickerTests(QtTestCase):
    def test_selection_emits_path_and_browse_request(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            picker = FolderPicker("Source folder")
            changed = QSignalSpy(picker.pathChanged)
            browse = QSignalSpy(picker.browseRequested)
            picker.set_path(temp_dir)
            self.assertEqual(changed.count(), 1)
            self.assertEqual(changed.at(0)[0], temp_dir)
            self.assertFalse(picker.edit.property("invalid"))
            QTest.mouseClick(picker.browse_button, Qt.MouseButton.LeftButton)
            self.assertEqual(browse.count(), 1)
            self.assertIs(browse.at(0)[0], picker)

    def test_missing_path_has_inline_feedback_and_can_recover(self) -> None:
        picker = FolderPicker("Output folder")
        picker.set_path("Z:/folder-that-does-not-exist")
        self.assertTrue(picker.edit.property("invalid"))
        self.assertFalse(picker.error_label.isHidden())
        self.assertIn("Folder not found", picker.error_label.text())
        with tempfile.TemporaryDirectory() as temp_dir:
            picker.set_path(temp_dir)
        self.assertFalse(picker.edit.property("invalid"))
        self.assertTrue(picker.error_label.isHidden())

    def test_output_folder_can_be_created_on_demand(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            future_path = Path(temp_dir) / "new-output"
            picker = FolderPicker("Output folder", must_exist=False)
            picker.set_path(str(future_path))
            self.assertFalse(picker.edit.property("invalid"))
            self.assertTrue(picker.error_label.isHidden())

    def test_file_path_is_not_accepted_as_a_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / "image.png"
            file_path.write_text("content", encoding="utf-8")
            picker = FolderPicker("Output folder", must_exist=False)
            picker.set_path(str(file_path))
            self.assertTrue(picker.edit.property("invalid"))
            self.assertIn("points to a file", picker.error_label.text())

class ProgressAndStatusTests(QtTestCase):
    def test_progress_update_changes_counts_bar_and_current_file(self) -> None:
        panel = ProgressPanel()
        panel.update_progress(3, 8, "photo-3.png", 2, 1)
        self.assertEqual(panel.progress_bar.maximum(), 8)
        self.assertEqual(panel.progress_bar.value(), 3)
        self.assertEqual(panel.discovered_label.text(), "Discovered: 8")
        self.assertEqual(panel.completed_label.text(), "Completed: 2")
        self.assertEqual(panel.failed_label.text(), "Failed: 1")
        self.assertEqual(panel.current_file_label.text(), "Current file: photo-3.png")
        self.assertIn("Processed 3/8", panel.status_label.text())

    def test_status_states_keep_text_and_semantic_state(self) -> None:
        indicator = StatusIndicator()
        for state, text in (("running", "Rotation is running"), ("paused", "Rotation is paused"),
                            ("success", "ImageMagick ready"), ("error", "Wallpaper change failed")):
            indicator.set_state(state, text)
            self.assertEqual(indicator.property("state"), state)
            self.assertEqual(indicator.label.text(), text)
            self.assertIn(state.capitalize(), indicator.accessibleName())

class ImagePreviewTests(QtTestCase):
    def test_valid_image_loads_asynchronously(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.png"
            image = QImage(32, 24, QImage.Format.Format_RGB32)
            image.fill(QColor("#42618d"))
            self.assertTrue(image.save(str(path)))
            preview = ImagePreview()
            spy = QSignalSpy(preview.loadFinished)
            preview.set_path(str(path))
            self.wait_for(spy)
            self.assertEqual(spy.at(0), [str(path), True, ""])
            self.assertIsNotNone(preview.image_label.pixmap())
            self.assertIn("sample.png", preview.image_label.accessibleDescription())

    def test_missing_and_unreadable_images_show_recovery_state(self) -> None:
        preview = ImagePreview()
        missing_spy = QSignalSpy(preview.loadFinished)
        preview.set_path("missing.png")
        self.assertEqual(missing_spy.at(0)[1], False)
        self.assertEqual(preview.image_label.text(), "Preview unavailable")

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "not-an-image.png"
            path.write_text("not image data", encoding="utf-8")
            spy = QSignalSpy(preview.loadFinished)
            preview.set_path(str(path))
            self.wait_for(spy)
            self.assertFalse(spy.at(0)[1])
            self.assertEqual(preview.image_label.text(), "Preview unavailable")
