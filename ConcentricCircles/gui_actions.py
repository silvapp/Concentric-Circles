"""Event handlers for the desktop window."""

from __future__ import annotations

from dataclasses import replace
import math
from pathlib import Path
import secrets
from typing import TYPE_CHECKING

from PySide6 import QtCore, QtGui
from PySide6.QtWidgets import QColorDialog, QFileDialog, QInputDialog, QMessageBox

from .model import DivisionLines, TextureDesign, TextureSettings
from .presets import PatternPreset, export_presets, import_presets, save_presets
from .svg_export import save_svg

if TYPE_CHECKING:
    from .gui import MainWindow


MAX_ESTIMATED_PATHS = 200_000


def _settings_from_window(window: "MainWindow") -> TextureSettings:
    return TextureSettings(
        width_mm=window.spin_width.value(),
        height_mm=window.spin_height.value(),
        object_count=window.spin_objects.value(),
        spacing_mm=window.spin_spacing.value(),
        line_spacing_mm=window.spin_line_spacing.value(),
        radius_jitter=window.spin_jitter.value() / 100.0,
        largest_radius_mm=window.spin_largest_radius.value(),
        smallest_radius_mm=window.spin_smallest_radius.value(),
        seed=window.spin_seed.value(),
        background_color=window.background_color,
        path_color=window.path_color,
    ).validated()


def _estimated_path_work(settings: TextureSettings) -> float:
    rings = settings.object_count * settings.largest_radius_mm / settings.spacing_mm
    vertical_lines = math.floor(settings.width_mm / settings.line_spacing_mm) + 1
    return rings + vertical_lines * (settings.object_count + 1)


def _randomize_seed(window: "MainWindow") -> None:
    minimum = window.spin_seed.minimum()
    maximum = window.spin_seed.maximum()
    seed = minimum + secrets.randbelow(maximum - minimum + 1)
    if seed == window.spin_seed.value():
        seed = minimum if seed != minimum else minimum + 1

    signals_were_blocked = window.spin_seed.blockSignals(True)
    try:
        window.spin_seed.setValue(seed)
    finally:
        window.spin_seed.blockSignals(signals_were_blocked)


def _division_values(window: "MainWindow", orientation: str) -> tuple[float, ...]:
    lines = window.canvas.division_lines
    return (
        lines.vertical_x_mm
        if orientation == "vertical"
        else lines.horizontal_y_mm
    )


def _division_value_from_spin(window: "MainWindow", orientation: str) -> float:
    spin = (
        window.spin_division_x
        if orientation == "vertical"
        else window.spin_division_y
    )
    return round(spin.value(), 3)


def _replace_division_axis(
    window: "MainWindow",
    orientation: str,
    values: tuple[float, ...],
) -> DivisionLines:
    current = window.canvas.division_lines
    lines = (
        DivisionLines(values, current.horizontal_y_mm)
        if orientation == "vertical"
        else DivisionLines(current.vertical_x_mm, values)
    )
    settings = window.canvas.design.settings
    return lines.validated(settings.width_mm, settings.height_mm)


def _apply_division_lines(
    window: "MainWindow",
    orientation: str,
    values: tuple[float, ...],
    selected_value: float | None,
    status: str,
) -> None:
    lines = _replace_division_axis(window, orientation, values)
    window.canvas.set_division_lines(lines)
    if orientation == "vertical":
        window.refresh_division_controls(vertical_selection=selected_value)
    else:
        window.refresh_division_controls(horizontal_selection=selected_value)
    window.schedule_persist()
    window.set_status(status)


def on_add_division_line(window: "MainWindow", orientation: str) -> None:
    value = _division_value_from_spin(window, orientation)
    values = _division_values(window, orientation)
    axis = "X" if orientation == "vertical" else "Y"
    if value in values:
        window.set_status(
            f"Linia podziałowa w pozycji {axis} = {value:.3f} mm już istnieje.",
            error=True,
        )
        return
    _apply_division_lines(
        window,
        orientation,
        values + (value,),
        value,
        f"Dodano linię podziałową: {axis} = {value:.3f} mm.",
    )


