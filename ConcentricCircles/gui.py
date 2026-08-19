"""PathRefine-inspired PySide6 desktop interface."""

from __future__ import annotations

import sys

from PySide6 import QtCore, QtGui
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .canvas import TextureCanvas
from .persistence import PersistedState, clear_state, load_state, save_state
from .presets import PresetLibrary, load_presets
from .settings_store import create_settings_store
from .theme import apply_theme
from .ui_scale import apply_application_font_scale, px


class MainWindow(QMainWindow):
    def __init__(self, settings_store: QtCore.QSettings | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Koła koncentryczne — SVG")
        self.resize(px(1280), px(800))
        app = QApplication.instance()
        self._system_palette = QtGui.QPalette(app.palette()) if app else QtGui.QPalette()
        self._system_style_name = app.style().objectName() if app else ""
        self._settings_store = (
            settings_store if settings_store is not None else create_settings_store()
        )
        initial_state, recovered = load_state(self._settings_store)
        self._presets, presets_recovered = load_presets(self._settings_store)
        self._selected_preset_name: str | None = None
        self._persist_dirty = False
        self._persist_timer = QtCore.QTimer(self)
        self._persist_timer.setSingleShot(True)
        self._persist_timer.setInterval(250)
        self._persist_timer.timeout.connect(self._save_persistent_state)
        self.background_color = initial_state.design.settings.background_color
        self.path_color = initial_state.design.settings.path_color
        self._theme_is_dark = False
        self._build_ui(initial_state)
        self.refresh_preset_controls()
        self.apply_selected_theme()
        if recovered or presets_recovered:
            invalid_message = (
                "Zapisany projekt i biblioteka presetów były nieprawidłowe i zostały usunięte."
                if recovered and presets_recovered
                else "Zapisany projekt był nieprawidłowy i został usunięty."
                if recovered
                else "Zapisana biblioteka presetów była nieprawidłowa i została usunięta."
            )
            self.set_status(
                invalid_message,
                error=True,
            )
        else:
            self.set_status(f"Gotowe — widoczne ścieżki: {self.path_count()}.")

    def _double_spin(
        self,
        value: float,
        minimum: float,
        maximum: float,
        suffix: str,
        decimals: int = 2,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(minimum, maximum)
        spin.setValue(value)
        spin.setSuffix(suffix)
        spin.setKeyboardTracking(False)
        return spin

    @property
    def presets(self) -> PresetLibrary:
        return dict(self._presets)

    def refresh_preset_controls(self, preferred_name: str | None = None) -> None:
        selected = preferred_name or self._selected_preset_name
        if selected not in self._presets:
            selected = None

        blocker = QtCore.QSignalBlocker(self.combo_presets)
        self.combo_presets.clear()
        if self._presets:
            names = sorted(self._presets, key=str.casefold)
            for name in names:
                self.combo_presets.addItem(name, name)
            if selected is None:
                selected = names[0]
            self.combo_presets.setCurrentIndex(self.combo_presets.findData(selected))
            self.combo_presets.setEnabled(True)
        else:
            self.combo_presets.addItem("Brak zapisanych presetów", None)
            self.combo_presets.setEnabled(False)
        del blocker

        self._selected_preset_name = selected
        has_selection = selected is not None
        self.btn_preset_delete.setEnabled(has_selection)
        self.btn_preset_export.setEnabled(bool(self._presets))

    def _on_preset_selection_changed(self) -> None:
        selected = self.combo_presets.currentData()
        self._selected_preset_name = (
            str(selected) if selected in self._presets else None
        )
        has_selection = self._selected_preset_name is not None
        self.btn_preset_delete.setEnabled(has_selection)
        if has_selection:
            from .gui_actions import on_apply_preset

            on_apply_preset(self)

    def _build_ui(self, initial_state: PersistedState) -> None:
        from . import gui_actions as actions

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        splitter = QSplitter(QtCore.Qt.Orientation.Horizontal)
        root.addWidget(splitter)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        left_scroll.setMinimumWidth(px(350))
        left_scroll.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(12, 10, 12, 10)
        left_layout.setSpacing(10)

        title = QLabel("Koła koncentryczne")
        title_font = QtGui.QFont(title.font())
        title_font.setPointSizeF(title_font.pointSizeF() * 1.35)
        title_font.setBold(True)
        title.setFont(title_font)
        subtitle = QLabel(
            "Generuj przycięte operacjami logicznymi linie środkowe do eksportu SVG."
        )
        subtitle.setWordWrap(True)
        left_layout.addWidget(title)
        left_layout.addWidget(subtitle)

        tab_row = QWidget()
        tab_layout = QHBoxLayout(tab_row)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.setSpacing(6)
        tab_group = QButtonGroup(self)
        tab_group.setExclusive(True)
        stack = QStackedWidget()
        tab_map: dict[QToolButton, int] = {}

        generate_page = QWidget()
        generate_layout = QVBoxLayout(generate_page)
        generate_layout.setContentsMargins(8, 10, 8, 10)
        generate_layout.setSpacing(10)

        preset_group = QGroupBox("Presety wzoru")
        preset_layout = QGridLayout(preset_group)
        self.combo_presets = QComboBox()
        self.btn_preset_add = QPushButton("Dodaj")
        self.btn_preset_delete = QPushButton("Usuń")
        self.btn_preset_import = QPushButton("Importuj")
        self.btn_preset_export = QPushButton("Eksportuj")
        preset_layout.addWidget(QLabel("Preset:"), 0, 0)
        preset_layout.addWidget(self.combo_presets, 0, 1)
        preset_layout.addWidget(self.btn_preset_add, 1, 0)
        preset_layout.addWidget(self.btn_preset_delete, 1, 1)
        preset_layout.addWidget(self.btn_preset_import, 2, 0)
        preset_layout.addWidget(self.btn_preset_export, 2, 1)
        generate_layout.addWidget(preset_group)

        geometry_group = QGroupBox("Geometria tekstury")
        geometry_form = QFormLayout(geometry_group)
        geometry_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        geometry_form.setHorizontalSpacing(12)
        geometry_form.setVerticalSpacing(8)

        defaults = initial_state.design.settings
        self.spin_width = self._double_spin(defaults.width_mm, 10.0, 3000.0, " mm")
        self.spin_height = self._double_spin(defaults.height_mm, 10.0, 3000.0, " mm")
        self.spin_objects = QSpinBox()
        self.spin_objects.setRange(1, 50)
        self.spin_objects.setValue(defaults.object_count)
        self.spin_objects.setKeyboardTracking(False)
        self.spin_spacing = self._double_spin(defaults.spacing_mm, 0.1, 100.0, " mm", 3)
        self.spin_line_spacing = self._double_spin(
            defaults.line_spacing_mm, 0.1, 100.0, " mm", 3
        )
        self.spin_jitter = self._double_spin(defaults.radius_jitter * 100.0, 0.0, 95.0, " %", 1)
        self.spin_largest_radius = self._double_spin(
            defaults.largest_radius_mm, 0.1, 4000.0, " mm", 2
        )
        self.spin_smallest_radius = self._double_spin(
            defaults.smallest_radius_mm, 0.1, 4000.0, " mm", 2
        )
        self.spin_seed = QSpinBox()
        self.spin_seed.setRange(-2_147_483_647, 2_147_483_647)
        self.spin_seed.setValue(defaults.seed)
        self.spin_seed.setKeyboardTracking(False)
        geometry_form.addRow("Szerokość:", self.spin_width)
        geometry_form.addRow("Wysokość:", self.spin_height)
        geometry_form.addRow("Obiekty:", self.spin_objects)
        geometry_form.addRow("Odstęp pierścieni:", self.spin_spacing)
        geometry_form.addRow("Odstęp linii pionowych:", self.spin_line_spacing)
        geometry_form.addRow("Odchylenie promienia:", self.spin_jitter)
        geometry_form.addRow("Największy promień:", self.spin_largest_radius)
        geometry_form.addRow("Najmniejszy promień:", self.spin_smallest_radius)
        geometry_form.addRow("Ziarno:", self.spin_seed)
        generate_layout.addWidget(geometry_group)

        division_group = QGroupBox("Linie podziału materiału")
        division_layout = QVBoxLayout(division_group)
        division_layout.setSpacing(6)

        division_layout.addWidget(QLabel("Pionowe — pozycja X:"))
        self.list_division_x = QListWidget()
        self.list_division_x.setMaximumHeight(px(90))
        self.spin_division_x = self._double_spin(
            defaults.width_mm * 0.5,
            0.001,
            defaults.width_mm - 0.001,
            " mm",
            3,
        )
        vertical_buttons = QHBoxLayout()
        self.btn_division_x_add = QPushButton("Dodaj")
        self.btn_division_x_change = QPushButton("Zmień")
        self.btn_division_x_delete = QPushButton("Usuń")
        vertical_buttons.addWidget(self.btn_division_x_add)
        vertical_buttons.addWidget(self.btn_division_x_change)
        vertical_buttons.addWidget(self.btn_division_x_delete)
        division_layout.addWidget(self.list_division_x)
        division_layout.addWidget(self.spin_division_x)
        division_layout.addLayout(vertical_buttons)

        division_layout.addSpacing(4)
        division_layout.addWidget(QLabel("Poziome — pozycja Y:"))
        self.list_division_y = QListWidget()
        self.list_division_y.setMaximumHeight(px(90))
        self.spin_division_y = self._double_spin(
            defaults.height_mm * 0.5,
            0.001,
            defaults.height_mm - 0.001,
            " mm",
            3,
        )
        horizontal_buttons = QHBoxLayout()
        self.btn_division_y_add = QPushButton("Dodaj")
        self.btn_division_y_change = QPushButton("Zmień")
        self.btn_division_y_delete = QPushButton("Usuń")
        horizontal_buttons.addWidget(self.btn_division_y_add)
        horizontal_buttons.addWidget(self.btn_division_y_change)
        horizontal_buttons.addWidget(self.btn_division_y_delete)
        division_layout.addWidget(self.list_division_y)
        division_layout.addWidget(self.spin_division_y)
        division_layout.addLayout(horizontal_buttons)
        generate_layout.addWidget(division_group)

        appearance_group = QGroupBox("Wygląd podglądu")
        appearance_form = QFormLayout(appearance_group)
        self.btn_background_color = QPushButton()
        self.btn_path_color = QPushButton()
        self.btn_background_color.setFixedWidth(px(76))
        self.btn_path_color.setFixedWidth(px(76))
        appearance_form.addRow("Tło:", self.btn_background_color)
        appearance_form.addRow("Ścieżki:", self.btn_path_color)
        generate_layout.addWidget(appearance_group)
        note = QLabel(
            "Kolor tła i ścieżek wpływa wyłącznie na wygląd. Eksportowana geometria "
            "pozostaje nierozszerzonymi, pojedynczymi ścieżkami SVG."
        )
        note.setWordWrap(True)
        generate_layout.addWidget(note)
        generate_layout.addStretch(1)

        settings_page = QWidget()
        settings_layout = QVBoxLayout(settings_page)
        settings_layout.setContentsMargins(8, 10, 8, 10)
        settings_form = QFormLayout()
        self.combo_theme = QComboBox()
        self.combo_theme.addItem("Systemowy", "system")
        self.combo_theme.addItem("Jasny", "light")
        self.combo_theme.addItem("Ciemny", "dark")
        self.combo_theme.setCurrentIndex(self.combo_theme.findData(initial_state.theme))
        settings_form.addRow("Motyw:", self.combo_theme)
        settings_layout.addLayout(settings_form)
        help_group = QGroupBox("Edycja obiektów koncentrycznych")
        help_layout = QVBoxLayout(help_group)
        help_label = QLabel(
            "• Przeciągnij zielony środek obiektu, aby go przesunąć\n"
            "• Kliknij dwukrotnie, aby dodać najmniejszy obiekt na pierwszym planie\n"
            "• Kliknij prawym przyciskiem lub naciśnij Delete, aby usunąć obiekt\n"
            "• Wybierz środek i użyj Ctrl + rolka, aby zmienić rozmiar\n"
            "• Przeciągnij środkowym przyciskiem, aby przesunąć widok; rolka zmienia skalę\n"
            "• Naciśnij F, aby dopasować cały obszar roboczy"
        )
        help_label.setWordWrap(True)
        help_layout.addWidget(help_label)
        settings_layout.addWidget(help_group)
        self.btn_reset = QPushButton("Przywróć domyślny projekt i ustawienia")
        settings_layout.addWidget(self.btn_reset)
        settings_layout.addStretch(1)

        for label, page in (("Generowanie", generate_page), ("Ustawienia", settings_page)):
            index = stack.addWidget(page)
            button = QToolButton()
            button.setObjectName("pageTab")
            button.setText(label)
            button.setCheckable(True)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            button.setMinimumHeight(px(26))
            tab_group.addButton(button)
            tab_layout.addWidget(button)
            tab_map[button] = index
        first_button = next(iter(tab_map))
        first_button.setChecked(True)
        stack.setCurrentIndex(0)
        tab_group.buttonClicked.connect(lambda button: stack.setCurrentIndex(tab_map[button]))
        left_layout.addWidget(tab_row)
        left_layout.addWidget(stack, 1)
        left_scroll.setWidget(left_panel)
        splitter.addWidget(left_scroll)

        self.canvas = TextureCanvas(initial_state.design, initial_state.division_lines)
        preview_container = QWidget()
        preview_layout = QGridLayout(preview_container)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.addWidget(self.canvas, 0, 0)

        controls_panel = QWidget()
        controls_panel.setObjectName("previewControlsPanel")
        controls_panel.setMaximumWidth(px(230))
        controls_layout = QVBoxLayout(controls_panel)
        controls_layout.setContentsMargins(10, 10, 10, 10)
        controls_layout.setSpacing(6)
        operations_header = QLabel("Operacje")
        operations_header.setObjectName("sectionHeader")
        self.btn_generate = QPushButton("Generuj losowy układ")
        self.btn_generate.setObjectName("primaryAction")
        self.btn_save = QPushButton("Zapisz SVG")
        controls_layout.addWidget(operations_header)
        controls_layout.addWidget(self.btn_generate)
        controls_layout.addWidget(self.btn_save)
        preview_header = QLabel("Podgląd")
        preview_header.setObjectName("sectionHeader")
        self.cb_show_objects = QCheckBox("Pokaż środki i obrysy obiektów")
        self.cb_show_objects.setChecked(initial_state.show_objects)
        self.btn_fit = QPushButton("Dopasuj widok")
        controls_layout.addSpacing(4)
        controls_layout.addWidget(preview_header)
        controls_layout.addWidget(self.cb_show_objects)
        controls_layout.addWidget(self.btn_fit)
        preview_layout.addWidget(
            controls_panel,
            0,
            0,
            alignment=QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignRight,
        )

        status_panel = QWidget()
        status_panel.setObjectName("previewStatusPanel")
        status_layout = QVBoxLayout(status_panel)
        status_layout.setContentsMargins(10, 8, 10, 8)
        self.lbl_status = QLabel()
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        status_layout.addWidget(self.lbl_status)
        preview_layout.addWidget(
            status_panel,
            0,
            0,
            alignment=QtCore.Qt.AlignmentFlag.AlignBottom,
        )
        splitter.addWidget(preview_container)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([px(370), px(910)])

        for control in (
            self.spin_width,
            self.spin_height,
            self.spin_objects,
            self.spin_spacing,
            self.spin_line_spacing,
            self.spin_jitter,
            self.spin_largest_radius,
            self.spin_smallest_radius,
            self.spin_seed,
        ):
            control.valueChanged.connect(lambda _value: actions.on_settings_changed(self))
        self.btn_background_color.clicked.connect(lambda: actions.on_pick_color(self, "background"))
        self.btn_path_color.clicked.connect(lambda: actions.on_pick_color(self, "path"))
        self.combo_presets.currentIndexChanged.connect(
            lambda _index: self._on_preset_selection_changed()
        )
        self.btn_preset_add.clicked.connect(lambda: actions.on_add_preset(self))
        self.btn_preset_delete.clicked.connect(lambda: actions.on_delete_preset(self))
        self.btn_preset_import.clicked.connect(lambda: actions.on_import_presets(self))
        self.btn_preset_export.clicked.connect(lambda: actions.on_export_presets(self))
        self.list_division_x.itemSelectionChanged.connect(
            lambda: self._on_division_selection_changed("vertical")
        )
        self.list_division_y.itemSelectionChanged.connect(
            lambda: self._on_division_selection_changed("horizontal")
        )
        self.btn_division_x_add.clicked.connect(
            lambda: actions.on_add_division_line(self, "vertical")
        )
        self.btn_division_x_change.clicked.connect(
            lambda: actions.on_change_division_line(self, "vertical")
        )
        self.btn_division_x_delete.clicked.connect(
            lambda: actions.on_delete_division_line(self, "vertical")
        )
        self.btn_division_y_add.clicked.connect(
            lambda: actions.on_add_division_line(self, "horizontal")
        )
        self.btn_division_y_change.clicked.connect(
            lambda: actions.on_change_division_line(self, "horizontal")
        )
        self.btn_division_y_delete.clicked.connect(
            lambda: actions.on_delete_division_line(self, "horizontal")
        )
        self.btn_generate.clicked.connect(lambda: actions.on_generate(self))
        self.btn_save.clicked.connect(lambda: actions.on_save_svg(self))
        self.btn_fit.clicked.connect(self.canvas.fit_view)
        self.cb_show_objects.toggled.connect(self.canvas.set_show_objects)
        self.cb_show_objects.toggled.connect(lambda _checked: self.schedule_persist())
        self.combo_theme.currentIndexChanged.connect(lambda _index: actions.on_theme_changed(self))
        self.canvas.designChanged.connect(lambda design: actions.on_design_edited(self, design))
        self.canvas.statusChanged.connect(self.set_status)
        self.btn_reset.clicked.connect(lambda: actions.on_reset(self))
        self.canvas.set_show_objects(initial_state.show_objects)
        self.refresh_division_controls()
        self.refresh_color_buttons()

    def selected_division_value(self, orientation: str) -> float | None:
        list_widget = (
            self.list_division_x if orientation == "vertical" else self.list_division_y
        )
        selected = list_widget.selectedItems()
        if not selected:
            return None
        return float(selected[0].data(QtCore.Qt.ItemDataRole.UserRole))

    def _on_division_selection_changed(self, orientation: str) -> None:
        selected = self.selected_division_value(orientation)
        if orientation == "vertical":
            spin = self.spin_division_x
            change_button = self.btn_division_x_change
            delete_button = self.btn_division_x_delete
        else:
            spin = self.spin_division_y
            change_button = self.btn_division_y_change
            delete_button = self.btn_division_y_delete
        has_selection = selected is not None
        change_button.setEnabled(has_selection)
        delete_button.setEnabled(has_selection)
        if selected is not None:
            spin.setValue(selected)

    def refresh_division_controls(
        self,
        *,
        vertical_selection: float | None = None,
        horizontal_selection: float | None = None,
    ) -> None:
        previous_vertical = self.selected_division_value("vertical")
        previous_horizontal = self.selected_division_value("horizontal")
        if vertical_selection is None:
            vertical_selection = previous_vertical
        if horizontal_selection is None:
            horizontal_selection = previous_horizontal

        settings = self.canvas.design.settings
        self.spin_division_x.setRange(0.001, settings.width_mm - 0.001)
        self.spin_division_y.setRange(0.001, settings.height_mm - 0.001)

        def populate(
            list_widget: QListWidget,
            values: tuple[float, ...],
            selected_value: float | None,
        ) -> None:
            blocker = QtCore.QSignalBlocker(list_widget)
            list_widget.clear()
            selected_item: QListWidgetItem | None = None
            for value in values:
                formatted_value = self.locale().toString(value, "f", 3)
                item = QListWidgetItem(f"{formatted_value} mm")
                item.setData(QtCore.Qt.ItemDataRole.UserRole, value)
                list_widget.addItem(item)
                if selected_value is not None and value == selected_value:
                    selected_item = item
            if selected_item is not None:
                selected_item.setSelected(True)
                list_widget.setCurrentItem(selected_item)
            del blocker

        populate(
            self.list_division_x,
            self.canvas.division_lines.vertical_x_mm,
            vertical_selection,
        )
        populate(
            self.list_division_y,
            self.canvas.division_lines.horizontal_y_mm,
            horizontal_selection,
        )
        self._on_division_selection_changed("vertical")
        self._on_division_selection_changed("horizontal")

    def path_count(self) -> int:
        return len(self.canvas.background_lines) + sum(
            len(item.arcs) for item in self.canvas.geometry
        )

    def set_status(self, message: str, error: bool = False) -> None:
        self.lbl_status.setText(message)
        self.lbl_status.setStyleSheet("color: #FF7B7B;" if error else "")

    def refresh_color_buttons(self) -> None:
        for button, color in (
            (self.btn_background_color, self.background_color),
            (self.btn_path_color, self.path_color),
        ):
            foreground = "#111111" if QtGui.QColor(color).lightness() > 145 else "#FFFFFF"
            button.setText(color)
            button.setStyleSheet(
                f"background-color: {color}; color: {foreground}; border: 1px solid #71857A;"
            )

    def apply_selected_theme(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        self._theme_is_dark = apply_theme(
            app,
            str(self.combo_theme.currentData()),
            self._system_palette,
            self._system_style_name,
        )
        self.refresh_color_buttons()
        self.canvas.update()

    def schedule_persist(self) -> None:
        self._persist_dirty = True
        self._persist_timer.start()

    def _current_persisted_state(self) -> PersistedState:
        return PersistedState(
            design=self.canvas.design,
            division_lines=self.canvas.division_lines,
            theme=str(self.combo_theme.currentData()),
            show_objects=self.cb_show_objects.isChecked(),
        )

    def _save_persistent_state(self) -> None:
        if not self._persist_dirty:
            return
        try:
            save_state(self._settings_store, self._current_persisted_state())
        except OSError as exc:
            self.set_status(f"Nie udało się zapisać stanu aplikacji: {exc}", error=True)
            return
        self._persist_dirty = False

    def flush_persistent_state(self) -> None:
        self._persist_timer.stop()
        self._save_persistent_state()

    def restore_defaults(self) -> None:
        defaults = PersistedState.default()
        controls = (
            self.spin_width,
            self.spin_height,
            self.spin_objects,
            self.spin_spacing,
            self.spin_line_spacing,
            self.spin_jitter,
            self.spin_largest_radius,
            self.spin_smallest_radius,
            self.spin_seed,
            self.combo_theme,
            self.cb_show_objects,
        )
        blockers = [QtCore.QSignalBlocker(control) for control in controls]
        settings = defaults.design.settings
        self.spin_width.setValue(settings.width_mm)
        self.spin_height.setValue(settings.height_mm)
        self.spin_objects.setValue(settings.object_count)
        self.spin_spacing.setValue(settings.spacing_mm)
        self.spin_line_spacing.setValue(settings.line_spacing_mm)
        self.spin_jitter.setValue(settings.radius_jitter * 100.0)
        self.spin_largest_radius.setValue(settings.largest_radius_mm)
        self.spin_smallest_radius.setValue(settings.smallest_radius_mm)
        self.spin_seed.setValue(settings.seed)
        self.combo_theme.setCurrentIndex(self.combo_theme.findData(defaults.theme))
        self.cb_show_objects.setChecked(defaults.show_objects)
        del blockers

        self.background_color = settings.background_color
        self.path_color = settings.path_color
        self.canvas.set_design(defaults.design)
        self.canvas.set_division_lines(defaults.division_lines)
        self.refresh_division_controls()
        self.canvas.set_show_objects(defaults.show_objects)
        self.canvas.fit_view()
        self.apply_selected_theme()
        self._persist_timer.stop()
        self._persist_dirty = False
        try:
            clear_state(self._settings_store)
        except OSError as exc:
            self.set_status(
                f"Przywrócono ustawienia domyślne, ale nie udało się usunąć zapisanego stanu: {exc}",
                error=True,
            )
            return
        self.set_status(
            f"Przywrócono ustawienia domyślne — widoczne ścieżki: {self.path_count()}."
        )

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # type: ignore[override]
        self.flush_persistent_state()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Concentric Circles")
    app.setApplicationDisplayName("Koła koncentryczne")
    apply_application_font_scale(app)
    window = MainWindow()
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
