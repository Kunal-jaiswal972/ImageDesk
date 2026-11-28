from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from imagedesk.core.conversion.converter import convert_batch, preflight_output
from imagedesk.core.conversion.scanner import enumerate_images
from imagedesk.core.models.conversion import ConversionResult
from imagedesk.core.wallpaper.selector import choose_random_image, enumerate_wallpapers
from imagedesk.services.imagemagick import find_magick, validate_magick
from imagedesk.services.logging import log_error, log_exception
from imagedesk.services.wallpaper.factory import create_wallpaper_service


class ScanWorker(QThread):
    completed = Signal(object, object, object, str, bool)

    def __init__(self, source_dir: str, output_dir: str) -> None:
        super().__init__()
        self.source_dir = source_dir
        self.output_dir = output_dir
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            images = enumerate_images(
                self.source_dir,
                exclude_dirs=[self.output_dir],
                cancel_event=self.cancel_event,
            )
            if self.cancel_event.is_set():
                self.completed.emit([], [], [], "", True)
                return
            previous, collisions = preflight_output(self.output_dir, len(images))
        except Exception as exc:
            log_exception("Could not scan images or inspect the output folder", exc)
            self.completed.emit([], [], [], str(exc), False)
        else:
            self.completed.emit(images, previous, collisions, "", False)


class ConversionWorker(QThread):
    progress = Signal(int, int, str, int, int)
    completed = Signal(object)

    def __init__(
        self,
        images: list[Path],
        source_dir: str,
        output_dir: str,
        executable: str,
        background_color: str,
        quality: int,
        allow_replace_previous: bool,
    ) -> None:
        super().__init__()
        self.images = images
        self.source_dir = source_dir
        self.output_dir = output_dir
        self.executable = executable
        self.background_color = background_color
        self.quality = quality
        self.allow_replace_previous = allow_replace_previous
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        result = convert_batch(
            images=self.images,
            source_dir=self.source_dir,
            output_dir=self.output_dir,
            executable=self.executable,
            background_color=self.background_color,
            quality=self.quality,
            allow_replace_previous=self.allow_replace_previous,
            cancel_event=self.cancel_event,
            progress=lambda *args: self.progress.emit(*args),
        )
        self.completed.emit(result)


class ImageMagickCheckWorker(QThread):
    completed = Signal(str, bool, str, str)

    def __init__(self, executable_hint: str) -> None:
        super().__init__()
        self.executable_hint = executable_hint

    def run(self) -> None:
        executable = find_magick(self.executable_hint)
        if not executable:
            log_error("ImageMagick executable is unavailable", "No magick executable was found on PATH or at the configured path.")
            self.completed.emit(self.executable_hint, False, "", "")
            return
        valid, details = validate_magick(executable)
        if valid:
            self.completed.emit(self.executable_hint, True, details, "")
        else:
            log_error(f"Could not verify ImageMagick at {executable}", details)
            self.completed.emit(self.executable_hint, False, "", details)


class WallpaperWorker(QThread):
    completed = Signal(str, str)

    def __init__(self, folder: str, previous: str = "", requested_path: str = "") -> None:
        super().__init__()
        self.folder = folder
        self.previous = previous
        self.requested_path = requested_path

    def run(self) -> None:
        try:
            if self.requested_path:
                selected = Path(self.requested_path).expanduser()
                if not selected.is_file():
                    raise RuntimeError(f"The previously selected wallpaper is no longer available: {selected}")
            else:
                images = enumerate_wallpapers(self.folder)
                selected = choose_random_image(images, self.previous)
                if selected is None:
                    raise RuntimeError(f"No supported images were found in: {self.folder}")
            create_wallpaper_service().set_wallpaper(selected)
        except Exception as exc:
            log_exception("Could not apply wallpaper", exc)
            self.completed.emit("", str(exc))
        else:
            self.completed.emit(str(selected), "")
