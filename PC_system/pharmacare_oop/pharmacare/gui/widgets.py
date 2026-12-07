"""Small reusable PyQt6 helpers shared by every tab."""
from datetime import date, datetime
from decimal import Decimal

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor
from PyQt6.QtWidgets import (QAbstractItemView, QHeaderView, QMessageBox,
                             QPushButton, QTableWidget, QTableWidgetItem)

STATUS_COLOURS = {                       # colour is always paired with the status TEXT
    "Expired": QColor("#f6c7c3"),
    "Out of Stock": QColor("#f6c7c3"),
    "Low Stock": QColor("#fde2a7"),
    "Expiring Soon": QColor("#fff3b0"),
    "Cancelled": QColor("#e0e0e0"),
}


def make_button(text, role=None, tooltip=""):
    button = QPushButton(text)
    if role:
        button.setProperty("role", role)
    if tooltip:
        button.setToolTip(tooltip)
        button.setAccessibleDescription(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def make_table(headers, name="Data table"):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels([str(h) for h in headers])
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setStretchLastSection(True)
    table.setAccessibleName(name)
    return table


def format_cell(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def fill_table(table, rows, pks=None, backgrounds=None):
    """rows = list of lists; pks = id stored in the first cell; backgrounds = QColor or None per row."""
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            item = QTableWidgetItem(format_cell(value))
            if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if backgrounds and backgrounds[r] is not None:
                item.setBackground(QBrush(backgrounds[r]))
                item.setForeground(QBrush(QColor("#14262b")))
            if c == 0 and pks is not None:
                item.setData(Qt.ItemDataRole.UserRole, pks[r])
            table.setItem(r, c, item)


def fill_table_from_dicts(table, rows):
    """Show a list of dicts (report rows) using the dict keys as column headers."""
    headers = list(rows[0].keys()) if rows else []
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels([h.replace("_", " ").title() for h in headers])
    fill_table(table, [[row[h] for h in headers] for row in rows])


def selected_pk(table):
    items = table.selectedItems()
    if not items:
        return None
    first = table.item(items[0].row(), 0)
    return first.data(Qt.ItemDataRole.UserRole) if first else None


def fill_combo(combo, items):
    """items = [(label, value)].  Keeps the previous selection when it still exists."""
    previous = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    for label, value in items:
        combo.addItem(label, value)
    index = combo.findData(previous) if previous is not None else -1
    combo.setCurrentIndex(index if index >= 0 else 0)
    combo.blockSignals(False)


def show_error(parent, error):
    QMessageBox.warning(parent, "PharmaCare", str(error))


def show_info(parent, text):
    QMessageBox.information(parent, "PharmaCare", text)


def confirm(parent, text):
    answer = QMessageBox.question(
        parent, "Please confirm", text,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No)
    return answer == QMessageBox.StandardButton.Yes


def lock_combo(combo, value):
    """Select `value` and disable the combo box (e.g. 'Served by' = the logged-in user)."""
    index = combo.findData(value)
    if index >= 0:
        combo.setCurrentIndex(index)
        combo.setEnabled(False)
