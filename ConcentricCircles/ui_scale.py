"""Small UI scaling helpers adapted from PathRefine."""

from __future__ import annotations

from PySide6 import QtGui
from PySide6.QtWidgets import QApplication


UI_SCALE = 0.9


def px(value: int | float) -> int:
    raw = float(value)
    if raw == 0.0:
        return 0
    return max(1, int(round(raw * UI_SCALE)))


def apply_application_font_scale(app: QApplication) -> None:
    if bool(app.property("_concentric_circles_font_scaled")):
        return
    font = QtGui.QFont(app.font())
    if font.pointSizeF() > 0.0:
        font.setPointSizeF(max(1.0, font.pointSizeF() * UI_SCALE))
    elif font.pixelSize() > 0:
        font.setPixelSize(px(font.pixelSize()))
    app.setFont(font)
    app.setProperty("_concentric_circles_font_scaled", True)

