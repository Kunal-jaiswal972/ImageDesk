import tempfile
import unittest
from pathlib import Path
from unittest import mock
from imagedesk.core.conversion.converter import preflight_output
from imagedesk.services.imagemagick import build_convert_command, build_subprocess_options, find_magick, run_image_command
from imagedesk.ui.workers.qt_workers import ImageMagickCheckWorker

class ImageMagickCommandTests(unittest.TestCase):
    def test_explicit_imagemagick_path_detection(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "magick.exe"
            executable.write_text("binary placeholder", encoding="utf-8")
            self.assertEqual(find_magick(str(executable)), str(executable.resolve()))
            self.assertIsNone(find_magick(str(Path(temp) / "missing.exe")))

    def test_command_uses_safe_argument_list_and_first_frame(self) -> None:
        source = Path("/tmp/folder with spaces/animation file.gif")
        destination = Path("/tmp/output folder/1.jpg")
        command = build_convert_command("magick", source, destination, "#ffffff", 98)
        self.assertEqual(command[0], "magick")
        self.assertIn(f"{source}[0]", command)
        self.assertIn("-auto-orient", command)
        self.assertIn("4:4:4", command)
        self.assertIn("98", command)
        self.assertEqual(command[-1], str(destination))

    def test_preflight_distinguishes_unowned_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            (output / "1.jpg").write_bytes(b"unrelated")
            previous, collisions = preflight_output(output, 2)
            self.assertEqual(previous, [])
            self.assertEqual(collisions, ["1.jpg"])

    def test_windows_subprocess_options_hide_console_and_do_not_use_shell(self) -> None:
        options = build_subprocess_options("win32")
        self.assertFalse(options["shell"])
        self.assertIn("startupinfo", options)
        if hasattr(__import__("subprocess"), "CREATE_NO_WINDOW"):
            self.assertIn("creationflags", options)
            self.assertNotEqual(options["creationflags"], 0)

    def test_non_windows_subprocess_options_do_not_add_console_flags(self) -> None:
        for platform_name in ("linux", "darwin"):
            options = build_subprocess_options(platform_name)
            self.assertFalse(options["shell"])
            self.assertNotIn("startupinfo", options)
            self.assertNotIn("creationflags", options)

    def test_run_image_command_preserves_stderr_and_process_arguments(self) -> None:
        process = mock.Mock()
        process.returncode = 7
        process.communicate.return_value = ("", "bad input")
        with mock.patch("imagedesk.services.imagemagick.subprocess.Popen", return_value=process) as popen:
            return_code, error = run_image_command(["magick", "input.png", "output.jpg"], None)
        self.assertEqual(return_code, 7)
        self.assertEqual(error, "bad input")
        kwargs = popen.call_args.kwargs
        self.assertEqual(popen.call_args.args[0], ["magick", "input.png", "output.jpg"])
        self.assertFalse(kwargs["shell"])
        self.assertEqual(kwargs["stdout"], __import__("subprocess").PIPE)
        self.assertEqual(kwargs["stderr"], __import__("subprocess").PIPE)

    def test_minimize_lifecycle_does_not_hide_window_on_state_change(self) -> None:
        source = (Path(__file__).resolve().parents[1] / "imagedesk" / "ui" / "main_window" / "lifecycle.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("and self.isMinimized()", source)

    def test_tray_lifecycle_retains_icon_menu_activation_and_show(self) -> None:
        source = (Path(__file__).resolve().parents[1] / "imagedesk" / "ui" / "tray.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("self.icon.show()", source)
        self.assertIn("setContextMenu(menu)", source)
        self.assertIn("show_requested.emit()", source)

class ImageMagickStatusTests(unittest.TestCase):
    def test_check_worker_reports_missing_installation(self) -> None:
        worker = ImageMagickCheckWorker("")
        results = []
        worker.completed.connect(lambda *args: results.append(args))
        with mock.patch("imagedesk.ui.workers.qt_workers.find_magick", return_value=None):
            worker.run()
        self.assertEqual(results, [("", False, "", "")])

    def test_check_worker_reports_version_or_validation_error(self) -> None:
        worker = ImageMagickCheckWorker("magick.exe")
        results = []
        worker.completed.connect(lambda *args: results.append(args))
        with (
            mock.patch("imagedesk.ui.workers.qt_workers.find_magick", return_value="C:/ImageMagick/magick.exe"),
            mock.patch(
                "imagedesk.ui.workers.qt_workers.validate_magick",
                return_value=(True, "Version: ImageMagick 7.1.1"),
            ),
        ):
            worker.run()
        self.assertEqual(results, [("magick.exe", True, "Version: ImageMagick 7.1.1", "")])

        results.clear()
        with (
            mock.patch("imagedesk.ui.workers.qt_workers.find_magick", return_value="C:/ImageMagick/magick.exe"),
            mock.patch(
                "imagedesk.ui.workers.qt_workers.validate_magick",
                return_value=(False, "Unable to start ImageMagick"),
            ),
        ):
            worker.run()
        self.assertEqual(results, [("magick.exe", False, "", "Unable to start ImageMagick")])
