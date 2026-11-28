from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ConversionResult:
    discovered: int
    converted: int
    failed: int
    output_dir: str
    failures: list[tuple[str, str]] = field(default_factory=list)
    cancelled: bool = False
    error: str = ""
