from __future__ import annotations

import logging
import tempfile
import unittest
from pathlib import Path

from imagedesk.services.logging import close_application_logging, configure_application_logging, log_error, log_exception
from imagedesk.services.uninstall import installed_uninstaller_path, remove_stale_conversion_staging


class UninstallServiceTests(unittest.TestCase):
    def test_uninstaller_is_found_next_to_frozen_windows_executable_with_spaces(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            install_dir = Path(temp) / "Program Files" / "Image Desk"
            install_dir.mkdir(parents=True)
            executable = install_dir / "ImageDesk.exe"
            uninstaller = install_dir / "unins000.exe"
            executable.touch()
            uninstaller.touch()

            self.assertEqual(
                installed_uninstaller_path("win32", True, executable), uninstaller
            )
            self.assertIsNone(installed_uninstaller_path("linux", True, executable))
            self.assertIsNone(installed_uninstaller_path("win32", False, executable))

    def test_stale_cleanup_only_removes_direct_app_staging_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "output with spaces"
            output.mkdir()
            stale = output / ".imgdesk-stage-old"
            stale.mkdir()
            (stale / "partial.jpg").touch()
            regular = output / "my temp folder"
            regular.mkdir()
            (output / ".imgdesk-stage-file").write_text("keep", encoding="utf-8")

            removed, failures = remove_stale_conversion_staging(output)

            self.assertEqual(removed, [stale])
            self.assertEqual(failures, [])
            self.assertFalse(stale.exists())
            self.assertTrue(regular.is_dir())
            self.assertTrue((output / ".imgdesk-stage-file").is_file())


class ApplicationLoggingTests(unittest.TestCase):
    def tearDown(self) -> None:
        logger = logging.getLogger("imagedesk")
        for handler in tuple(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

    def test_handled_errors_and_tracebacks_are_written_to_rotating_log(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = configure_application_logging(Path(temp))
            log_error("conversion failed", "ImageMagick returned exit code 1")
            try:
                raise ValueError("bad setting")
            except ValueError as exc:
                log_exception("settings could not be loaded", exc)

            content = path.read_text(encoding="utf-8")
            self.assertIn("conversion failed", content)
            self.assertIn("ImageMagick returned exit code 1", content)
            self.assertIn("settings could not be loaded", content)
            self.assertIn("ValueError: bad setting", content)
            self.assertEqual(logging.getLogger("imagedesk").handlers[0].stream.name, str(path))
            close_application_logging()


if __name__ == "__main__":
    unittest.main()
