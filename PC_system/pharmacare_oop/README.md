# PharmaCare Pharmacy Management System

**PROG211 Object-Oriented Programming 1 - Group Project** (Limkokwing University of Creative Technology, Sierra Leone)
*Collaborative Python OOP System with PostgreSQL & PyQt6 under DPG Standards*

PharmaCare helps a pharmacy in Freetown manage its **medicines, stock, suppliers, customers, staff and sales**.
It sits on top of the PostgreSQL database designed in the Database Management System assignment
(`sql/pharmacare_schema.sql`: 9 tables, 4 views, 2 stored procedures, 6 triggers). The database keeps the rules
(no selling expired medicine, no negative stock, automatic stock reduction and audit trail); the Python OOP
layer and the PyQt6 desktop interface use it.

**Group members:** _[Member 1 name + ID]_, _[Member 2 name + ID]_, _[Member 3 name + ID]_
**Domain:** Health - Pharmacy / medicine stock and sales management

---

## 1. Quick start

```bash
# 1. Create the database and load the schema + sample data
createdb pharmacy_db                       # or: CREATE DATABASE pharmacy_db;  in psql
psql -d pharmacy_db -f sql/pharmacare_schema.sql
psql -d pharmacy_db -f sql/pharmacare_login.sql     # login accounts table (optional: the app also creates it)

# 2. Install Python packages (Python 3.10+)
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Tell the program how to reach PostgreSQL
cp .env.example .env        # then edit .env (host, database, user, password)

# 4. Run the desktop application
python main.py
```

**First start:** the app asks you to create the first account (choose a staff member with the *Manager* role).
After that, every start shows the sign-in screen.

No database or GUI needed to see the OOP concepts or run the tests:

```bash
python demo_oop.py                          # console demonstration of Tasks 2-6
python -m unittest discover -s tests -v     # 25 unit tests
```

## 2. Project structure

```
main.py                    starts the PyQt6 application
demo_oop.py                console demo of every OOP concept (no database)
sql/pharmacare_schema.sql  PostgreSQL schema, sample data, views, procedures, triggers
sql/pharmacare_login.sql   login accounts table (app_users)
pharmacare/
  config.py                DBConfig (settings from .env / environment variables)
  exceptions.py            PharmaCareError -> ValidationError / BusinessRuleError / DatabaseError
  store.py                 InMemoryStore (dictionary) - add / update / delete / display
  models/
    base.py                Entity (abstract base class), Auditable (mixin), FieldSpec (namedtuple), validators
    people.py              Person (abstract) -> Customer, Staff -> Pharmacist, Manager
    catalog.py             Category, Supplier, Medicine (abstract) -> Tablet, Capsule, Syrup, Injection, ...
    payments.py            PaymentMethod (abstract) -> Cash, MobileMoney -> OrangeMoney / Afrimoney, Card
    sales.py               SaleLine (namedtuple), Cart, Sale
  db/
    database.py            Database (psycopg2 connection, transactions)
    repositories.py        Repository + one sub-class per table, ReportRepository (SQL views)
  gui/                     PyQt6: main_window, crud_tab, sales_tabs, widgets, styles, app
tests/test_oop.py          unit tests
```

## 3. How the brief is covered

