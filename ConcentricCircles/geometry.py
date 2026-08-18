"""Exact layered circular-arc geometry."""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Iterable

from .model import ConcentricObject, TextureDesign, object_seed


Point = tuple[float, float]
Polygon = tuple[Point, ...]
AngleInterval = tuple[float, float]
TAU = math.tau
EPSILON = 1.0e-9


@dataclass(frozen=True, slots=True)
class Arc:
    """A positive-angle circular arc in SVG's downward-positive plane."""

    object_id: int
    cx: float
    cy: float
    radius: float
    start_angle: float
    end_angle: float

    @property
    def span(self) -> float:
        return self.end_angle - self.start_angle

    def point_at(self, angle: float) -> Point:
        return (
            self.cx + self.radius * math.cos(angle),
            self.cy + self.radius * math.sin(angle),
        )


@dataclass(frozen=True, slots=True)
class VerticalSegment:
    """One visible portion of a vertical background centerline."""

    x: float
    start_y: float
    end_y: float


@dataclass(frozen=True, slots=True)
class ObjectGeometry:
    item: ConcentricObject
    footprint_radius: float
    arcs: tuple[Arc, ...]


def point_in_convex_polygon(point: Point, polygon: Polygon) -> bool:
    """Return whether a point lies inside or on a convex polygon."""

    if len(polygon) < 3:
        return False
    sign = 0
    px, py = point
    for index, start in enumerate(polygon):
        end = polygon[(index + 1) % len(polygon)]
        cross = (end[0] - start[0]) * (py - start[1]) - (
            end[1] - start[1]
        ) * (px - start[0])
        if abs(cross) <= 1.0e-7:
            continue
        current_sign = 1 if cross > 0.0 else -1
        if sign and current_sign != sign:
            return False
        sign = current_sign
    return True


def _segment_circle_angles(
    start: Point,
    end: Point,
    cx: float,
    cy: float,
    radius: float,
) -> tuple[float, ...]:
    sx = start[0] - cx
    sy = start[1] - cy
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    a = dx * dx + dy * dy
    if a <= EPSILON:
        return ()
    b = 2.0 * (sx * dx + sy * dy)
    c = sx * sx + sy * sy - radius * radius
    discriminant = b * b - 4.0 * a * c
    if discriminant <= EPSILON:
        return ()
    root = math.sqrt(discriminant)
    angles: list[float] = []
    for fraction in ((-b - root) / (2.0 * a), (-b + root) / (2.0 * a)):
        if -EPSILON <= fraction <= 1.0 + EPSILON:
            fraction = min(1.0, max(0.0, fraction))
            x = start[0] + fraction * dx
            y = start[1] + fraction * dy
            angles.append(math.atan2(y - cy, x - cx) % TAU)
    return tuple(angles)


def _unique_angles(angles: Iterable[float]) -> tuple[float, ...]:
    ordered = sorted(angle % TAU for angle in angles)
    unique: list[float] = []
    for angle in ordered:
        if not unique or abs(angle - unique[-1]) > 1.0e-7:
            unique.append(angle)
    if len(unique) > 1 and unique[0] + TAU - unique[-1] <= 1.0e-7:
        unique.pop()
    return tuple(unique)


def circle_arcs_in_polygon(
    item: ConcentricObject,
    radius: float,
    polygon: Polygon,
) -> tuple[Arc, ...]:
    """Return exact circle intervals lying inside a convex polygon."""

    if radius <= 0.0 or len(polygon) < 3:
        return ()
    crossings: list[float] = []
    for index, start in enumerate(polygon):
        crossings.extend(
            _segment_circle_angles(
                start,
                polygon[(index + 1) % len(polygon)],
                item.x,
                item.y,
                radius,
            )
        )
    angles = _unique_angles(crossings)
    if not angles:
        cardinal_points = tuple(
            (
                item.x + radius * math.cos(angle),
                item.y + radius * math.sin(angle),
            )
            for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5)
        )
        if all(point_in_convex_polygon(point, polygon) for point in cardinal_points):
            return (Arc(item.id, item.x, item.y, radius, 0.0, TAU),)
        return ()

    arcs: list[Arc] = []
    for index, start_angle in enumerate(angles):
        end_angle = angles[(index + 1) % len(angles)]
        if index == len(angles) - 1:
            end_angle += TAU
        midpoint = (start_angle + end_angle) * 0.5
        test = (
            item.x + radius * math.cos(midpoint),
            item.y + radius * math.sin(midpoint),
        )
        if point_in_convex_polygon(test, polygon):
            arcs.append(
                Arc(item.id, item.x, item.y, radius, start_angle, end_angle)
            )
    return tuple(arcs)


def _blocked_intervals(
    source: ConcentricObject,
    source_radius: float,
    blocker: ConcentricObject,
    blocker_radius: float,
) -> tuple[AngleInterval, ...]:
    """Return source-circle angles contained by one foreground disk."""

    dx = blocker.x - source.x
    dy = blocker.y - source.y
    distance = math.hypot(dx, dy)
    if distance <= EPSILON:
        return ((0.0, TAU),) if source_radius <= blocker_radius + EPSILON else ()
    if distance + source_radius <= blocker_radius + EPSILON:
        return ((0.0, TAU),)
    if distance >= source_radius + blocker_radius - EPSILON:
        return ()
    if distance + blocker_radius <= source_radius + EPSILON:
        return ()

    cosine = (
        distance * distance
        + source_radius * source_radius
        - blocker_radius * blocker_radius
    ) / (2.0 * distance * source_radius)
    half_span = math.acos(min(1.0, max(-1.0, cosine)))
    direction = math.atan2(dy, dx) % TAU
    start = (direction - half_span) % TAU
    end = (direction + half_span) % TAU
    if start <= end:
        return ((start, end),)
    return ((0.0, end), (start, TAU))


