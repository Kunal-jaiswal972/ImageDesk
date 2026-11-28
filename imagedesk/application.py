from __future__ import annotations

import sys

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from imagedesk.core.models.settings import AppConfig
from imagedesk.services.logging import close_application_logging, configure_application_logging, install_exception_hooks
from imagedesk.services.settings import config_file_path, load_config
from imagedesk.ui.main_window import MainWindow
from imagedesk.ui.styles.theme import apply_theme
from imagedesk.ui.tray import load_application_icon


def is_automatic_launch(argv: list[str] | None = None) -> bool:
    """Identify an OS startup invocation without interpreting arbitrary commands."""
    arguments = sys.argv[1:] if argv is None else argv[1:]
    return "--autostart" in arguments


def show_initial_window(window: MainWindow, config: AppConfig, automatic_launch: bool) -> None:
    minimized = automatic_launch and config.start_minimized
    if minimized:
        window.showMinimized()
    else:
        window.show()
    if config.window_maximized and not minimized:
        window.showMaximized()


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv if argv is None else argv)
    automatic_launch = is_automatic_launch(arguments)
    qt_arguments = [argument for argument in arguments if argument != "--autostart"]
    settings_path = config_file_path()
    configure_application_logging(settings_path.parent)
    install_exception_hooks()
    app = QApplication(qt_arguments)
    app.setProperty("automaticLaunch", automatic_launch)
    app.setApplicationName("ImageDesk")
    app.setOrganizationName("ImageDesk")
    app.setQuitOnLastWindowClosed(False)
    apply_theme(app)
    app.setWindowIcon(load_application_icon())

    config = load_config(settings_path)
    window = MainWindow(config, settings_path)
    show_initial_window(window, config, automatic_launch)
    if automatic_launch and config.auto_start_on_login and config.start_minimized:
        window.show_startup_notification()
    exit_code = app.exec()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    del window
    close_application_logging()
    return exit_code
