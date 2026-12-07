"""New Sale (point of sale), Sales History, Restock and Reports screens."""
import csv

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDoubleSpinBox, QFileDialog,
                             QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                             QSpinBox, QVBoxLayout, QWidget)

from ..exceptions import PharmaCareError
from ..models import PAYMENT_METHODS, Cart, PaymentMethod
from .widgets import (STATUS_COLOURS, confirm, fill_combo, fill_table, fill_table_from_dicts,
                      lock_combo, make_button, make_table, selected_pk, show_error, show_info)


class SaleTab(QWidget):
    """Point of sale: build a cart, validate the payment, call sp_process_sale."""

    def __init__(self, repos, user=None, parent=None):
        super().__init__(parent)
        self.repos = repos
        self.user = user                    # logged-in account: the sale is recorded under this staff member
        self.cart = Cart()
        self._build_ui()

    def _build_ui(self):
        details = QGroupBox("Sale details")
        form = QFormLayout(details)
        self.customer = QComboBox()
        self.customer.setAccessibleName("Customer")
        self.staff = QComboBox()
        self.staff.setAccessibleName("Served by")
        self.payment = QComboBox()
        self.payment.setAccessibleName("Payment method")
        for method in PAYMENT_METHODS:
            self.payment.addItem(method, method)
        self.reference = QLineEdit()
        self.reference.setAccessibleName("Payment reference")
        self.payment.currentTextChanged.connect(self._payment_changed)
        form.addRow("Customer", self.customer)
        form.addRow("Served by *", self.staff)
        form.addRow("Payment method *", self.payment)
        form.addRow("Payment reference", self.reference)
        self._payment_changed(self.payment.currentText())

        picker = QGroupBox("Add medicine")
        pick_row = QHBoxLayout(picker)
        self.medicine = QComboBox()
        self.medicine.setAccessibleName("Medicine")
        self.medicine.setMinimumWidth(380)
        self.quantity = QSpinBox()
        self.quantity.setRange(1, 100_000)
        self.quantity.setAccessibleName("Quantity")
        add_btn = make_button("Add to cart", tooltip="Put this medicine in the cart")
        add_btn.clicked.connect(self.add_item)
        pick_row.addWidget(self.medicine, 1)
        pick_row.addWidget(QLabel("Qty"))
        pick_row.addWidget(self.quantity)
        pick_row.addWidget(add_btn)

        self.table = make_table(["Medicine", "Qty", "Unit price (NLe)", "Line total (NLe)"], "Cart")
        self.total_label = QLabel("Total: NLe 0.00")
        self.total_label.setProperty("role", "total")
        remove_btn = make_button("Remove selected", "secondary")
        clear_btn = make_button("Clear cart", "secondary")
        self.complete_btn = make_button("Complete sale", tooltip="Save the sale in PostgreSQL")
        remove_btn.clicked.connect(self.remove_item)
        clear_btn.clicked.connect(self.clear_cart)
        self.complete_btn.clicked.connect(self.complete_sale)
        buttons = QHBoxLayout()
        buttons.addWidget(remove_btn)
        buttons.addWidget(clear_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.total_label)
        buttons.addWidget(self.complete_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(details)
        layout.addWidget(picker)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons)

    def on_show(self):
        try:
            self.repos.medicines.refresh()
            self.repos.customers.refresh()
            self.repos.staff.refresh()
        except PharmaCareError as error:
            show_error(self, error)
            return
        fill_combo(self.customer, [("Walk-in customer", None)] +
                   [(c.describe(), c.pk) for c in self.repos.customers.store.all()])
        fill_combo(self.staff, [(s.describe(), s.pk) for s in self.repos.staff.store.all()])
        if self.user:
            lock_combo(self.staff, self.user.staff_id)
        sellable = [m for m in self.repos.medicines.store.all() if not m.is_expired and m.stock_quantity > 0]
        fill_combo(self.medicine, [
            (f"{m.describe()} - NLe {m.unit_price:.2f} - stock {m.stock_quantity}", m.pk) for m in sellable])
        self.refresh_cart()

    def _payment_changed(self, name):
        if name in PAYMENT_METHODS:
            self.reference.setPlaceholderText(PaymentMethod.create(name).reference_hint)

    def refresh_cart(self):
        lines = self.cart.lines()
        fill_table(self.table, [[l.medicine_name, l.quantity, l.unit_price, l.line_total] for l in lines],
                   [l.medicine_id for l in lines])
        self.total_label.setText(f"Total: NLe {self.cart.total:,.2f}")

    def add_item(self):
        medicine = self.repos.medicines.store.get(self.medicine.currentData())
        if medicine is None:
            show_error(self, "There is no medicine available to sell.")
            return
        try:
            self.cart.add(medicine, self.quantity.value())
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.refresh_cart()

    def remove_item(self):
        pk = selected_pk(self.table)
        if pk is not None:
            self.cart.remove(pk)
            self.refresh_cart()

    def clear_cart(self):
        self.cart.clear()
        self.reference.clear()
        self.refresh_cart()

    def complete_sale(self):
        if self.staff.currentData() is None:
            show_error(self, "Choose the staff member who served the customer.")
            return
        try:
            method = self.payment.currentText()
            note = PaymentMethod.create(method).process(self.cart.total, self.reference.text().strip())
            sale = self.repos.sales.process_sale(
                self.cart, self.customer.currentData(), self.staff.currentData(), method)
        except PharmaCareError as error:
            show_error(self, error)
            return
        show_info(self, f"Sale #{sale.pk} completed.\nTotal: NLe {sale.total_amount:,.2f}\n{note}")
        self.clear_cart()
        self.on_show()


