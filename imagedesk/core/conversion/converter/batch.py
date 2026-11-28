from __future__ import annotations

import shutil
import tempfile
import threading
from pathlib import Path
from typing import Callable, Sequence

from imagedesk.core.conversion.converter.manifest import (
    MANIFEST_NAME,
    _commit_batch,
    preflight_output,
)
from imagedesk.core.models.conversion import ConversionResult
from imagedesk.services.imagemagick import build_convert_command, run_image_command
from imagedesk.services.logging import log_error, log_exception

ProgressCallback = Callable[[int, int, str, int, int], None]


def convert_batch(
    images: Sequence[Path],
    output_dir: str | Path,
    executable: str,
    source_dir: str | Path | None = None,
    background_color: str = "#000000",
    quality: int = 98,
    allow_replace_previous: bool = False,
    cancel_event: threading.Event | None = None,
    progress: ProgressCallback | None = None,
) -> ConversionResult:
    """Convert a discovered image list into a numbered JPEG batch.

    Conversion happens in a temporary directory. The visible batch is changed
    only after staging succeeds, and previous app-owned files are backed up so
    a failed commit can be rolled back.
    """
    output = Path(output_dir).expanduser().resolve()
    source = Path(source_dir).expanduser().resolve() if source_dir else (images[0].parent.resolve() if images else Path.cwd())
    discovered = len(images)
    failures: list[tuple[str, str]] = []
    converted_names: list[str] = []

    try:
        output.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        log_exception(f"Could not create conversion output folder {output}", exc)
        return ConversionResult(discovered, 0, 0, str(output), error=str(exc))

    if not images:
        return ConversionResult(0, 0, 0, str(output))

    # Refuse unsafe collisions before starting expensive conversions.
    old_owned, collisions = preflight_output(output, discovered)
    if collisions:
        return ConversionResult(
            discovered, 0, 0, str(output),
            error=("The following output names already exist and are not part of the "
                   "previous ImageDesk batch: " + ", ".join(collisions[:8])),
        )
    if old_owned and not allow_replace_previous:
        return ConversionResult(
            discovered, 0, 0, str(output),
            error="A previous ImageDesk batch exists. Confirm replacement and try again.",
        )

    try:
        staging = Path(tempfile.mkdtemp(prefix=".imgdesk-stage-", dir=output))
    except OSError as exc:
        log_exception(f"Could not create conversion staging folder in {output}", exc)
        return ConversionResult(discovered, 0, 0, str(output), error=f"Could not create a temporary conversion folder: {exc}")
    try:
        success_count = 0
        failed_count = 0
        for index, image in enumerate(images, start=1):
            if cancel_event and cancel_event.is_set():
                return ConversionResult(
                    discovered, success_count, failed_count, str(output), failures, cancelled=True
                )
            current_target = staging / f"{success_count + 1}.jpg"
            command = build_convert_command(
                executable, image, current_target, background_color, quality
            )
            return_code, error = run_image_command(command, cancel_event)
            if cancel_event and cancel_event.is_set():
                return ConversionResult(
                    discovered, success_count, failed_count, str(output), failures, cancelled=True
                )
            if return_code == 0 and current_target.is_file() and current_target.stat().st_size > 0:
                success_count += 1
                converted_names.append(current_target.name)
            else:
                failed_count += 1
                detail = error or f"ImageMagick exited with status {return_code}"
                failures.append((str(image), detail))
                log_error(f"ImageMagick conversion failed for {image}", detail)

            if progress:
                progress(index, discovered, str(image), success_count, failed_count)

        if not converted_names:
            return ConversionResult(discovered, 0, failed_count, str(output), failures)

        _commit_batch(
            staging=staging,
            output=output,
            source=source,
            generated_names=converted_names,
            allow_replace_previous=allow_replace_previous,
        )
        return ConversionResult(discovered, success_count, failed_count, str(output), failures)
    except Exception as exc:
        log_exception(f"Could not commit conversion batch to {output}", exc)
        return ConversionResult(
            discovered,
            0,
            len(failures),
            str(output),
            failures,
            error=f"The new batch was not committed: {exc}",
        )
    finally:
        shutil.rmtree(staging, ignore_errors=True)
