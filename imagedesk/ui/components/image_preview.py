from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QImageReader, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class _PreviewSignals(QObject):
    loaded = Signal(int, object, str)


class _PreviewTask(QRunnable):
    def __init__(self, request_id: int, path: str, size: QSize) -> None:
        super().__init__()
        self.request_id = request_id
        self.path = path
        self.size = size
        self.signals = _PreviewSignals()

    def run(self) -> None:
        reader = QImageReader(self.path)
        reader.setAutoTransform(True)
        source_size = reader.size()
        if source_size.isValid() and self.size.isValid():
            scaled = source_size.scaled(self.size, Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(scaled)
        image = reader.read()
        self.signals.loaded.emit(self.request_id, image, reader.errorString() if image.isNull() else "")


class ImagePreview(QFrame):
    loadFinished = Signal(str, bool, str)

    def __init__(self, placeholder: str = "No wallpaper applied this session", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("previewFrame")
        self.setMinimumSize(180, 120)
        self.setMaximumSize(300, 210)
        self.placeholder = placeholder
        self.image_label = QLabel(placeholder)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setWordWrap(True)
        self.image_label.setAccessibleName("Wallpaper preview")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.image_label)
        self._request_id = 0
        self._tasks: dict[int, _PreviewTask] = {}
        self._pixmap: QPixmap | None = None
        self._path = ""

    def set_path(self, path: str) -> None:
        self._request_id += 1
        request_id = self._request_id
        self._path = path
        self._pixmap = None
        if not path or not Path(path).is_file():
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText(self.placeholder if not path else "Preview unavailable")
            self.image_label.setAccessibleDescription("No readable wallpaper preview")
            if path:
                self.loadFinished.emit(path, False, "The image file does not exist.")
            return
        self.image_label.setPixmap(QPixmap())
        self.image_label.setText("Loading preview…")
        label_size = self.image_label.size()
        preview_bounds = (
            label_size.boundedTo(QSize(280, 180))
            if label_size.width() > 0 and label_size.height() > 0
            else QSize(280, 180)
        )
        task = _PreviewTask(request_id, path, preview_bounds * self.devicePixelRatioF())
        task.signals.loaded.connect(self._on_loaded)
        self._tasks[request_id] = task
        QThreadPool.globalInstance().start(task)

    def _on_loaded(self, request_id: int, image: QImage, error: str) -> None:
        self._tasks.pop(request_id, None)
        if request_id != self._request_id:
            return
        if image.isNull():
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Preview unavailable")
            self.image_label.setToolTip(error or "The image could not be read.")
            self.image_label.setAccessibleDescription("Wallpaper preview could not be read")
            self.loadFinished.emit(self._path, False, error or "The image could not be read.")
            return
        self._pixmap = QPixmap.fromImage(image)
        self._show_pixmap()
        self.image_label.setToolTip(self._path)
        self.image_label.setAccessibleDescription(f"Preview of {Path(self._path).name}")
        self.loadFinished.emit(self._path, True, "")

    def _show_pixmap(self) -> None:
        if self._pixmap is not None:
            self.image_label.setPixmap(self._pixmap.scaled(
                self.image_label.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().resizeEvent(event)
        self._show_pixmap()
