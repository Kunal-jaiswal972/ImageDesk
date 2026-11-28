from __future__ import annotations

from pathlib import Path

from imagedesk.core.models.conversion import ConversionResult


def write_conversion_failures(
    result: ConversionResult, config_directory: Path
) -> Path:
    path = config_directory / "conversion-errors.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        log.write(f"\n--- Conversion {result.output_dir} ---\n")
        for filename, error in result.failures:
            log.write(f"{filename}\n{error}\n\n")
    return path
