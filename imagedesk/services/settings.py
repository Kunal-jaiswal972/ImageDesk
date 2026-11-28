from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from imagedesk.core.models.settings import AppConfig
from imagedesk.core.wallpaper.scheduler import clamp_interval


def default_config_dir() -> Path:
    """Return a per-user configuration directory without extra dependencies."""
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return root / "ImageDesk"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ImageDesk"
    root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return root / "imagedesk"


def config_file_path() -> Path:
    return default_config_dir() / "settings.json"


def load_config(path: Path | None = None) -> AppConfig:
    path = path or config_file_path()
    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError, TypeError):
        return AppConfig()

    if not isinstance(raw, dict):
        return AppConfig()
    allowed = {field.name for field in fields(AppConfig)}
    values = {key: value for key, value in raw.items() if key in allowed}
    try:
        config = AppConfig(**values)
        for name in ("source_dir", "output_dir", "wallpaper_dir", "last_wallpaper", "background_color", "imagemagick_path"):
            value = getattr(config, name)
            if not isinstance(value, str):
                setattr(config, name, str(value) if value is not None else "")
        config.interval_minutes = clamp_interval(config.interval_minutes)
        config.jpeg_quality = max(95, min(100, int(config.jpeg_quality)))
        config.rotation_enabled = bool(config.rotation_enabled)
        config.rotation_paused = bool(config.rotation_paused)
        config.start_immediately = bool(config.start_immediately)
        config.start_rotation_after_conversion = bool(config.start_rotation_after_conversion)
        config.minimize_to_tray = bool(config.minimize_to_tray)
        for name in ("window_x", "window_y", "window_width", "window_height"):
            value = getattr(config, name)
            if isinstance(value, bool) or not isinstance(value, int):
                setattr(config, name, None)
        config.window_maximized = bool(config.window_maximized)
        return config
    except (TypeError, ValueError):
        return AppConfig()


def save_config(config: AppConfig, path: Path | None = None) -> None:
    path = path or config_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(asdict(config), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)
