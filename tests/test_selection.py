from __future__ import annotations
import unittest
from pathlib import Path
from imagedesk.core.conversion.naming import sequential_output_names
from imagedesk.core.wallpaper.selector import choose_random_image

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
