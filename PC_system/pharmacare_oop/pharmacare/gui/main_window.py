"""Main window: one tab per screen.  Each tab refreshes its data when it is opened."""
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMainWindow, QMessageBox, QTabWidget

from .crud_tab import CrudTab, MedicineTab, StaffTab
from .login import PasswordDialog, UsersTab
from .sales_tabs import ReportsTab, RestockTab, SaleTab, SalesHistoryTab

ABOUT_TEXT = (
    "<b>PharmaCare Pharmacy Management System</b><br>"
    "Python OOP + PostgreSQL + PyQt6.<br><br>"
    "Built as a Digital Public Good: open licence, open standards (SQL, CSV, UTF-8), "
    "no tracking or external services, data stays in your own PostgreSQL database, "
    "and every stock change is recorded in an audit trail.<br><br>"
    "Supports UN Sustainable Development Goal 3 (Good health and well-being)."
)


class MainWindow(QMainWindow):
    def __init__(self, repos, config, auth, user):
        super().__init__()
        self.repos = repos
        self.auth = auth
        self.user = user                  # the logged-in UserAccount
        self.logged_out = False           # True when the user chose "Log out" (app shows the login again)
        self.setWindowTitle("PharmaCare Pharmacy Management System")
        self.resize(1250, 760)

        r = repos
        category_choices = lambda: [(c.category_name, c.pk) for c in r.categories.store.all()]
        supplier_choices = lambda: [(s.supplier_name, s.pk) for s in r.suppliers.store.all()]

        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("Main sections")
        self._add(MedicineTab(
            r.medicines,
            (("ID", lambda m: m.pk), ("Medicine", lambda m: m.medicine_name),
             ("Form", lambda m: m.dosage_form), ("Strength", lambda m: m.strength),
             ("Category", lambda m: m.category_name), ("Supplier", lambda m: m.supplier_name),
             ("Price (NLe)", lambda m: m.unit_price), ("Stock", lambda m: m.stock_quantity),
             ("Reorder at", lambda m: m.reorder_level), ("Expiry", lambda m: m.expiry_date),
             ("Status", lambda m: m.status)),
            {"category_id": category_choices, "supplier_id": supplier_choices},
            depends_on=(r.categories, r.suppliers)), "Medicines")
        self._add(CrudTab(
            r.customers,
            (("ID", lambda c: c.pk), ("Name", lambda c: c.full_name), ("Phone", lambda c: c.phone),
             ("Address", lambda c: c.address), ("Registered", lambda c: c.registered_on))), "Customers")
        if user.can("view_reports"):                       # managers only
            self._add(StaffTab(
                r.staff,
                (("ID", lambda s: s.pk), ("Name", lambda s: s.full_name), ("Role", lambda s: s.job_role),
                 ("Phone", lambda s: s.phone), ("Hired", lambda s: s.hire_date))), "Staff")
        self._add(CrudTab(
            r.suppliers,
            (("ID", lambda s: s.pk), ("Supplier", lambda s: s.supplier_name),
             ("Phone", lambda s: s.contact_phone), ("Email", lambda s: s.email),
             ("City", lambda s: s.city))), "Suppliers")
        self._add(CrudTab(
            r.categories,
            (("ID", lambda c: c.pk), ("Category", lambda c: c.category_name),
             ("Description", lambda c: c.description))), "Categories")
        self._add(SaleTab(r, user), "New Sale")
        self._add(SalesHistoryTab(r, user), "Sales History")
        if user.can("restock"):                            # pharmacists and managers
            self._add(RestockTab(r, user), "Restock")
        if user.can("view_reports"):                       # managers only
            self._add(ReportsTab(r), "Reports")
            self._add(UsersTab(auth, user), "Users")

        self.tabs.currentChanged.connect(self._tab_changed)
        self.setCentralWidget(self.tabs)
        self.statusBar().showMessage(
            f"Signed in as {user.full_name} ({user.role}) | "
            f"Connected to {config.dbname} on {config.host}:{config.port}")
        account = self.menuBar().addMenu("&Account")
        account.addAction("&Change password...", self.change_password)
        logout = QAction("&Log out", self)
        logout.triggered.connect(self.log_out)
        account.addAction(logout)
        self.menuBar().addMenu("&Help").addAction("&About PharmaCare", self.show_about)
        self._tab_changed(0)

    def _add(self, widget, title):
        self.tabs.addTab(widget, title)

    def _tab_changed(self, index):
        self.tabs.widget(index).on_show()

    def change_password(self):
        if PasswordDialog(self.auth, self.user.user_id, parent=self).exec():
            QMessageBox.information(self, "PharmaCare", "Your password was changed.")

    def log_out(self):
        if QMessageBox.question(self, "Log out", "Log out of PharmaCare?") == QMessageBox.StandardButton.Yes:
            self.logged_out = True
            self.close()

    def show_about(self):
        QMessageBox.about(self, "About PharmaCare", ABOUT_TEXT)