def on_change_division_line(window: "MainWindow", orientation: str) -> None:
    selected = window.selected_division_value(orientation)
    if selected is None:
        window.set_status("Najpierw wybierz linię podziałową do zmiany.", error=True)
        return
    value = _division_value_from_spin(window, orientation)
    values = _division_values(window, orientation)
    axis = "X" if orientation == "vertical" else "Y"
    if value != selected and value in values:
        window.set_status(
            f"Linia podziałowa w pozycji {axis} = {value:.3f} mm już istnieje.",
            error=True,
        )
        return
    updated = tuple(value if item == selected else item for item in values)
    _apply_division_lines(
        window,
        orientation,
        updated,
        value,
        f"Zmieniono linię podziałową na {axis} = {value:.3f} mm.",
    )


def on_delete_division_line(window: "MainWindow", orientation: str) -> None:
    selected = window.selected_division_value(orientation)
    if selected is None:
        window.set_status("Najpierw wybierz linię podziałową do usunięcia.", error=True)
        return
    values = tuple(
        value for value in _division_values(window, orientation) if value != selected
    )
    axis = "X" if orientation == "vertical" else "Y"
    _apply_division_lines(
        window,
        orientation,
        values,
        None,
        f"Usunięto linię podziałową: {axis} = {selected:.3f} mm.",
    )


def _preset_name_match(window: "MainWindow", name: str) -> str | None:
    folded = name.casefold()
    return next(
        (existing for existing in window._presets if existing.casefold() == folded),
        None,
    )


def _pattern_for_preset(window: "MainWindow") -> PatternPreset:
    design = window.canvas.design
    settings = replace(design.settings, object_count=len(design.objects))
    return PatternPreset.from_design(TextureDesign(settings, design.objects))


def _replace_preset_library(
    window: "MainWindow",
    presets: dict[str, PatternPreset],
    selected_name: str | None,
) -> bool:
    try:
        save_presets(window._settings_store, presets)
    except OSError as exc:
        window.set_status(f"Nie udało się zapisać presetów: {exc}", error=True)
        return False
    window._presets = presets
    window.refresh_preset_controls(selected_name)
    return True


def on_settings_changed(window: "MainWindow") -> None:
    try:
        settings = _settings_from_window(window)
        if _estimated_path_work(settings) > MAX_ESTIMATED_PATHS:
            raise ValueError(
                "Ten układ jest zbyt gęsty dla interaktywnego podglądu. "
                "Zwiększ odstęp pierścieni lub linii pionowych albo zmniejsz płótno lub liczbę środków."
            )
        old_settings = window.canvas.design.settings
        dimensions_changed = (
            settings.width_mm != old_settings.width_mm
            or settings.height_mm != old_settings.height_mm
        )
        design = window.canvas.design.with_settings(
            settings,
            scale_objects=dimensions_changed,
        )
        old_lines = window.canvas.division_lines
        division_lines = old_lines.pruned(settings.width_mm, settings.height_mm)
        removed_lines = (
            len(old_lines.vertical_x_mm)
            + len(old_lines.horizontal_y_mm)
            - len(division_lines.vertical_x_mm)
            - len(division_lines.horizontal_y_mm)
        )
        window.canvas.set_design(design)
        window.canvas.set_division_lines(division_lines)
        window.refresh_division_controls()
        window.schedule_persist()
        suffix = (
            f" Usunięto linie podziałowe poza materiałem: {removed_lines}."
            if removed_lines
            else ""
        )
        window.set_status(
            f"Gotowe — widoczne ścieżki: {window.path_count()}.{suffix}"
        )
    except ValueError as exc:
        window.set_status(str(exc), error=True)


def on_generate(window: "MainWindow") -> None:
    try:
        settings = _settings_from_window(window)
        if _estimated_path_work(settings) > MAX_ESTIMATED_PATHS:
            raise ValueError(
                "Żądany układ jest zbyt gęsty. "
                "Zwiększ odstęp pierścieni lub linii pionowych."
            )
        _randomize_seed(window)
        settings = _settings_from_window(window)
        design = TextureDesign.generated(settings)
        window.canvas.set_design(design, emit=True)
        window.canvas.fit_view()
        window.set_status(
            f"Wygenerowano układ — obiekty koncentryczne: {len(design.objects)}, "
            f"widoczne ścieżki: {window.path_count()}."
        )
    except ValueError as exc:
        window.set_status(str(exc), error=True)


