"""Sales: SaleLine (immutable tuple), Cart (dict of lines) and the Sale entity."""
from collections import namedtuple
from datetime import datetime
from decimal import Decimal

from ..exceptions import BusinessRuleError, ValidationError
from .base import Entity, clean_int
from .payments import PAYMENT_METHODS

SALE_STATUSES = ("Completed", "Cancelled")


class SaleLine(namedtuple("SaleLine", "medicine_id medicine_name quantity unit_price")):
    """One row of the cart.  A namedtuple is immutable, so a line is replaced, never edited."""
    __slots__ = ()

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class Cart:
    """Shopping basket for one sale (dictionary: medicine_id -> SaleLine)."""

    def __init__(self):
        self._lines = {}

    def add(self, medicine, quantity):
        qty = clean_int(quantity, "Quantity", 1)
        if medicine.is_expired:
            raise BusinessRuleError(f"Cannot sell {medicine.medicine_name} - it expired on {medicine.expiry_date}.")
        already = self._lines[medicine.pk].quantity if medicine.pk in self._lines else 0
        if already + qty > medicine.stock_quantity:
            raise BusinessRuleError(
                f"Only {medicine.stock_quantity} unit(s) of {medicine.medicine_name} in stock "
                f"({already} already in the cart).")
        self._lines[medicine.pk] = SaleLine(
            medicine.pk, f"{medicine.medicine_name} {medicine.strength}", already + qty, medicine.unit_price)

    def remove(self, medicine_id):
        self._lines.pop(medicine_id, None)

    def clear(self):
        self._lines.clear()

    def lines(self):
        return list(self._lines.values())

    @property
    def total(self):
        return sum((line.line_total for line in self._lines.values()), Decimal("0.00"))

    def medicine_ids(self):
        return [line.medicine_id for line in self._lines.values()]

    def quantities(self):
        return [line.quantity for line in self._lines.values()]

    def __len__(self):
        return len(self._lines)

    def __iter__(self):
        return iter(self.lines())


class Sale(Entity):
    """A saved sale header.  Sales are created by the stored procedure sp_process_sale."""
    TABLE = "sales"
    PK = "sale_id"
    FIELDS = ()

    def __init__(self, staff_id, payment_method, customer_id=None, sale_date=None,
                 total_amount=0, status="Completed", sale_id=None,
                 customer_name=None, staff_name=None):
        super().__init__(sale_id)
        if payment_method not in PAYMENT_METHODS:
            raise ValidationError("Unknown payment method.")
        if status not in SALE_STATUSES:
            raise ValidationError("Unknown sale status.")
        self.staff_id = staff_id
        self.payment_method = payment_method
        self.customer_id = customer_id
        self.sale_date = sale_date or datetime.now()
        self.total_amount = Decimal(str(total_amount))
        self.__status = status
        self.customer_name = customer_name or "Walk-in customer"
        self.staff_name = staff_name

    @property
    def status(self):
        return self.__status

    @property
    def is_cancelled(self):
        return self.__status == "Cancelled"

    def cancel(self):
        """Business rule (same as the SQL trigger): a cancelled sale stays cancelled."""
        if self.is_cancelled:
            raise BusinessRuleError(f"Sale {self.pk} is already cancelled.")
        self.__status = "Cancelled"

    def describe(self):
        return (f"Sale #{self.pk} - {self.customer_name} - {self.payment_method} - "
                f"NLe {self.total_amount:.2f} - {self.status}")

    def to_row(self):
        return {"customer_id": self.customer_id, "staff_id": self.staff_id,
                "payment_method": self.payment_method, "status": self.status}

    @classmethod
    def from_row(cls, row):
        return cls(row["staff_id"], row["payment_method"], row.get("customer_id"),
                   row["sale_date"], row["total_amount"], row["status"], row["sale_id"],
                   row.get("customer_name"), row.get("staff_name"))
