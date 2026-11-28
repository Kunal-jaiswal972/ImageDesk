from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from imagedesk.core.conversion.naming import sequential_output_names
from imagedesk.services.logging import log_exception

MANIFEST_NAME = ".imagedesk-manifest.json"


def read_manifest(output_dir: str | Path) -> set[str]:
    path = Path(output_dir) / MANIFEST_NAME
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        log_exception(f"Could not read ImageDesk output manifest {path}", exc)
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
        except OSError as exc:
            log_exception(f"Could not verify ImageDesk output file {image}", exc)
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
    except Exception as exc:
        log_exception(f"Could not commit ImageDesk output batch in {output}", exc)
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
