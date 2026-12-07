"""Abstract base class, mixin and validation helpers shared by every model.

OOP concepts shown here
  * Abstract base class (ABC) with abstract methods      -> Task 6
  * Mixin used for multiple inheritance (Auditable)      -> Task 5
  * namedtuple (immutable tuple) for field descriptions  -> Task 3 extra credit
"""
import re
from abc import ABC, abstractmethod
from collections import namedtuple
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from ..exceptions import ValidationError

# Immutable description of one form field (tuple => cannot be changed by accident)
FieldSpec = namedtuple("FieldSpec", "name label kind required choices",
                       defaults=(True, None))

PHONE_RE = re.compile(r"\+?\d{8,15}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


# ---------------------------------------------------------------- validators
def clean_text(value, label, required=True, max_len=None):
    text = "" if value is None else str(value).strip()
    if not text:
        if required:
            raise ValidationError(f"{label} is required.")
        return None
    if max_len and len(text) > max_len:
        raise ValidationError(f"{label} must be at most {max_len} characters.")
    return text


def clean_int(value, label, minimum=0):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a whole number.") from None
    if number < minimum:
        raise ValidationError(f"{label} must be at least {minimum}.")
    return number


def clean_money(value, label):
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValidationError(f"{label} must be a number.") from None
    if amount <= 0:
        raise ValidationError(f"{label} must be greater than zero.")
    return amount


def clean_date(value, label):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a valid date (YYYY-MM-DD).") from None


def clean_phone(value, label="Phone number"):
    text = clean_text(value, label, max_len=20).replace(" ", "").replace("-", "")
    if not PHONE_RE.fullmatch(text):
        raise ValidationError(f"{label} must have 8-15 digits, optionally starting with '+'.")
    return text


# ------------------------------------------------------------------ Entity
class Entity(ABC):
    """Abstract parent of every record that is stored in PostgreSQL.

    Sub-classes must implement to_row(), from_row() and describe().
    """

    TABLE = ""          # PostgreSQL table name
    PK = ""             # primary-key column name
    FIELDS = ()         # tuple of FieldSpec used to build the GUI forms

    _instances_created = 0          # class attribute shared by all objects

    def __init__(self, pk=None):
        self._pk = pk
        Entity._instances_created += 1

    @property
    def pk(self):
        return self._pk

    @pk.setter
    def pk(self, value):
        self._pk = value

    @classmethod
    def instances_created(cls):
        """Class method: how many entity objects exist so far."""
        return Entity._instances_created

    @abstractmethod
    def to_row(self):
        """Return {column: value} for INSERT / UPDATE (primary key excluded)."""

    @classmethod
    @abstractmethod
    def from_row(cls, row):
        """Build an object from a database row (a dict)."""

    @abstractmethod
    def describe(self):
        """One-line human readable text (also used for searching)."""

    def matches(self, text):
        return text.lower() in self.describe().lower()

    def __repr__(self):
        return f"<{type(self).__name__} #{self._pk}: {self.describe()}>"


# ----------------------------------------------------------------- mixin
class Auditable:
    """Mixin that adds an in-memory audit trail to any class (multiple inheritance)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)     # cooperative: continues along the MRO
        self._audit_log = []

    def record_event(self, message):
        self._audit_log.append((datetime.now().isoformat(timespec="seconds"), message))

    @property
    def audit_trail(self):
        """Read-only copy (a tuple cannot be modified by the caller)."""
        return tuple(self._audit_log)
