from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget


class StatusIndicator(QWidget):
    STATES = {"running", "paused", "stopped", "success", "warning", "error"}

    def __init__(self, text: str = "", state: str = "stopped", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("statusIndicator")
        self.marker = QFrame()
        self.marker.setObjectName("statusMarker")
        self.marker.setFixedSize(8, 8)
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.label.setAccessibleName("Status")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.marker, 0)
        layout.addWidget(self.label, 1)
        self.set_state(state, text)

    def set_state(self, state: str, text: str | None = None) -> None:
        state = state if state in self.STATES else "stopped"
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)
        if text is not None:
            self.label.setText(text)
        self.label.setAccessibleName(self.label.text())
        self.label.setAccessibleDescription(state.capitalize())
        self.setAccessibleName(f"{state.capitalize()}: {self.label.text()}")

    def setText(self, text: str) -> None:  # noqa: N802 - QLabel-like compatibility
        lowered = text.casefold()
        if any(word in lowered for word in ("failed", "error", "could not")):
            state = "error"
        elif "paused" in lowered:
            state = "paused"
        elif any(word in lowered for word in ("running", "resumed", "selecting", "changing")):
            state = "running"
        elif any(word in lowered for word in ("ready", "complete", "success", "current wallpaper")):
            state = "success"
        elif "checking" in lowered:
            state = "running"
        else:
            state = "stopped"
        self.set_state(state, text)
