"""Repositories: the only place where Python objects meet SQL (Task 7).

Repository (abstract-style base class) implements generic CRUD for any Entity.
Sub-classes customise the query (joins) or forbid operations -> polymorphism.
Every repository owns an InMemoryStore (Task 3) that caches the table.
"""
import re
from abc import ABC

from ..exceptions import BusinessRuleError, DatabaseError
from ..models import Category, Customer, Medicine, Sale, Staff, Supplier
from ..store import InMemoryStore

_IDENT = re.compile(r"[a-z_][a-z0-9_]*")


def _ident(name):
    """Quote a table/column name that comes from OUR code (never from user input)."""
    if not _IDENT.fullmatch(name):
        raise ValueError(f"unsafe SQL identifier: {name!r}")
    return f'"{name}"'


class Repository(ABC):
    entity_cls = None                       # set by every concrete repository

    def __init__(self, db):
        self.db = db
        self.store = InMemoryStore()

    # ---- reading -------------------------------------------------------------
    def list_sql(self):
        e = self.entity_cls
        return f"SELECT * FROM {_ident(e.TABLE)} ORDER BY {_ident(e.PK)}"

    def refresh(self):
        """Reload the whole table from PostgreSQL into memory."""
        rows = self.db.execute(self.list_sql(), fetch="all")
        self.store.load([self.entity_cls.from_row(r) for r in rows])
        return self.store.all()

    def get(self, pk):
        query = f"SELECT * FROM ({self.list_sql()}) AS q WHERE q.{_ident(self.entity_cls.PK)} = %s"
        row = self.db.execute(query, (pk,), fetch="one")
        return self.entity_cls.from_row(row) if row else None

    # ---- writing ---------------------------------------------------------------
    def add(self, entity):
        e = self.entity_cls
        row = entity.to_row()
        columns = ", ".join(_ident(c) for c in row)
        marks = ", ".join(["%s"] * len(row))
        query = (f"INSERT INTO {_ident(e.TABLE)} ({columns}) VALUES ({marks}) "
                 f"RETURNING {_ident(e.PK)}")
        result = self._write(query, tuple(row.values()), fetch="one")
        entity.pk = result[e.PK]
        return self._cache(self.get(entity.pk))

    def update(self, entity):
        e = self.entity_cls
        if entity.pk is None:
            raise BusinessRuleError("Select a record before updating it.")
        row = entity.to_row()
        assignments = ", ".join(f"{_ident(c)} = %s" for c in row)
        query = f"UPDATE {_ident(e.TABLE)} SET {assignments} WHERE {_ident(e.PK)} = %s"
        if self._write(query, tuple(row.values()) + (entity.pk,)) == 0:
            raise BusinessRuleError("That record no longer exists.")
        return self._cache(self.get(entity.pk))

    def delete(self, pk):
        e = self.entity_cls
        query = f"DELETE FROM {_ident(e.TABLE)} WHERE {_ident(e.PK)} = %s"
        if self._write(query, (pk,)) == 0:
            raise BusinessRuleError("That record no longer exists.")
        if pk in self.store:
            self.store.delete(pk)

    # ---- helpers ----------------------------------------------------------------
    def _cache(self, entity):
        if entity.pk in self.store:
            self.store.update(entity)
        else:
            self.store.add(entity)
        return entity

    def _write(self, query, params, fetch=None):
        try:
            return self.db.execute(query, params, fetch=fetch)
        except DatabaseError as exc:
            raise DatabaseError(self._friendly(str(exc))) from exc

    @staticmethod
    def _friendly(message):
        text = message.lower()
        if "duplicate key" in text or "unique" in text:
            return "A record with the same unique value (name, phone number or email) already exists."
        if "foreign key" in text:
            return "A selected value does not exist, or this record is still used by other records."
        if "check constraint" in text:
            return "A value is outside the range allowed by the database."
        return message


class CategoryRepository(Repository):
    entity_cls = Category


class SupplierRepository(Repository):
    entity_cls = Supplier


class CustomerRepository(Repository):
    entity_cls = Customer


class StaffRepository(Repository):
    entity_cls = Staff


