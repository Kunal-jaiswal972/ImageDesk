from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon, QWidget


def load_application_icon() -> QIcon:
    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        icon_path = bundle_root / "assets" / "icon.ico"
    else:
        icon_path = Path(__file__).resolve().parents[2] / "packaging" / "assets" / "icon.ico"
    if icon_path.is_file():
        icon = QIcon(str(icon_path))
        if not icon.isNull():
            return icon
    return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)


class SystemTrayController(QObject):
    show_requested = Signal()
    change_wallpaper_requested = Signal()
    toggle_rotation_requested = Signal()
    exit_requested = Signal()
    message_clicked = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.icon: QSystemTrayIcon | None = None
        self.rotation_action: QAction | None = None

        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.icon = QSystemTrayIcon(parent)
        icon = load_application_icon()
        if icon.isNull():
            icon = parent.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.icon.setIcon(icon)
        self.icon.setToolTip("ImageDesk — wallpaper rotation")
        menu = QMenu(parent)
        show_action = QAction("Show ImageDesk", parent)
        show_action.triggered.connect(lambda _checked=False: self.show_requested.emit())
        change_action = QAction("Change wallpaper now", parent)
        change_action.triggered.connect(
            lambda _checked=False: self.change_wallpaper_requested.emit()
        )
        self.rotation_action = QAction("Pause rotation", parent)
        self.rotation_action.triggered.connect(
            lambda _checked=False: self.toggle_rotation_requested.emit()
        )
        exit_action = QAction("Exit", parent)
        exit_action.triggered.connect(lambda _checked=False: self.exit_requested.emit())
        menu.addAction(show_action)
        menu.addAction(change_action)
        menu.addAction(self.rotation_action)
        menu.addSeparator()
        menu.addAction(exit_action)
        self.icon.setContextMenu(menu)
        self.icon.activated.connect(self._on_activated)
        self.icon.messageClicked.connect(self.message_clicked.emit)
        self.icon.show()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_requested.emit()
