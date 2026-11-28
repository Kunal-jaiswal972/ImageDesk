from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from imagedesk.core.models.settings import AppConfig
from imagedesk.core.wallpaper.scheduler import MAX_INTERVAL_MINUTES, MIN_INTERVAL_MINUTES, clamp_interval, interval_milliseconds
from imagedesk.services.settings import load_config, save_config
from imagedesk.services.wallpaper.factory import create_wallpaper_service
from imagedesk.services.wallpaper.linux import LinuxWallpaperService
from imagedesk.services.wallpaper.macos import MacOSWallpaperService
from imagedesk.services.wallpaper.windows import WindowsWallpaperService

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

    def test_old_settings_default_window_geometry(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            path.write_text('{"interval_minutes": 17}', encoding="utf-8")
            config = load_config(path)
            self.assertIsNone(config.window_x)
            self.assertIsNone(config.window_y)
            self.assertIsNone(config.window_width)
            self.assertIsNone(config.window_height)
            self.assertFalse(config.window_maximized)

    def test_window_geometry_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            original = AppConfig(window_x=125, window_y=90, window_width=1100, window_height=760, window_maximized=True)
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
