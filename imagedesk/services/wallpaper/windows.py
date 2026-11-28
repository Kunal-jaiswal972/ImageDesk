from __future__ import annotations

import ctypes
from pathlib import Path

from .base import WallpaperError, WallpaperService


class WindowsWallpaperService(WallpaperService):
    def _apply(self, image: Path) -> None:
        result = ctypes.windll.user32.SystemParametersInfoW(
            20, 0, str(image), 0x01 | 0x02
        )
        if not result:
            error = ctypes.get_last_error()
            raise WallpaperError(f"Windows could not set the wallpaper (error {error}).")
