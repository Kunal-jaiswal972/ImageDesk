from __future__ import annotations

import sys

from .base import WallpaperError, WallpaperService
from .linux import LinuxWallpaperService
from .macos import MacOSWallpaperService
from .windows import WindowsWallpaperService


def create_wallpaper_service(platform: str | None = None) -> WallpaperService:
    platform_name = platform or sys.platform
    if platform_name == "win32":
        return WindowsWallpaperService()
    if platform_name == "darwin":
        return MacOSWallpaperService()
    if platform_name.startswith("linux"):
        return LinuxWallpaperService()
    raise WallpaperError(
        f"Wallpaper changing is not implemented for {platform_name}."
    )
