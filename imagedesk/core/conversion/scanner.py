from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Iterable

from .naming import natural_sort_key


SUPPORTED_IMAGE_EXTENSIONS = frozenset(
    {
        ".apng", ".arw", ".avif", ".bmp", ".cr2", ".cr3", ".crw", ".cut",
        ".dcm", ".dds", ".dib", ".dng", ".emf", ".eps", ".erf", ".exr",
        ".fax", ".fit", ".fits", ".gif", ".hdr", ".heic", ".heif", ".icns",
        ".ico", ".iiq", ".j2k", ".jp2", ".jpe", ".jpeg", ".jpg", ".jng",
        ".jxl", ".mat", ".mef", ".miff", ".mng", ".mos", ".mrw", ".nef",
        ".nrw", ".orf", ".otb", ".pam", ".pbm", ".pcd", ".pcx", ".pdf",
        ".pef", ".pfm", ".pgm", ".pic", ".pict", ".png", ".pnm", ".ppm",
        ".ps", ".psb", ".psd", ".raf", ".ras", ".raw", ".rw2", ".sgi",
        ".sixel", ".svg", ".svgz", ".tga", ".tif", ".tiff", ".wbmp", ".webp",
        ".wmf", ".wpg", ".xbm", ".xcf", ".xpm", ".xps", ".yuv",
    }
)


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def enumerate_images(
    source_dir: str | Path,
    exclude_dirs: Iterable[str | Path] = (),
    cancel_event: threading.Event | None = None,
) -> list[Path]:
    """Recursively enumerate supported image files in deterministic order."""
    source = Path(source_dir).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"Source folder does not exist: {source}")
    if not source.is_dir():
        raise NotADirectoryError(f"Source path is not a folder: {source}")

    exclusions: list[Path] = []
    for item in exclude_dirs:
        try:
            exclusions.append(Path(item).expanduser().resolve())
        except OSError:
            continue

    found: list[Path] = []
    for current, dirs, files in os.walk(source):
        if cancel_event and cancel_event.is_set():
            break
        current_path = Path(current).resolve()
        dirs[:] = sorted(
            [
                directory for directory in dirs
                if not any(
                    _is_within((current_path / directory).resolve(), excluded)
                    for excluded in exclusions
                )
            ],
            key=natural_sort_key,
        )
        for filename in files:
            if cancel_event and cancel_event.is_set():
                break
            path = current_path / filename
            if path.suffix.casefold() in SUPPORTED_IMAGE_EXTENSIONS and path.is_file():
                found.append(path)

    return sorted(found, key=lambda path: natural_sort_key(path.relative_to(source)))