| Brief task | Where it is done |
|---|---|
| **Task 1 - GUI (PyQt6)** | `pharmacare/gui/`. Forms to add/update records, tables to display data, buttons for CRUD linked to PostgreSQL. Tabs: Medicines, Customers, Staff, Suppliers, Categories, New Sale, Sales History, Restock, Reports. |
| **Task 2 - Classes & objects** | 10+ domain classes (`Medicine`, `Customer`, `Staff`, `Supplier`, `Category`, `Sale`, `Cart`, `PaymentMethod`...). Instance methods (`reduce_stock`), class methods (`Medicine.create`, `get_total_created`), static methods (`Person.is_valid_phone`, `Customer.loyalty_tier`). `demo_oop.py` creates and uses objects. |
| **Task 3 - Data structures** | `InMemoryStore` (dict of objects with add/update/delete/display), lists for filtering/search, `Cart` (dict of lines), **tuples** for constants (`DOSAGE_FORMS`, `JOB_ROLES`, `PAYMENT_METHODS`) and immutable `namedtuple`s (`SaleLine`, `FieldSpec`) - extra credit. |
| **Task 4 - Encapsulation** | Private attributes (`self.__unit_price`, `self.__phone`...) with `@property` getters and validating setters in every model. |
| **Task 5 - Inheritance** | Single: `Customer(Person)`. Multilevel: `Pharmacist -> Staff -> Person -> Entity`. **Multiple:** `Pharmacist(Auditable, Staff)`, `Manager(Auditable, Staff)`. Hierarchical: 8 `Medicine` sub-classes, `PaymentMethod` tree, exception tree. `super()` and method overriding (`permissions()`, `describe()`). |
| **Task 6 - Polymorphism & interfaces** | Abstract base classes `Entity`, `Person`, `Medicine`, `PaymentMethod` with `@abstractmethod`. Every dosage form overrides `dosage_instruction()` / `storage_advice()`; every payment method overrides `process()`; repositories override `list_sql()` / `delete()`. |
| **Task 7 - PostgreSQL** | `psycopg2` in `db/database.py`. All queries are parameterised. The app **calls the database's own stored procedures** (`sp_process_sale`, `sp_restock_medicine`), reads its **views** for reports, and lets its **triggers** enforce stock rules - their error messages are shown to the user. |

### Class diagram (simplified)

```mermaid
classDiagram
    class Entity {<<abstract>> +pk +to_row() +from_row() +describe()}
    class Auditable {<<mixin>> +record_event() +audit_trail}
    class Person {<<abstract>> -full_name -phone +role_label()}
    class Customer
    class Staff {+permissions()}
    class Pharmacist
    class Manager
    class Medicine {<<abstract>> -unit_price -stock_quantity +dosage_instruction() +storage_advice()}
    class Tablet
    class Syrup
    class PaymentMethod {<<abstract>> +process()}
    Entity <|-- Person
    Entity <|-- Medicine
    Entity <|-- Sale
    Entity <|-- Supplier
    Entity <|-- Category
    Person <|-- Customer
    Person <|-- Staff
    Staff <|-- Pharmacist
    Staff <|-- Manager
    Auditable <|-- Pharmacist
    Auditable <|-- Manager
    Medicine <|-- Tablet
    Medicine <|-- Syrup
    PaymentMethod <|-- Cash
    PaymentMethod <|-- MobileMoney
    PaymentMethod <|-- Card
    MobileMoney <|-- OrangeMoney
    MobileMoney <|-- Afrimoney
```

## 4. Example usage

### Console demo (`python demo_oop.py`, shortened)

```text
Instance method  : Paracetamol 500mg (Tablet) | status: In Stock
Static method    : Customer.loyalty_tier(120) -> Silver
Setter blocks a bad price : Unit price must be greater than zero.
Setter blocks bad phone   : Phone number must have 8-15 digits, optionally starting with '+'.
Multilevel  : Pharmacist -> ['Pharmacist', 'Auditable', 'Staff', 'Person', 'Entity', 'ABC', 'object']
Pharmacist describe(): Fatima Jalloh (Pharmacist) - +23276300001 [can dispense]
Staff      describe(): Joseph Kanu (Pharmacy Assistant) - +23278300003
Tablet  -> Swallow with water as directed on the label or by the pharmacist.
Syrup   -> Shake well and measure with the supplied spoon or cup.
Cash         : Cash received. Change due: NLe 10.00
Abstract class Person cannot be instantiated -> Can't instantiate abstract class Person ...
```

### Desktop application (sample input -> output)