def on_design_edited(window: "MainWindow", design: TextureDesign) -> None:
    window.spin_objects.blockSignals(True)
    window.spin_objects.setValue(len(design.objects))
    window.spin_objects.blockSignals(False)
    window.schedule_persist()
    window.set_status(
        f"Zmieniono układ — obiekty: {len(design.objects)}, "
        f"widoczne ścieżki: {window.path_count()}."
    )


def on_pick_color(window: "MainWindow", target: str) -> None:
    current = window.background_color if target == "background" else window.path_color
    selected = QColorDialog.getColor(QtGui.QColor(current), window, "Wybierz kolor")
    if not selected.isValid():
        return
    value = selected.name().upper()
    if target == "background":
        window.background_color = value
    else:
        window.path_color = value
    window.refresh_color_buttons()
    on_settings_changed(window)


def on_save_svg(window: "MainWindow") -> None:
    default_path = str(Path.home() / "kola-koncentryczne.svg")
    filename, _selected_filter = QFileDialog.getSaveFileName(
        window,
        "Zapisz SVG z liniami środkowymi",
        default_path,
        "Pliki SVG (*.svg)",
    )
    if not filename:
        return
    if not filename.lower().endswith(".svg"):
        filename += ".svg"
    try:
        save_svg(filename, window.canvas.design)
    except (OSError, ValueError) as exc:
        QMessageBox.critical(window, "Eksport SVG nie powiódł się", str(exc))
        window.set_status(f"Eksport SVG nie powiódł się: {exc}", error=True)
        return
    window.set_status(
        f"Zapisano ścieżki środkowe ({window.path_count()}) do pliku {filename}"
    )


def on_theme_changed(window: "MainWindow") -> None:
    window.apply_selected_theme()
    window.schedule_persist()


def on_apply_preset(window: "MainWindow") -> None:
    name = window._selected_preset_name
    if name is None:
        window.set_status("Najpierw wybierz preset do zastosowania.", error=True)
        return
    preset = window._presets.get(name)
    if preset is None:
        window.set_status(f"Preset „{name}” już nie istnieje.", error=True)
        window.refresh_preset_controls()
        return

    design = preset.to_design(window.canvas.design.settings)
    texture_settings = design.settings

    controls = (
        window.spin_width,
        window.spin_height,
        window.spin_objects,
        window.spin_spacing,
        window.spin_line_spacing,
        window.spin_jitter,
        window.spin_largest_radius,
        window.spin_smallest_radius,
        window.spin_seed,
    )
    blockers = [QtCore.QSignalBlocker(control) for control in controls]
    window.spin_width.setValue(texture_settings.width_mm)
    window.spin_height.setValue(texture_settings.height_mm)
    window.spin_objects.setValue(texture_settings.object_count)
    window.spin_spacing.setValue(texture_settings.spacing_mm)
    window.spin_line_spacing.setValue(texture_settings.line_spacing_mm)
    window.spin_jitter.setValue(texture_settings.radius_jitter * 100.0)
    window.spin_largest_radius.setValue(texture_settings.largest_radius_mm)
    window.spin_smallest_radius.setValue(texture_settings.smallest_radius_mm)
    window.spin_seed.setValue(texture_settings.seed)
    del blockers

    old_lines = window.canvas.division_lines
    division_lines = old_lines.pruned(
        texture_settings.width_mm,
        texture_settings.height_mm,
    )
    removed_lines = (
        len(old_lines.vertical_x_mm)
        + len(old_lines.horizontal_y_mm)
        - len(division_lines.vertical_x_mm)
        - len(division_lines.horizontal_y_mm)
    )
    window.canvas.set_design(design)
    window.canvas.set_division_lines(division_lines)
    window.refresh_division_controls()
    window.canvas.fit_view()
    window._selected_preset_name = name
    window.schedule_persist()
    window.refresh_preset_controls(name)
    suffix = (
        f" Usunięto linie podziałowe poza materiałem: {removed_lines}."
        if removed_lines
        else ""
    )
    window.set_status(f"Zastosowano wzór „{name}”.{suffix}")


