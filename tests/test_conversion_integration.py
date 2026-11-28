import tempfile
import unittest
from pathlib import Path
from imagedesk.core.conversion.converter import MANIFEST_NAME, preflight_output, convert_batch
from imagedesk.services.imagemagick import find_magick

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
