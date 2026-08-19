"""Interactive 2D preview and concentric-object editor."""

from __future__ import annotations

from dataclasses import replace
import math

from PySide6 import QtCore, QtGui
from PySide6.QtWidgets import QWidget

from .geometry import (
    ObjectGeometry,
    VerticalSegment,
    build_background_lines,
    build_geometry,
)
from .model import ConcentricObject, DivisionLines, TextureDesign


MIN_ZOOM = 0.25
MAX_ZOOM = 100.0


class TextureCanvas(QWidget):
    designChanged = QtCore.Signal(object)
    statusChanged = QtCore.Signal(str)

    def __init__(
        self,
        design: TextureDesign,
        division_lines: DivisionLines = DivisionLines(),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._design = design
        self._division_lines = division_lines.validated(
            design.settings.width_mm,
            design.settings.height_mm,
        )
        self._background_lines: tuple[VerticalSegment, ...] = build_background_lines(design)
        self._geometry: tuple[ObjectGeometry, ...] = build_geometry(design)
        self._selected_id: int | None = None
        self._dragging_id: int | None = None
        self._panning = False
        self._last_mouse = QtCore.QPointF()
        self._zoom = 1.0
        self._pan = QtCore.QPointF()
        self._show_objects = True
        self.setMinimumSize(420, 280)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

    @property
    def design(self) -> TextureDesign:
        return self._design

    @property
    def geometry(self) -> tuple[ObjectGeometry, ...]:
        return self._geometry

    @property
    def background_lines(self) -> tuple[VerticalSegment, ...]:
        return self._background_lines

    @property
    def division_lines(self) -> DivisionLines:
        return self._division_lines

    def set_design(self, design: TextureDesign, *, emit: bool = False) -> None:
        self._design = design
        self._background_lines = build_background_lines(design)
        self._geometry = build_geometry(design)
        if self._selected_id is not None and not any(
            item.id == self._selected_id for item in design.objects
        ):
            self._selected_id = None
        self.update()
        if emit:
            self.designChanged.emit(design)

    def set_show_objects(self, visible: bool) -> None:
        self._show_objects = bool(visible)
        self.update()

    def set_division_lines(self, division_lines: DivisionLines) -> None:
        self._division_lines = division_lines.validated(
            self._design.settings.width_mm,
            self._design.settings.height_mm,
        )
        self.update()

    def fit_view(self) -> None:
        self._zoom = 1.0
        self._pan = QtCore.QPointF()
        self.update()

    def _world_bounds(self) -> tuple[float, float, float, float]:
        settings = self._design.settings
        mx = settings.width_mm * settings.overscan_ratio
        my = settings.height_mm * settings.overscan_ratio
        return (-mx, -my, settings.width_mm + mx, settings.height_mm + my)

    def _base_scale(self) -> float:
        left, top, right, bottom = self._world_bounds()
        width = max(1.0, right - left)
        height = max(1.0, bottom - top)
        return max(
            1.0e-6,
            min(
                max(1.0, self.width() - 48.0) / width,
                max(1.0, self.height() - 48.0) / height,
            ),
        )

    def _scale(self) -> float:
        return self._base_scale() * self._zoom

    def _world_center(self) -> QtCore.QPointF:
        left, top, right, bottom = self._world_bounds()
        return QtCore.QPointF((left + right) * 0.5, (top + bottom) * 0.5)

    def world_to_screen(self, point: tuple[float, float]) -> QtCore.QPointF:
        world_center = self._world_center()
        scale = self._scale()
        return QtCore.QPointF(
            self.width() * 0.5 + self._pan.x() + (point[0] - world_center.x()) * scale,
            self.height() * 0.5 + self._pan.y() + (point[1] - world_center.y()) * scale,
        )

    def screen_to_world(self, point: QtCore.QPointF) -> tuple[float, float]:
        world_center = self._world_center()
        scale = self._scale()
        return (
            world_center.x() + (point.x() - self.width() * 0.5 - self._pan.x()) / scale,
            world_center.y() + (point.y() - self.height() * 0.5 - self._pan.y()) / scale,
        )

    def _canvas_rect(self) -> QtCore.QRectF:
        top_left = self.world_to_screen((0.0, 0.0))
        bottom_right = self.world_to_screen(
            (self._design.settings.width_mm, self._design.settings.height_mm)
        )
        return QtCore.QRectF(top_left, bottom_right).normalized()

    def _hit_object(self, position: QtCore.QPointF) -> int | None:
        if not self._show_objects:
            return None
        layer_rank = {
            item.id: index
            for index, item in enumerate(self._design.objects_back_to_front())
        }
        candidates: list[tuple[float, int, int]] = []
        for item in self._design.objects:
            screen = self.world_to_screen((item.x, item.y))
            distance = math.hypot(screen.x() - position.x(), screen.y() - position.y())
            if distance <= 11.0:
                candidates.append((distance, -layer_rank[item.id], item.id))
        return min(candidates)[2] if candidates else None

    def _duplicate(self, x: float, y: float, *, ignore_id: int | None = None) -> bool:
        threshold = max(
            1.0e-6,
            min(self._design.settings.width_mm, self._design.settings.height_mm) * 1.0e-6,
        )
        return any(
            item.id != ignore_id and math.hypot(item.x - x, item.y - y) < threshold
            for item in self._design.objects
        )

    def _bounded_position(self, x: float, y: float) -> tuple[float, float]:
        left, top, right, bottom = self._world_bounds()
        return (min(right, max(left, x)), min(bottom, max(top, y)))

    def _move_object(self, object_id: int, x: float, y: float) -> None:
        x, y = self._bounded_position(x, y)
        if self._duplicate(x, y, ignore_id=object_id):
            self.statusChanged.emit("Obiekty koncentryczne nie mogą zajmować tej samej pozycji.")
            return
        objects = tuple(
            replace(item, x=x, y=y) if item.id == object_id else item
            for item in self._design.objects
        )
        self.set_design(replace(self._design, objects=objects), emit=True)
        self.statusChanged.emit(f"Przesunięto obiekt koncentryczny {object_id + 1}.")

    def _add_object(self, x: float, y: float) -> None:
        x, y = self._bounded_position(x, y)
        if self._duplicate(x, y):
            self.statusChanged.emit("W tej pozycji znajduje się już obiekt koncentryczny.")
            return
        item = ConcentricObject(self._design.next_object_id(), x, y, 0.0)
        objects = self._design.objects + (item,)
        settings = replace(self._design.settings, object_count=len(objects))
        self._selected_id = item.id
        self.set_design(TextureDesign(settings, objects), emit=True)
        self.statusChanged.emit(
            f"Dodano obiekt {item.id + 1} o minimalnym rozmiarze na pierwszym planie."
        )

    def delete_selected(self) -> None:
        if self._selected_id is None:
            return
        if len(self._design.objects) <= 1:
            self.statusChanged.emit("Projekt musi zawierać co najmniej jeden obiekt koncentryczny.")
            return
        removed = self._selected_id
        objects = tuple(item for item in self._design.objects if item.id != removed)
        settings = replace(self._design.settings, object_count=len(objects))
        self._selected_id = None
        self.set_design(TextureDesign(settings, objects), emit=True)
        self.statusChanged.emit(f"Usunięto obiekt koncentryczny {removed + 1}.")

    def _resize_selected(self, wheel_steps: float) -> None:
        if self._selected_id is None:
            self.statusChanged.emit("Przed zmianą rozmiaru wybierz środek obiektu koncentrycznego.")
            return
        selected = next(
            (item for item in self._design.objects if item.id == self._selected_id),
            None,
        )
        if selected is None:
            return
        settings = self._design.settings
        radius_range = settings.largest_radius_mm - settings.smallest_radius_mm
        if radius_range <= 0.0:
            self.statusChanged.emit(
                "Największy i najmniejszy promień są równe; zmiana rozmiaru jest wyłączona."
            )
            return
        new_factor = min(1.0, max(0.0, selected.size_factor + wheel_steps * 0.025))
        if math.isclose(new_factor, selected.size_factor, abs_tol=1.0e-12):
            boundary = "największy" if new_factor >= 1.0 else "najmniejszy"
            self.statusChanged.emit(
                f"Obiekt {selected.id + 1} ma już {boundary} promień."
            )
            return
        objects = tuple(
            replace(item, size_factor=new_factor) if item.id == selected.id else item
            for item in self._design.objects
        )
        design = replace(self._design, objects=objects)
        self.set_design(design, emit=True)
        resized = next(item for item in design.objects if item.id == selected.id)
        self.statusChanged.emit(
            f"Zmieniono promień obiektu {selected.id + 1} na "
            f"{design.radius_for(resized):.2f} mm."
        )

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # type: ignore[override]
        del event
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        base = self.palette().color(QtGui.QPalette.ColorRole.Base)
        painter.fillRect(
            self.rect(),
            base.darker(112) if base.lightness() < 128 else base.darker(104),
        )

        canvas_rect = self._canvas_rect()
        painter.fillRect(canvas_rect, QtGui.QColor(self._design.settings.background_color))
        painter.save()
        painter.setClipRect(canvas_rect)
        pen = QtGui.QPen(QtGui.QColor(self._design.settings.path_color))
        pen.setWidthF(1.0)
        pen.setCosmetic(True)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        path = QtGui.QPainterPath()
        scale = self._scale()
        for segment in self._background_lines:
            path.moveTo(self.world_to_screen((segment.x, segment.start_y)))
            path.lineTo(self.world_to_screen((segment.x, segment.end_y)))
        for geometry in self._geometry:
            for arc in geometry.arcs:
                start = self.world_to_screen(arc.point_at(arc.start_angle))
                path.moveTo(start)
                center = self.world_to_screen((arc.cx, arc.cy))
                radius = arc.radius * scale
                rect = QtCore.QRectF(
                    center.x() - radius,
                    center.y() - radius,
                    radius * 2.0,
                    radius * 2.0,
                )
                path.arcTo(
                    rect,
                    -math.degrees(arc.start_angle),
                    -math.degrees(arc.span),
                )
        painter.drawPath(path)
        painter.restore()

        border = QtGui.QPen(QtGui.QColor("#7C6752"))
        border.setWidthF(1.0)
        border.setCosmetic(True)
        painter.setPen(border)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawRect(canvas_rect)

        if self._show_objects:
            for item in self._design.objects_back_to_front():
                point = self.world_to_screen((item.x, item.y))
                selected = item.id == self._selected_id
                footprint = self._design.radius_for(item) * scale
                boundary_color = QtGui.QColor("#4ADA9A" if selected else "#24AE6F")
                boundary_color.setAlpha(190 if selected else 95)
                boundary_pen = QtGui.QPen(boundary_color, 1.0)
                boundary_pen.setCosmetic(True)
                boundary_pen.setStyle(QtCore.Qt.PenStyle.DashLine)
                painter.setPen(boundary_pen)
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawEllipse(point, footprint, footprint)

                painter.setPen(QtGui.QPen(QtGui.QColor("#E8FFF3"), 2.0))
                painter.setBrush(
                    QtGui.QColor("#4ADA9A") if selected else QtGui.QColor("#24AE6F")
                )
                handle_radius = 7.0 if selected else 5.0
                painter.drawEllipse(point, handle_radius, handle_radius)
                painter.setPen(QtGui.QPen(QtGui.QColor("#0E281A"), 1.0))
                painter.drawLine(point.x() - 3.0, point.y(), point.x() + 3.0, point.y())
                painter.drawLine(point.x(), point.y() - 3.0, point.x(), point.y() + 3.0)

        painter.save()
        painter.setClipRect(canvas_rect)
        division_pen = QtGui.QPen(QtGui.QColor("#111111"), 2.0)
        division_pen.setCosmetic(True)
        division_pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
        painter.setPen(division_pen)
        division_path = QtGui.QPainterPath()
        settings = self._design.settings
        for x in self._division_lines.vertical_x_mm:
            division_path.moveTo(self.world_to_screen((x, 0.0)))
            division_path.lineTo(self.world_to_screen((x, settings.height_mm)))
        for y in self._division_lines.horizontal_y_mm:
            division_path.moveTo(self.world_to_screen((0.0, y)))
            division_path.lineTo(self.world_to_screen((settings.width_mm, y)))
        painter.drawPath(division_path)
        painter.restore()
        painter.end()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:  # type: ignore[override]
        position = event.position()
        self.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)
        if event.button() == QtCore.Qt.MouseButton.MiddleButton:
            self._panning = True
            self._last_mouse = position
            self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        hit = self._hit_object(position)
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            if hit is not None:
                self._selected_id = hit
                self.delete_selected()
            event.accept()
            return
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._selected_id = hit
            self._dragging_id = hit
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:  # type: ignore[override]
        position = event.position()
        if self._panning:
            self._pan += position - self._last_mouse
            self._last_mouse = position
            self.update()
            event.accept()
            return
        if self._dragging_id is not None:
            x, y = self.screen_to_world(position)
            self._move_object(self._dragging_id, x, y)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == QtCore.Qt.MouseButton.MiddleButton:
            self._panning = False
            self.unsetCursor()
            event.accept()
            return
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._dragging_id = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            x, y = self.screen_to_world(event.position())
            left, top, right, bottom = self._world_bounds()
            if left <= x <= right and top <= y <= bottom:
                self._add_object(x, y)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:  # type: ignore[override]
        if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta:
                self._resize_selected(delta / 120.0)
            event.accept()
            return
        position = event.position()
        world_before = self.screen_to_world(position)
        factor = 1.15 if event.angleDelta().y() > 0 else 1.0 / 1.15
        self._zoom = min(MAX_ZOOM, max(MIN_ZOOM, self._zoom * factor))
        screen_after = self.world_to_screen(world_before)
        self._pan += position - screen_after
        self.update()
        event.accept()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:  # type: ignore[override]
        if event.key() in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace):
            self.delete_selected()
            event.accept()
            return
        if event.key() == QtCore.Qt.Key.Key_F:
            self.fit_view()
            event.accept()
            return
        super().keyPressEvent(event)
