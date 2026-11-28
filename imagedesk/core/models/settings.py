from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    source_dir: str = ""
    output_dir: str = str(Path.home() / "Pictures" / "ImageDesk")
    wallpaper_dir: str = ""
    interval_minutes: int = 10
    rotation_enabled: bool = False
    rotation_paused: bool = False
    start_immediately: bool = True
    last_wallpaper: str = ""
    background_color: str = "#000000"
    jpeg_quality: int = 98
    imagemagick_path: str = ""
    start_rotation_after_conversion: bool = False
    minimize_to_tray: bool = True
    window_x: int | None = None
    window_y: int | None = None
    window_width: int | None = None
    window_height: int | None = None
    window_maximized: bool = False

    @property
    def effective_wallpaper_dir(self) -> str:
        return self.wallpaper_dir.strip() or self.output_dir