class SalesHistoryTab(QWidget):
    """List of sales; selecting one shows its items; a sale can be cancelled (stock returns)."""

    def __init__(self, repos, user=None, parent=None):
        super().__init__(parent)
        self.repos = repos
        self.can_cancel = user is None or user.can("cancel_sales")     # managers only
        self.table = make_table(["ID", "Date", "Customer", "Served by", "Payment", "Total (NLe)", "Status"],
                                "Sales history")
        self.table.itemSelectionChanged.connect(self.on_select)
        self.items_table = make_table(["Item", "Medicine", "Qty", "Unit price", "Line total"], "Sale items")
        self.cancel_btn = make_button("Cancel selected sale", "danger",
                                      "Marks the sale as cancelled and returns the stock")
        self.cancel_btn.clicked.connect(self.cancel_sale)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setVisible(self.can_cancel)
        refresh_btn = make_button("Refresh", "secondary")
        refresh_btn.clicked.connect(self.on_show)
        buttons = QHBoxLayout()
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(refresh_btn)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addWidget(self.table, 3)
        layout.addWidget(QLabel("Items in the selected sale:"))
        layout.addWidget(self.items_table, 2)
        layout.addLayout(buttons)

    def on_show(self):
        try:
            sales = self.repos.sales.refresh()
        except PharmaCareError as error:
            show_error(self, error)
            return
        sales = sorted(sales, key=lambda s: s.pk, reverse=True)
        fill_table(self.table,
                   [[s.pk, s.sale_date, s.customer_name, s.staff_name, s.payment_method,
                     s.total_amount, s.status] for s in sales],
                   [s.pk for s in sales], [STATUS_COLOURS.get(s.status) for s in sales])
        self.items_table.setRowCount(0)
        self.cancel_btn.setEnabled(False)

    def on_select(self):
        pk = selected_pk(self.table)
        sale = self.repos.sales.store.get(pk) if pk is not None else None
        self.cancel_btn.setEnabled(self.can_cancel and sale is not None and not sale.is_cancelled)
        if sale is None:
            return
        try:
            items = self.repos.sales.items(pk)
        except PharmaCareError as error:
            show_error(self, error)
            return
        fill_table(self.items_table, [[i["item_id"], i["medicine"], i["quantity"], i["unit_price"],
                                       i["line_total"]] for i in items])

    def cancel_sale(self):
        pk = selected_pk(self.table)
        if pk is None or not confirm(self, f"Cancel sale #{pk}? The stock will be returned."):
            return
        try:
            self.repos.sales.cancel(pk)
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.on_show()


