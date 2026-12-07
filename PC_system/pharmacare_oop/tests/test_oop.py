"""Unit tests - run with:  python -m unittest discover -s tests -v
They need neither PostgreSQL nor PyQt6."""
import unittest
from datetime import date, timedelta
from decimal import Decimal

from pharmacare.db.repositories import (CustomerRepository, MedicineRepository,
                                        ReportRepository, SaleRepository)
from pharmacare.auth import (AuthService, UserAccount, check_password_strength, check_username,
                             hash_password, verify_password)
from pharmacare.exceptions import (AuthenticationError, BusinessRuleError, DatabaseError,
                                   ValidationError)
from pharmacare.models import (Cart, Customer, Manager, Medicine, PaymentMethod, Person,
                               Pharmacist, Staff, Tablet)
from pharmacare.store import InMemoryStore

TODAY = date.today()


def medicine(form="Tablet", pk=1, stock=100, days=300, price="2.50", reorder=20):
    return Medicine.create(form, medicine_name="Test", strength="10mg", category_id=1, supplier_id=1,
                           unit_price=price, stock_quantity=stock, reorder_level=reorder,
                           expiry_date=TODAY + timedelta(days=days), medicine_id=pk)


class FakeDB:
    """Records SQL and returns queued results (no PostgreSQL needed)."""

    def __init__(self, *results):
        self.calls, self.results = [], list(results)

    def execute(self, query, params=None, fetch=None):
        self.calls.append((query, params, fetch))
        return self.results.pop(0) if self.results else None


class ClassesAndEncapsulation(unittest.TestCase):
    def test_abstract_classes_cannot_be_created(self):
        with self.assertRaises(TypeError):
            Person("A B", "+23276000000")
        with self.assertRaises(TypeError):
            Medicine("x", "1mg", 1, 1, 1)

    def test_setters_validate(self):
        m = medicine()
        with self.assertRaises(ValidationError):
            m.unit_price = 0
        with self.assertRaises(ValidationError):
            m.stock_quantity = -1
        with self.assertRaises(ValidationError):
            Customer("Ama", "12")
        with self.assertRaises(ValidationError):
            Staff("A B", "+23276000000", TODAY + timedelta(days=1), "Cashier")

    def test_private_attribute_is_name_mangled(self):
        m = medicine()
        self.assertFalse(hasattr(m, "__unit_price"))
        self.assertEqual(m.unit_price, Decimal("2.50"))

    def test_static_class_instance_methods(self):
        self.assertTrue(Person.is_valid_phone("+23276200001"))
        self.assertEqual(Customer.loyalty_tier(120), "Silver")
        before = Medicine.get_total_created()
        medicine()
        self.assertEqual(Medicine.get_total_created(), before + 1)


class InheritanceAndPolymorphism(unittest.TestCase):
    def test_multiple_inheritance_and_super(self):
        p = Pharmacist("Fatima Jalloh", "+23276300001", TODAY - timedelta(days=5), 1)
        self.assertIsInstance(p, Staff)
        p.record_event("dispensed")
        self.assertEqual(len(p.audit_trail), 1)
        self.assertIn("restock", p.permissions())
        self.assertEqual([c.__name__ for c in Pharmacist.__mro__[:3]], ["Pharmacist", "Auditable", "Staff"])

    def test_factory_builds_subclasses(self):
        args = ("A B", "+23276300001", TODAY - timedelta(days=5))
        self.assertIsInstance(Staff.create(*args, "Manager"), Manager)
        self.assertIsInstance(Staff.create(*args, "Pharmacist"), Pharmacist)
        self.assertIs(type(Staff.create(*args, "Cashier")), Staff)

    def test_dosage_forms_override_methods(self):
        texts = {medicine(form).dosage_instruction() for form in
                 ("Tablet", "Capsule", "Syrup", "Injection", "Cream", "Drops", "Sachet", "Inhaler")}
        self.assertEqual(len(texts), 8)
        self.assertIsInstance(medicine("Tablet"), Tablet)
        with self.assertRaises(ValidationError):
            Medicine.create("Gas")

    def test_payments(self):
        self.assertIn("Change due: NLe 5.00", PaymentMethod.create("Cash").process(Decimal("5"), "10"))
        with self.assertRaises(BusinessRuleError):
            PaymentMethod.create("Cash").process(Decimal("5"), "2")
        with self.assertRaises(ValidationError):
            PaymentMethod.create("Afrimoney").process(Decimal("5"), "12")
        self.assertIn("confirmed", PaymentMethod.create("Orange Money").process(Decimal("5"), "TX12345"))
        with self.assertRaises(ValidationError):
            PaymentMethod.create("Bitcoin")


