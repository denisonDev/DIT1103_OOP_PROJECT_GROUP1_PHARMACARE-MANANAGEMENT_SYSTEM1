"""Catalogue: Category, Supplier and the Medicine class hierarchy.

Medicine is an ABSTRACT base class.  One concrete sub-class exists for every
dosage form allowed by the database (Tablet, Capsule, Syrup...).  Each sub-class
overrides dosage_instruction() and storage_advice()  -> polymorphism (Task 6).
"""
from abc import abstractmethod
from datetime import date
from decimal import Decimal

from ..exceptions import BusinessRuleError, ValidationError
from .base import (EMAIL_RE, Entity, FieldSpec, clean_date, clean_int,
                   clean_money, clean_phone, clean_text)

DOSAGE_FORMS = ("Tablet", "Capsule", "Syrup", "Injection",
                "Cream", "Drops", "Sachet", "Inhaler")


class Category(Entity):
    TABLE = "categories"
    PK = "category_id"
    FIELDS = (
        FieldSpec("category_name", "Category name", "text"),
        FieldSpec("description", "Description", "text", False),
    )

    def __init__(self, category_name, description=None, category_id=None):
        super().__init__(category_id)
        self.category_name = category_name
        self.description = description

    @property
    def category_name(self):
        return self.__name

    @category_name.setter
    def category_name(self, value):
        self.__name = clean_text(value, "Category name", max_len=60)

    @property
    def description(self):
        return self.__description

    @description.setter
    def description(self, value):
        self.__description = clean_text(value, "Description", required=False)

    def describe(self):
        return f"{self.category_name} - {self.description or 'no description'}"

    def to_row(self):
        return {"category_name": self.category_name, "description": self.description}

    @classmethod
    def from_row(cls, row):
        return cls(row["category_name"], row.get("description"), row["category_id"])


class Supplier(Entity):
    TABLE = "suppliers"
    PK = "supplier_id"
    FIELDS = (
        FieldSpec("supplier_name", "Supplier name", "text"),
        FieldSpec("contact_phone", "Contact phone", "phone"),
        FieldSpec("email", "Email", "text", False),
        FieldSpec("city", "City", "text"),
    )

    def __init__(self, supplier_name, contact_phone, email=None, city="", supplier_id=None):
        super().__init__(supplier_id)
        self.supplier_name = supplier_name
        self.contact_phone = contact_phone
        self.email = email
        self.city = city

    @property
    def supplier_name(self):
        return self.__name

    @supplier_name.setter
    def supplier_name(self, value):
        self.__name = clean_text(value, "Supplier name", max_len=100)

    @property
    def contact_phone(self):
        return self.__phone

    @contact_phone.setter
    def contact_phone(self, value):
        self.__phone = clean_phone(value, "Contact phone")

    @property
    def email(self):
        return self.__email

    @email.setter
    def email(self, value):
        text = clean_text(value, "Email", required=False, max_len=100)
        if text is not None and not EMAIL_RE.fullmatch(text):
            raise ValidationError("Email address is not valid.")
        self.__email = text

    @property
    def city(self):
        return self.__city

    @city.setter
    def city(self, value):
        self.__city = clean_text(value, "City", max_len=50)

    def describe(self):
        return f"{self.supplier_name} ({self.city}) - {self.contact_phone}"

    def to_row(self):
        return {"supplier_name": self.supplier_name, "contact_phone": self.contact_phone,
                "email": self.email, "city": self.city}

    @classmethod
    def from_row(cls, row):
        return cls(row["supplier_name"], row["contact_phone"], row.get("email"),
                   row["city"], row["supplier_id"])


