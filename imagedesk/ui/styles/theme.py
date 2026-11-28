from __future__ import annotations

from PySide6.QtWidgets import QApplication

COLORS = {
    "window": "#171a20",
    "control": "#14171c",
    "section": "#1e222a",
    "border": "#303641",
    "text": "#e6e9ef",
    "muted": "#aeb6c4",
    "accent": "#6b9fe8",
    "success": "#53b77a",
    "warning": "#e5ae59",
    "error": "#e27676",
    "tab": "#20242c",
    "disabled_surface": "#22262d",
    "button": "#2a303a",
    "button_border": "#3b4350",
    "button_hover": "#353d49",
    "button_pressed": "#414b5a",
    "disabled_border": "#30343b",
    "tab_selected": "#303846",
    "primary": "#355782",
    "primary_border": "#557cab",
    "primary_hover": "#426a99",
    "danger": "#73313a",
    "danger_border": "#a74c58",
    "danger_hover": "#85404a",
    "danger_pressed": "#57242c",
    "input_border": "#363d48",
    "checkbox_border": "#596578",
    "selection": "#42618d",
    "progress_track": "#2b3038",
    "list_border": "#2b3038",
    "scrollbar": "#3b4350",
    "scrollbar_hover": "#596578",
    "disabled_text": "#737b88",
    "white": "#ffffff",
}

SPACING = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 24,
    "window_x": 22,
    "window_y": 18,
    "section_gap": 14,
}
RADII = {"control": 6, "section": 8, "small": 5}
CONTROL_HEIGHT = 34
TYPOGRAPHY = {"body": 10, "app_title": 23, "section_title": 15}


def application_stylesheet() -> str:
    stylesheet = """
        QMainWindow, QWidget#appRoot, QWidget#tabPage { background: $window; color: $text; }
        QLabel { color: $text; }
        QLabel[secondary="true"] { color: $muted; }
        QTabWidget::pane { border: 0; }
        QTabBar::tab {
            background: $tab; color: $muted; padding: 9px 16px;
            margin-right: 4px; border-radius: $radius_control; min-height: 18px;
        }
        QTabBar::tab:selected { background: $tab_selected; color: $white; font-weight: 600; }
        QTabBar::tab:focus { border: 1px solid $accent; }
        QFrame#sectionCard { background: $section; border: 1px solid $border; border-radius: $radius_section; }
        QLabel#sectionTitle { font-size: $section_title_size; font-weight: 600; }
        QLabel#appTitle { font-size: $app_title_size; font-weight: 650; }
        QLabel#settingsTitle { font-size: $settings_title_size; font-weight: 650; }
        QLabel#appSubtitle, QLabel[secondary="true"] { color: $muted; }
        QLabel#folderError { color: $error; font-size: 12px; }
        QPushButton {
            background: $button; color: $text; border: 1px solid $button_border;
            border-radius: $radius_control; padding: 7px 12px; min-height: 18px;
        }
        QPushButton:hover { background: $button_hover; }
        QPushButton:pressed { background: $button_pressed; }
        QPushButton:disabled { color: $disabled_text; background: $disabled_surface; border-color: $disabled_border; }
        QPushButton[variant="primary"] { background: $primary; border-color: $primary_border; font-weight: 600; }
        QPushButton[variant="primary"]:hover { background: $primary_hover; }
        QPushButton[variant="primary"]:disabled {
            color: $disabled_text; background: $disabled_surface;
            border-color: $disabled_border; font-weight: normal;
        }
        QPushButton[variant="danger"] {
            background: $danger; color: $white; border-color: $danger_border; font-weight: 600;
        }
        QPushButton[variant="danger"]:hover { background: $danger_hover; }
        QPushButton[variant="danger"]:pressed { background: $danger_pressed; }
        QPushButton[variant="danger"]:disabled {
            color: $disabled_text; background: $disabled_surface;
            border-color: $disabled_border; font-weight: normal;
        }
        QLineEdit, QSpinBox, QComboBox, QListWidget {
            background: $control; color: $text; border: 1px solid $input_border;
            border-radius: $radius_small; padding: 6px; selection-background-color: $selection;
            min-height: $control_text_height;
        }
        QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QListWidget:focus,
        QPushButton:focus { border: 1px solid $accent; }
        QLineEdit[invalid="true"] { border: 1px solid $error; }
        QProgressBar { border: 0; border-radius: 4px; background: $progress_track; height: 9px; text-align: center; }
        QProgressBar::chunk { background: $accent; border-radius: 4px; }
        QListWidget { padding: 4px; }
        QListWidget::item { padding: 5px 6px; border-bottom: 1px solid $list_border; }
        QScrollArea { border: 0; background: transparent; }
        QScrollArea > QWidget > QWidget { background: #171a20; }
        QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
        QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
        QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
            background: $scrollbar; border-radius: 4px; min-width: 26px; min-height: 26px;
        }
        QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: $scrollbar_hover; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; height: 0; }
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical,
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
        QDialog, QMenu { background: $window; color: $text; }
        QMenu::item { padding: 6px 22px 6px 10px; }
        QMenu::item:selected { background: #303846; }
        QCheckBox { spacing: 8px; }
        QCheckBox::indicator { width: 16px; height: 16px; }
        QCheckBox::indicator:unchecked {
            background: $control; border: 1px solid $checkbox_border; border-radius: 4px;
        }
        QCheckBox::indicator:unchecked:hover {
            background: $button_hover; border-color: $accent;
        }
        QCheckBox::indicator:unchecked:focus { border-color: $accent; }
        QCheckBox::indicator:unchecked:disabled {
            background: $disabled_surface; border-color: $disabled_border;
        }
        QWidget#statusIndicator[state="success"] { color: $success; }
        QWidget#statusIndicator[state="warning"] { color: $warning; }
        QWidget#statusIndicator[state="error"] { color: $error; }
        QWidget#statusIndicator[state="running"] { color: $accent; }
        QWidget#statusIndicator[state="paused"], QWidget#statusIndicator[state="stopped"] { color: $muted; }
        QFrame#statusMarker { background: $muted; border-radius: 4px; }
        QWidget#statusIndicator[state="success"] QFrame#statusMarker { background: $success; }
        QWidget#statusIndicator[state="warning"] QFrame#statusMarker { background: $warning; }
        QWidget#statusIndicator[state="error"] QFrame#statusMarker { background: $error; }
        QWidget#statusIndicator[state="running"] QFrame#statusMarker { background: $accent; }
        QFrame#previewFrame { background: $control; border: 1px solid $border; border-radius: 7px; }
    """
    for name, value in COLORS.items():
        stylesheet = stylesheet.replace(value, f"${name}")
    tokens = {
        **COLORS,
        "radius_control": f"{RADII['control']}px",
        "radius_section": f"{RADII['section']}px",
        "radius_small": f"{RADII['small']}px",
        "control_text_height": f"{CONTROL_HEIGHT - 14}px",
        "section_title_size": f"{TYPOGRAPHY['section_title']}px",
        "settings_title_size": "19px",
        "app_title_size": f"{TYPOGRAPHY['app_title']}px",
    }
    for name, value in sorted(tokens.items(), key=lambda item: len(item[0]), reverse=True):
        stylesheet = stylesheet.replace(f"${name}", value)
    return stylesheet


def apply_theme(app: QApplication) -> None:
    app.setStyleSheet(application_stylesheet())
