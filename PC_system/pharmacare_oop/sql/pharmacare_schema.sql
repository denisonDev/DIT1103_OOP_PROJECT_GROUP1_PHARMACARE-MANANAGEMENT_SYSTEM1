/*
================================================================================
 DCOMP 114 - DATABASE SYSTEMS | Assignment 2: Individual PostgreSQL Project
 SYSTEM : Pharmacy Management System (PharmaCare Pharmacy, Freetown)
 DBMS   : PostgreSQL 14+ (tested on PostgreSQL 16)
--------------------------------------------------------------------------------
 HOW TO RUN
   1. Create an empty database first (run these two lines separately, then
      connect to the new database):
          -- CREATE DATABASE pharmacy_db;
          -- \c pharmacy_db
   2. Run this whole file. It is safe to re-run: it drops old objects first.

 SCRIPT SECTIONS
   0. Clean-up
   1. Tables (9 tables, PK / FK / constraints / indexes)
   2. Sample Data
   3. Advanced SQL Queries (A1-A3)
   4. JOINS (J1-J5: INNER, LEFT, RIGHT)
   5. Views (4 views, each created then run)
   6. Stored Procedures (2 procedures)
   7. Triggers (6 triggers + their functions)
   8. Testing & Demonstration (procedures, triggers, constraints)

 NOTE ON ORDER: The sample data in Section 2 represents HISTORICAL records, so
 it is loaded before the triggers exist (the stock balances are already the
 current balances). All live behaviour of procedures and triggers is
 demonstrated in Section 8, after everything has been created.
================================================================================
*/


/* ============================================================================
   SECTION 0 : CLEAN-UP (allows the script to be re-run)
   ============================================================================ */
DROP VIEW      IF EXISTS v_current_stock_report, v_customer_purchase_summary,
                         v_daily_sales_summary, v_low_stock_reorder_list CASCADE;
DROP PROCEDURE IF EXISTS sp_process_sale(INT, INT, VARCHAR, INT[], INT[], INT);
DROP PROCEDURE IF EXISTS sp_restock_medicine(INT, INT, INT, NUMERIC, DATE);
DROP TABLE     IF EXISTS stock_audit, restock_log, sale_items, sales,
                         medicines, customers, staff, suppliers, categories CASCADE;
DROP FUNCTION  IF EXISTS fn_validate_sale_item(), fn_prevent_sale_item_change(),
                         fn_reduce_stock_after_sale(), fn_update_sale_total(),
                         fn_set_medicine_updated_at(), fn_audit_stock_change(),
                         fn_handle_sale_status_change() CASCADE;


/* ============================================================================
   SECTION 1 : TABLES
   ============================================================================ */

-- 1.1 Medicine categories (e.g. Antibiotics, Antimalarials)
CREATE TABLE categories (
    category_id    SERIAL       PRIMARY KEY,
    category_name  VARCHAR(60)  NOT NULL UNIQUE,
    description    TEXT
);

-- 1.2 Companies that supply medicines to the pharmacy
CREATE TABLE suppliers (
    supplier_id    SERIAL       PRIMARY KEY,
    supplier_name  VARCHAR(100) NOT NULL UNIQUE,
    contact_phone  VARCHAR(20)  NOT NULL,
    email          VARCHAR(100) UNIQUE,
    city           VARCHAR(50)  NOT NULL
);

