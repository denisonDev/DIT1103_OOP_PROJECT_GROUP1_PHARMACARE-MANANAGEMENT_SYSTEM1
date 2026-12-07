"""CrudTab: one reusable screen with a form, a table and Add / Update / Delete buttons.

The form is generated from the entity's FIELDS tuple, so Customers, Staff, Suppliers,
Categories and Medicines all share this one class (inheritance + polymorphism):
sub-classes only override make_entity() / row_color().
"""
from decimal import Decimal

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtWidgets import (QComboBox, QDateEdit, QDoubleSpinBox, QFormLayout,
                             QGroupBox, QHBoxLayout, QLabel, QLineEdit, QSpinBox,
                             QVBoxLayout, QWidget)

from ..exceptions import PharmaCareError
from ..models import Medicine, Staff
from .widgets import (STATUS_COLOURS, confirm, fill_combo, fill_table, make_button,
                      make_table, selected_pk, show_error, show_info)


class CrudTab(QWidget):
    def __init__(self, repo, columns, choice_sources=None, depends_on=(), parent=None):
        super().__init__(parent)
        self.repo = repo
        self.entity_cls = repo.entity_cls
        self.columns = columns                      # tuple of (header, function(entity) -> value)
        self.choice_sources = choice_sources or {}  # field name -> function returning [(label, value)]
        self.depends_on = depends_on                # other repositories to reload when the tab opens
        self.widgets = {}
        self._build_ui()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        title = self.entity_cls.__name__
        left = QVBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search...")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(f"Search {title}")
        self.search.textChanged.connect(self.populate)
        self.table = make_table([h for h, _ in self.columns], f"{title} table")
        self.table.itemSelectionChanged.connect(self.on_select)
        self.count_label = QLabel("")
        self.count_label.setProperty("role", "hint")
        left.addWidget(self.search)
        left.addWidget(self.table)
        left.addWidget(self.count_label)

        form_box = QGroupBox(f"{title} details")
        form = QFormLayout(form_box)
        for spec in self.entity_cls.FIELDS:
            widget = self._make_widget(spec)
            widget.setAccessibleName(spec.label)
            self.widgets[spec.name] = widget
            form.addRow(spec.label + (" *" if spec.required else ""), widget)
        note = QLabel("* required")
        note.setProperty("role", "hint")
        form.addRow(note)

        self.add_btn = make_button("Add", tooltip="Save a new record in PostgreSQL")
        self.update_btn = make_button("Update", tooltip="Save changes to the selected record")
        self.delete_btn = make_button("Delete", "danger", "Delete the selected record")
        self.clear_btn = make_button("Clear form", "secondary")
        self.refresh_btn = make_button("Refresh", "secondary", "Reload from the database")
        self.add_btn.clicked.connect(self.add_record)
        self.update_btn.clicked.connect(self.update_record)
        self.delete_btn.clicked.connect(self.delete_record)
        self.clear_btn.clicked.connect(self.clear_form)
        self.refresh_btn.clicked.connect(self.on_show)
        row1, row2 = QHBoxLayout(), QHBoxLayout()
        for button in (self.add_btn, self.update_btn, self.delete_btn):
            row1.addWidget(button)
        for button in (self.clear_btn, self.refresh_btn):
            row2.addWidget(button)
        form.addRow(row1)
        form.addRow(row2)
        form_box.setMinimumWidth(360)

        root = QHBoxLayout(self)
        root.addLayout(left, 3)
        root.addWidget(form_box, 1)
        self._set_selection_buttons(False)

    def _make_widget(self, spec):
        if spec.kind == "int":
            widget = QSpinBox()
            widget.setRange(0, 1_000_000)
        elif spec.kind == "decimal":
            widget = QDoubleSpinBox()
            widget.setRange(0, 10_000_000)
            widget.setDecimals(2)
        elif spec.kind == "date":
            widget = QDateEdit(QDate.currentDate())
            widget.setCalendarPopup(True)
            widget.setDisplayFormat("yyyy-MM-dd")
        elif spec.kind == "choice":
            widget = QComboBox()
        else:                                               # text / phone
            widget = QLineEdit()
            widget.setClearButtonEnabled(True)
        return widget

    # ----------------------------------------------------- reading / writing the form
    def _choices(self, spec):
        if spec.name in self.choice_sources:
            return self.choice_sources[spec.name]()
        return [(c, c) for c in (spec.choices or ())]

    def refresh_choices(self):
        for spec in self.entity_cls.FIELDS:
            if spec.kind == "choice":
                fill_combo(self.widgets[spec.name], self._choices(spec))

    def read_form(self):
        values = {}
        for spec in self.entity_cls.FIELDS:
            widget = self.widgets[spec.name]
            if spec.kind == "int":
                values[spec.name] = widget.value()
            elif spec.kind == "decimal":
                values[spec.name] = Decimal(str(round(widget.value(), 2)))
            elif spec.kind == "date":
                values[spec.name] = widget.date().toPyDate()
            elif spec.kind == "choice":
                values[spec.name] = widget.currentData()
            else:
                text = widget.text().strip()
                values[spec.name] = text if (text or spec.required) else None
        return values

    def write_form(self, entity):
        for spec in self.entity_cls.FIELDS:
            widget = self.widgets[spec.name]
            value = getattr(entity, spec.name)
            if spec.kind == "int":
                widget.setValue(int(value))
            elif spec.kind == "decimal":
                widget.setValue(float(value))
            elif spec.kind == "date":
                widget.setDate(QDate(value.year, value.month, value.day))
            elif spec.kind == "choice":
                index = widget.findData(value)
                widget.setCurrentIndex(max(index, 0))
            else:
                widget.setText("" if value is None else str(value))

    def clear_form(self):
        self.table.clearSelection()
        for spec in self.entity_cls.FIELDS:
            widget = self.widgets[spec.name]
            if spec.kind in ("int", "decimal"):
                widget.setValue(0)
            elif spec.kind == "date":
                widget.setDate(QDate.currentDate())
            elif spec.kind == "choice":
                widget.setCurrentIndex(0)
            else:
                widget.clear()
        self._set_selection_buttons(False)

    # --------------------------------------------------- hooks for sub-classes
    def make_entity(self, values, pk):
        """Build an entity from the form values (default: constructor keyword arguments)."""
        return self.entity_cls(**values, **{self.entity_cls.PK: pk})

    def row_color(self, entity):
        return None

    # -------------------------------------------------------------- actions
    def on_show(self):
        try:
            for repo in self.depends_on:
                repo.refresh()
            self.repo.refresh()
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.refresh_choices()
        self.populate()

    def populate(self):
        entities = self.repo.store.search(self.search.text())
        rows = [[getter(e) for _, getter in self.columns] for e in entities]
        fill_table(self.table, rows, [e.pk for e in entities], [self.row_color(e) for e in entities])
        self.count_label.setText(f"{len(entities)} record(s)")

    def on_select(self):
        pk = selected_pk(self.table)
        entity = self.repo.store.get(pk) if pk is not None else None
        self._set_selection_buttons(entity is not None)
        if entity is not None:
            self.write_form(entity)

    def _set_selection_buttons(self, selected):
        self.update_btn.setEnabled(selected)
        self.delete_btn.setEnabled(selected)
        self.add_btn.setEnabled(True)

    def add_record(self):
        try:
            entity = self.make_entity(self.read_form(), None)
            saved = self.repo.add(entity)
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.populate()
        self.clear_form()
        show_info(self, f"Saved: {saved.describe()}")

    def update_record(self):
        pk = selected_pk(self.table)
        if pk is None:
            show_error(self, "Select a record in the table first.")
            return
        try:
            saved = self.repo.update(self.make_entity(self.read_form(), pk))
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.populate()
        show_info(self, f"Updated: {saved.describe()}")

    def delete_record(self):
        pk = selected_pk(self.table)
        if pk is None:
            return
        entity = self.repo.store.get(pk)
        if not confirm(self, f"Delete this record?\n\n{entity.describe()}"):
            return
        try:
            self.repo.delete(pk)
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.populate()
        self.clear_form()


class MedicineTab(CrudTab):
    """Medicines need the factory (dosage form -> sub-class) and status colours."""

    def make_entity(self, values, pk):
        dosage_form = values.pop("dosage_form")
        return Medicine.create(dosage_form, medicine_id=pk, **values)

    def row_color(self, entity):
        return STATUS_COLOURS.get(entity.status)


class StaffTab(CrudTab):
    """Staff use Staff.create() so the right sub-class (Pharmacist, Manager...) is built."""

    def make_entity(self, values, pk):
        return Staff.create(staff_id=pk, **values)