def _subtract_interval(
    segments: tuple[AngleInterval, ...],
    blocked: AngleInterval,
) -> tuple[AngleInterval, ...]:
    result: list[AngleInterval] = []
    blocked_start, blocked_end = blocked
    for start, end in segments:
        if blocked_end <= start + EPSILON or blocked_start >= end - EPSILON:
            result.append((start, end))
            continue
        if blocked_start > start + EPSILON:
            result.append((start, min(end, blocked_start)))
        if blocked_end < end - EPSILON:
            result.append((max(start, blocked_end), end))
    return tuple(result)


def subtract_foreground_disk(
    arcs: Iterable[Arc],
    source: ConcentricObject,
    blocker: ConcentricObject,
    blocker_radius: float,
) -> tuple[Arc, ...]:
    """Bake one foreground object's circular footprint out of source arcs."""

    result: list[Arc] = []
    for arc in arcs:
        segments: tuple[AngleInterval, ...] = ((arc.start_angle, arc.end_angle),)
        blocked = _blocked_intervals(source, arc.radius, blocker, blocker_radius)
        for block_start, block_end in blocked:
            for shift in (-TAU, 0.0, TAU):
                segments = _subtract_interval(
                    segments,
                    (block_start + shift, block_end + shift),
                )
                if not segments:
                    break
            if not segments:
                break
        result.extend(
            Arc(
                object_id=arc.object_id,
                cx=arc.cx,
                cy=arc.cy,
                radius=arc.radius,
                start_angle=start,
                end_angle=end,
            )
            for start, end in segments
            if end - start > 1.0e-8
        )
    return tuple(result)


def jittered_radii(
    design: TextureDesign,
    item: ConcentricObject,
    maximum: float,
) -> tuple[float, ...]:
    """Build stable ring radii ending exactly at the object's footprint."""

    settings = design.settings
    source = random.Random(object_seed(settings.seed, item.id))
    radius = 0.0
    radii: list[float] = []
    while True:
        offset = source.uniform(-settings.radius_jitter, settings.radius_jitter)
        radius += settings.spacing_mm * (1.0 + offset)
        if radius > maximum + EPSILON:
            break
        radii.append(radius)
    if not radii:
        radii.append(maximum)
    elif math.isclose(radii[-1], maximum, abs_tol=EPSILON):
        radii[-1] = maximum
    elif maximum - radii[-1] < settings.spacing_mm * 0.5:
        radii[-1] = maximum
    else:
        radii.append(maximum)
    return tuple(radii)


def _merged_intervals(intervals: Iterable[AngleInterval]) -> tuple[AngleInterval, ...]:
    ordered = sorted(intervals)
    if not ordered:
        return ()
    merged: list[AngleInterval] = [ordered[0]]
    for start, end in ordered[1:]:
        previous_start, previous_end = merged[-1]
        if start <= previous_end + EPSILON:
            merged[-1] = (previous_start, max(previous_end, end))
        else:
            merged.append((start, end))
    return tuple(merged)


def build_background_lines(design: TextureDesign) -> tuple[VerticalSegment, ...]:
    """Build evenly spaced vertical lines outside every object footprint."""

    settings = design.settings.validated()
    line_count = math.floor(settings.width_mm / settings.line_spacing_mm + EPSILON)
    result: list[VerticalSegment] = []
    for index in range(line_count + 1):
        x = index * settings.line_spacing_mm
        if math.isclose(x, settings.width_mm, abs_tol=EPSILON):
            x = settings.width_mm

        blocked: list[AngleInterval] = []
        for item in design.objects:
            footprint = design.radius_for(item)
            dx = abs(x - item.x)
            if dx >= footprint:
                continue
            half_height = math.sqrt(max(0.0, footprint * footprint - dx * dx))
            start = max(0.0, item.y - half_height)
            end = min(settings.height_mm, item.y + half_height)
            if end - start > EPSILON:
                blocked.append((start, end))

        cursor = 0.0
        for start, end in _merged_intervals(blocked):
            if start - cursor > EPSILON:
                result.append(VerticalSegment(x, cursor, start))
            cursor = max(cursor, end)
        if settings.height_mm - cursor > EPSILON:
            result.append(VerticalSegment(x, cursor, settings.height_mm))
    return tuple(result)


def build_geometry(design: TextureDesign) -> tuple[ObjectGeometry, ...]:
    """Generate exact arcs from background to foreground with baked occlusion."""

    settings = design.settings.validated()
    canvas: Polygon = (
        (0.0, 0.0),
        (settings.width_mm, 0.0),
        (settings.width_mm, settings.height_mm),
        (0.0, settings.height_mm),
    )
    ordered = design.objects_back_to_front()
    result: list[ObjectGeometry] = []
    for index, item in enumerate(ordered):
        footprint = design.radius_for(item)
        arcs: list[Arc] = []
        for radius in jittered_radii(design, item, footprint):
            visible: tuple[Arc, ...] = circle_arcs_in_polygon(item, radius, canvas)
            for blocker in ordered[index + 1 :]:
                visible = subtract_foreground_disk(
                    visible,
                    item,
                    blocker,
                    design.radius_for(blocker),
                )
                if not visible:
                    break
            arcs.extend(visible)
        result.append(ObjectGeometry(item, footprint, tuple(arcs)))
    return tuple(result)


def all_arcs(geometry: Iterable[ObjectGeometry]) -> tuple[Arc, ...]:
    return tuple(arc for item in geometry for arc in item.arcs)