-- 1.3 Medicines held in stock
CREATE TABLE medicines (
    medicine_id     SERIAL        PRIMARY KEY,
    medicine_name   VARCHAR(100)  NOT NULL,
    dosage_form     VARCHAR(30)   NOT NULL
                    CHECK (dosage_form IN ('Tablet','Capsule','Syrup','Injection',
                                           'Cream','Drops','Sachet','Inhaler')),
    strength        VARCHAR(30)   NOT NULL,
    category_id     INT           NOT NULL
                    REFERENCES categories(category_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    supplier_id     INT           NOT NULL
                    REFERENCES suppliers(supplier_id)  ON UPDATE CASCADE ON DELETE RESTRICT,
    unit_price      NUMERIC(10,2) NOT NULL CHECK (unit_price > 0),      -- price in NLe
    stock_quantity  INT           NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
    reorder_level   INT           NOT NULL DEFAULT 20 CHECK (reorder_level >= 0),
    expiry_date     DATE          NOT NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_medicine UNIQUE (medicine_name, strength, dosage_form)
);

-- 1.4 Registered customers (walk-in customers are stored as NULL in sales)
CREATE TABLE customers (
    customer_id    SERIAL       PRIMARY KEY,
    full_name      VARCHAR(100) NOT NULL,
    phone          VARCHAR(20)  NOT NULL UNIQUE,
    address        VARCHAR(150),
    registered_on  DATE         NOT NULL DEFAULT CURRENT_DATE
);

-- 1.5 Pharmacy employees
CREATE TABLE staff (
    staff_id    SERIAL       PRIMARY KEY,
    full_name   VARCHAR(100) NOT NULL,
    job_role    VARCHAR(30)  NOT NULL
                CHECK (job_role IN ('Pharmacist','Pharmacy Assistant','Cashier','Manager')),
    phone       VARCHAR(20)  NOT NULL UNIQUE,
    hire_date   DATE         NOT NULL CHECK (hire_date <= CURRENT_DATE)
);

-- 1.6 Sales header (one row per transaction)
CREATE TABLE sales (
    sale_id         SERIAL        PRIMARY KEY,
    customer_id     INT           REFERENCES customers(customer_id) ON DELETE SET NULL,
    staff_id        INT           NOT NULL REFERENCES staff(staff_id) ON DELETE RESTRICT,
    sale_date       TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    payment_method  VARCHAR(20)   NOT NULL
                    CHECK (payment_method IN ('Cash','Orange Money','Afrimoney','Card')),
    total_amount    NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    status          VARCHAR(15)   NOT NULL DEFAULT 'Completed'
                    CHECK (status IN ('Completed','Cancelled'))
);

-- 1.7 Sales detail (one row per medicine sold in a sale)
CREATE TABLE sale_items (
    item_id      SERIAL        PRIMARY KEY,
    sale_id      INT           NOT NULL REFERENCES sales(sale_id)       ON DELETE CASCADE,
    medicine_id  INT           NOT NULL REFERENCES medicines(medicine_id) ON DELETE RESTRICT,
    quantity     INT           NOT NULL CHECK (quantity > 0),
    unit_price   NUMERIC(10,2) NOT NULL CHECK (unit_price > 0),
    line_total   NUMERIC(12,2) GENERATED ALWAYS AS (quantity * unit_price) STORED,
    CONSTRAINT uq_sale_medicine UNIQUE (sale_id, medicine_id)
);

-- 1.8 Records every delivery received from a supplier
CREATE TABLE restock_log (
    restock_id     SERIAL        PRIMARY KEY,
    medicine_id    INT           NOT NULL REFERENCES medicines(medicine_id),
    supplier_id    INT           NOT NULL REFERENCES suppliers(supplier_id),
    staff_id       INT           NOT NULL REFERENCES staff(staff_id),
    quantity       INT           NOT NULL CHECK (quantity > 0),
    unit_cost      NUMERIC(10,2) NOT NULL CHECK (unit_cost > 0),
    received_date  DATE          NOT NULL DEFAULT CURRENT_DATE
);

-- 1.9 Audit trail: every change to a medicine's stock is logged here (by trigger)
CREATE TABLE stock_audit (
    audit_id        SERIAL       PRIMARY KEY,
    medicine_id     INT          NOT NULL REFERENCES medicines(medicine_id),
    old_quantity    INT          NOT NULL,
    new_quantity    INT          NOT NULL,
    change_amount   INT          GENERATED ALWAYS AS (new_quantity - old_quantity) STORED,
    reason          VARCHAR(100) NOT NULL,
    changed_by      VARCHAR(60)  NOT NULL DEFAULT CURRENT_USER,
    changed_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Indexes on foreign keys / frequently searched columns (faster joins & reports)
CREATE INDEX idx_medicines_category ON medicines(category_id);
CREATE INDEX idx_medicines_supplier ON medicines(supplier_id);
CREATE INDEX idx_sales_customer     ON sales(customer_id);
CREATE INDEX idx_sales_staff        ON sales(staff_id);
CREATE INDEX idx_sales_date         ON sales(sale_date);
CREATE INDEX idx_sale_items_medicine ON sale_items(medicine_id);
CREATE INDEX idx_stock_audit_medicine ON stock_audit(medicine_id);


/* ============================================================================
   SECTION 2 : SAMPLE DATA (currency: New Leone, NLe)
   ============================================================================ */

INSERT INTO categories (category_name, description) VALUES
 ('Antibiotics',            'Medicines that treat bacterial infections'),
 ('Analgesics',             'Pain relievers and fever reducers'),
 ('Antimalarials',          'Treatment of malaria'),
 ('Vitamins & Supplements', 'Vitamins, minerals and nutritional supplements'),
 ('Antihypertensives',      'Medicines for high blood pressure'),
 ('Gastrointestinal',       'Stomach, ulcer and diarrhoea medicines'),
 ('Dermatological',         'Skin creams and ointments'),
 ('Respiratory',            'Asthma and cough medicines'),
 ('Eye & Ear Care',         'Eye drops and ear drops');

INSERT INTO suppliers (supplier_name, contact_phone, email, city) VALUES
 ('Freetown Medical Supplies Ltd', '+23276100001', 'orders@fms.sl',        'Freetown'),
 ('Sierra Pharma Distributors',    '+23277100002', 'sales@sierrapharma.sl','Freetown'),
 ('Bo Health Wholesale',           '+23278100003', 'info@bohealth.sl',     'Bo'),
 ('Kenema Medic Depot',            '+23279100004', 'depot@kenemamedic.sl', 'Kenema'),
 ('West Africa Pharma Link',       '+23230100005', 'supply@wapl.sl',       'Freetown'),
 ('Makeni Pharma Traders',         '+23288100006', 'hello@makenipharma.sl','Makeni');

INSERT INTO medicines
 (medicine_name, dosage_form, strength, category_id, supplier_id, unit_price, stock_quantity, reorder_level, expiry_date) VALUES
 ('Amoxicillin',            'Capsule',   '500mg',    1, 1,  3.50, 240,  50, CURRENT_DATE + 520),
 ('Ciprofloxacin',          'Tablet',    '500mg',    1, 1,  4.00, 180,  40, CURRENT_DATE + 430),
 ('Metronidazole',          'Tablet',    '400mg',    1, 2,  1.50, 300,  60, CURRENT_DATE + 610),
 ('Paracetamol',            'Tablet',    '500mg',    2, 2,  0.50, 800, 150, CURRENT_DATE + 700),
 ('Ibuprofen',              'Tablet',    '400mg',    2, 2,  0.80, 420, 100, CURRENT_DATE + 380),
 ('Diclofenac',             'Tablet',    '50mg',     2, 1,  1.20,  12,  30, CURRENT_DATE + 300),
 ('Artemether/Lumefantrine','Tablet',    '20/120mg', 3, 1, 12.00, 150,  60, CURRENT_DATE + 450),
 ('Artesunate',             'Injection', '60mg',     3, 3, 25.00,  35,  20, CURRENT_DATE + 250),
 ('Quinine',                'Tablet',    '300mg',    3, 3,  6.00,   8,  25, CURRENT_DATE + 200),
 ('Vitamin C',              'Tablet',    '500mg',    4, 4,  0.30, 900, 200, CURRENT_DATE + 600),
 ('Multivitamin',           'Syrup',     '200ml',    4, 4, 18.00,  60,  20, CURRENT_DATE + 350),
 ('Ferrous Sulphate',       'Tablet',    '200mg',    4, 4,  0.40, 500, 100, CURRENT_DATE + 540),
 ('Amlodipine',             'Tablet',    '5mg',      5, 1,  2.50, 140,  40, CURRENT_DATE + 480),
 ('Lisinopril',             'Tablet',    '10mg',     5, 5,  3.00,  90,  30, CURRENT_DATE + 400),
 ('Atenolol',               'Tablet',    '50mg',     5, 5,  2.00,   6,  30, CURRENT_DATE + 60),
 ('Omeprazole',             'Capsule',   '20mg',     6, 2,  2.20, 210,  50, CURRENT_DATE + 500),
 ('Oral Rehydration Salts', 'Sachet',    '20.5g',    6, 3,  1.00, 400, 100, CURRENT_DATE + 700),
 ('Loperamide',             'Capsule',   '2mg',      6, 5,  1.80,  70,  30, CURRENT_DATE + 75),
 ('Hydrocortisone',         'Cream',     '1% 15g',   7, 2,  8.50,  45,  15, CURRENT_DATE + 420),
 ('Salbutamol',             'Inhaler',   '100mcg',   8, 3, 35.00,  25,  10, CURRENT_DATE + 330),
 ('Cotrimoxazole',          'Tablet',    '480mg',    1, 1,  1.00,  15,  30, CURRENT_DATE - 20);   -- already expired

INSERT INTO customers (full_name, phone, address, registered_on) VALUES
 ('Aminata Kamara',   '+23276200001', 'Aberdeen, Freetown',    CURRENT_DATE - 400),
 ('Mohamed Sesay',    '+23277200002', 'Lumley, Freetown',      CURRENT_DATE - 380),
 ('Fatmata Bangura',  '+23278200003', 'Congo Town, Freetown',  CURRENT_DATE - 350),
 ('Ibrahim Conteh',   '+23279200004', 'Wellington, Freetown',  CURRENT_DATE - 300),
 ('Mariama Koroma',   '+23230200005', 'Kissy, Freetown',       CURRENT_DATE - 280),
 ('Abdul Turay',      '+23231200006', 'Hill Station, Freetown',CURRENT_DATE - 240),
 ('Isatu Jalloh',     '+23232200007', 'Goderich, Freetown',    CURRENT_DATE - 200),
 ('Alhaji Mansaray',  '+23233200008', 'Bo Town, Bo',           CURRENT_DATE - 150),
 ('Hawa Sankoh',      '+23234200009', 'Kenema City, Kenema',   CURRENT_DATE - 120),
 ('Sorie Bah',        '+23235200010', 'Murray Town, Freetown', CURRENT_DATE - 90),
 ('Kadiatu Fofanah',  '+23236200011', 'Regent, Freetown',      CURRENT_DATE - 30),   -- never bought
 ('Musa Kargbo',      '+23237200012', 'Makeni Town, Makeni',   CURRENT_DATE - 15);   -- never bought

INSERT INTO staff (full_name, job_role, phone, hire_date) VALUES
 ('Fatima Jalloh',    'Pharmacist',         '+23276300001', CURRENT_DATE - 1500),
 ('Ernest Cole',      'Pharmacist',         '+23277300002', CURRENT_DATE - 1100),
 ('Joseph Kanu',      'Pharmacy Assistant', '+23278300003', CURRENT_DATE - 700),
 ('Memunatu Barrie',  'Cashier',            '+23279300004', CURRENT_DATE - 500),
 ('Ibrahim Sillah',   'Manager',            '+23230300005', CURRENT_DATE - 2000),
 ('Tenneh Lahai',     'Pharmacy Assistant', '+23231300006', CURRENT_DATE - 60);   -- no sales yet

-- Sales headers: sale_id 1..26 are generated in this order.
-- (total_amount is filled in below once the items exist.)
INSERT INTO sales (customer_id, staff_id, sale_date, payment_method, status) VALUES
 (1,    1, CURRENT_TIMESTAMP - INTERVAL '85 days', 'Cash',         'Completed'),  -- 1
 (2,    2, CURRENT_TIMESTAMP - INTERVAL '80 days', 'Orange Money', 'Completed'),  -- 2
 (NULL, 4, CURRENT_TIMESTAMP - INTERVAL '78 days', 'Cash',         'Completed'),  -- 3
 (3,    1, CURRENT_TIMESTAMP - INTERVAL '72 days', 'Afrimoney',    'Completed'),  -- 4
 (4,    2, CURRENT_TIMESTAMP - INTERVAL '70 days', 'Cash',         'Completed'),  -- 5
 (5,    1, CURRENT_TIMESTAMP - INTERVAL '66 days', 'Card',         'Completed'),  -- 6
 (NULL, 3, CURRENT_TIMESTAMP - INTERVAL '63 days', 'Cash',         'Completed'),  -- 7
 (6,    2, CURRENT_TIMESTAMP - INTERVAL '60 days', 'Orange Money', 'Completed'),  -- 8
 (7,    4, CURRENT_TIMESTAMP - INTERVAL '58 days', 'Cash',         'Cancelled'),  -- 9
 (1,    1, CURRENT_TIMESTAMP - INTERVAL '55 days', 'Cash',         'Completed'),  -- 10
 (8,    2, CURRENT_TIMESTAMP - INTERVAL '50 days', 'Afrimoney',    'Completed'),  -- 11
 (2,    1, CURRENT_TIMESTAMP - INTERVAL '47 days', 'Cash',         'Completed'),  -- 12
 (9,    3, CURRENT_TIMESTAMP - INTERVAL '44 days', 'Orange Money', 'Completed'),  -- 13
 (3,    2, CURRENT_TIMESTAMP - INTERVAL '40 days', 'Cash',         'Completed'),  -- 14
 (NULL, 4, CURRENT_TIMESTAMP - INTERVAL '36 days', 'Cash',         'Completed'),  -- 15
 (10,   1, CURRENT_TIMESTAMP - INTERVAL '33 days', 'Card',         'Completed'),  -- 16
 (4,    2, CURRENT_TIMESTAMP - INTERVAL '29 days', 'Cash',         'Completed'),  -- 17
 (5,    1, CURRENT_TIMESTAMP - INTERVAL '25 days', 'Orange Money', 'Completed'),  -- 18
 (1,    3, CURRENT_TIMESTAMP - INTERVAL '21 days', 'Cash',         'Completed'),  -- 19
 (6,    2, CURRENT_TIMESTAMP - INTERVAL '17 days', 'Afrimoney',    'Completed'),  -- 20
 (8,    1, CURRENT_TIMESTAMP - INTERVAL '14 days', 'Cash',         'Completed'),  -- 21
 (2,    4, CURRENT_TIMESTAMP - INTERVAL '10 days', 'Cash',         'Completed'),  -- 22
 (NULL, 5, CURRENT_TIMESTAMP - INTERVAL '7 days',  'Orange Money', 'Completed'),  -- 23
 (9,    1, CURRENT_TIMESTAMP - INTERVAL '4 days',  'Cash',         'Completed'),  -- 24
 (10,   3, CURRENT_TIMESTAMP - INTERVAL '2 days',  'Cash',         'Completed'),  -- 25
 (3,    1, CURRENT_TIMESTAMP - INTERVAL '1 day',   'Card',         'Completed');  -- 26

-- Sales detail: the unit price is copied from the medicine's current price.
INSERT INTO sale_items (sale_id, medicine_id, quantity, unit_price)
SELECT v.sale_id, v.medicine_id, v.qty, m.unit_price
FROM (VALUES
  (1,4,20),(1,1,10),(1,10,10),
  (2,7,2),(2,4,10),
  (3,4,10),(3,5,6),
  (4,13,30),(4,14,30),
  (5,3,14),(5,16,10),(5,17,4),
  (6,8,2),(6,7,1),
  (7,10,20),(7,12,30),
  (8,2,10),(8,5,10),(8,4,20),
  (9,11,2),(9,10,10),
  (10,1,15),(10,4,20),
  (11,13,30),(11,16,14),(11,6,6),
  (12,7,2),(12,9,4),
  (13,4,30),(13,12,30),(13,10,30),
  (14,14,30),(14,15,10),
  (15,17,6),(15,4,10),
  (16,8,1),(16,11,1),
  (17,3,14),(17,2,10),
  (18,5,10),(18,6,6),
  (19,7,2),(19,10,15),
  (20,13,30),(20,4,15),
  (21,19,2),(21,16,14),
  (22,12,30),(22,9,4),
  (23,4,10),(23,5,6),(23,17,5),
  (24,1,10),(24,3,7),
  (25,10,10),(25,11,1),
  (26,7,2),(26,4,12)
) AS v(sale_id, medicine_id, qty)
JOIN medicines m ON m.medicine_id = v.medicine_id;

-- Fill in each sale's total from its items
UPDATE sales s
SET total_amount = COALESCE((SELECT SUM(si.line_total)
                             FROM sale_items si
                             WHERE si.sale_id = s.sale_id), 0);

-- Supplier deliveries already received
INSERT INTO restock_log (medicine_id, supplier_id, staff_id, quantity, unit_cost, received_date) VALUES
 (1,  1, 5, 300, 2.60, CURRENT_DATE - 90),
 (4,  2, 5, 1000,0.30, CURRENT_DATE - 88),
 (7,  1, 5, 200, 9.00, CURRENT_DATE - 75),
 (10, 4, 1, 1000,0.18, CURRENT_DATE - 60),
 (13, 1, 5, 200, 1.80, CURRENT_DATE - 45),
 (16, 2, 1, 250, 1.60, CURRENT_DATE - 30);

-- Quick check that data was loaded
SELECT 'categories' AS table_name, COUNT(*) AS row_count FROM categories
UNION ALL SELECT 'suppliers',   COUNT(*) FROM suppliers
UNION ALL SELECT 'medicines',   COUNT(*) FROM medicines
UNION ALL SELECT 'customers',   COUNT(*) FROM customers
UNION ALL SELECT 'staff',       COUNT(*) FROM staff
UNION ALL SELECT 'sales',       COUNT(*) FROM sales
UNION ALL SELECT 'sale_items',  COUNT(*) FROM sale_items
UNION ALL SELECT 'restock_log', COUNT(*) FROM restock_log
UNION ALL SELECT 'stock_audit', COUNT(*) FROM stock_audit;


/* ============================================================================
   SECTION 3 : ADVANCED SQL QUERIES
   ============================================================================ */

-- A1. Which 5 medicines earn the most revenue? (completed sales only)
--     Uses: INNER JOINs, GROUP BY, aggregate functions, ORDER BY, LIMIT
SELECT m.medicine_name || ' ' || m.strength  AS medicine,
       c.category_name                        AS category,
       SUM(si.quantity)                       AS units_sold,
       SUM(si.line_total)                     AS revenue_nle
FROM sale_items si
INNER JOIN sales      s ON s.sale_id      = si.sale_id
INNER JOIN medicines  m ON m.medicine_id  = si.medicine_id
INNER JOIN categories c ON c.category_id  = m.category_id
WHERE s.status = 'Completed'
GROUP BY m.medicine_id, m.medicine_name, m.strength, c.category_name
ORDER BY revenue_nle DESC
LIMIT 5;

-- A2. Monthly revenue with a running total and month-on-month % change
--     Uses: CTE (WITH), window functions SUM() OVER and LAG()
WITH monthly AS (
    SELECT DATE_TRUNC('month', s.sale_date)::DATE AS sale_month,
           COUNT(DISTINCT s.sale_id)              AS sales_count,
           SUM(si.line_total)                     AS revenue
    FROM sales s
    INNER JOIN sale_items si ON si.sale_id = s.sale_id
    WHERE s.status = 'Completed'
    GROUP BY DATE_TRUNC('month', s.sale_date)
)
SELECT sale_month,
       sales_count,
       revenue,
       SUM(revenue) OVER (ORDER BY sale_month) AS running_total,
       ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY sale_month))
             / NULLIF(LAG(revenue) OVER (ORDER BY sale_month), 0), 1) AS pct_change_vs_prev_month
