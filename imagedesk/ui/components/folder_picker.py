from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget
from imagedesk.ui.styles.theme import SPACING


class FolderPicker(QWidget):
    pathChanged = Signal(str)
    browseRequested = Signal(object)

    def __init__(
        self,
        label: str,
        placeholder: str = "Choose a folder",
        must_exist: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.label_text = label
        self.must_exist = must_exist
        self.label = QLabel(label)
        self.label.setMinimumWidth(112)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setAccessibleName(label)
        self.browse_button = QPushButton("Browse…")
        self.browse_button.setAccessibleName(f"Browse for {label.lower()}")
        self.error_label = QLabel()
        self.error_label.setObjectName("folderError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SPACING["md"])
        row.addWidget(self.label)
        row.addWidget(self.edit, 1)
        row.addWidget(self.browse_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING["xs"])
        layout.addLayout(row)
        layout.addWidget(self.error_label)

        self.edit.textChanged.connect(self._on_text_changed)
        self.browse_button.clicked.connect(lambda: self.browseRequested.emit(self))
        self._validate_path()

    @property
    def path(self) -> str:
        return self.edit.text()

    def set_path(self, path: str) -> None:
        self.edit.setText(path)

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802 - Qt API name
        super().setEnabled(enabled)
        self.edit.setEnabled(enabled)
        self.browse_button.setEnabled(enabled)

    def _on_text_changed(self, value: str) -> None:
        self._validate_path()
        self.pathChanged.emit(value)

    def _validate_path(self) -> None:
        value = self.edit.text().strip()
        path = Path(value).expanduser() if value else None
        is_file = bool(path) and path.is_file()
        missing = bool(path) and self.must_exist and not path.is_dir()
        invalid = is_file or missing
        self.edit.setProperty("invalid", invalid)
        self.edit.style().unpolish(self.edit)
        self.edit.style().polish(self.edit)
        if invalid:
            message = (
                "This path points to a file. Choose a folder instead."
                if is_file
                else "Folder not found. Check the path or browse to an existing folder."
            )
            self.error_label.setText(message)
            self.error_label.show()
            self.edit.setAccessibleDescription(message)
        else:
            self.error_label.clear()
            self.error_label.hide()
            self.edit.setAccessibleDescription("")
