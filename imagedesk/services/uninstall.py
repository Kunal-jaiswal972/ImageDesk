from __future__ import annotations

import shutil
import sys
from pathlib import Path


UNINSTALLER_NAME = "unins000.exe"
STAGING_DIRECTORY_PREFIX = ".imgdesk-stage-"


def installed_uninstaller_path(
    platform: str | None = None,
    frozen: bool | None = None,
    executable: str | Path | None = None,
) -> Path | None:
    """Return the adjacent Windows installer uninstaller, if this is installed."""
    target_platform = sys.platform if platform is None else platform
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if target_platform != "win32" or not is_frozen:
        return None
    executable_path = Path(executable or sys.executable).expanduser().resolve()
    candidate = executable_path.parent / UNINSTALLER_NAME
    return candidate if candidate.is_file() else None


def remove_stale_conversion_staging(output_directory: str | Path) -> tuple[list[Path], list[tuple[Path, OSError]]]:
    """Remove only app-named staging dirs under the currently configured output."""
    text = str(output_directory).strip()
    if not text:
        return [], []
    root = Path(text).expanduser().resolve()
    if not root.is_dir():
        return [], []

    removed: list[Path] = []
    failures: list[tuple[Path, OSError]] = []
    for candidate in root.glob(f"{STAGING_DIRECTORY_PREFIX}*"):
        try:
            if candidate.is_symlink() or not candidate.is_dir():
                continue
            resolved = candidate.resolve(strict=True)
            if resolved.parent != root:
                continue
            shutil.rmtree(resolved)
            removed.append(resolved)
        except OSError as exc:
            failures.append((candidate, exc))
    return removed, failures