FROM monthly
ORDER BY sale_month;

-- A3. Which medicines are priced above the average price of their own category?
--     Uses: derived-table (subquery) join with AVG()
SELECT c.category_name,
       m.medicine_name || ' ' || m.strength AS medicine,
       m.unit_price,
       ROUND(ca.avg_price, 2)               AS category_avg_price
FROM medicines m
INNER JOIN categories c ON c.category_id = m.category_id
INNER JOIN (SELECT category_id, AVG(unit_price) AS avg_price
            FROM medicines
            GROUP BY category_id) ca ON ca.category_id = m.category_id
WHERE m.unit_price > ca.avg_price
ORDER BY c.category_name, m.unit_price DESC;


/* ============================================================================
   SECTION 4 : JOINS  (INNER, LEFT and RIGHT)
   ============================================================================ */

-- J1. INNER JOIN - Full invoice lines for two sales (5 tables joined)
--     Question: "What exactly was sold, to whom, and who served them?"
SELECT s.sale_id,
       s.sale_date::DATE        AS sale_date,
       c.full_name              AS customer,
       st.full_name             AS served_by,
       m.medicine_name          AS medicine,
       si.quantity,
       si.unit_price,
       si.line_total
FROM sales s
INNER JOIN customers  c  ON c.customer_id  = s.customer_id
INNER JOIN staff      st ON st.staff_id    = s.staff_id
INNER JOIN sale_items si ON si.sale_id     = s.sale_id
INNER JOIN medicines  m  ON m.medicine_id  = si.medicine_id
WHERE s.sale_id IN (11, 13)
ORDER BY s.sale_id, m.medicine_name;

