from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence

from imagedesk.core.conversion.naming import sequential_output_names
from imagedesk.core.conversion.scanner import enumerate_images
from imagedesk.core.models.conversion import ConversionResult
from imagedesk.services.imagemagick import build_convert_command, run_image_command


MANIFEST_NAME = ".imagedesk-manifest.json"


ProgressCallback = Callable[[int, int, str, int, int], None]


def read_manifest(output_dir: str | Path) -> set[str]:
    path = Path(output_dir) / MANIFEST_NAME
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return set()
    names = payload.get("generated_files", []) if isinstance(payload, dict) else []
    if not isinstance(names, list):
        return set()
    # Accept only simple JPEG basenames. Never follow a path from a manifest.
    safe_names = {
        name for name in names
        if isinstance(name, str)
        and Path(name).name == name
        and name.casefold().endswith(".jpg")
    }
    checksums = payload.get("sha256") if isinstance(payload, dict) else None
    if not isinstance(checksums, dict):
        # Backward compatibility for early v1 manifests that recorded names only.
        return safe_names

    output = Path(output_dir)
    owned: set[str] = set()
    for name in safe_names:
        image = output / name
        expected = checksums.get(name)
        if not image.is_file() or not isinstance(expected, str):
            continue
        digest = hashlib.sha256()
        try:
            with image.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        except OSError:
            continue
        if digest.hexdigest() == expected:
            owned.add(name)
    return owned


def preflight_output(output_dir: str | Path, image_count: int) -> tuple[list[str], list[str]]:
    """Return (previous app-owned files, unowned name collisions)."""
    output = Path(output_dir).expanduser().resolve()
    owned = read_manifest(output)
    targets = set(sequential_output_names(image_count))
    previous = sorted(name for name in owned if (output / name).is_file())
    collisions = sorted(
        name for name in targets
        if (output / name).exists() and name not in owned
    )
    return previous, collisions


def _write_manifest(output: Path, generated_names: list[str], source_dir: Path) -> None:
    checksums: dict[str, str] = {}
    for name in generated_names:
        digest = hashlib.sha256()
        with (output / name).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        checksums[name] = digest.hexdigest()
    payload = {
        "version": 1,
        "generated_files": generated_names,
        "sha256": checksums,
        "source_dir": str(source_dir),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest = output / MANIFEST_NAME
    temporary = output / (MANIFEST_NAME + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, manifest)


def _commit_batch(
    staging: Path,
    output: Path,
    source: Path,
    generated_names: list[str],
    allow_replace_previous: bool,
) -> None:
    old_owned = read_manifest(output)
    existing_owned = {name for name in old_owned if (output / name).is_file()}
    if existing_owned and not allow_replace_previous:
        raise FileExistsError("A previous ImageDesk batch exists; confirmation is required to replace it.")

    targets = set(generated_names)
    unowned_collisions = [
        name for name in targets
        if (output / name).exists() and name not in old_owned
    ]
    if unowned_collisions:
        sample = ", ".join(unowned_collisions[:8])
        raise FileExistsError(
            "Refusing to overwrite files that are not owned by ImageDesk: " + sample
        )

    backup = staging / "previous-batch-backup"
    backup.mkdir()
    moved_old: list[str] = []
    installed_new: list[str] = []
    try:
        for name in sorted(existing_owned):
            os.replace(output / name, backup / name)
            moved_old.append(name)

        for name in generated_names:
            os.replace(staging / name, output / name)
            installed_new.append(name)

        _write_manifest(output, generated_names, source)
    except Exception:
        for name in installed_new:
            try:
                (output / name).unlink(missing_ok=True)
            except OSError:
                pass
        for name in moved_old:
            try:
                if (backup / name).exists():
                    os.replace(backup / name, output / name)
            except OSError:
                pass
        raise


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