def on_add_preset(window: "MainWindow") -> None:
    name, accepted = QInputDialog.getText(
        window,
        "Dodaj preset",
        "Nazwa presetu:",
    )
    if not accepted:
        return
    name = name.strip()
    if not name:
        window.set_status("Nazwa presetu nie może być pusta.", error=True)
        return
    existing_name = _preset_name_match(window, name)
    if existing_name is not None:
        answer = QMessageBox.question(
            window,
            "Nadpisz preset",
            f"Preset „{existing_name}” już istnieje. Nadpisać go bieżącym wzorem?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        name = existing_name
    try:
        pattern = _pattern_for_preset(window)
    except ValueError as exc:
        window.set_status(str(exc), error=True)
        return

    updated = dict(window._presets)
    updated[name] = pattern
    if _replace_preset_library(window, updated, name):
        action = "Nadpisano" if existing_name is not None else "Dodano"
        window.set_status(f"{action} preset „{name}”.")


def on_delete_preset(window: "MainWindow") -> None:
    name = window._selected_preset_name
    if name is None or name not in window._presets:
        window.set_status("Najpierw wybierz preset do usunięcia.", error=True)
        return
    answer = QMessageBox.question(
        window,
        "Usuń preset",
        f"Usunąć preset „{name}”?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if answer != QMessageBox.StandardButton.Yes:
        return
    updated = dict(window._presets)
    del updated[name]
    if _replace_preset_library(window, updated, None):
        window.set_status(f"Usunięto preset „{name}”.")


def on_export_presets(window: "MainWindow") -> None:
    if not window._presets:
        window.set_status("Brak presetów do wyeksportowania.", error=True)
        return
    default_path = str(Path.home() / "presety-kol-koncentrycznych.json")
    filename, _selected_filter = QFileDialog.getSaveFileName(
        window,
        "Eksportuj presety",
        default_path,
        "Pliki JSON (*.json)",
    )
    if not filename:
        return
    if not filename.lower().endswith(".json"):
        filename += ".json"
    try:
        export_presets(filename, window._presets)
    except OSError as exc:
        QMessageBox.critical(window, "Eksport presetów nie powiódł się", str(exc))
        window.set_status(f"Eksport presetów nie powiódł się: {exc}", error=True)
        return
    window.set_status(
        f"Wyeksportowano presety ({len(window._presets)}) do pliku {filename}"
    )


def on_import_presets(window: "MainWindow") -> None:
    filename, _selected_filter = QFileDialog.getOpenFileName(
        window,
        "Importuj presety",
        str(Path.home()),
        "Pliki JSON (*.json)",
    )
    if not filename:
        return
    try:
        imported = import_presets(filename)
    except (OSError, ValueError) as exc:
        QMessageBox.critical(window, "Import presetów nie powiódł się", str(exc))
        window.set_status(f"Import presetów nie powiódł się: {exc}", error=True)
        return
    if not imported:
        window.set_status("Wybrany plik nie zawiera presetów.", error=True)
        return

    conflicts = [
        name for name in imported if _preset_name_match(window, name) is not None
    ]
    if conflicts:
        answer = QMessageBox.question(
            window,
            "Konflikt nazw presetów",
            "Import nadpisze istniejące presety o tych samych nazwach. Kontynuować?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

    merged = dict(window._presets)
    for name, settings in imported.items():
        existing = _preset_name_match(window, name)
        if existing is not None:
            merged.pop(existing, None)
        merged[name] = settings
    selected = window._selected_preset_name
    if selected not in merged:
        selected = sorted(imported, key=str.casefold)[0]
    if _replace_preset_library(window, merged, selected):
        window.set_status(f"Zaimportowano presety: {len(imported)}.")


def on_reset(window: "MainWindow") -> None:
    answer = QMessageBox.question(
        window,
        "Przywróć ustawienia domyślne",
        "Odrzucić zapisany projekt i przywrócić wszystkie ustawienia domyślne?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if answer == QMessageBox.StandardButton.Yes:
        window.restore_defaults()
