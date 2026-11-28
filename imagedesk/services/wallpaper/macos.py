from __future__ import annotations

from pathlib import Path

from .base import WallpaperService, run_system_command


class MacOSWallpaperService(WallpaperService):
    def _apply(self, image: Path) -> None:
        posix_path = str(image.resolve()).replace("\\", "\\\\").replace('"', '\\"')
        script = (
            'tell application "System Events" to '
            f'tell every desktop to set picture to POSIX file "{posix_path}"'
        )
        run_system_command(["osascript", "-e", script], "set the macOS desktop wallpaper")