class MedicineRepository(Repository):
    entity_cls = Medicine

    def list_sql(self):                      # overridden: join to get readable names
        return ("SELECT m.*, c.category_name, s.supplier_name "
                "FROM medicines m "
                "JOIN categories c ON c.category_id = m.category_id "
                "JOIN suppliers  s ON s.supplier_id = m.supplier_id "
                "ORDER BY m.medicine_id")

    def restock(self, medicine_id, staff_id, quantity, unit_cost, new_expiry=None):
        """Calls the stored procedure sp_restock_medicine (logs delivery, raises stock)."""
        self._write("CALL sp_restock_medicine(%s::int, %s::int, %s::int, %s::numeric, %s::date)",
                    (medicine_id, staff_id, quantity, unit_cost, new_expiry))
        return self._cache(self.get(medicine_id))

    def restock_history(self, limit=50):
        return self.db.execute(
            "SELECT r.restock_id, r.received_date, m.medicine_name || ' ' || m.strength AS medicine, "
            "       sp.supplier_name, r.quantity, r.unit_cost, st.full_name AS received_by "
            "FROM restock_log r "
            "JOIN medicines m  ON m.medicine_id = r.medicine_id "
            "JOIN suppliers sp ON sp.supplier_id = r.supplier_id "
            "JOIN staff st     ON st.staff_id = r.staff_id "
            "ORDER BY r.restock_id DESC LIMIT %s", (limit,), fetch="all")

    def needing_reorder(self):
        """Uses the in-memory dictionary (no SQL) - Task 3."""
        return self.store.filter(lambda m: m.needs_reorder)


class SaleRepository(Repository):
    entity_cls = Sale

    def list_sql(self):
        return ("SELECT s.*, COALESCE(c.full_name, 'Walk-in customer') AS customer_name, "
                "       st.full_name AS staff_name "
                "FROM sales s "
                "LEFT JOIN customers c ON c.customer_id = s.customer_id "
                "JOIN staff st ON st.staff_id = s.staff_id "
                "ORDER BY s.sale_id DESC")

    def process_sale(self, cart, customer_id, staff_id, payment_method):
        """Calls sp_process_sale: one atomic transaction; triggers check/reduce stock."""
        if len(cart) == 0:
            raise BusinessRuleError("The cart is empty.")
        row = self._write(
            "CALL sp_process_sale(%s::int, %s::int, %s::varchar, %s::int[], %s::int[], %s::int)",
            (customer_id, staff_id, payment_method, cart.medicine_ids(), cart.quantities(), None),
            fetch="one")
        sale_id = next(iter(row.values()))             # the INOUT parameter p_sale_id
        return self._cache(self.get(sale_id))

    def cancel(self, sale_id):
        """Sets status to Cancelled; the SQL trigger returns the stock."""
        self._write("UPDATE sales SET status = 'Cancelled' WHERE sale_id = %s", (sale_id,))
        return self._cache(self.get(sale_id))

    def items(self, sale_id):
        return self.db.execute(
            "SELECT si.item_id, m.medicine_name || ' ' || m.strength AS medicine, "
            "       si.quantity, si.unit_price, si.line_total "
            "FROM sale_items si JOIN medicines m ON m.medicine_id = si.medicine_id "
            "WHERE si.sale_id = %s ORDER BY si.item_id", (sale_id,), fetch="all")

    # sales are history: they are created by the procedure and never edited/deleted
    def add(self, entity):
        raise BusinessRuleError("Sales are created with process_sale().")

    def update(self, entity):
        raise BusinessRuleError("A sale cannot be edited. Cancel it instead.")

    def delete(self, pk):
        raise BusinessRuleError("A sale cannot be deleted. Cancel it instead.")


class ReportRepository:
    """Read-only reports that use the SQL views of the database."""

    REPORTS = {
        "Stock status (all medicines)":
            "SELECT medicine, dosage_form, category_name, supplier_name, stock_quantity, "
            "       reorder_level, unit_price, stock_value, expiry_date, stock_status "
            "FROM v_current_stock_report "
            "ORDER BY CASE stock_status WHEN 'Expired' THEN 1 WHEN 'Out of Stock' THEN 2 "
            "         WHEN 'Low Stock' THEN 3 WHEN 'Expiring Soon' THEN 4 ELSE 5 END, medicine",
        "Reorder list (low stock)":
            "SELECT * FROM v_low_stock_reorder_list ORDER BY medicine",
        "Customer purchase summary":
            "SELECT * FROM v_customer_purchase_summary ORDER BY total_spent DESC, full_name",
        "Daily sales (last 30 days)":
            "SELECT * FROM v_daily_sales_summary ORDER BY sale_day DESC LIMIT 30",
        "Stock audit trail (latest 200)":
            "SELECT a.audit_id, m.medicine_name, a.old_quantity, a.new_quantity, a.change_amount, "
            "       a.reason, a.changed_by, a.changed_at "
            "FROM stock_audit a JOIN medicines m ON m.medicine_id = a.medicine_id "
            "ORDER BY a.audit_id DESC LIMIT 200",
    }

    def __init__(self, db):
        self.db = db

    def names(self):
        return tuple(self.REPORTS)

    def run(self, name):
        return self.db.execute(self.REPORTS[name], fetch="all")


class Repositories:
    """Container that creates and shares every repository."""

    def __init__(self, db):
        self.db = db
        self.categories = CategoryRepository(db)
        self.suppliers = SupplierRepository(db)
        self.medicines = MedicineRepository(db)
        self.customers = CustomerRepository(db)
        self.staff = StaffRepository(db)
        self.sales = SaleRepository(db)
        self.reports = ReportRepository(db)