class DataStructures(unittest.TestCase):
    def test_store_crud(self):
        store = InMemoryStore()
        m = medicine(pk=7)
        store.add(m)
        with self.assertRaises(BusinessRuleError):
            store.add(m)
        m.add_stock(5)
        store.update(m)
        self.assertEqual(store.get(7).stock_quantity, 105)
        self.assertEqual(len(store.search("test")), 1)
        store.delete(7)
        self.assertEqual(len(store), 0)
        with self.assertRaises(BusinessRuleError):
            store.delete(7)

    def test_status_matches_sql_view(self):
        self.assertEqual(medicine(days=-1).status, "Expired")
        self.assertEqual(medicine(stock=0).status, "Out of Stock")
        self.assertEqual(medicine(stock=10).status, "Low Stock")
        self.assertEqual(medicine(days=60).status, "Expiring Soon")
        self.assertEqual(medicine().status, "In Stock")

    def test_cart(self):
        cart = Cart()
        m = medicine(stock=10)
        cart.add(m, 4)
        cart.add(m, 3)
        self.assertEqual(cart.lines()[0].quantity, 7)
        self.assertEqual(cart.total, Decimal("17.50"))
        with self.assertRaises(BusinessRuleError):
            cart.add(m, 4)
        with self.assertRaises(BusinessRuleError):
            cart.add(medicine(pk=2, days=-3), 1)
        with self.assertRaises(AttributeError):
            cart.lines()[0].quantity = 1          # namedtuple is immutable


class RepositoriesWithFakeDB(unittest.TestCase):
    def test_insert_sql_is_parameterised(self):
        row = {"customer_id": 9, "full_name": "Ama Kamara", "phone": "+23276200001",
               "address": None, "registered_on": TODAY}
        db = FakeDB({"customer_id": 9}, row)
        repo = CustomerRepository(db)
        saved = repo.add(Customer("Ama Kamara", "+23276200001"))
        query, params, _ = db.calls[0]
        self.assertTrue(query.startswith('INSERT INTO "customers"'))
        self.assertIn("%s", query)
        self.assertNotIn("Ama", query)             # values travel as parameters, never inside the SQL text
        self.assertEqual(saved.pk, 9)
        self.assertIn(9, repo.store)

    def test_process_sale_calls_procedure(self):
        sale_row = {"sale_id": 30, "customer_id": None, "staff_id": 1, "sale_date": TODAY,
                    "payment_method": "Cash", "total_amount": Decimal("5.00"), "status": "Completed",
                    "customer_name": "Walk-in customer", "staff_name": "Fatima"}
        db = FakeDB({"p_sale_id": 30}, sale_row)
        repo = SaleRepository(db)
        cart = Cart()
        cart.add(medicine(pk=4), 2)
        sale = repo.process_sale(cart, None, 1, "Cash")
        query, params, _ = db.calls[0]
        self.assertIn("CALL sp_process_sale", query)
        self.assertEqual(params, (None, 1, "Cash", [4], [2], None))
        self.assertEqual(sale.pk, 30)

    def test_sales_cannot_be_deleted_or_empty_cart(self):
        repo = SaleRepository(FakeDB())
        with self.assertRaises(BusinessRuleError):
            repo.delete(1)
        with self.assertRaises(BusinessRuleError):
            repo.process_sale(Cart(), None, 1, "Cash")

    def test_database_errors_become_friendly(self):
        class Failing(FakeDB):
            def execute(self, *a, **k):
                raise DatabaseError('duplicate key value violates unique constraint "customers_phone_key"')
        with self.assertRaises(DatabaseError) as ctx:
            CustomerRepository(Failing()).delete(1)
        self.assertIn("already exists", str(ctx.exception))

    def test_restock_and_reports(self):
        row = {"medicine_id": 6, "medicine_name": "Diclofenac", "dosage_form": "Tablet", "strength": "50mg",
               "category_id": 2, "supplier_id": 1, "unit_price": Decimal("1.20"), "stock_quantity": 212,
               "reorder_level": 30, "expiry_date": TODAY + timedelta(days=720),
               "category_name": "Analgesics", "supplier_name": "Freetown Medical Supplies Ltd"}
        db = FakeDB(1, row)
        repo = MedicineRepository(db)
        fresh = repo.restock(6, 5, 200, Decimal("0.80"), TODAY + timedelta(days=720))
        self.assertIn("CALL sp_restock_medicine", db.calls[0][0])
        self.assertEqual(db.calls[0][1][:3], (6, 5, 200))
        self.assertEqual(fresh.stock_quantity, 212)
        self.assertEqual(len(ReportRepository(FakeDB()).names()), 5)


