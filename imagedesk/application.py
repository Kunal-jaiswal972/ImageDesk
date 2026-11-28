from __future__ import annotations

import sys

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from imagedesk.services.settings import config_file_path, load_config
from imagedesk.ui.main_window import MainWindow
from imagedesk.ui.styles.theme import apply_theme
from imagedesk.ui.tray import load_application_icon


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("ImageDesk")
    app.setOrganizationName("ImageDesk")
    app.setQuitOnLastWindowClosed(False)
    apply_theme(app)
    app.setWindowIcon(load_application_icon())

    settings_path = config_file_path()
    config = load_config(settings_path)
    window = MainWindow(config, settings_path)
    if config.start_minimized:
        window.showMinimized()
    else:
        window.show()
    if config.window_maximized and not config.start_minimized:
        window.showMaximized()
    exit_code = app.exec()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    del window
    return exit_code
