from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from imagedesk.core.conversion.naming import natural_sort_key
from imagedesk.core.conversion.scanner import enumerate_images
from imagedesk.core.wallpaper.selector import enumerate_wallpapers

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