| Screen | Input | Result |
|---|---|---|
| **New Sale** | Customer *Aminata Kamara*, served by *Fatima Jalloh*, add *Paracetamol 500mg x 10*, payment *Cash* | "Sale #27 completed. Total: NLe 5.00". Stock of Paracetamol drops by 10 (trigger) and an audit row is written. |
| **New Sale** | Add *Atenolol x 50* (only 6 in stock) | "Only 6 unit(s) of Atenolol in stock" (checked in Python; the SQL trigger enforces it again). |
| **Sales History** | Select sale #27, *Cancel selected sale* | Status becomes *Cancelled*; stock returns (trigger). |
| **Restock** | *Diclofenac*, quantity 200, unit cost 0.80 | Delivery logged; stock goes from 12 to 212. |
| **Medicines** | Add *Amoxicillin / Capsule / 500mg*, price -3 | Error: "Unit price must be greater than zero." (encapsulation) |
| **Reports** | *Stock status*, then *Export to CSV* | Table of Expired / Low Stock / Expiring Soon items; CSV file saved. |

### Login system

| Item | How it works |
|---|---|
| Accounts | Table `app_users` (`sql/pharmacare_login.sql`): one account per staff member, linked by `staff_id`. |
| Passwords | Never stored. Only a salted PBKDF2-HMAC-SHA256 hash (200 000 rounds) is saved (`pharmacare/auth.py`). Minimum 8 characters with a letter and a digit. |
| Brute force | 5 wrong passwords lock the account for 15 minutes; the same message is shown for an unknown user and a wrong password. |
| Roles | The staff member's job role decides the screens, using the existing polymorphic `permissions()` method. **Manager**: everything + Staff, Reports, Users, cancel sales. **Pharmacist**: no Staff/Reports/Users, can Restock. **Pharmacy Assistant / Cashier**: Medicines, Customers, Suppliers, Categories, New Sale, Sales History (cannot cancel). |
| Accountability | "Served by" and "Received by" are filled with, and locked to, the signed-in user. |
| Users tab (managers) | Create accounts, reset passwords, enable/disable accounts. Menu *Account*: change password, log out. |

## 5. Digital Public Goods (DPG) alignment

| DPG principle | How PharmaCare follows it |
|---|---|
| Relevance to the SDGs | Supports **SDG 3 - Good health and well-being**: keeps medicines available, prevents expired or out-of-stock dispensing, supports access to essential medicines. |
| Open licence | MIT licence (`LICENSE`); only open-source dependencies (Python, PostgreSQL, PyQt6, psycopg2). |
| Clear ownership & documentation | This README, docstrings in every module, SQL file with commented sections, group report. |
| Platform independence | Runs on Windows, Linux and macOS; PostgreSQL is open source and no paid service is required. |
| Mechanism for data extraction | **Export to CSV** on the Reports screen; all data stays in standard PostgreSQL tables. |
| Privacy & applicable laws | Data never leaves the pharmacy's own database; no tracking or cloud calls; passwords in `.env` (git-ignored); parameterised SQL prevents injection. |
| Adherence to standards & best practices | SQL, CSV, UTF-8; PEP 8 style; layered design (models / repositories / GUI); unit tests. |
| Do no harm by design | Expired and insufficient stock cannot be sold; sales cannot be deleted (cancel returns stock); every stock change is audited; confirmation before deleting. |
| Accessibility / inclusion | High-contrast colours, visible keyboard focus, accessible names on inputs, tooltips, colour never used alone (status text is always shown), keyboard-friendly forms. |

## 6. Design notes

* **Layers:** `models` (business rules) -> `db` (repositories, SQL) -> `gui` (screens). The GUI never writes SQL.
* **Database is the authority.** Python validates early to give friendly messages, but the SQL constraints, procedures and triggers always have the final word. If a trigger rejects a sale, the whole transaction is rolled back and its message is displayed.
* **Cache:** each repository keeps an `InMemoryStore` copy of its table; it is reloaded when a tab is opened and updated after each write.
* **Sales are history:** they are created by `sp_process_sale` and only cancelled, never edited or deleted.

## 7. Submission checklist (from the brief)

- [x] README explaining DPG alignment, example usage, Python source, SQL schema
- [x] PyQt6 GUI implementation
- [ ] Group report (hardcopy, 10-15 pages, Tahoma 10, line spacing 1.15, justified) with screenshots
- [ ] Add the lecturer (Amandus Benjamin Coker) as a GitHub collaborator
- [ ] Presentation
