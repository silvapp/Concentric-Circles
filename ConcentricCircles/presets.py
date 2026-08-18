"""Named concentric-pattern presets with QSettings and JSON persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path

from PySide6.QtCore import QSettings

from .model import (
    DEFAULT_BACKGROUND_COLOR,
    DEFAULT_PATH_COLOR,
    ConcentricObject,
    TextureDesign,
    TextureSettings,
)
from .persistence import (
    decode_concentric_object,
    decode_texture_settings,
    encode_concentric_object,
    encode_texture_settings,
)


PRESETS_KEY = "editor/presets"


@dataclass(frozen=True, slots=True)
class PatternSettings:
    width_mm: float
    height_mm: float
    object_count: int
    spacing_mm: float
    line_spacing_mm: float
    radius_jitter: float
    largest_radius_mm: float
    smallest_radius_mm: float
    seed: int
    overscan_ratio: float

    @classmethod
    def from_texture_settings(cls, settings: TextureSettings) -> "PatternSettings":
        return cls(
            width_mm=settings.width_mm,
            height_mm=settings.height_mm,
            object_count=settings.object_count,
            spacing_mm=settings.spacing_mm,
            line_spacing_mm=settings.line_spacing_mm,
            radius_jitter=settings.radius_jitter,
            largest_radius_mm=settings.largest_radius_mm,
            smallest_radius_mm=settings.smallest_radius_mm,
            seed=settings.seed,
            overscan_ratio=settings.overscan_ratio,
        )

    def to_texture_settings(
        self,
        background_color: str,
        path_color: str,
    ) -> TextureSettings:
        settings = TextureSettings(
            width_mm=self.width_mm,
            height_mm=self.height_mm,
            object_count=self.object_count,
            spacing_mm=self.spacing_mm,
            line_spacing_mm=self.line_spacing_mm,
            radius_jitter=self.radius_jitter,
            largest_radius_mm=self.largest_radius_mm,
            smallest_radius_mm=self.smallest_radius_mm,
            seed=self.seed,
            background_color=background_color,
            path_color=path_color,
            overscan_ratio=self.overscan_ratio,
        )
        return decode_texture_settings(encode_texture_settings(settings))


@dataclass(frozen=True, slots=True)
class PatternPreset:
    settings: PatternSettings
    objects: tuple[ConcentricObject, ...]

    @classmethod
    def from_design(cls, design: TextureDesign) -> "PatternPreset":
        return cls(
            settings=PatternSettings.from_texture_settings(design.settings),
            objects=design.objects,
        ).validated()

    def validated(self) -> "PatternPreset":
        settings = self.settings.to_texture_settings(
            DEFAULT_BACKGROUND_COLOR,
            DEFAULT_PATH_COLOR,
        )
        if len(self.objects) != settings.object_count:
            raise ValueError("Liczba obiektów presetu nie zgadza się z ustawieniami.")
        if not 1 <= len(self.objects) <= 50:
            raise ValueError("Preset musi zawierać od 1 do 50 obiektów.")
        if len({item.id for item in self.objects}) != len(self.objects):
            raise ValueError("Identyfikatory obiektów presetu muszą być unikatowe.")

        margin_x = settings.width_mm * settings.overscan_ratio
        margin_y = settings.height_mm * settings.overscan_ratio
        for item in self.objects:
            if item.id < 0 or not all(
                math.isfinite(value) for value in (item.x, item.y, item.size_factor)
            ):
                raise ValueError("Preset zawiera nieprawidłowy obiekt koncentryczny.")
            if not 0.0 <= item.size_factor <= 1.0:
                raise ValueError("Rozmiar obiektu presetu jest nieprawidłowy.")
            if not -margin_x <= item.x <= settings.width_mm + margin_x:
                raise ValueError("Pozycja obiektu presetu wykracza poza obszar roboczy.")
            if not -margin_y <= item.y <= settings.height_mm + margin_y:
                raise ValueError("Pozycja obiektu presetu wykracza poza obszar roboczy.")
        return self

    def to_design(self, current_settings: TextureSettings) -> TextureDesign:
        self.validated()
        settings = self.settings.to_texture_settings(
            current_settings.background_color,
            current_settings.path_color,
        )
        return TextureDesign(settings, self.objects)


PresetLibrary = dict[str, PatternPreset]


def _preset_name(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("Nazwa presetu musi być tekstem.")
    name = value.strip()
    if not name:
        raise ValueError("Nazwa presetu nie może być pusta.")
    return name


def _decode_pattern_settings(payload: object) -> PatternSettings:
    expected = {
        "width_mm",
        "height_mm",
        "object_count",
        "spacing_mm",
        "line_spacing_mm",
        "radius_jitter",
        "largest_radius_mm",
        "smallest_radius_mm",
        "seed",
        "overscan_ratio",
    }
    if not isinstance(payload, dict) or set(payload) != expected:
        raise ValueError("Ustawienia wzoru mają nieprawidłową strukturę.")
    full_settings = dict(payload)
    full_settings["background_color"] = DEFAULT_BACKGROUND_COLOR
    full_settings["path_color"] = DEFAULT_PATH_COLOR
    return PatternSettings.from_texture_settings(
        decode_texture_settings(full_settings)
    )


def preset_bytes(presets: PresetLibrary) -> bytes:
    folded_names: set[str] = set()
    items: list[dict[str, object]] = []
    for raw_name in sorted(presets, key=str.casefold):
        name = _preset_name(raw_name)
        if name.casefold() in folded_names:
            raise ValueError(f"Powtórzona nazwa presetu: {name}.")
        preset = presets[raw_name].validated()
        items.append(
            {
                "name": name,
                "settings": asdict(preset.settings),
                "objects": [encode_concentric_object(item) for item in preset.objects],
            }
        )
        folded_names.add(name.casefold())
    return json.dumps(
        {"presets": items},
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")


def presets_from_bytes(payload: bytes | str) -> PresetLibrary:
    try:
        root = json.loads(payload)
    except (TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Plik presetów nie zawiera prawidłowego JSON.") from exc
    if not isinstance(root, dict) or set(root) != {"presets"}:
        raise ValueError("Plik presetów ma nieprawidłową strukturę.")
    items = root["presets"]
    if not isinstance(items, list):
        raise ValueError("Lista presetów jest nieprawidłowa.")

    result: PresetLibrary = {}
    folded_names: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"name", "settings", "objects"}:
            raise ValueError("Wpis presetu ma nieprawidłową strukturę.")
        name = _preset_name(item["name"])
        if name.casefold() in folded_names:
            raise ValueError(f"Plik zawiera powtórzoną nazwę presetu: {name}.")
        objects_data = item["objects"]
        if not isinstance(objects_data, list):
            raise ValueError("Lista obiektów presetu jest nieprawidłowa.")
        preset = PatternPreset(
            settings=_decode_pattern_settings(item["settings"]),
            objects=tuple(decode_concentric_object(value) for value in objects_data),
        ).validated()
        result[name] = preset
        folded_names.add(name.casefold())
    return result


def save_presets(settings: QSettings, presets: PresetLibrary) -> None:
    settings.setValue(PRESETS_KEY, preset_bytes(presets).decode("utf-8"))
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise OSError("magazyn ustawień zgłosił błąd zapisu presetów")


def load_presets(settings: QSettings) -> tuple[PresetLibrary, bool]:
    raw = settings.value(PRESETS_KEY)
    if raw is None:
        return {}, False
    try:
        return presets_from_bytes(str(raw)), False
    except (TypeError, ValueError):
        settings.remove(PRESETS_KEY)
        settings.sync()
        return {}, True


def export_presets(path: str | Path, presets: PresetLibrary) -> None:
    Path(path).write_bytes(preset_bytes(presets))


def import_presets(path: str | Path) -> PresetLibrary:
    return presets_from_bytes(Path(path).read_bytes())
