from __future__ import annotations

import json
from pathlib import Path

from imagedesk import __version__
from imagedesk.services.logging import log_exception, log_error


class ActivityMixin:
    @property
    def activity_file(self) -> Path:
        return self.config_path.parent / "activity.jsonl"

    def _record_activity(self, entry: dict[str, object]) -> None:
        try:
            self.activity_file.parent.mkdir(parents=True, exist_ok=True)
            with self.activity_file.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as exc:
            log_exception("Could not write ImageDesk activity history", exc)
        self.refresh_activity()

    def refresh_activity(self) -> None:
        self.conversion_history.clear()
        self.wallpaper_history.clear()
        self.error_history.clear()
        records = []
        try:
            for line in self.activity_file.read_text(encoding="utf-8").splitlines():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    log_error("Could not read an ImageDesk activity entry", "Invalid JSON in activity.jsonl.")
                    continue
        except FileNotFoundError:
            pass
        except OSError as exc:
            log_exception("Could not read ImageDesk activity history", exc)
        for item in reversed(records[-200:]):
            at = item.get("at", "Unknown time")
            if item.get("kind") == "conversion":
                self.conversion_history.addItem(
                    f"{at}  ·  {item.get('converted', 0)}/{item.get('discovered', 0)} converted  ·  "
                    f"{item.get('failed', 0)} failed  ·  {item.get('output_dir', '')}"
                )
                if item.get("error"):
                    self.error_history.addItem(f"{at}  ·  Conversion: {item['error']}")
            elif item.get("kind") == "wallpaper":
                self.wallpaper_history.addItem(f"{at}  ·  {item.get('path', '')}")
            elif item.get("kind") == "wallpaper_error":
                self.error_history.addItem(f"{at}  ·  Wallpaper: {item.get('error', '')}")
        error_log = self.config_path.parent / "conversion-errors.log"
        if error_log.is_file():
            try:
                lines = [line.strip() for line in error_log.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
                for line in lines[-12:]:
                    self.error_history.addItem(line[:500])
            except OSError as exc:
                log_exception("Could not read the detailed conversion error log", exc)
        application_log = self.config_path.parent / "imagedesk.log"
        if application_log.is_file():
            try:
                lines = [line.strip() for line in application_log.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
                for line in lines[-12:]:
                    self.error_history.addItem(line[:500])
            except OSError as exc:
                log_exception("Could not read the ImageDesk application log", exc)
        self.log_path_label.setText(f"Activity: {self.activity_file}\nApplication log: {application_log}\nConversion error log: {error_log}")
        self.activity_magick_label.setText(f"ImageMagick status: {self.magick_status_label.text()}")
        self.version_label.setText(f"ImageDesk version: {__version__}")
        self.settings_version_label.setText(f"ImageDesk version: {__version__}")
        history_sections = (
            (self.activity_page.conversion_section, self.conversion_history),
            (self.activity_page.wallpaper_section, self.wallpaper_history),
            (self.activity_page.error_section, self.error_history),
        )
        for section, items in history_sections:
            section.setVisible(items.count() > 0)
        self.empty_state.setVisible(not any(items.count() for _, items in history_sections))