class LoginSystem(unittest.TestCase):
    @staticmethod
    def row(password="Secret123", role="Manager", active=True, locked=False):
        return {"user_id": 1, "username": "fatima", "password_hash": hash_password(password),
                "is_active": active, "last_login": None, "is_locked": locked, "staff_id": 2,
                "full_name": "Fatima Jalloh", "phone": "+23276300001", "hire_date": TODAY,
                "job_role": role}

    def test_hash_is_salted_and_verifiable(self):
        a, b = hash_password("Secret123"), hash_password("Secret123")
        self.assertNotEqual(a, b)                          # different random salt
        self.assertNotIn("Secret123", a)                   # the password itself is never stored
        self.assertTrue(verify_password("Secret123", a))
        self.assertFalse(verify_password("secret123", a))
        self.assertFalse(verify_password("x", "not-a-hash"))

    def test_username_and_password_rules(self):
        self.assertEqual(check_username("  Fatima.J "), "fatima.j")
        for bad in ("ab", "has space", "a" * 31, "bad!"):
            with self.assertRaises(ValidationError):
                check_username(bad)
        for bad in ("short1", "onlyletters", "12345678"):
            with self.assertRaises(ValidationError):
                check_password_strength(bad)
        check_password_strength("Secret123")

    def test_successful_login_returns_polymorphic_user(self):
        db = FakeDB(self.row(), 1)
        user = AuthService(db).authenticate(" Fatima ", "Secret123")
        self.assertIsInstance(user, UserAccount)
        self.assertIsInstance(user.staff, Manager)
        self.assertTrue(user.can("cancel_sales") and user.is_manager)
        self.assertIn("last_login", db.calls[-1][0])

    def test_role_decides_permissions(self):
        cashier = UserAccount.from_row(self.row(role="Cashier"))
        self.assertFalse(cashier.can("restock") or cashier.is_manager)
        self.assertTrue(UserAccount.from_row(self.row(role="Pharmacist")).can("restock"))

    def test_wrong_password_and_unknown_user_give_same_message(self):
        with self.assertRaises(AuthenticationError) as wrong:
            AuthService(FakeDB(self.row(), 1)).authenticate("fatima", "Wrong1234")
        with self.assertRaises(AuthenticationError) as unknown:
            AuthService(FakeDB(None)).authenticate("nobody", "Wrong1234")
        self.assertEqual(str(wrong.exception), str(unknown.exception))

    def test_wrong_password_counts_failed_attempt(self):
        db = FakeDB(self.row(), 1)
        with self.assertRaises(AuthenticationError):
            AuthService(db).authenticate("fatima", "Wrong1234")
        self.assertIn("failed_attempts", db.calls[-1][0])

    def test_locked_and_disabled_accounts(self):
        with self.assertRaises(AuthenticationError) as locked:
            AuthService(FakeDB(self.row(locked=True))).authenticate("fatima", "Secret123")
        self.assertIn("locked", str(locked.exception))
        with self.assertRaises(AuthenticationError) as disabled:
            AuthService(FakeDB(self.row(active=False))).authenticate("fatima", "Secret123")
        self.assertIn("disabled", str(disabled.exception))

    def test_create_user_stores_only_a_hash(self):
        db = FakeDB(1)
        AuthService(db).create_user(2, "Fatima", "Secret123")
        query, params, _ = db.calls[0]
        self.assertEqual(params[1], "fatima")
        self.assertTrue(params[2].startswith("pbkdf2_sha256$"))
        self.assertNotIn("Secret123", params)

    def test_duplicate_username_message(self):
        class Failing(FakeDB):
            def execute(self, *a, **k):
                raise DatabaseError('duplicate key value violates unique constraint "uq_app_users_username"')
        with self.assertRaises(ValidationError):
            AuthService(Failing()).create_user(2, "fatima", "Secret123")


if __name__ == "__main__":
    unittest.main()
