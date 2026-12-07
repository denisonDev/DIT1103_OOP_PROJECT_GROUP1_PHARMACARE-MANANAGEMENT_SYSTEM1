"""Payment methods: an abstract base class with polymorphic process().

Hierarchy:  PaymentMethod (ABC)
              |- Cash
              |- MobileMoney (abstract intermediate class)
              |     |- OrangeMoney
              |     |- Afrimoney
              |- Card
"""
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation

from ..exceptions import BusinessRuleError, ValidationError

PAYMENT_METHODS = ("Cash", "Orange Money", "Afrimoney", "Card")   # matches the SQL CHECK


class PaymentMethod(ABC):
    NAME = ""
    reference_hint = ""
    _REGISTRY = {}

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.NAME:
            PaymentMethod._REGISTRY[cls.NAME] = cls

    @classmethod
    def create(cls, name):
        try:
            return cls._REGISTRY[name]()
        except KeyError:
            raise ValidationError("Payment method must be one of: " + ", ".join(PAYMENT_METHODS) + ".") from None

    @abstractmethod
    def process(self, amount, reference=""):
        """Validate the payment and return a confirmation message."""


class Cash(PaymentMethod):
    NAME = "Cash"
    reference_hint = "Cash received (optional, e.g. 50.00)"

    def process(self, amount, reference=""):
        try:
            tendered = Decimal(reference) if reference else Decimal(amount)
        except InvalidOperation:
            raise ValidationError("Cash received must be a number.") from None
        if tendered < amount:
            raise BusinessRuleError(f"Cash received (NLe {tendered:.2f}) is less than the total (NLe {amount:.2f}).")
        return f"Cash received. Change due: NLe {tendered - amount:.2f}"


class MobileMoney(PaymentMethod):
    """Intermediate abstract class: no NAME, so it is not registered as a method."""
    PROVIDER = ""
    reference_hint = "Transaction ID (at least 6 characters)"

    def process(self, amount, reference=""):
        if len(reference.strip()) < 6:
            raise ValidationError(f"Enter the {self.PROVIDER} transaction ID (at least 6 characters).")
        return f"{self.PROVIDER} payment of NLe {amount:.2f} confirmed (ref {reference.strip()})."


class OrangeMoney(MobileMoney):
    NAME = "Orange Money"
    PROVIDER = "Orange Money"


class Afrimoney(MobileMoney):
    NAME = "Afrimoney"
    PROVIDER = "Afrimoney"


class Card(PaymentMethod):
    NAME = "Card"
    reference_hint = "Card approval code (at least 4 characters)"

    def process(self, amount, reference=""):
        if len(reference.strip()) < 4:
            raise ValidationError("Enter the card approval code (at least 4 characters).")
        return f"Card payment of NLe {amount:.2f} approved (code {reference.strip()})."