-- J2. LEFT JOIN - Registered customers who have NEVER bought anything
--     Question: "Which customers should we send a promotion to?"
--     (LEFT JOIN keeps every customer; sale_id IS NULL means no match found)
SELECT c.customer_id, c.full_name, c.phone, c.address, c.registered_on
FROM customers c
LEFT JOIN sales s ON s.customer_id = c.customer_id
WHERE s.sale_id IS NULL
ORDER BY c.registered_on;

-- J3. RIGHT JOIN - Medicines that have NEVER been sold
--     Question: "Which stock is not moving?"
--     (RIGHT JOIN keeps every medicine; item_id IS NULL means never sold)
SELECT m.medicine_id,
       m.medicine_name || ' ' || m.strength AS medicine,
       m.stock_quantity,
       m.expiry_date
FROM sale_items si
RIGHT JOIN medicines m ON m.medicine_id = si.medicine_id
WHERE si.item_id IS NULL
ORDER BY m.medicine_name;

-- J4. RIGHT JOIN - Sales performance of ALL staff (including staff with no sales)
--     Question: "How many sales has each employee handled?"
SELECT st.staff_id,
       st.full_name,
       st.job_role,
       COUNT(s.sale_id)                  AS sales_handled,
       COALESCE(SUM(s.total_amount), 0)  AS total_value_nle
FROM sales s
RIGHT JOIN staff st ON st.staff_id = s.staff_id AND s.status = 'Completed'
GROUP BY st.staff_id, st.full_name, st.job_role
ORDER BY total_value_nle DESC;

