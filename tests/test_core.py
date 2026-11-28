from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock, skipUnless

from imagedesk.core.conversion.converter import (
    MANIFEST_NAME,
    preflight_output,
    convert_batch,
)
from imagedesk.core.conversion.naming import natural_sort_key, sequential_output_names
from imagedesk.core.conversion.scanner import enumerate_images
from imagedesk.core.models.settings import AppConfig
from imagedesk.core.wallpaper.scheduler import (
    MAX_INTERVAL_MINUTES,
    MIN_INTERVAL_MINUTES,
    clamp_interval,
    interval_milliseconds,
)
from imagedesk.core.wallpaper.selector import choose_random_image, enumerate_wallpapers
from imagedesk.services.imagemagick import (
    build_convert_command,
    build_subprocess_options,
    find_magick,
    run_image_command,
)
from imagedesk.services.settings import load_config, save_config
from imagedesk.services.wallpaper.factory import create_wallpaper_service
from imagedesk.services.wallpaper.linux import LinuxWallpaperService
from imagedesk.services.wallpaper.macos import MacOSWallpaperService
from imagedesk.services.wallpaper.windows import WindowsWallpaperService
from imagedesk.ui.workers.qt_workers import ImageMagickCheckWorker


class NaturalSortingTests(unittest.TestCase):
    def test_natural_sort_orders_numeric_parts(self) -> None:
        values = ["img10.png", "img2.png", "img1.png"]
        self.assertEqual(sorted(values, key=natural_sort_key), ["img1.png", "img2.png", "img10.png"])

    def test_image_enumeration_is_recursive_and_naturally_sorted(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            (root / "nested").mkdir(parents=True)
            (root / "img10.png").touch()
            (root / "img2.png").touch()
            (root / "nested" / "img1.webp").touch()
            (root / "notes.txt").touch()
            result = enumerate_images(root)
            self.assertEqual(
                [p.relative_to(root).as_posix() for p in result],
                ["img2.png", "img10.png", "nested/img1.webp"],
            )

    def test_wallpaper_enumeration_uses_desktop_safe_formats(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("one.jpg", "two.PNG", "three.gif", "document.pdf"):
                (root / name).touch()
            self.assertEqual([p.name for p in enumerate_wallpapers(root)], ["one.jpg", "two.PNG"])

    def test_pre_cancelled_enumeration_returns_no_files(self) -> None:
        import threading

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "one.png").touch()
            cancellation = threading.Event()
            cancellation.set()
            self.assertEqual(enumerate_images(root, cancel_event=cancellation), [])

    def test_enumeration_excludes_output_subfolder(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            output = root / "output"
            output.mkdir(parents=True)
            (root / "input.png").touch()
            (output / "1.jpg").touch()
            result = enumerate_images(root, exclude_dirs=[output])
            self.assertEqual([p.name for p in result], ["input.png"])


class NamingAndRandomSelectionTests(unittest.TestCase):
    def test_sequential_names_start_at_one(self) -> None:
        self.assertEqual(sequential_output_names(4), ["1.jpg", "2.jpg", "3.jpg", "4.jpg"])
        self.assertEqual(sequential_output_names(0), [])
        with self.assertRaises(ValueError):
            sequential_output_names(-1)

    def test_random_selection_excludes_previous_when_possible(self) -> None:
        images = [Path("/wallpapers/a.jpg"), Path("/wallpapers/b.jpg"), Path("/wallpapers/c.jpg")]
        selected = choose_random_image(images, str(images[1]), randbelow=lambda size: 0)
        self.assertEqual(selected, images[0])
        self.assertNotEqual(selected.resolve(), images[1].resolve())

    def test_single_image_can_be_selected_again(self) -> None:
        image = Path("/wallpapers/only.jpg")
        self.assertEqual(choose_random_image([image], str(image), randbelow=lambda size: 0), image)

    def test_empty_wallpaper_list_returns_none(self) -> None:
        self.assertIsNone(choose_random_image([]))


class IntervalTests(unittest.TestCase):
    def test_interval_is_clamped_to_supported_limits(self) -> None:
        self.assertEqual(clamp_interval(-10), MIN_INTERVAL_MINUTES)
        self.assertEqual(clamp_interval(0), MIN_INTERVAL_MINUTES)
        self.assertEqual(clamp_interval(10), 10)
        self.assertEqual(clamp_interval(100000), MAX_INTERVAL_MINUTES)

    def test_invalid_persisted_settings_fall_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            path.write_text("[]", encoding="utf-8")
            config = load_config(path)
            self.assertEqual(config.interval_minutes, 10)

    def test_persisted_interval_is_clamped(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            path.write_text('{"interval_minutes": 99999}', encoding="utf-8")
            config = load_config(path)
            self.assertEqual(config.interval_minutes, MAX_INTERVAL_MINUTES)

    def test_settings_round_trip_preserves_existing_keys(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            original = AppConfig(
                source_dir="source",
                output_dir="output",
                wallpaper_dir="wallpapers",
                interval_minutes=17,
                rotation_enabled=True,
                last_wallpaper="wallpapers/one.jpg",
            )
            save_config(original, path)
            self.assertEqual(load_config(path), original)

    def test_interval_milliseconds_uses_clamped_interval(self) -> None:
        self.assertEqual(interval_milliseconds(0), 60_000)
        self.assertEqual(interval_milliseconds(2), 120_000)
        self.assertEqual(interval_milliseconds(24 * 60 + 1), 24 * 60 * 60 * 1000)

    def test_wallpaper_factory_selects_platform_adapters(self) -> None:
        self.assertIsInstance(create_wallpaper_service("win32"), WindowsWallpaperService)
        self.assertIsInstance(create_wallpaper_service("darwin"), MacOSWallpaperService)
        self.assertIsInstance(create_wallpaper_service("linux"), LinuxWallpaperService)

    def test_wallpaper_factory_rejects_unsupported_platform(self) -> None:
        from imagedesk.services.wallpaper.base import WallpaperError

        with self.assertRaises(WallpaperError):
            create_wallpaper_service("freebsd")


class ImageMagickCommandTests(unittest.TestCase):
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
        source = (Path(__file__).resolve().parents[1] / "imagedesk" / "ui" / "main_window.py").read_text(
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


@skipUnless(find_magick(), "ImageMagick is not installed")
class ImageMagickIntegrationTests(unittest.TestCase):
    def test_real_conversion_writes_numbered_jpeg_and_manifest(self) -> None:
        executable = find_magick()
        self.assertIsNotNone(executable)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source folder"
            output = root / "output folder"
            source.mkdir()
            output.mkdir()
            image = source / "red square.png"
            import subprocess

            subprocess.run(
                [executable, "-size", "16x12", "xc:red", str(image)],
                check=True,
                capture_output=True,
            )
            result = convert_batch(
                images=[image],
                source_dir=source,
                output_dir=output,
                executable=executable,
                background_color="#000000",
                quality=98,
            )
            self.assertEqual(result.converted, 1)
            self.assertEqual(result.failed, 0)
            self.assertTrue((output / "1.jpg").is_file())
            self.assertIn("1.jpg", (output / MANIFEST_NAME).read_text(encoding="utf-8"))

    def test_transparency_is_composited_onto_configured_background(self) -> None:
        executable = find_magick()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            output.mkdir()
            image = source / "transparent.png"
            import subprocess

            subprocess.run([executable, "-size", "4x4", "xc:none", str(image)], check=True)
            result = convert_batch(
                [image], output, executable, source_dir=source, background_color="#ffffff"
            )
            self.assertEqual(result.converted, 1)
            pixel = subprocess.run(
                [executable, str(output / "1.jpg"), "-format", "%[pixel:p{0,0}]", "info:"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertIn("255", pixel)

    def test_animated_input_uses_its_first_frame(self) -> None:
        executable = find_magick()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            output.mkdir()
            image = source / "two-frames.gif"
            import subprocess

            subprocess.run(
                [
                    executable, "-size", "4x4", "xc:red", "-delay", "10",
                    "-size", "4x4", "xc:blue", "-delay", "10", "-loop", "0", str(image),
                ],
                check=True,
                capture_output=True,
            )
            result = convert_batch([image], output, executable, source_dir=source)
            self.assertEqual(result.converted, 1)
            pixel = subprocess.run(
                [executable, str(output / "1.jpg"), "-format", "%[pixel:p{0,0}]", "info:"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertIn("254", pixel)

    def test_failed_image_does_not_stop_later_files(self) -> None:
        executable = find_magick()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            output.mkdir()
            broken = source / "01-broken.png"
            broken.write_bytes(b"not an image")
            valid = source / "02-valid.png"
            import subprocess

            subprocess.run([executable, "-size", "4x4", "xc:green", str(valid)], check=True)
            result = convert_batch([broken, valid], output, executable, source_dir=source)
            self.assertEqual(result.discovered, 2)
            self.assertEqual(result.converted, 1)
            self.assertEqual(result.failed, 1)
            self.assertTrue((output / "1.jpg").is_file())

    def test_unowned_output_is_never_overwritten(self) -> None:
        executable = find_magick()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            output.mkdir()
            image = source / "input.png"
            import subprocess

            subprocess.run([executable, "-size", "5x5", "xc:blue", str(image)], check=True)
            old_content = b"do not overwrite this"
            (output / "1.jpg").write_bytes(old_content)
            result = convert_batch([image], output, executable, source_dir=source)
            self.assertTrue(result.error)
            self.assertEqual((output / "1.jpg").read_bytes(), old_content)


    def test_edited_previous_output_is_not_treated_as_owned(self) -> None:
        executable = find_magick()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            output.mkdir()
            image = source / "input.png"
            import subprocess

            subprocess.run([executable, "-size", "5x5", "xc:orange", str(image)], check=True)
            first = convert_batch([image], output, executable, source_dir=source)
            self.assertEqual(first.converted, 1)
            # A user modification changes the hash from the generated manifest.
            (output / "1.jpg").write_bytes(b"user-owned file")
            previous, collisions = preflight_output(output, 1)
            self.assertEqual(previous, [])
            self.assertEqual(collisions, ["1.jpg"])

    def test_confirmed_replacement_removes_stale_previous_files(self) -> None:
        executable = find_magick()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            output.mkdir()
            import subprocess

            image1 = source / "one.png"
            image2 = source / "two.png"
            subprocess.run([executable, "-size", "5x5", "xc:blue", str(image1)], check=True)
            subprocess.run([executable, "-size", "5x5", "xc:red", str(image2)], check=True)
            first = convert_batch([image1, image2], output, executable, source_dir=source)
            self.assertEqual(first.converted, 2)
            second = convert_batch(
                [image1], output, executable, source_dir=source, allow_replace_previous=True
            )
            self.assertEqual(second.converted, 1)
            self.assertTrue((output / "1.jpg").exists())
            self.assertFalse((output / "2.jpg").exists())


if __name__ == "__main__":
    unittest.main()
