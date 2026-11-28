from __future__ import annotations

import subprocess
from abc import ABC, abstractmethod
from pathlib import Path


class WallpaperError(RuntimeError):
    pass


def run_system_command(command: list[str], description: str) -> None:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=15, check=False
        )
    except FileNotFoundError as exc:
        raise WallpaperError(
            f"Required system command not found for {description}: {command[0]}"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise WallpaperError(f"Timed out while {description}.") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise WallpaperError(f"Could not {description}. {detail}".strip())


class WallpaperService(ABC):
    def set_wallpaper(self, path: str | Path) -> None:
        image = Path(path).expanduser().resolve()
        if not image.is_file():
            raise WallpaperError(f"Wallpaper image no longer exists: {image}")
        try:
            self._apply(image)
        except WallpaperError:
            raise
        except Exception as exc:
            raise WallpaperError(str(exc)) from exc

    @abstractmethod
    def _apply(self, image: Path) -> None:
        raise NotImplementedError
