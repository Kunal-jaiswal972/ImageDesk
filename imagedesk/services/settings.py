from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from imagedesk.core.models.settings import AppConfig
from imagedesk.core.wallpaper.scheduler import clamp_interval
from imagedesk.services.logging import log_exception, log_error


CURRENT_SETTINGS_SCHEMA = 2
_STRING_FIELDS = (
    "source_dir", "output_dir", "wallpaper_dir", "last_wallpaper",
    "background_color", "imagemagick_path",
)
_BOOL_FIELDS = (
    "rotation_enabled", "rotation_paused", "start_immediately",
    "start_rotation_after_conversion", "minimize_to_tray", "close_to_tray",
    "show_tray_icon", "start_minimized", "auto_start_on_login", "remember_window_geometry",
    "resume_wallpaper_rotation", "notify_conversion_finished",
    "notify_conversion_failed", "notify_wallpaper_failed", "window_maximized",
)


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


def _validated_config(raw: dict[str, Any]) -> AppConfig:
    """Load recognized values independently so one bad field cannot erase others."""
    allowed = {item.name for item in fields(AppConfig)} - {"extra_settings"}
    values = {key: value for key, value in raw.items() if key in allowed}
    config = AppConfig()
    for name, value in values.items():
        try:
            if name in _BOOL_FIELDS:
                if type(value) is bool:
                    setattr(config, name, value)
            elif name in _STRING_FIELDS:
                if isinstance(value, str):
                    setattr(config, name, value)
            elif name in ("window_x", "window_y", "window_width", "window_height"):
                if value is None or (isinstance(value, int) and not isinstance(value, bool)):
                    setattr(config, name, value)
            elif name == "jpeg_quality":
                if isinstance(value, int) and not isinstance(value, bool):
                    config.jpeg_quality = max(95, min(100, value))
            elif name == "interval_minutes":
                if isinstance(value, int) and not isinstance(value, bool):
                    config.interval_minutes = clamp_interval(value)
            elif name == "settings_schema_version":
                if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= CURRENT_SETTINGS_SCHEMA:
                    config.settings_schema_version = value
        except (TypeError, ValueError, OverflowError) as exc:
            log_exception(f"Ignoring invalid stored setting {name!r}", exc)
            continue
    config.settings_schema_version = CURRENT_SETTINGS_SCHEMA
    config.extra_settings = {
        key: value for key, value in raw.items()
        if key not in allowed and key != "extra_settings"
    }
    return config


def migrate_settings(raw: dict[str, Any]) -> dict[str, Any]:
    """Upgrade known settings schemas while leaving existing preference keys intact."""
    migrated = dict(raw)
    version = migrated.get("settings_schema_version", 0)
    if not isinstance(version, int) or isinstance(version, bool) or version < 0:
        version = 0
    # Schema 1 adds app-level behavior and notification preferences. Dataclass
    # defaults supply these when absent; split the former combined tray setting
    # so legacy users retain their previous close-to-tray choice.
    if version < 1:
        if "close_to_tray" not in migrated:
            legacy_tray = migrated.get("minimize_to_tray", AppConfig.minimize_to_tray)
            migrated["close_to_tray"] = legacy_tray if type(legacy_tray) is bool else AppConfig.close_to_tray
        migrated["settings_schema_version"] = 1
    if version < 2:
        migrated["minimize_to_tray"] = False
        migrated["settings_schema_version"] = 2
    return migrated


def load_config(path: Path | None = None) -> AppConfig:
    path = path or config_file_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return AppConfig()
    except (json.JSONDecodeError, OSError, TypeError) as exc:
        log_exception(f"Could not load settings from {path}", exc)
        return AppConfig()
    if not isinstance(raw, dict):
        log_error(f"Could not load settings from {path}", "The settings file did not contain a JSON object.")
        return AppConfig()
    return _validated_config(migrate_settings(raw))


def save_config(config: AppConfig, path: Path | None = None) -> None:
    path = path or config_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    values = asdict(config)
    extras = values.pop("extra_settings", {})
    values.update({key: value for key, value in extras.items() if key not in values})
    values["settings_schema_version"] = CURRENT_SETTINGS_SCHEMA
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(values, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def reset_config(path: Path | None = None) -> AppConfig:
    """Persist and return defaults; caller must obtain explicit user confirmation."""
    config = AppConfig()
    save_config(config, path)
    return config
