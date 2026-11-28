from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    settings_schema_version: int = 2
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
    minimize_to_tray: bool = False
    close_to_tray: bool = True
    show_tray_icon: bool = True
    start_minimized: bool = False
    auto_start_on_login: bool = False
    remember_window_geometry: bool = True
    resume_wallpaper_rotation: bool = True
    notify_conversion_finished: bool = False
    notify_conversion_failed: bool = True
    notify_wallpaper_failed: bool = True
    window_x: int | None = None
    window_y: int | None = None
    window_width: int | None = None
    window_height: int | None = None
    window_maximized: bool = False
    extra_settings: dict[str, object] = field(default_factory=dict, repr=False, compare=False)

    @property
    def effective_wallpaper_dir(self) -> str:
        return self.wallpaper_dir.strip() or self.output_dir