# ----------------------------------------------------------------- Medicine
class Medicine(Entity):
    """Abstract medicine.  Use Medicine.create('Tablet', ...) to get the right sub-class."""

    TABLE = "medicines"
    PK = "medicine_id"
    FIELDS = (
        FieldSpec("medicine_name", "Medicine name", "text"),
        FieldSpec("dosage_form", "Dosage form", "choice", True, DOSAGE_FORMS),
        FieldSpec("strength", "Strength (e.g. 500mg)", "text"),
        FieldSpec("category_id", "Category", "choice"),
        FieldSpec("supplier_id", "Supplier", "choice"),
        FieldSpec("unit_price", "Unit price (NLe)", "decimal"),
        FieldSpec("stock_quantity", "Stock quantity", "int"),
        FieldSpec("reorder_level", "Reorder level", "int"),
        FieldSpec("expiry_date", "Expiry date", "date"),
    )

    DOSAGE_FORM = ""                 # overridden by every concrete sub-class
    EXPIRY_WARNING_DAYS = 90         # class attribute (same rule as the SQL view)
    _REGISTRY = {}                   # dosage form -> sub-class
    total_created = 0                # class attribute: counts Medicine objects

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.DOSAGE_FORM:
            Medicine._REGISTRY[cls.DOSAGE_FORM] = cls

    def __init__(self, medicine_name, strength, category_id, supplier_id, unit_price,
                 stock_quantity=0, reorder_level=20, expiry_date=None,
                 medicine_id=None, category_name=None, supplier_name=None):
        super().__init__(medicine_id)
        self.medicine_name = medicine_name
        self.strength = strength
        self.category_id = category_id
        self.supplier_id = supplier_id
        self.unit_price = unit_price
        self.stock_quantity = stock_quantity
        self.reorder_level = reorder_level
        self.expiry_date = expiry_date
        self.category_name = category_name        # display-only values from SQL joins
        self.supplier_name = supplier_name
        Medicine.total_created += 1

    # --- encapsulated attributes (private + validated property) ------------
    @property
    def medicine_name(self):
        return self.__name

    @medicine_name.setter
    def medicine_name(self, value):
        self.__name = clean_text(value, "Medicine name", max_len=100)

    @property
    def strength(self):
        return self.__strength

    @strength.setter
    def strength(self, value):
        self.__strength = clean_text(value, "Strength", max_len=30)

    @property
    def category_id(self):
        return self.__category_id

    @category_id.setter
    def category_id(self, value):
        if value is None:
            raise ValidationError("Category is required.")
        self.__category_id = int(value)

    @property
    def supplier_id(self):
        return self.__supplier_id

    @supplier_id.setter
    def supplier_id(self, value):
        if value is None:
            raise ValidationError("Supplier is required.")
        self.__supplier_id = int(value)

    @property
    def unit_price(self):
        return self.__unit_price

    @unit_price.setter
    def unit_price(self, value):
        self.__unit_price = clean_money(value, "Unit price")

    @property
    def stock_quantity(self):
        return self.__stock

    @stock_quantity.setter
    def stock_quantity(self, value):
        self.__stock = clean_int(value, "Stock quantity", 0)

    @property
    def reorder_level(self):
        return self.__reorder

    @reorder_level.setter
    def reorder_level(self, value):
        self.__reorder = clean_int(value, "Reorder level", 0)

    @property
    def expiry_date(self):
        return self.__expiry

    @expiry_date.setter
    def expiry_date(self, value):
        self.__expiry = clean_date(value, "Expiry date")

    @property
    def dosage_form(self):
        return self.DOSAGE_FORM

    # --- derived values -----------------------------------------------------
    @property
    def is_expired(self):
        return self.expiry_date < date.today()

    @property
    def days_to_expiry(self):
        return (self.expiry_date - date.today()).days

    @property
    def stock_value(self):
        return self.unit_price * self.stock_quantity

    @property
    def needs_reorder(self):
        return self.stock_quantity <= self.reorder_level

    @property
    def suggested_order_qty(self):
        return max(self.reorder_level * 3 - self.stock_quantity, 0)

    @property
    def status(self):
        """Same labels as the SQL view v_current_stock_report."""
        if self.is_expired:
            return "Expired"
        if self.stock_quantity == 0:
            return "Out of Stock"
        if self.needs_reorder:
            return "Low Stock"
        if self.days_to_expiry <= self.EXPIRY_WARNING_DAYS:
            return "Expiring Soon"
        return "In Stock"

    # --- behaviour on the in-memory object (instance methods) ---------------
    def reduce_stock(self, quantity):
        quantity = clean_int(quantity, "Quantity", 1)
        if self.is_expired:
            raise BusinessRuleError(f"Cannot sell {self.medicine_name} - it expired on {self.expiry_date}.")
        if quantity > self.stock_quantity:
            raise BusinessRuleError(
                f"Insufficient stock for {self.medicine_name}: requested {quantity}, available {self.stock_quantity}.")
        self.stock_quantity -= quantity

    def add_stock(self, quantity):
        self.stock_quantity += clean_int(quantity, "Quantity", 1)

    # --- abstract behaviour: every dosage form answers differently ----------
    @abstractmethod
    def dosage_instruction(self):
        """General usage reminder for this dosage form."""

    @abstractmethod
    def storage_advice(self):
        """General storage reminder for this dosage form."""

    # --- Entity contract ------------------------------------------------------
    def describe(self):
        return f"{self.medicine_name} {self.strength} ({self.dosage_form})"

    def to_row(self):
        return {"medicine_name": self.medicine_name, "dosage_form": self.dosage_form,
                "strength": self.strength, "category_id": self.category_id,
                "supplier_id": self.supplier_id, "unit_price": self.unit_price,
                "stock_quantity": self.stock_quantity, "reorder_level": self.reorder_level,
                "expiry_date": self.expiry_date}

    @classmethod
    def create(cls, dosage_form, **kwargs):
        """Factory (class method): build the sub-class that matches the dosage form."""
        try:
            sub_class = cls._REGISTRY[dosage_form]
        except KeyError:
            raise ValidationError("Dosage form must be one of: " + ", ".join(DOSAGE_FORMS) + ".") from None
        return sub_class(**kwargs)

    @classmethod
    def from_row(cls, row):
        return cls.create(
            row["dosage_form"], medicine_name=row["medicine_name"], strength=row["strength"],
            category_id=row["category_id"], supplier_id=row["supplier_id"],
            unit_price=row["unit_price"], stock_quantity=row["stock_quantity"],
            reorder_level=row["reorder_level"], expiry_date=row["expiry_date"],
            medicine_id=row["medicine_id"], category_name=row.get("category_name"),
            supplier_name=row.get("supplier_name"))

    @classmethod
    def get_total_created(cls):
        return Medicine.total_created

    def __lt__(self, other):                      # lets sorted() order medicines by name
        return self.describe().lower() < other.describe().lower()


