"""Data model and deterministic texture generation."""

from __future__ import annotations

from dataclasses import dataclass, replace
import math
import random


DEFAULT_BACKGROUND_COLOR = "#D7B98A"
DEFAULT_PATH_COLOR = "#3A2618"


@dataclass(frozen=True, slots=True)
class TextureSettings:
    """Geometry and preview settings, expressed in millimeters."""

    width_mm: float = 2810.0
    height_mm: float = 2720.0
    object_count: int = 4
    spacing_mm: float = 10.0
    line_spacing_mm: float = 10.0
    radius_jitter: float = 0.35
    largest_radius_mm: float = 1500.0
    smallest_radius_mm: float = 200.0
    seed: int = 0
    background_color: str = DEFAULT_BACKGROUND_COLOR
    path_color: str = DEFAULT_PATH_COLOR
    overscan_ratio: float = 0.15

    def validated(self) -> "TextureSettings":
        values = (
            self.width_mm,
            self.height_mm,
            self.spacing_mm,
            self.line_spacing_mm,
            self.radius_jitter,
            self.largest_radius_mm,
            self.smallest_radius_mm,
            self.overscan_ratio,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Ustawienia tekstury muszą być liczbami skończonymi.")
        if self.width_mm <= 0.0 or self.height_mm <= 0.0:
            raise ValueError("Wymiary płótna muszą być większe od zera.")
        if self.spacing_mm <= 0.0:
            raise ValueError("Odstęp pierścieni musi być większy od zera.")
        if self.line_spacing_mm <= 0.0:
            raise ValueError("Odstęp linii pionowych musi być większy od zera.")
        if not 0.0 <= self.radius_jitter < 1.0:
            raise ValueError("Odchylenie promienia musi wynosić od 0% do mniej niż 100%.")
        if self.largest_radius_mm <= 0.0 or self.smallest_radius_mm <= 0.0:
            raise ValueError("Promienie obiektów muszą być większe od zera.")
        if self.smallest_radius_mm > self.largest_radius_mm:
            raise ValueError("Najmniejszy promień nie może być większy od największego.")
        if self.object_count < 1:
            raise ValueError("Wymagany jest co najmniej jeden obiekt koncentryczny.")
        if not 0.0 <= self.overscan_ratio <= 1.0:
            raise ValueError("Margines roboczy musi wynosić od 0% do 100%.")
        return self


@dataclass(frozen=True, slots=True)
class ConcentricObject:
    """One positioned and layered concentric-circle object."""

    id: int
    x: float
    y: float
    size_factor: float


@dataclass(frozen=True, slots=True)
class TextureDesign:
    """Complete current design shown by the editor."""

    settings: TextureSettings
    objects: tuple[ConcentricObject, ...]

    @classmethod
    def generated(cls, settings: TextureSettings) -> "TextureDesign":
        settings = settings.validated()
        random_source = random.Random(settings.seed)
        margin_x = settings.width_mm * settings.overscan_ratio
        margin_y = settings.height_mm * settings.overscan_ratio

        def size_factor(index: int) -> float:
            if settings.object_count == 1:
                return 1.0
            return 1.0 - index / (settings.object_count - 1)

        objects = tuple(
            ConcentricObject(
                id=index,
                x=random_source.uniform(-margin_x, settings.width_mm + margin_x),
                y=random_source.uniform(-margin_y, settings.height_mm + margin_y),
                size_factor=size_factor(index),
            )
            for index in range(settings.object_count)
        )
        return cls(settings=settings, objects=objects)

    def with_settings(
        self,
        settings: TextureSettings,
        *,
        scale_objects: bool = False,
    ) -> "TextureDesign":
        settings = settings.validated()
        objects = self.objects
        if scale_objects:
            x_scale = settings.width_mm / self.settings.width_mm
            y_scale = settings.height_mm / self.settings.height_mm
            objects = tuple(
                replace(item, x=item.x * x_scale, y=item.y * y_scale)
                for item in objects
            )
        return replace(self, settings=settings, objects=objects)

    def next_object_id(self) -> int:
        return max((item.id for item in self.objects), default=-1) + 1

    def radius_for(self, item: ConcentricObject) -> float:
        factor = min(1.0, max(0.0, item.size_factor))
        return self.settings.smallest_radius_mm + factor * (
            self.settings.largest_radius_mm - self.settings.smallest_radius_mm
        )

    def objects_back_to_front(self) -> tuple[ConcentricObject, ...]:
        """Return larger objects first, breaking equal sizes by creation order."""

        return tuple(sorted(self.objects, key=lambda item: (-self.radius_for(item), item.id)))


def object_seed(global_seed: int, object_id: int) -> int:
    """Return a stable per-object seed without relying on randomized hashes."""

    return (int(global_seed) * 1_000_003) ^ (int(object_id) * 2_654_435_761)
