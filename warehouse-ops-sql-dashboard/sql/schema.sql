-- Warehouse operations data model (SQLite).
-- Mirrors the core tables an ERP exposes for shipping, receiving and inventory.

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS inventory_counts;
DROP TABLE IF EXISTS receipt_lines;
DROP TABLE IF EXISTS receipts;
DROP TABLE IF EXISTS shipment_lines;
DROP TABLE IF EXISTS shipments;
DROP TABLE IF EXISTS items;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id   INTEGER PRIMARY KEY,
    customer_name TEXT NOT NULL,
    region        TEXT NOT NULL
);

CREATE TABLE suppliers (
    supplier_id   INTEGER PRIMARY KEY,
    supplier_name TEXT NOT NULL
);

CREATE TABLE items (
    item_id     INTEGER PRIMARY KEY,
    item_number TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    uom         TEXT NOT NULL,
    unit_price  REAL NOT NULL,
    unit_cost   REAL NOT NULL
);

CREATE TABLE shipments (
    shipment_id   INTEGER PRIMARY KEY,
    customer_id   INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date    TEXT NOT NULL,          -- ISO date
    promise_date  TEXT NOT NULL,
    ship_date     TEXT,                   -- NULL = not shipped yet
    carrier       TEXT NOT NULL
);

CREATE TABLE shipment_lines (
    shipment_line_id INTEGER PRIMARY KEY,
    shipment_id      INTEGER NOT NULL REFERENCES shipments(shipment_id),
    item_id          INTEGER NOT NULL REFERENCES items(item_id),
    qty              REAL NOT NULL,
    unit_price       REAL NOT NULL
);

CREATE TABLE receipts (
    receipt_id    INTEGER PRIMARY KEY,
    supplier_id   INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    po_number     TEXT NOT NULL,
    arrival_date  TEXT NOT NULL,          -- truck at the dock
    received_date TEXT                    -- posted in the ERP; NULL = still on the dock
);

CREATE TABLE receipt_lines (
    receipt_line_id INTEGER PRIMARY KEY,
    receipt_id      INTEGER NOT NULL REFERENCES receipts(receipt_id),
    item_id         INTEGER NOT NULL REFERENCES items(item_id),
    qty_ordered     REAL NOT NULL,
    qty_received    REAL NOT NULL,
    qc_status       TEXT NOT NULL CHECK (qc_status IN ('PASS', 'HOLD', 'REJECT'))
);

CREATE TABLE inventory_counts (
    count_id     INTEGER PRIMARY KEY,
    item_id      INTEGER NOT NULL REFERENCES items(item_id),
    locator      TEXT NOT NULL,
    count_date   TEXT NOT NULL,
    system_qty   REAL NOT NULL,           -- what the ERP says is on hand
    counted_qty  REAL NOT NULL            -- what was physically counted
);

CREATE INDEX idx_ship_dates   ON shipments(ship_date);
CREATE INDEX idx_rcpt_dates   ON receipts(arrival_date);
CREATE INDEX idx_count_dates  ON inventory_counts(count_date);
