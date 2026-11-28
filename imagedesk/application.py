from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from imagedesk.services.settings import config_file_path, load_config
from imagedesk.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("ImageDesk")
    app.setOrganizationName("ImageDesk")
    app.setQuitOnLastWindowClosed(False)

    settings_path = config_file_path()
    config = load_config(settings_path)
    window = MainWindow(config, settings_path)
    window.show()
    return app.exec()
