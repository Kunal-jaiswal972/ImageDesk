from __future__ import annotations

from pathlib import Path

from imagedesk.core.conversion.naming import natural_sort_key
from imagedesk.core.conversion.scanner import enumerate_images


def enumerate_wallpapers(folder: str | Path) -> list[Path]:
    """Enumerate supported desktop wallpaper formats at any depth."""
    extensions = {".jpg", ".jpeg", ".png", ".bmp"}
    return [
        path for path in enumerate_images(folder)
        if path.suffix.casefold() in extensions
    ]


def choose_random_image(
    images: list[Path], previous: str = "", randbelow=None
) -> Path | None:
    """Choose randomly while avoiding the previous image when possible."""
    if not images:
        return None
    import secrets

    choose_index = randbelow or secrets.randbelow
    candidates = list(images)
    if len(candidates) > 1 and previous:
        previous_resolved = str(Path(previous).expanduser().resolve())
        candidates = [path for path in candidates if str(path.resolve()) != previous_resolved]
    if not candidates:
        candidates = list(images)
    candidates.sort(key=lambda path: natural_sort_key(path.name))
    return candidates[choose_index(len(candidates))]