class RestockTab(QWidget):
    """Record a supplier delivery with the stored procedure sp_restock_medicine."""

    def __init__(self, repos, user=None, parent=None):
        super().__init__(parent)
        self.repos = repos
        self.user = user
        box = QGroupBox("Receive a delivery")
        form = QFormLayout(box)
        self.medicine = QComboBox()
        self.medicine.setAccessibleName("Medicine")
        self.medicine.currentIndexChanged.connect(self._show_info)
        self.info = QLabel("")
        self.info.setProperty("role", "hint")
        self.staff = QComboBox()
        self.staff.setAccessibleName("Received by")
        self.quantity = QSpinBox()
        self.quantity.setRange(1, 1_000_000)
        self.quantity.setAccessibleName("Quantity received")
        self.cost = QDoubleSpinBox()
        self.cost.setRange(0.01, 10_000_000)
        self.cost.setDecimals(2)
        self.cost.setAccessibleName("Unit cost")
        self.new_expiry_on = QCheckBox("New batch has a different expiry date")
        self.new_expiry = QDateEdit(QDate.currentDate().addDays(365))
        self.new_expiry.setCalendarPopup(True)
        self.new_expiry.setDisplayFormat("yyyy-MM-dd")
        self.new_expiry.setEnabled(False)
        self.new_expiry_on.toggled.connect(self.new_expiry.setEnabled)
        form.addRow("Medicine *", self.medicine)
        form.addRow("", self.info)
        form.addRow("Received by *", self.staff)
        form.addRow("Quantity *", self.quantity)
        form.addRow("Unit cost (NLe) *", self.cost)
        form.addRow(self.new_expiry_on, self.new_expiry)
        save_btn = make_button("Record delivery", tooltip="Adds the quantity to stock and logs the delivery")
        save_btn.clicked.connect(self.restock)
        form.addRow(save_btn)
        self.table = make_table(["ID", "Date", "Medicine", "Supplier", "Qty", "Unit cost", "Received by"],
                                "Restock history")
        layout = QVBoxLayout(self)
        layout.addWidget(box)
        layout.addWidget(QLabel("Latest deliveries:"))
        layout.addWidget(self.table, 1)

    def on_show(self):
        try:
            self.repos.medicines.refresh()
            self.repos.staff.refresh()
            history = self.repos.medicines.restock_history()
        except PharmaCareError as error:
            show_error(self, error)
            return
        fill_combo(self.medicine, [(m.describe(), m.pk) for m in self.repos.medicines.store.all()])
        staff = self.repos.staff.store.all()
        allowed = [s for s in staff if "restock" in s.permissions()] or staff   # polymorphic permissions()
        fill_combo(self.staff, [(s.describe(), s.pk) for s in allowed])
        if self.user:
            lock_combo(self.staff, self.user.staff_id)
        fill_table(self.table, [[h["restock_id"], h["received_date"], h["medicine"], h["supplier_name"],
                                 h["quantity"], h["unit_cost"], h["received_by"]] for h in history])
        self._show_info()

    def _show_info(self):
        medicine = self.repos.medicines.store.get(self.medicine.currentData())
        if medicine:
            self.info.setText(f"Supplier: {medicine.supplier_name} | In stock: {medicine.stock_quantity} | "
                              f"Status: {medicine.status}")

    def restock(self):
        medicine_id, staff_id = self.medicine.currentData(), self.staff.currentData()
        if medicine_id is None or staff_id is None:
            show_error(self, "Choose a medicine and the staff member who received it.")
            return
        expiry = self.new_expiry.date().toPyDate() if self.new_expiry_on.isChecked() else None
        try:
            medicine = self.repos.medicines.restock(
                medicine_id, staff_id, self.quantity.value(), round(self.cost.value(), 2), expiry)
        except PharmaCareError as error:
            show_error(self, error)
            return
        show_info(self, f"{medicine.describe()} now has {medicine.stock_quantity} units in stock.")
        self.on_show()


class ReportsTab(QWidget):
    """Run the SQL views and export the result to CSV (open, portable format)."""

    def __init__(self, repos, parent=None):
        super().__init__(parent)
        self.repos = repos
        self.rows = []
        self.report = QComboBox()
        self.report.setAccessibleName("Report")
        for name in repos.reports.names():
            self.report.addItem(name, name)
        run_btn = make_button("Run report")
        self.export_btn = make_button("Export to CSV", "secondary", "Save the table as a CSV file")
        run_btn.clicked.connect(self.run_report)
        self.export_btn.clicked.connect(self.export_csv)
        self.export_btn.setEnabled(False)
        self.table = make_table([], "Report results")
        top = QHBoxLayout()
        top.addWidget(QLabel("Report:"))
        top.addWidget(self.report, 1)
        top.addWidget(run_btn)
        top.addWidget(self.export_btn)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table, 1)

    def on_show(self):
        self.run_report()

    def run_report(self):
        try:
            self.rows = self.repos.reports.run(self.report.currentData())
        except PharmaCareError as error:
            show_error(self, error)
            return
        fill_table_from_dicts(self.table, self.rows)
        self.export_btn.setEnabled(bool(self.rows))

    def export_csv(self):
        if not self.rows:
            return
        suggested = self.report.currentText().lower().replace(" ", "_").replace("(", "").replace(")", "") + ".csv"
        path, _ = QFileDialog.getSaveFileName(self, "Export to CSV", suggested, "CSV files (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(self.rows[0].keys()))
            writer.writeheader()
            writer.writerows(self.rows)
        show_info(self, f"Saved {len(self.rows)} row(s) to\n{path}")