class Tablet(Medicine):
    DOSAGE_FORM = "Tablet"

    def dosage_instruction(self):
        return "Swallow with water as directed on the label or by the pharmacist."

    def storage_advice(self):
        return "Store in a cool, dry place away from direct sunlight."


class Capsule(Medicine):
    DOSAGE_FORM = "Capsule"

    def dosage_instruction(self):
        return "Swallow whole with water; do not open or crush unless told to."

    def storage_advice(self):
        return "Keep in a tightly closed container, away from heat and moisture."


class Syrup(Medicine):
    DOSAGE_FORM = "Syrup"

    def dosage_instruction(self):
        return "Shake well and measure with the supplied spoon or cup."

    def storage_advice(self):
        return "Keep the cap tightly closed and follow the label for how long it stays usable once opened."


class Injection(Medicine):
    DOSAGE_FORM = "Injection"

    def dosage_instruction(self):
        return "To be given by a trained health worker only."

    def storage_advice(self):
        return "Store exactly as stated on the label; some injections need refrigeration."


class Cream(Medicine):
    DOSAGE_FORM = "Cream"

    def dosage_instruction(self):
        return "For external use only - apply a thin layer to the affected skin."

    def storage_advice(self):
        return "Close the tube after use and keep it in a cool place."


class Drops(Medicine):
    DOSAGE_FORM = "Drops"

    def dosage_instruction(self):
        return "Use the number of drops prescribed; avoid touching the dropper tip."

    def storage_advice(self):
        return "Keep the bottle closed; check the label for how long it stays usable once opened."


class Sachet(Medicine):
    DOSAGE_FORM = "Sachet"

    def dosage_instruction(self):
        return "Mix the powder with the amount of clean water stated on the pack."

    def storage_advice(self):
        return "Keep sachets dry and sealed until use."


class Inhaler(Medicine):
    DOSAGE_FORM = "Inhaler"

    def dosage_instruction(self):
        return "Use the technique shown by the pharmacist and rinse the mouth if advised."

    def storage_advice(self):
        return "Keep away from heat and do not puncture the canister."
