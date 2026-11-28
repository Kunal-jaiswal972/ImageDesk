from __future__ import annotations

import re
from pathlib import Path


def natural_sort_key(value: str | Path) -> tuple:
    """Natural, case-insensitive sort key with a deterministic tie-breaker."""
    text = str(value).replace("\\", "/")
    pieces = re.split(r"(\d+)", text.casefold())
    key = tuple((1, int(part)) if part.isdigit() else (0, part) for part in pieces)
    return key + ((2, text),)


def sequential_output_names(count: int) -> list[str]:
    if count < 0:
        raise ValueError("Image count cannot be negative")
    return [f"{index}.jpg" for index in range(1, count + 1)]