-- J5. LEFT JOIN - Supplier overview including suppliers with no medicines yet
--     Question: "How many products and how much stock value does each supplier provide?"
SELECT sp.supplier_name,
       sp.city,
       COUNT(m.medicine_id)                                  AS medicines_supplied,
       COALESCE(SUM(m.stock_quantity), 0)                    AS units_in_stock,
       COALESCE(SUM(m.stock_quantity * m.unit_price), 0)     AS stock_value_nle
FROM suppliers sp
LEFT JOIN medicines m ON m.supplier_id = sp.supplier_id
GROUP BY sp.supplier_id, sp.supplier_name, sp.city
ORDER BY stock_value_nle DESC;


/* ============================================================================
   SECTION 5 : VIEWS  (each view is created, run, and explained)
   ============================================================================ */

-- ---------------------------------------------------------------------------
-- VIEW 1: v_current_stock_report
-- PURPOSE: Gives the pharmacist a live stock report with a status label
--          (Expired / Out of Stock / Low Stock / Expiring Soon / In Stock) and
--          the money value of the stock, without rewriting the 3-table join.
-- ---------------------------------------------------------------------------
CREATE VIEW v_current_stock_report AS
SELECT m.medicine_id,
       m.medicine_name || ' ' || m.strength AS medicine,
       m.dosage_form,
       c.category_name,
       sp.supplier_name,
       m.stock_quantity,
       m.reorder_level,
       m.unit_price,
       (m.stock_quantity * m.unit_price)    AS stock_value,
       m.expiry_date,
       CASE
           WHEN m.expiry_date < CURRENT_DATE           THEN 'Expired'
           WHEN m.stock_quantity = 0                   THEN 'Out of Stock'
           WHEN m.stock_quantity <= m.reorder_level    THEN 'Low Stock'
           WHEN m.expiry_date <= CURRENT_DATE + 90     THEN 'Expiring Soon'
           ELSE 'In Stock'
       END AS stock_status
FROM medicines m
INNER JOIN categories c  ON c.category_id = m.category_id
INNER JOIN suppliers  sp ON sp.supplier_id = m.supplier_id;

-- Run the view: show the items that need attention first
SELECT medicine, category_name, stock_quantity, reorder_level, expiry_date, stock_status
FROM v_current_stock_report
ORDER BY CASE stock_status WHEN 'Expired' THEN 1 WHEN 'Out of Stock' THEN 2
                           WHEN 'Low Stock' THEN 3 WHEN 'Expiring Soon' THEN 4 ELSE 5 END,
         medicine;

-- ---------------------------------------------------------------------------
-- VIEW 2: v_customer_purchase_summary
-- PURPOSE: One row per customer showing number of purchases, total money spent,
--          last purchase date and a loyalty tier. Uses LEFT JOIN so customers
--          who have not bought yet still appear. Helps marketing/loyalty work.
-- ---------------------------------------------------------------------------
CREATE VIEW v_customer_purchase_summary AS
SELECT c.customer_id,
       c.full_name,
       c.phone,
       COUNT(s.sale_id)                    AS total_purchases,
       COALESCE(SUM(s.total_amount), 0)    AS total_spent,
       MAX(s.sale_date)::DATE              AS last_purchase_date,
       CASE
           WHEN COALESCE(SUM(s.total_amount), 0) >= 250 THEN 'Gold'
           WHEN COALESCE(SUM(s.total_amount), 0) >= 100 THEN 'Silver'
           WHEN COALESCE(SUM(s.total_amount), 0) >  0   THEN 'Bronze'
           ELSE 'No purchases yet'
       END AS loyalty_tier
FROM customers c
LEFT JOIN sales s ON s.customer_id = c.customer_id AND s.status = 'Completed'
GROUP BY c.customer_id, c.full_name, c.phone;

-- Run the view
SELECT * FROM v_customer_purchase_summary ORDER BY total_spent DESC, full_name;

-- ---------------------------------------------------------------------------
-- VIEW 3: v_daily_sales_summary
-- PURPOSE: Daily totals (number of sales, units sold, revenue) for completed
--          sales. Used by the manager for end-of-day and trend reports.
-- ---------------------------------------------------------------------------
CREATE VIEW v_daily_sales_summary AS
SELECT s.sale_date::DATE              AS sale_day,
       COUNT(DISTINCT s.sale_id)      AS number_of_sales,
       SUM(si.quantity)               AS units_sold,
       SUM(si.line_total)             AS revenue_nle
FROM sales s
INNER JOIN sale_items si ON si.sale_id = s.sale_id
WHERE s.status = 'Completed'
GROUP BY s.sale_date::DATE;

-- Run the view: the 8 most recent trading days
SELECT * FROM v_daily_sales_summary ORDER BY sale_day DESC LIMIT 8;

-- ---------------------------------------------------------------------------
-- VIEW 4: v_low_stock_reorder_list
-- PURPOSE: Ready-made purchasing list: medicines at/below reorder level with
--          the supplier's phone number and a suggested order quantity
--          (enough to reach 3 x the reorder level).
-- ---------------------------------------------------------------------------
CREATE VIEW v_low_stock_reorder_list AS
SELECT m.medicine_id,
       m.medicine_name || ' ' || m.strength AS medicine,
       m.stock_quantity,
       m.reorder_level,
       GREATEST(m.reorder_level * 3 - m.stock_quantity, 0) AS suggested_order_qty,
       sp.supplier_name,
       sp.contact_phone
FROM medicines m
INNER JOIN suppliers sp ON sp.supplier_id = m.supplier_id
WHERE m.stock_quantity <= m.reorder_level;

-- Run the view
SELECT * FROM v_low_stock_reorder_list ORDER BY medicine;


/* ============================================================================
   SECTION 6 : STORED PROCEDURES
   (Demonstrated in Section 8, after the triggers they work with exist.)
   ============================================================================ */

