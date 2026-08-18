"""Centerline SVG serialization."""

from __future__ import annotations

from pathlib import Path
import math
from xml.etree import ElementTree as ET

from .geometry import (
    Arc,
    TAU,
    VerticalSegment,
    all_arcs,
    build_background_lines,
    build_geometry,
)
from .model import TextureDesign


SVG_NAMESPACE = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NAMESPACE)


def format_number(value: float) -> str:
    if abs(value) < 5.0e-7:
        value = 0.0
    text = f"{value:.5f}".rstrip("0").rstrip(".")
    return text or "0"


def _point(arc: Arc, angle: float) -> tuple[float, float]:
    return (
        arc.cx + arc.radius * math.cos(angle),
        arc.cy + arc.radius * math.sin(angle),
    )


def arc_path_data(arc: Arc) -> str:
    """Serialize one centerline arc using exact SVG elliptical-arc commands."""

    start_x, start_y = _point(arc, arc.start_angle)
    radius = format_number(arc.radius)
    commands = [f"M {format_number(start_x)} {format_number(start_y)}"]
    if arc.span >= TAU - 1.0e-7:
        middle_x, middle_y = _point(arc, arc.start_angle + math.pi)
        commands.append(
            f"A {radius} {radius} 0 0 1 {format_number(middle_x)} {format_number(middle_y)}"
        )
        commands.append(
            f"A {radius} {radius} 0 0 1 {format_number(start_x)} {format_number(start_y)}"
        )
        return " ".join(commands)

    end_x, end_y = _point(arc, arc.end_angle)
    large_arc = 1 if arc.span > math.pi else 0
    commands.append(
        f"A {radius} {radius} 0 {large_arc} 1 {format_number(end_x)} {format_number(end_y)}"
    )
    return " ".join(commands)


def segment_path_data(segment: VerticalSegment) -> str:
    """Serialize one vertical background centerline."""

    return (
        f"M {format_number(segment.x)} {format_number(segment.start_y)} "
        f"L {format_number(segment.x)} {format_number(segment.end_y)}"
    )


def svg_bytes(design: TextureDesign) -> bytes:
    """Return a standalone SVG containing centerline paths only."""

    settings = design.settings.validated()
    root = ET.Element(
        f"{{{SVG_NAMESPACE}}}svg",
        {
            "version": "1.1",
            "width": f"{format_number(settings.width_mm)}mm",
            "height": f"{format_number(settings.height_mm)}mm",
            "viewBox": (
                f"0 0 {format_number(settings.width_mm)} "
                f"{format_number(settings.height_mm)}"
            ),
        },
    )
    group = ET.SubElement(
        root,
        f"{{{SVG_NAMESPACE}}}g",
        {
            "id": "texture-centerlines",
            "fill": "none",
            "stroke": settings.path_color,
            "stroke-width": "0.2",
            "stroke-linecap": "butt",
            "stroke-linejoin": "round",
        },
    )
    background_group = ET.SubElement(
        group,
        f"{{{SVG_NAMESPACE}}}g",
        {"id": "background-vertical-centerlines"},
    )
    for index, segment in enumerate(build_background_lines(design), start=1):
        ET.SubElement(
            background_group,
            f"{{{SVG_NAMESPACE}}}path",
            {
                "id": f"line-{index}",
                "d": segment_path_data(segment),
            },
        )
    circle_group = ET.SubElement(
        group,
        f"{{{SVG_NAMESPACE}}}g",
        {"id": "concentric-object-centerlines"},
    )
    for index, arc in enumerate(all_arcs(build_geometry(design)), start=1):
        ET.SubElement(
            circle_group,
            f"{{{SVG_NAMESPACE}}}path",
            {
                "id": f"arc-{index}",
                "d": arc_path_data(arc),
                "data-object-id": str(arc.object_id),
            },
        )
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def save_svg(path: str | Path, design: TextureDesign) -> None:
    Path(path).write_bytes(svg_bytes(design))
