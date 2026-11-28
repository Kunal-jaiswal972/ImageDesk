from __future__ import annotations

import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Sequence


def build_subprocess_options(platform: str | None = None) -> dict[str, object]:
    """Build direct-process options, hiding Windows console windows when needed."""
    target_platform = platform if platform is not None else sys.platform
    options: dict[str, object] = {"shell": False}
    if target_platform == "win32":
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        startupinfo = getattr(subprocess, "STARTUPINFO", None)
        if startupinfo is not None:
            startup = startupinfo()
            startup.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 1)
            startup.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
            options["startupinfo"] = startup
    return options


def find_magick(explicit_path: str = "") -> str | None:
    """Resolve ImageMagick without invoking a shell."""
    explicit = explicit_path.strip()
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        return shutil.which(explicit)
    return shutil.which("magick") or shutil.which("magick.exe")


def validate_magick(executable: str) -> tuple[bool, str]:
    try:
        process = subprocess.run(
            [executable, "-version"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            **build_subprocess_options(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    output = (process.stdout or process.stderr).strip()
    if process.returncode != 0:
        return False, output or f"ImageMagick exited with status {process.returncode}"
    return True, output.splitlines()[0] if output else "ImageMagick is available"


def build_convert_command(
    executable: str,
    source: Path,
    destination: Path,
    background_color: str,
    quality: int,
) -> list[str]:
    source_spec = f"{source}[0]"
    return [
        executable,
        source_spec,
        "-auto-orient",
        "-background", background_color,
        "-alpha", "remove",
        "-alpha", "off",
        "-sampling-factor", "4:4:4",
        "-quality", str(max(95, min(100, int(quality)))),
        "-define", "jpeg:dct-method=float",
        str(destination),
    ]


def run_image_command(
    command: Sequence[str], cancel_event: threading.Event | None
) -> tuple[int, str]:
    """Run ImageMagick with cooperative process cancellation."""
    try:
        process = subprocess.Popen(
            list(command),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            **build_subprocess_options(),
        )
    except OSError as exc:
        return 127, str(exc)

    while True:
        try:
            _stdout, stderr = process.communicate(timeout=0.2)
            return process.returncode or 0, (stderr or "").strip()
        except subprocess.TimeoutExpired:
            if cancel_event and cancel_event.is_set():
                process.terminate()
                try:
                    _stdout, stderr = process.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    _stdout, stderr = process.communicate()
                return 130, "Conversion cancelled" + (f": {stderr.strip()}" if stderr else "")