-- ---------------------------------------------------------------------------
-- PROCEDURE 1: sp_process_sale
-- PURPOSE : Process a complete sale in ONE call: validates the input, creates
--           the sales record, adds every medicine as a sale item. The triggers
--           then check stock/expiry, reduce stock and calculate the total.
--           If any medicine fails validation, the WHOLE sale is rolled back.
-- PARAMS  : customer id (NULL = walk-in), staff id, payment method,
--           array of medicine ids, array of quantities,
--           INOUT sale id (returns the new sale_id).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_process_sale(
    IN    p_customer_id    INT,
    IN    p_staff_id       INT,
    IN    p_payment_method VARCHAR,
    IN    p_medicine_ids   INT[],
    IN    p_quantities     INT[],
    INOUT p_sale_id        INT DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    i        INT;
    v_total  NUMERIC(12,2);
BEGIN
    -- Input validation
    IF p_medicine_ids IS NULL OR COALESCE(array_length(p_medicine_ids, 1), 0) = 0 THEN
        RAISE EXCEPTION 'A sale must contain at least one medicine.';
    END IF;

    IF array_length(p_medicine_ids, 1) <> COALESCE(array_length(p_quantities, 1), 0) THEN
        RAISE EXCEPTION 'Medicine list and quantity list must have the same length.';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM staff WHERE staff_id = p_staff_id) THEN
        RAISE EXCEPTION 'Staff member % does not exist.', p_staff_id;
    END IF;

    IF p_customer_id IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM customers WHERE customer_id = p_customer_id) THEN
        RAISE EXCEPTION 'Customer % does not exist.', p_customer_id;
    END IF;

    -- 1) Create the sale header
    INSERT INTO sales (customer_id, staff_id, payment_method)
    VALUES (p_customer_id, p_staff_id, p_payment_method)
    RETURNING sale_id INTO p_sale_id;

    -- 2) Add each medicine (triggers validate stock, reduce stock, update total)
    FOR i IN 1 .. array_length(p_medicine_ids, 1) LOOP
        INSERT INTO sale_items (sale_id, medicine_id, quantity)
        VALUES (p_sale_id, p_medicine_ids[i], p_quantities[i]);
    END LOOP;

    SELECT total_amount INTO v_total FROM sales WHERE sale_id = p_sale_id;
    RAISE NOTICE 'Sale % processed successfully. Total = NLe %', p_sale_id, v_total;
END;
$$;

