"""People: Person (abstract) -> Customer, Staff -> Pharmacist / Manager.

Task 4  Encapsulation : private attributes + @property getters/setters
Task 5  Inheritance   : single (Customer<-Person), multilevel (Pharmacist<-Staff<-Person),
                        multiple (Pharmacist(Auditable, Staff)), hierarchical (Staff roles)
Task 6  Polymorphism  : role_label(), permissions() and describe() are overridden
"""
from abc import abstractmethod
from datetime import date

from ..exceptions import ValidationError
from .base import (PHONE_RE, Auditable, Entity, FieldSpec, clean_date,
                   clean_phone, clean_text)

JOB_ROLES = ("Pharmacist", "Pharmacy Assistant", "Cashier", "Manager")   # tuple: immutable


class Person(Entity):
    """Abstract person.  Cannot be instantiated because role_label() is abstract."""

    def __init__(self, full_name, phone, pk=None):
        super().__init__(pk)
        self.full_name = full_name          # goes through the validating setter
        self.phone = phone

    # --- encapsulation: private variables + property accessors -------------
    @property
    def full_name(self):
        return self.__full_name

    @full_name.setter
    def full_name(self, value):
        self.__full_name = clean_text(value, "Full name", max_len=100)

    @property
    def phone(self):
        return self.__phone

    @phone.setter
    def phone(self, value):
        self.__phone = clean_phone(value)

    @staticmethod
    def is_valid_phone(phone):
        """Static method: needs neither an instance nor the class."""
        return bool(PHONE_RE.fullmatch(str(phone).replace(" ", "")))

    @abstractmethod
    def role_label(self):
        """Text such as 'Customer' or 'Pharmacist' (implemented by sub-classes)."""

    def describe(self):
        return f"{self.full_name} ({self.role_label()}) - {self.phone}"


class Customer(Person):
    TABLE = "customers"
    PK = "customer_id"
    FIELDS = (
        FieldSpec("full_name", "Full name", "text"),
        FieldSpec("phone", "Phone (e.g. +23276200001)", "phone"),
        FieldSpec("address", "Address", "text", False),
        FieldSpec("registered_on", "Registered on", "date"),
    )
    TIERS = ((250, "Gold"), (100, "Silver"), (0.01, "Bronze"))   # same rule as the SQL view

    def __init__(self, full_name, phone, address=None, registered_on=None, customer_id=None):
        super().__init__(full_name, phone, customer_id)
        self.address = address
        self.registered_on = registered_on or date.today()

    @property
    def address(self):
        return self.__address

    @address.setter
    def address(self, value):
        self.__address = clean_text(value, "Address", required=False, max_len=150)

    @property
    def registered_on(self):
        return self.__registered_on

    @registered_on.setter
    def registered_on(self, value):
        self.__registered_on = clean_date(value, "Registration date")

    def role_label(self):
        return "Customer"

    @staticmethod
    def loyalty_tier(total_spent):
        for threshold, name in Customer.TIERS:
            if total_spent >= threshold:
                return name
        return "No purchases yet"

    def to_row(self):
        return {"full_name": self.full_name, "phone": self.phone,
                "address": self.address, "registered_on": self.registered_on}

    @classmethod
    def from_row(cls, row):
        return cls(row["full_name"], row["phone"], row.get("address"),
                   row["registered_on"], row["customer_id"])


class Staff(Person):
    TABLE = "staff"
    PK = "staff_id"
    FIELDS = (
        FieldSpec("full_name", "Full name", "text"),
        FieldSpec("phone", "Phone (e.g. +23276300001)", "phone"),
        FieldSpec("job_role", "Job role", "choice", True, JOB_ROLES),
        FieldSpec("hire_date", "Hire date", "date"),
    )

    def __init__(self, full_name, phone, hire_date, job_role="Pharmacy Assistant", staff_id=None):
        super().__init__(full_name, phone, staff_id)
        self.hire_date = hire_date
        self.job_role = job_role

    @property
    def hire_date(self):
        return self.__hire_date

    @hire_date.setter
    def hire_date(self, value):
        day = clean_date(value, "Hire date")
        if day > date.today():
            raise ValidationError("Hire date cannot be in the future.")
        self.__hire_date = day

    @property
    def job_role(self):
        return self.__job_role

    @job_role.setter
    def job_role(self, value):
        if value not in JOB_ROLES:
            raise ValidationError("Job role must be one of: " + ", ".join(JOB_ROLES) + ".")
        self.__job_role = value

    def role_label(self):
        return self.job_role

    def permissions(self):
        """What this employee may do (overridden in sub-classes)."""
        return ("record_sales",)

    def to_row(self):
        return {"full_name": self.full_name, "job_role": self.job_role,
                "phone": self.phone, "hire_date": self.hire_date}

    @classmethod
    def create(cls, full_name, phone, hire_date, job_role, staff_id=None):
        """Factory: choose the right sub-class from the job role (polymorphic creation)."""
        if job_role == "Pharmacist":
            return Pharmacist(full_name, phone, hire_date, staff_id)
        if job_role == "Manager":
            return Manager(full_name, phone, hire_date, staff_id)
        return Staff(full_name, phone, hire_date, job_role, staff_id)

    @classmethod
    def from_row(cls, row):
        return cls.create(row["full_name"], row["phone"], row["hire_date"],
                          row["job_role"], row["staff_id"])


class Pharmacist(Auditable, Staff):
    """Multiple inheritance: Auditable (mixin) + Staff.  MRO: Pharmacist, Auditable, Staff, Person..."""

    def __init__(self, full_name, phone, hire_date, staff_id=None):
        super().__init__(full_name=full_name, phone=phone, hire_date=hire_date,
                         job_role="Pharmacist", staff_id=staff_id)

    def permissions(self):
        return super().permissions() + ("dispense", "restock")        # method overriding + super()

    def describe(self):
        return super().describe() + " [can dispense]"


class Manager(Auditable, Staff):
    def __init__(self, full_name, phone, hire_date, staff_id=None):
        super().__init__(full_name=full_name, phone=phone, hire_date=hire_date,
                         job_role="Manager", staff_id=staff_id)

    def permissions(self):
        return super().permissions() + ("dispense", "restock", "cancel_sales", "view_reports")

    def describe(self):
        return super().describe() + " [manager]"
