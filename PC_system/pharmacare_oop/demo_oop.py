"""Console demonstration of every OOP concept in the brief (no database needed).

Run:  python demo_oop.py
"""
from datetime import date, timedelta
from decimal import Decimal

from pharmacare.exceptions import BusinessRuleError, PharmaCareError, ValidationError
from pharmacare.models import (Cart, Customer, Entity, Manager, Medicine, PaymentMethod,
                               Person, Pharmacist, Staff, Tablet)
from pharmacare.store import InMemoryStore


def title(text):
    print("\n" + "=" * 70 + f"\n{text}\n" + "=" * 70)


today = date.today()

# ---------------------------------------------------------------- Task 2
title("TASK 2 - Classes & objects (instance, class and static methods)")
para = Medicine.create("Tablet", medicine_name="Paracetamol", strength="500mg", category_id=2,
                       supplier_id=2, unit_price="0.50", stock_quantity=800, reorder_level=150,
                       expiry_date=today + timedelta(days=700), medicine_id=4)
syrup = Medicine.create("Syrup", medicine_name="Multivitamin", strength="200ml", category_id=4,
                        supplier_id=4, unit_price="18.00", stock_quantity=10, reorder_level=20,
                        expiry_date=today + timedelta(days=350), medicine_id=11)
old = Medicine.create("Tablet", medicine_name="Cotrimoxazole", strength="480mg", category_id=1,
                      supplier_id=1, unit_price="1.00", stock_quantity=15, reorder_level=30,
                      expiry_date=today - timedelta(days=20), medicine_id=21)
aminata = Customer("Aminata Kamara", "+23276200001", "Aberdeen, Freetown", customer_id=1)
print("Instance method  :", para.describe(), "| status:", para.status)
print("Class method     : Medicine.get_total_created() ->", Medicine.get_total_created())
print("Static method    : Person.is_valid_phone('+23276200001') ->", Person.is_valid_phone("+23276200001"))
print("Static method    : Customer.loyalty_tier(120) ->", Customer.loyalty_tier(120))
print("Interaction      : selling 5 tablets ...", end=" ")
para.reduce_stock(5)
print("stock is now", para.stock_quantity)

# ---------------------------------------------------------------- Task 3
title("TASK 3 - Data structures (dictionary store, list filters, tuples)")
store = InMemoryStore()
for item in (para, syrup, old):
    store.add(item)
print(store.display())
print("Needs reorder   :", [m.describe() for m in store.filter(lambda m: m.needs_reorder)])
syrup.add_stock(100)
store.update(syrup)
store.delete(old.pk)
print("\nAfter add_stock(100) on Multivitamin and deleting Cotrimoxazole:")
print(store.display())
line = Cart()
line.add(para, 3)
print("Tuple (SaleLine):", line.lines()[0], "-> immutable, line total", line.lines()[0].line_total)

# ---------------------------------------------------------------- Task 4
title("TASK 4 - Encapsulation (private variables, getters, setters, @property)")
try:
    para.unit_price = -5
except ValidationError as error:
    print("Setter blocks a bad price :", error)
try:
    para.stock_quantity = -1
except ValidationError as error:
    print("Setter blocks bad stock   :", error)
try:
    Customer("Test", "abc")
except ValidationError as error:
    print("Setter blocks bad phone   :", error)
print("Direct access to para.__unit_price fails:", not hasattr(para, "__unit_price"))
print("Read through the property  : para.unit_price =", para.unit_price)

# ---------------------------------------------------------------- Task 5
title("TASK 5 - Inheritance (single, multilevel, multiple, hierarchical)")
fatima = Pharmacist("Fatima Jalloh", "+23276300001", today - timedelta(days=1500), 1)
ibrahim = Manager("Ibrahim Sillah", "+23230300005", today - timedelta(days=2000), 5)
joseph = Staff.create("Joseph Kanu", "+23278300003", today - timedelta(days=700), "Pharmacy Assistant", 3)
print("Single      : Customer ->", [c.__name__ for c in Customer.__mro__[:3]])
print("Multilevel  : Pharmacist ->", [c.__name__ for c in Pharmacist.__mro__])
print("Multiple    : Pharmacist(Auditable, Staff) has audit trail ->", end=" ")
fatima.record_event("dispensed sale #27")
print(fatima.audit_trail)
print("Hierarchical: Medicine sub-classes ->", sorted(Medicine._REGISTRY))
print("super()     :", fatima.permissions())
print("isinstance  :", isinstance(fatima, Staff), isinstance(fatima, Person), isinstance(fatima, Entity))

# ---------------------------------------------------------------- Task 6
title("TASK 6 - Polymorphism & abstract classes")
for obj in (fatima, ibrahim, joseph, aminata):
    print(f"{type(obj).__name__:<10} describe(): {obj.describe()}")
for m in (para, syrup):
    print(f"{type(m).__name__:<7} -> {m.dosage_instruction()}")
for label in ("Cash", "Orange Money", "Card"):
    method = PaymentMethod.create(label)
    try:
        print(f"{label:<13}:", method.process(Decimal("10.00"), "20" if label == "Cash" else "ABC123"))
    except PharmaCareError as error:
        print(f"{label:<13}: rejected ->", error)
for abstract in (Person, Medicine):
    try:
        abstract("x")
    except TypeError as error:
        print(f"Abstract class {abstract.__name__} cannot be instantiated ->", str(error)[:60], "...")

title("Business rules in memory (same rules as the SQL triggers)")
try:
    old.reduce_stock(1)
except BusinessRuleError as error:
    print(error)
try:
    Cart().add(syrup, 500)
except BusinessRuleError as error:
    print(error)
print("\nEntity objects created in this demo:", Entity.instances_created())
