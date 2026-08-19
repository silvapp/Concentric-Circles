"""Persistent editor state stored with Qt's application settings."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math

from PySide6 import QtGui
from PySide6.QtCore import QSettings

from .model import ConcentricObject, DivisionLines, TextureDesign, TextureSettings


STATE_KEY = "editor/state"
THEMES = {"system", "light", "dark"}
MAX_ESTIMATED_PATHS = 200_000


@dataclass(frozen=True, slots=True)
class PersistedState:
    design: TextureDesign
    division_lines: DivisionLines = DivisionLines()
    theme: str = "system"
    show_objects: bool = True

    @classmethod
    def default(cls) -> "PersistedState":
        return cls(TextureDesign.generated(TextureSettings()))


def save_state(settings: QSettings, state: PersistedState) -> None:
    payload = {
        "design": {
            "settings": encode_texture_settings(state.design.settings),
            "objects": [encode_concentric_object(item) for item in state.design.objects],
        },
        "division_lines": {
            "vertical_x_mm": list(state.division_lines.vertical_x_mm),
            "horizontal_y_mm": list(state.division_lines.horizontal_y_mm),
        },
        "theme": state.theme,
        "show_objects": state.show_objects,
    }
    settings.setValue(STATE_KEY, json.dumps(payload, separators=(",", ":")))
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise OSError("magazyn ustawień zgłosił błąd zapisu")


def load_state(settings: QSettings) -> tuple[PersistedState, bool]:
    """Return the saved state and whether an invalid save had to be discarded."""

    raw = settings.value(STATE_KEY)
    if raw is None:
        return PersistedState.default(), False
    try:
        state = _decode_state(json.loads(str(raw)))
    except (TypeError, ValueError, KeyError, json.JSONDecodeError):
        try:
            clear_state(settings)
        except OSError:
            pass
        return PersistedState.default(), True
    return state, False


def clear_state(settings: QSettings) -> None:
    settings.remove(STATE_KEY)
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise OSError("magazyn ustawień zgłosił błąd zapisu")


def _decode_state(payload: object) -> PersistedState:
    root = _exact_dict(
        payload,
        {"design", "division_lines", "theme", "show_objects"},
    )
    design_data = _exact_dict(root["design"], {"settings", "objects"})
    texture_settings = decode_texture_settings(design_data["settings"])

    objects_data = design_data["objects"]
    if not isinstance(objects_data, list):
        raise TypeError("Obiekty muszą być listą.")
    objects = tuple(decode_concentric_object(item) for item in objects_data)
    if not 1 <= len(objects) <= 50:
        raise ValueError("Zapisany projekt musi zawierać od 1 do 50 obiektów.")
    if len({item.id for item in objects}) != len(objects):
        raise ValueError("Identyfikatory obiektów muszą być unikatowe.")

    division_data = _exact_dict(
        root["division_lines"],
        {"vertical_x_mm", "horizontal_y_mm"},
    )
    vertical_x_mm = _number_list(division_data["vertical_x_mm"])
    horizontal_y_mm = _number_list(division_data["horizontal_y_mm"])
    division_lines = DivisionLines(vertical_x_mm, horizontal_y_mm).validated(
        texture_settings.width_mm,
        texture_settings.height_mm,
    )

    theme = root["theme"]
    show_objects = root["show_objects"]
    if not isinstance(theme, str) or theme not in THEMES:
        raise ValueError("Nieznany motyw.")
    if type(show_objects) is not bool:
        raise TypeError("Widoczność obiektów musi być wartością logiczną.")
    return PersistedState(
        design=TextureDesign(texture_settings, objects),
        division_lines=division_lines,
        theme=theme,
        show_objects=show_objects,
    )


def encode_texture_settings(settings: TextureSettings) -> dict[str, object]:
    return asdict(settings)


def decode_texture_settings(payload: object) -> TextureSettings:
    settings_data = _exact_dict(
        payload,
        {
            "width_mm",
            "height_mm",
            "object_count",
            "spacing_mm",
            "line_spacing_mm",
            "radius_jitter",
            "largest_radius_mm",
            "smallest_radius_mm",
            "seed",
            "background_color",
            "path_color",
            "overscan_ratio",
        },
    )
    texture_settings = TextureSettings(
        width_mm=_number(settings_data["width_mm"]),
        height_mm=_number(settings_data["height_mm"]),
        object_count=_integer(settings_data["object_count"]),
        spacing_mm=_number(settings_data["spacing_mm"]),
        line_spacing_mm=_number(settings_data["line_spacing_mm"]),
        radius_jitter=_number(settings_data["radius_jitter"]),
        largest_radius_mm=_number(settings_data["largest_radius_mm"]),
        smallest_radius_mm=_number(settings_data["smallest_radius_mm"]),
        seed=_integer(settings_data["seed"]),
        background_color=_color(settings_data["background_color"]),
        path_color=_color(settings_data["path_color"]),
        overscan_ratio=_number(settings_data["overscan_ratio"]),
    ).validated()
    _validate_editor_ranges(texture_settings)
    return texture_settings


def encode_concentric_object(item: ConcentricObject) -> dict[str, object]:
    return asdict(item)


def decode_concentric_object(payload: object) -> ConcentricObject:
    item = _exact_dict(payload, {"id", "x", "y", "size_factor"})
    object_id = _integer(item["id"])
    size_factor = _number(item["size_factor"])
    if object_id < 0 or not 0.0 <= size_factor <= 1.0:
        raise ValueError("Nieprawidłowy obiekt koncentryczny.")
    return ConcentricObject(
        id=object_id,
        x=_number(item["x"]),
        y=_number(item["y"]),
        size_factor=size_factor,
    )


def _validate_editor_ranges(settings: TextureSettings) -> None:
    if not 10.0 <= settings.width_mm <= 3000.0:
        raise ValueError("Zapisana szerokość jest poza zakresem edytora.")
    if not 10.0 <= settings.height_mm <= 3000.0:
        raise ValueError("Zapisana wysokość jest poza zakresem edytora.")
    if not 1 <= settings.object_count <= 50:
        raise ValueError("Zapisana liczba obiektów jest poza zakresem edytora.")
    if not 0.1 <= settings.spacing_mm <= 100.0:
        raise ValueError("Zapisany odstęp pierścieni jest poza zakresem edytora.")
    if not 0.1 <= settings.line_spacing_mm <= 100.0:
        raise ValueError("Zapisany odstęp linii pionowych jest poza zakresem edytora.")
    if not 0.0 <= settings.radius_jitter <= 0.95:
        raise ValueError("Zapisane odchylenie promienia jest poza zakresem edytora.")
    if not 0.1 <= settings.largest_radius_mm <= 4000.0:
        raise ValueError("Zapisany największy promień jest poza zakresem edytora.")
    if not 0.1 <= settings.smallest_radius_mm <= 4000.0:
        raise ValueError("Zapisany najmniejszy promień jest poza zakresem edytora.")
    if not -2_147_483_647 <= settings.seed <= 2_147_483_647:
        raise ValueError("Zapisane ziarno jest poza zakresem edytora.")
    rings = settings.object_count * settings.largest_radius_mm / settings.spacing_mm
    vertical_lines = math.floor(settings.width_mm / settings.line_spacing_mm) + 1
    if rings + vertical_lines * (settings.object_count + 1) > MAX_ESTIMATED_PATHS:
        raise ValueError("Zapisany projekt jest zbyt gęsty dla edytora.")


def _exact_dict(value: object, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != keys:
        raise TypeError("Zapisany stan ma nieoczekiwaną strukturę.")
    return value


def _integer(value: object) -> int:
    if type(value) is not int:
        raise TypeError("Oczekiwano liczby całkowitej.")
    return value


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("Oczekiwano liczby.")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Oczekiwano liczby skończonej.")
    return result


def _number_list(value: object) -> tuple[float, ...]:
    if not isinstance(value, list):
        raise TypeError("Oczekiwano listy liczb.")
    return tuple(_number(item) for item in value)


def _color(value: object) -> str:
    if not isinstance(value, str) or not QtGui.QColor(value).isValid():
        raise ValueError("Nieprawidłowy zapisany kolor.")
    return value
