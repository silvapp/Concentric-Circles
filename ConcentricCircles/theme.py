"""PathRefine-inspired light, dark, and system themes."""

from __future__ import annotations

from PySide6 import QtGui
from PySide6.QtWidgets import QApplication, QStyleFactory

from .ui_scale import px


def dark_palette(base_palette: QtGui.QPalette) -> QtGui.QPalette:
    palette = QtGui.QPalette(base_palette)
    colors = {
        QtGui.QPalette.ColorRole.Window: "#222428",
        QtGui.QPalette.ColorRole.WindowText: "#E6ECE8",
        QtGui.QPalette.ColorRole.Base: "#181A1E",
        QtGui.QPalette.ColorRole.AlternateBase: "#2A2D32",
        QtGui.QPalette.ColorRole.Text: "#E4EAE6",
        QtGui.QPalette.ColorRole.Button: "#2E3237",
        QtGui.QPalette.ColorRole.ButtonText: "#E8EEE9",
        QtGui.QPalette.ColorRole.Highlight: "#24AE6F",
        QtGui.QPalette.ColorRole.HighlightedText: "#0A1810",
        QtGui.QPalette.ColorRole.ToolTipBase: "#F2F7F4",
        QtGui.QPalette.ColorRole.ToolTipText: "#121614",
    }
    for role, color in colors.items():
        palette.setColor(role, QtGui.QColor(color))
    return palette


def light_palette(base_palette: QtGui.QPalette) -> QtGui.QPalette:
    palette = QtGui.QPalette(base_palette)
    colors = {
        QtGui.QPalette.ColorRole.Window: "#F5F7F4",
        QtGui.QPalette.ColorRole.WindowText: "#1B2621",
        QtGui.QPalette.ColorRole.Base: "#FFFFFF",
        QtGui.QPalette.ColorRole.AlternateBase: "#ECF1ED",
        QtGui.QPalette.ColorRole.Text: "#1C2621",
        QtGui.QPalette.ColorRole.Button: "#ECF1ED",
        QtGui.QPalette.ColorRole.ButtonText: "#18221D",
        QtGui.QPalette.ColorRole.Highlight: "#24AE6F",
        QtGui.QPalette.ColorRole.HighlightedText: "#FFFFFF",
    }
    for role, color in colors.items():
        palette.setColor(role, QtGui.QColor(color))
    return palette


def control_stylesheet(dark: bool) -> str:
    if dark:
        field_bg, border, hover, text = "#18241F", "#5F7D70", "#7AA391", "#EEF6F1"
        disabled_bg, disabled_text = "#202522", "#8A9890"
        panel_bg, panel_border = "rgba(12,28,24,218)", "rgba(255,255,255,42)"
    else:
        field_bg, border, hover, text = "#FFFFFF", "#9BAAA1", "#71857A", "#1C2621"
        disabled_bg, disabled_text = "#EDF1EE", "#6F7D75"
        panel_bg, panel_border = "rgba(248,250,247,232)", "rgba(0,0,0,45)"
    return f"""
        QLineEdit, QComboBox, QAbstractSpinBox {{
            background-color: {field_bg}; color: {text};
            border: 1px solid {border}; border-radius: {px(4)}px;
            padding: {px(2)}px {px(6)}px; min-height: {px(22)}px;
            selection-background-color: #24AE6F;
        }}
        QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{ border-color: {hover}; }}
        QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{ border-color: #4ADA9A; }}
        QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{
            background-color: {disabled_bg}; color: {disabled_text};
        }}
        QPushButton {{ padding: {px(5)}px {px(9)}px; }}
        QPushButton#primaryAction {{
            background-color: #24AE6F; color: #0F2116;
            border: 1px solid #4ADA9A; border-radius: {px(5)}px;
            font-weight: 600;
        }}
        QPushButton#primaryAction:hover {{ background-color: #2AC378; }}
        QToolButton#pageTab {{
            border: 1px solid {border}; border-radius: {px(8)}px;
            padding: {px(2)}px {px(10)}px;
        }}
        QToolButton#pageTab:checked {{
            background-color: #24AE6F; color: #0F2116; border-color: #4ADA9A;
        }}
        QWidget#previewControlsPanel, QWidget#previewStatusPanel {{
            background-color: {panel_bg}; border: 1px solid {panel_border};
            border-radius: {px(8)}px;
        }}
        QLabel#sectionHeader {{ font-weight: 600; }}
    """


def apply_theme(
    app: QApplication,
    mode: str,
    system_palette: QtGui.QPalette,
    system_style_name: str,
) -> bool:
    normalized = mode if mode in {"system", "light", "dark"} else "system"
    if normalized == "system":
        if system_style_name:
            style = QStyleFactory.create(system_style_name)
            if style is not None:
                app.setStyle(style)
        app.setPalette(QtGui.QPalette(system_palette))
    else:
        fusion = QStyleFactory.create("Fusion")
        if fusion is not None:
            app.setStyle(fusion)
        app.setPalette(
            dark_palette(system_palette)
            if normalized == "dark"
            else light_palette(system_palette)
        )
    is_dark = app.palette().color(QtGui.QPalette.ColorRole.Base).lightness() < 128
    app.setStyleSheet(control_stylesheet(is_dark))
    return is_dark