CREATE OR REPLACE PROCEDURE sp_restock_medicine(
    IN p_medicine_id INT,
    IN p_staff_id    INT,
    IN p_quantity    INT,
    IN p_unit_cost   NUMERIC,
    IN p_new_expiry  DATE DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_supplier_id INT;
BEGIN
    IF p_quantity IS NULL OR p_quantity <= 0 THEN
        RAISE EXCEPTION 'Restock quantity must be greater than zero.';
    END IF;

    SELECT supplier_id INTO v_supplier_id
    FROM medicines WHERE medicine_id = p_medicine_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Medicine % does not exist.', p_medicine_id;
    END IF;

    IF p_new_expiry IS NOT NULL AND p_new_expiry <= CURRENT_DATE THEN
        RAISE EXCEPTION 'New batch expiry date must be in the future.';
    END IF;

    INSERT INTO restock_log (medicine_id, supplier_id, staff_id, quantity, unit_cost)
    VALUES (p_medicine_id, v_supplier_id, p_staff_id, p_quantity, p_unit_cost);

    -- Tell the audit trigger why the stock is changing
    PERFORM set_config('app.stock_reason', 'Restock from supplier', true);

    UPDATE medicines
    SET stock_quantity = stock_quantity + p_quantity,
        expiry_date    = COALESCE(p_new_expiry, expiry_date)
    WHERE medicine_id = p_medicine_id;

    PERFORM set_config('app.stock_reason', '', true);

    RAISE NOTICE 'Restocked medicine % with % units.', p_medicine_id, p_quantity;
END;
$$;


/* ============================================================================
   SECTION 7 : TRIGGERS  (each trigger = function + CREATE TRIGGER)
   ============================================================================ */

-- ---------------------------------------------------------------------------
-- TRIGGER 1: trg_validate_sale_item
-- EVENT  : INSERT on sale_items
-- TIMING : BEFORE (runs before the row is saved)
-- ACTION : Rejects the sale item if the sale is cancelled, the medicine does
--          not exist, is expired, or there is not enough stock. If no unit
--          price was supplied it copies the medicine's current price. The
--          medicine row is locked (FOR UPDATE) so two cashiers cannot sell
--          the same last units at the same time.
-- WHY    : Prevents invalid operations such as selling expired medicine or
--          selling stock that does not exist - a patient-safety requirement.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_validate_sale_item()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_status  VARCHAR(15);
    v_name    VARCHAR(100);
    v_stock   INT;
    v_expiry  DATE;
    v_price   NUMERIC(10,2);
BEGIN
    SELECT status INTO v_status FROM sales WHERE sale_id = NEW.sale_id;
    IF v_status = 'Cancelled' THEN
        RAISE EXCEPTION 'Cannot add items to cancelled sale %.', NEW.sale_id;
    END IF;

    SELECT medicine_name, stock_quantity, expiry_date, unit_price
    INTO   v_name, v_stock, v_expiry, v_price
    FROM   medicines
    WHERE  medicine_id = NEW.medicine_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Medicine % does not exist.', NEW.medicine_id;
    END IF;

    IF v_expiry < CURRENT_DATE THEN
        RAISE EXCEPTION 'Cannot sell % - it expired on %.', v_name, v_expiry;
    END IF;

    IF v_stock < NEW.quantity THEN
        RAISE EXCEPTION 'Insufficient stock for %: requested %, available %.',
                        v_name, NEW.quantity, v_stock;
    END IF;

    IF NEW.unit_price IS NULL THEN
        NEW.unit_price := v_price;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_validate_sale_item
BEFORE INSERT ON sale_items
FOR EACH ROW EXECUTE FUNCTION fn_validate_sale_item();

-- ---------------------------------------------------------------------------
-- TRIGGER 2: trg_reduce_stock_after_sale
-- EVENT  : INSERT on sale_items
-- TIMING : AFTER (runs after the sale item has been saved successfully)
-- ACTION : Subtracts the quantity sold from medicines.stock_quantity.
-- WHY    : Stock is updated automatically after every sale, so the stock
--          report is always correct and nobody has to update it by hand.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_reduce_stock_after_sale()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM set_config('app.stock_reason', 'Sale #' || NEW.sale_id, true);

    UPDATE medicines
    SET stock_quantity = stock_quantity - NEW.quantity
    WHERE medicine_id = NEW.medicine_id;

    PERFORM set_config('app.stock_reason', '', true);
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_reduce_stock_after_sale
AFTER INSERT ON sale_items
FOR EACH ROW EXECUTE FUNCTION fn_reduce_stock_after_sale();

-- ---------------------------------------------------------------------------
-- TRIGGER 3: trg_update_sale_total
-- EVENT  : INSERT on sale_items
-- TIMING : AFTER
-- ACTION : Recalculates sales.total_amount as the sum of the sale's line totals.
-- WHY    : The total on the receipt always matches the items sold, avoiding
--          manual calculation mistakes.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_update_sale_total()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE sales
    SET total_amount = (SELECT COALESCE(SUM(line_total), 0)
                        FROM sale_items
                        WHERE sale_id = NEW.sale_id)
    WHERE sale_id = NEW.sale_id;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_update_sale_total
AFTER INSERT ON sale_items
FOR EACH ROW EXECUTE FUNCTION fn_update_sale_total();

-- ---------------------------------------------------------------------------
-- TRIGGER 4: trg_prevent_sale_item_change
-- EVENT  : UPDATE or DELETE on sale_items
-- TIMING : BEFORE
-- ACTION : Always raises an error, blocking the change.
-- WHY    : Completed sales are financial records. Editing or deleting them
--          would break stock counts and totals. Mistakes must be handled by
--          cancelling the sale (see trigger 6), which keeps a clear history.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_prevent_sale_item_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Sale items cannot be changed or deleted. Cancel the sale instead.';
END;
$$;

CREATE TRIGGER trg_prevent_sale_item_change
BEFORE UPDATE OR DELETE ON sale_items
FOR EACH ROW EXECUTE FUNCTION fn_prevent_sale_item_change();

-- ---------------------------------------------------------------------------
-- TRIGGER 5: trg_set_medicine_updated_at
-- EVENT  : UPDATE on medicines
-- TIMING : BEFORE
-- ACTION : Sets medicines.updated_at to the current date and time.
-- WHY    : Automatically records when a medicine record (price, stock, expiry)
--          was last changed, without relying on the application to do it.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_set_medicine_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_set_medicine_updated_at
BEFORE UPDATE ON medicines
FOR EACH ROW EXECUTE FUNCTION fn_set_medicine_updated_at();

-- ---------------------------------------------------------------------------
-- TRIGGER 6: trg_audit_stock_change
-- EVENT  : UPDATE of stock_quantity on medicines
-- TIMING : AFTER
-- ACTION : Inserts a row into stock_audit with old quantity, new quantity,
--          who changed it, when, and the reason (sale, restock, cancellation
--          or manual adjustment).
-- WHY    : Gives a permanent audit trail so missing or mismatched stock can
--          be investigated - important for controlled medicines and theft
--          prevention.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_audit_stock_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO stock_audit (medicine_id, old_quantity, new_quantity, reason)
    VALUES (NEW.medicine_id,
            OLD.stock_quantity,
            NEW.stock_quantity,
            COALESCE(NULLIF(current_setting('app.stock_reason', true), ''),
                     'Manual adjustment'));
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_audit_stock_change
AFTER UPDATE OF stock_quantity ON medicines
FOR EACH ROW
WHEN (OLD.stock_quantity IS DISTINCT FROM NEW.stock_quantity)
EXECUTE FUNCTION fn_audit_stock_change();

-- ---------------------------------------------------------------------------
-- TRIGGER 7: trg_handle_sale_status_change
-- EVENT  : UPDATE of status on sales
-- TIMING : AFTER
-- ACTION : When a sale changes to 'Cancelled', returns all its quantities to
--          stock. A cancelled sale can never be re-activated (error).
-- WHY    : Updates the status consequences automatically so stock is not lost
--          when a sale is cancelled, and prevents double-restoring stock.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_handle_sale_status_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.status = 'Cancelled' THEN
        RAISE EXCEPTION 'Sale % is already cancelled and cannot be re-activated.', OLD.sale_id;
    END IF;

    IF NEW.status = 'Cancelled' THEN
        PERFORM set_config('app.stock_reason', 'Cancelled sale #' || NEW.sale_id, true);

        UPDATE medicines m
        SET stock_quantity = m.stock_quantity + si.quantity
        FROM sale_items si
        WHERE si.sale_id = NEW.sale_id
          AND si.medicine_id = m.medicine_id;

        PERFORM set_config('app.stock_reason', '', true);
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_handle_sale_status_change
AFTER UPDATE OF status ON sales
FOR EACH ROW
WHEN (OLD.status IS DISTINCT FROM NEW.status)
EXECUTE FUNCTION fn_handle_sale_status_change();


/* ============================================================================
   SECTION 8 : TESTING & DEMONSTRATION
   ============================================================================ */

-- ---- TEST 1: Stored procedure sp_process_sale (successful sale) -----------
-- Customer 5 buys 10 Paracetamol (id 4), 2 Artemether/Lumefantrine (id 7)
-- and 5 Amlodipine (id 13), served by staff 1, paid by Orange Money.
-- Stock BEFORE:
SELECT medicine_id, medicine_name, stock_quantity
FROM medicines WHERE medicine_id IN (4, 7, 13) ORDER BY medicine_id;

CALL sp_process_sale(5, 1, 'Orange Money', ARRAY[4, 7, 13], ARRAY[10, 2, 5], NULL);

-- Sale header created by the procedure (total filled in by trigger 3):
SELECT sale_id, customer_id, staff_id, payment_method, total_amount, status
FROM sales WHERE sale_id = (SELECT MAX(sale_id) FROM sales);

-- Sale items created (unit price filled in by trigger 1):
SELECT si.sale_id, m.medicine_name, si.quantity, si.unit_price, si.line_total
FROM sale_items si
INNER JOIN medicines m ON m.medicine_id = si.medicine_id
WHERE si.sale_id = (SELECT MAX(sale_id) FROM sales)
ORDER BY si.item_id;

-- Stock AFTER (reduced by trigger 2: expect 790, 148, 135):
SELECT medicine_id, medicine_name, stock_quantity
FROM medicines WHERE medicine_id IN (4, 7, 13) ORDER BY medicine_id;

-- Audit rows written by trigger 6:
SELECT medicine_id, old_quantity, new_quantity, change_amount, reason
FROM stock_audit ORDER BY audit_id;

-- ---- TEST 2: Walk-in sale (customer NULL) with one item -------------------
CALL sp_process_sale(NULL, 4, 'Cash', ARRAY[17], ARRAY[8], NULL);

-- ---- TEST 3: Not enough stock must be rejected (trigger 1) ----------------
-- Atenolol has only 6 units; asking for 50 must fail and leave NO partial sale.
DO $$
DECLARE v_sale INT;
BEGIN
    CALL sp_process_sale(1, 2, 'Cash', ARRAY[15], ARRAY[50], v_sale);
    RAISE NOTICE 'TEST 3 FAILED: the sale should have been rejected.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 3 PASSED - rejected: %', SQLERRM;
END $$;

-- ---- TEST 4: Expired medicine must be rejected (trigger 1) ----------------
DO $$
DECLARE v_sale INT;
BEGIN
    CALL sp_process_sale(1, 2, 'Cash', ARRAY[21], ARRAY[1], v_sale);
    RAISE NOTICE 'TEST 4 FAILED: the sale should have been rejected.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 4 PASSED - rejected: %', SQLERRM;
END $$;

-- ---- TEST 5: Whole sale rolls back if one item is invalid -----------------
-- First item is fine (Paracetamol), second is expired (Cotrimoxazole).
-- The Paracetamol stock must be unchanged afterwards.
SELECT stock_quantity AS paracetamol_stock_before FROM medicines WHERE medicine_id = 4;
DO $$
DECLARE v_sale INT;
BEGIN
    CALL sp_process_sale(2, 2, 'Cash', ARRAY[4, 21], ARRAY[5, 1], v_sale);
    RAISE NOTICE 'TEST 5 FAILED: the sale should have been rejected.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 5 PASSED - whole sale rolled back: %', SQLERRM;
END $$;
SELECT stock_quantity AS paracetamol_stock_after FROM medicines WHERE medicine_id = 4;

-- ---- TEST 6: Procedure input validation (unknown staff member) ------------
DO $$
DECLARE v_sale INT;
BEGIN
    CALL sp_process_sale(1, 999, 'Cash', ARRAY[4], ARRAY[1], v_sale);
    RAISE NOTICE 'TEST 6 FAILED: the sale should have been rejected.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 6 PASSED - rejected: %', SQLERRM;
END $$;

-- ---- TEST 7: Sale items cannot be edited or deleted (trigger 4) -----------
DO $$
BEGIN
    UPDATE sale_items SET quantity = 1 WHERE sale_id = 1;
    RAISE NOTICE 'TEST 7a FAILED: update should have been blocked.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 7a PASSED - update blocked: %', SQLERRM;
END $$;
DO $$
BEGIN
    DELETE FROM sale_items WHERE sale_id = 1;
    RAISE NOTICE 'TEST 7b FAILED: delete should have been blocked.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 7b PASSED - delete blocked: %', SQLERRM;
END $$;

-- ---- TEST 8: updated_at is refreshed automatically (trigger 5) ------------
SELECT pg_sleep(1);
UPDATE medicines SET unit_price = 0.55 WHERE medicine_id = 4;   -- Paracetamol price change
SELECT medicine_name, unit_price, created_at, updated_at,
       (updated_at > created_at) AS updated_at_refreshed
FROM medicines WHERE medicine_id = 4;

-- ---- TEST 9: Cancelling a sale returns stock (trigger 7) ------------------
-- Cancel the sale created in TEST 1 (the Orange Money sale for customer 5).
SELECT medicine_id, stock_quantity AS stock_before_cancel
FROM medicines WHERE medicine_id IN (4, 7, 13) ORDER BY medicine_id;

UPDATE sales SET status = 'Cancelled'
WHERE sale_id = (SELECT MAX(sale_id) - 1 FROM sales);          -- the TEST 1 sale

SELECT medicine_id, stock_quantity AS stock_after_cancel
FROM medicines WHERE medicine_id IN (4, 7, 13) ORDER BY medicine_id;

-- A cancelled sale cannot be re-activated:
DO $$
BEGIN
    UPDATE sales SET status = 'Completed'
    WHERE sale_id = (SELECT MAX(sale_id) - 1 FROM sales);
    RAISE NOTICE 'TEST 9 FAILED: re-activation should have been blocked.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 9 PASSED - re-activation blocked: %', SQLERRM;
END $$;

-- ---- TEST 10: Stored procedure sp_restock_medicine ------------------------
-- Diclofenac (id 6) is low on stock (12 units, reorder level 30).
SELECT medicine_id, medicine_name, stock_quantity, expiry_date
FROM medicines WHERE medicine_id = 6;

CALL sp_restock_medicine(6, 5, 200, 0.80, CURRENT_DATE + 720);

SELECT medicine_id, medicine_name, stock_quantity, expiry_date
FROM medicines WHERE medicine_id = 6;

SELECT restock_id, medicine_id, supplier_id, staff_id, quantity, unit_cost, received_date
FROM restock_log ORDER BY restock_id DESC LIMIT 1;

-- Invalid restock quantity is rejected:
DO $$
BEGIN
    CALL sp_restock_medicine(6, 5, -10, 0.80);
    RAISE NOTICE 'TEST 10 FAILED: negative quantity should have been rejected.';
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TEST 10 PASSED - rejected: %', SQLERRM;
END $$;

-- ---- TEST 11: Table constraints (PK / FK / CHECK / UNIQUE / NOT NULL) -----
DO $$
BEGIN   -- CHECK: price must be positive
    INSERT INTO medicines (medicine_name, dosage_form, strength, category_id, supplier_id,
                           unit_price, stock_quantity, expiry_date)
    VALUES ('Test Drug', 'Tablet', '1mg', 1, 1, -5, 10, CURRENT_DATE + 100);
    RAISE NOTICE 'TEST 11a FAILED';
EXCEPTION WHEN check_violation THEN
    RAISE NOTICE 'TEST 11a PASSED - CHECK blocked a negative price';
END $$;
DO $$
BEGIN   -- FOREIGN KEY: category must exist
    INSERT INTO medicines (medicine_name, dosage_form, strength, category_id, supplier_id,
                           unit_price, stock_quantity, expiry_date)
    VALUES ('Test Drug', 'Tablet', '1mg', 999, 1, 5, 10, CURRENT_DATE + 100);
    RAISE NOTICE 'TEST 11b FAILED';
EXCEPTION WHEN foreign_key_violation THEN
    RAISE NOTICE 'TEST 11b PASSED - FOREIGN KEY blocked an unknown category';
END $$;
DO $$
BEGIN   -- UNIQUE: duplicate customer phone number
    INSERT INTO customers (full_name, phone) VALUES ('Duplicate Phone', '+23276200001');
    RAISE NOTICE 'TEST 11c FAILED';
EXCEPTION WHEN unique_violation THEN
    RAISE NOTICE 'TEST 11c PASSED - UNIQUE blocked a duplicate phone number';
END $$;
DO $$
BEGIN   -- CHECK: only allowed payment methods
    INSERT INTO sales (staff_id, payment_method) VALUES (1, 'Bitcoin');
    RAISE NOTICE 'TEST 11d FAILED';
EXCEPTION WHEN check_violation THEN
    RAISE NOTICE 'TEST 11d PASSED - CHECK blocked an invalid payment method';
END $$;
DO $$
BEGIN   -- CHECK: stock can never go negative
    UPDATE medicines SET stock_quantity = -1 WHERE medicine_id = 1;
    RAISE NOTICE 'TEST 11e FAILED';
EXCEPTION WHEN check_violation THEN
    RAISE NOTICE 'TEST 11e PASSED - CHECK blocked negative stock';
END $$;

-- ---- FINAL CHECK: complete stock audit trail created by the triggers ------
SELECT a.audit_id, m.medicine_name, a.old_quantity, a.new_quantity,
       a.change_amount, a.reason
FROM stock_audit a
INNER JOIN medicines m ON m.medicine_id = a.medicine_id
ORDER BY a.audit_id;


SELECT medicine, stock_quantity, reorder_level, stock_status
FROM v_current_stock_report
WHERE stock_status <> 'In Stock'
ORDER BY medicine;